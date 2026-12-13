"""Archive and restore Nova's on-disk state.

``create_backup`` packs Nova's state files from the Home Assistant config
directory into a timestamped ``.tar.gz`` under ``nova_backups``;
``restore_backup`` unpacks one (the newest by default) back into the config
directory. Both are blocking and meant to run in an executor."""

from __future__ import annotations

import contextlib
import glob
import logging
import os
import posixpath
import sqlite3
import stat
import tarfile
import tempfile
import threading
import time
from typing import Any

_LOGGER = logging.getLogger(__name__)

# Top-level names (relative to the config dir) that make up Nova's state.
_STATE_PATHS = [
    "nova",
    "nova.db",
    "nova_memory",
    "nova_persona.txt",
    "nova_routines.yaml",
    ".nova_learned.json",
    ".nova_ignore_rules.json",
]
_BACKUP_SUBDIR = "nova_backups"

# Held while an archive takes its final name, so two backups in the same
# second cannot pick the same one.
_NAME_LOCK = threading.Lock()


def _archive_target(config_dir: str, link: str) -> str | None:
    """Where ``link`` resolves to, as a path inside the archive, or None when
    that is outside every state path. A state path that is itself a link (a
    data folder on another disk) counts as the place it points to."""
    target = os.path.realpath(link)
    root = os.path.realpath(config_dir)
    for name in _STATE_PATHS:
        allowed = os.path.realpath(os.path.join(root, name))
        if os.path.commonpath([allowed, target]) == allowed:
            rest = os.path.relpath(target, allowed)
            return name if rest == "." else posixpath.join(name, *rest.split(os.sep))
    return None


def _linked_state(config_dir: str) -> dict[str, str]:
    """State paths that are themselves links, mapped to what they resolve to."""
    linked = {}
    for name in _STATE_PATHS:
        source = os.path.join(config_dir, name)
        if os.path.islink(source) and os.path.exists(source):
            linked[name] = os.path.realpath(source)
    return linked


# Files SQLite keeps beside a database in write-ahead mode.
_DB_SIDE_SUFFIXES = ("-wal", "-shm", "-journal")
_SQLITE_MAGIC = b"SQLite format 3\x00"


def _is_sqlite(path: str) -> bool:
    """Whether the file starts with SQLite's own header. SQLite would treat a
    file of one byte, or none, as an empty database and quietly rewrite it, so
    only a file with the real header is snapshotted."""
    try:
        with open(path, "rb") as handle:
            return handle.read(len(_SQLITE_MAGIC)) == _SQLITE_MAGIC
    except OSError:
        return False


def _database_snapshots(root: str, arcroot: str, snap_dir: str) -> dict[str, tuple[str, str]]:
    """{archive name: (snapshot, original)} for each SQLite database under
    ``root``, copied with SQLite's own backup so each is whole and in one
    piece. A raw copy of a database being written can be torn, and its -wal
    and -shm files are copied at other moments. A ``.db`` file SQLite cannot
    read is left out, and is archived as it is."""
    if os.path.isfile(root) and not os.path.islink(root):
        candidates = [(root, arcroot)]
    else:
        candidates = []
        for folder, _dirs, files in os.walk(root):
            for filename in sorted(files):
                path = os.path.join(folder, filename)
                rel = os.path.relpath(path, root)
                candidates.append((path, posixpath.join(arcroot, *rel.split(os.sep))))
    # Opened through the one helper every Nova database uses, with its pragmas
    # off so a backup never changes a database's journal mode. Imported here
    # because this module also loads without the rest of Nova.
    from .persistence import sqlite as _store
    plain: dict[str, Any] = dict(busy_timeout_ms=None, wal=False, row_factory=False, mkdir=False)
    found: dict[str, tuple[str, str]] = {}
    for source, arcname in candidates:
        if not source.endswith(".db") or os.path.islink(source) or not _is_sqlite(source):
            continue
        target = os.path.join(snap_dir, f"{len(found)}.db")
        try:
            with contextlib.closing(_store.connect(source, timeout=10, **plain)) as src, \
                    contextlib.closing(_store.connect(target, **plain)) as dst:
                src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            _LOGGER.warning("Backup copied %s as it is: SQLite could not snapshot it (%s)",
                            arcname, exc)
            with contextlib.suppress(OSError):
                os.unlink(target)
            continue
        found[arcname] = (target, source)
    return found


# Home Assistant's backup hooks (13 Dec 2026). The Supervisor copies
# <config>/nova file by file and skips -shm files only at the top of the
# config folder. When a database's last connection closes mid-copy, SQLite
# deletes its -shm and -wal files and the whole backup fails. One connection
# held open from async_pre_backup to async_post_backup keeps them.
_held: list[sqlite3.Connection] = []


def _hold_databases(folder: str) -> list[sqlite3.Connection]:
    """An open connection to each SQLite database in ``folder``, each having
    read once so it holds the -shm file. Opened with the pragmas off, so the
    journal mode is never changed."""
    from .persistence import sqlite as _store
    held = []
    for path in sorted(glob.glob(os.path.join(folder, "*.db"))):
        if not _is_sqlite(path):
            continue
        try:
            conn = _store.connect(path, timeout=10, busy_timeout_ms=None, wal=False,
                                  row_factory=False, mkdir=False)
        except sqlite3.Error as exc:
            _LOGGER.warning("Backup could not hold %s open (%s)", path, exc)
            continue
        try:
            conn.execute("PRAGMA schema_version").fetchone()
        except sqlite3.Error as exc:
            conn.close()
            _LOGGER.warning("Backup could not hold %s open (%s)", path, exc)
            continue
        held.append(conn)
    return held


async def async_pre_backup(hass) -> None:
    """Before Home Assistant backs up: hold Nova's databases open."""
    _held.extend(await hass.async_add_executor_job(_hold_databases, hass.config.path("nova")))


async def async_post_backup(hass) -> None:
    """After Home Assistant's backup: let them go."""
    held = _held[:]
    _held.clear()

    def close_all() -> None:
        for conn in held:
            conn.close()

    await hass.async_add_executor_job(close_all)


def create_backup(config_dir: str) -> str:
    """Write a gzip tarball of the present state paths and return its path.
    SQLite databases go in as consistent snapshots, without their -wal and
    -shm files."""
    backup_dir = os.path.join(config_dir, _BACKUP_SUBDIR)
    os.makedirs(backup_dir, exist_ok=True)

    def skip_outside_links(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
        if not info.issym():
            return info
        inside = _archive_target(config_dir, os.path.join(config_dir, info.name))
        if inside is None:
            _LOGGER.warning("Backup skipped %s: it is a link to outside Nova's data", info.name)
            return None
        if os.path.isabs(info.linkname):
            # Restore refuses a link stored by its full path; store it
            # relative to its own folder so it points at the same file.
            info.linkname = posixpath.relpath(inside, posixpath.dirname(info.name) or ".")
        return info

    stamp = time.strftime("%Y%m%d-%H%M%S")

    # Written under a temporary name (owner-only from creation, and not
    # matched by the restore glob), then moved into place only on success.
    fd, tmp = tempfile.mkstemp(prefix=".nova-state-", suffix=".tmp", dir=backup_dir)
    try:
        with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w:gz") as tar, \
                tempfile.TemporaryDirectory(prefix=".nova-snap-", dir=backup_dir) as snap_dir:
            linked = _linked_state(config_dir)
            for name in _STATE_PATHS:
                source = os.path.join(config_dir, name)
                if os.path.exists(source):
                    # A state path that is a link is backed up as what it
                    # points to, not as the link.
                    real = linked.get(name, source)
                    snapshots = _database_snapshots(real, name, snap_dir)
                    left_out = set(snapshots) | {a + sfx for a in snapshots
                                                 for sfx in _DB_SIDE_SUFFIXES}

                    def keep(info: tarfile.TarInfo, _left_out=left_out):
                        return None if info.name in _left_out else skip_outside_links(info)

                    tar.add(real, arcname=name, filter=keep)
                    for arcname, (snapshot, original) in snapshots.items():
                        # The snapshot under the original's name, mode and date.
                        info = tar.gettarinfo(snapshot, arcname=arcname)
                        status = os.stat(original)
                        info.mode, info.mtime = stat.S_IMODE(status.st_mode), status.st_mtime
                        with open(snapshot, "rb") as snap_file:
                            tar.addfile(info, snap_file)

        with _NAME_LOCK:
            path = os.path.join(backup_dir, f"nova-state-{stamp}.tar.gz")
            count = 1
            while os.path.lexists(path):
                path = os.path.join(backup_dir, f"nova-state-{stamp}-{count}.tar.gz")
                count += 1
            os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
    return path


def restore_backup(config_dir: str, archive: str = "") -> str:
    """Extract an archive (default: newest by modification time) into ``config_dir``.

    The archive must be in the backups folder, and every member must be Nova
    state (9.9.0): otherwise ValueError is raised and nothing is touched."""
    backup_dir = os.path.join(config_dir, _BACKUP_SUBDIR)

    if not archive:
        candidates = glob.glob(os.path.join(backup_dir, "nova-state-*.tar.gz"))
        if not candidates:
            raise FileNotFoundError(f"no Nova backups found in {backup_dir}")
        path = max(candidates, key=lambda p: (os.stat(p).st_mtime_ns, p))
    else:
        path = archive if os.path.isabs(archive) else os.path.join(backup_dir, archive)
    _check_inside(backup_dir, path)
    if not os.path.exists(path):
        raise FileNotFoundError(path)

    linked = _linked_state(config_dir)
    with tarfile.open(path, "r:gz") as tar:
        _check_members(path, tar.getmembers())
        _clear_stale_side_files(config_dir, linked, tar.getmembers())
        if not linked:
            tar.extractall(config_dir, filter="data")
            return path
        # A state path that is a link here is restored into the place it
        # points to; the data filter is then applied to that place.
        members = tar.getmembers()
        tar.extractall(config_dir, filter="data", members=[
            m for m in members if _top(m.name) not in linked])
        for name, target in linked.items():
            if os.path.isdir(target):
                # Into the folder itself, so nothing can land beside it.
                dest = target
                moved = [_moved(m, name + "/", "") for m in members
                         if m.name.startswith(name + "/")]
            else:
                dest = os.path.dirname(target)
                moved = [_moved(m, name, os.path.basename(target)) for m in members
                         if m.name == name]
            if moved:
                tar.extractall(dest, filter="data", members=moved)
    return path


def _check_inside(backup_dir: str, path: str) -> None:
    """Refuse an archive that is not in the backups folder once links and
    ``..`` are resolved. The folder itself may be a link (to another disk)."""
    root = os.path.realpath(backup_dir)
    if os.path.commonpath([root, os.path.realpath(path)]) != root:
        raise ValueError(f"{path} is not in the Nova backups folder {backup_dir}, "
                         "so nothing was restored")


def _check_members(path: str, members) -> None:
    """Refuse the whole archive if any member is not Nova state: a name
    outside the state list, a full path, or one that climbs with ``..``."""
    for member in members:
        name = member.name
        parts = name.split("/")
        # A full path has an empty first part, which is not in the list.
        if parts[0] not in _STATE_PATHS or ".." in parts:
            raise ValueError(f"{path} holds {name}, which is not Nova state, "
                             "so nothing was restored")


def _clear_stale_side_files(config_dir: str, linked: dict[str, str], members) -> None:
    """Delete the -wal, -shm and -journal files beside each database the
    archive is about to replace. A leftover one belongs to the old database
    and must not be applied to the restored one. Done before extracting, so an
    older archive that carries its own side files keeps them."""
    for member in members:
        if not (member.isfile() and member.name.endswith(".db")):
            continue
        top = _top(member.name)
        if top in linked:
            rest = member.name.split("/")[1:]
            final = os.path.join(linked[top], *rest) if rest else linked[top]
        else:
            final = os.path.join(config_dir, member.name)
        for suffix in _DB_SIDE_SUFFIXES:
            with contextlib.suppress(OSError):
                os.unlink(final + suffix)


def _top(member_name: str) -> str:
    return member_name.split("/", 1)[0]


def _moved(member: tarfile.TarInfo, old: str, new: str) -> tarfile.TarInfo:
    """``member`` with its leading ``old`` swapped for ``new`` (a hard link's
    target too, so it still names the same member)."""
    def swap(name: str) -> str:
        return new + name[len(old):] if name.startswith(old) else name
    changes: dict[str, Any] = {"name": swap(member.name)}
    if member.islnk():
        changes["linkname"] = swap(member.linkname)
    return member.replace(**changes, deep=False)
