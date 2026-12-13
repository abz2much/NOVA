"""Acceptance tests for the Nova state backup/restore module, written from
its behaviour spec (archive layout, permissions, archive selection,
extraction safety and the documented quirks)."""
import importlib.util
import io
import os
import sqlite3
import stat
import tarfile
import time
from pathlib import Path

import pytest
import logging

STAMP_FORMAT = "%Y%m%d-%H%M%S"


@pytest.fixture
def bk(load):
    return load("backup")


@pytest.fixture
def fixed_stamp(monkeypatch):
    """Freeze the timestamp and record the format strings asked for."""
    seen = []

    def fake(fmt, *rest):
        seen.append((fmt, rest))
        return "20300102-030405"

    monkeypatch.setattr(time, "strftime", fake)
    return seen


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _populate(root: Path) -> None:
    _write(root / "nova" / "store.db", "STORE")
    _write(root / "nova" / "config.json", '{"k": 1}')
    _write(root / "nova" / "docs" / "note.md", "NOTE")
    _write(root / "nova.db", "KEYWORDS")
    _write(root / "nova_memory" / "index.bin", "VECTORS")
    _write(root / "nova_persona.txt", "PERSONA")
    _write(root / "nova_routines.yaml", "routines: []")
    _write(root / ".nova_learned.json", "{}")
    _write(root / ".nova_ignore_rules.json", "{}")


def _names(archive: str) -> list[str]:
    with tarfile.open(archive, "r:gz") as tar:
        return tar.getnames()


def _make_tgz(path: Path, members) -> Path:
    """members: iterable of (name, bytes | None, mode, linkname)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        for name, data, mode, link in members:
            info = tarfile.TarInfo(name)
            if link is not None:
                info.type = tarfile.SYMTYPE
                info.linkname = link
                tar.addfile(info)
            else:
                info.size = len(data)
                info.mode = mode
                tar.addfile(info, io.BytesIO(data))
    return path


# ── module contract ──────────────────────────────────────────────────────────

def test_constants_have_exact_values(bk):
    assert bk._STATE_PATHS == [
        "nova", "nova.db", "nova_memory", "nova_persona.txt", "nova_routines.yaml",
        ".nova_learned.json", ".nova_ignore_rules.json"]
    assert isinstance(bk._STATE_PATHS, list)
    assert bk._BACKUP_SUBDIR == "nova_backups"


def test_module_loads_standalone_without_home_assistant():
    path = Path(__file__).resolve().parents[2] / "custom_components" / "nova" / "backup.py"
    spec = importlib.util.spec_from_file_location("standalone_backup_mod", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert callable(mod.create_backup) and callable(mod.restore_backup)


def test_restore_archive_argument_defaults_to_empty_string(bk):
    import inspect
    sig = inspect.signature(bk.restore_backup)
    assert list(sig.parameters) == ["config_dir", "archive"]
    assert sig.parameters["archive"].default == ""
    assert list(inspect.signature(bk.create_backup).parameters) == ["config_dir"]


# ── create_backup ────────────────────────────────────────────────────────────

def test_create_names_archive_from_local_timestamp(bk, tmp_path, fixed_stamp):
    out = bk.create_backup(str(tmp_path))
    assert out == os.path.join(str(tmp_path), "nova_backups",
                               "nova-state-20300102-030405.tar.gz")
    assert fixed_stamp == [(STAMP_FORMAT, ())]
    assert os.path.isfile(out)


def test_create_real_timestamp_shape(bk, tmp_path):
    out = os.path.basename(bk.create_backup(str(tmp_path)))
    assert out.startswith("nova-state-") and out.endswith(".tar.gz")
    stamp = out[len("nova-state-"):-len(".tar.gz")]
    time.strptime(stamp, STAMP_FORMAT)


def test_create_returns_unnormalised_join(bk, tmp_path, fixed_stamp):
    cfg = str(tmp_path) + "/"
    out = bk.create_backup(cfg)
    assert out == os.path.join(cfg, "nova_backups", "nova-state-20300102-030405.tar.gz")


def test_create_makes_backup_folder_and_tolerates_existing(bk, tmp_path, fixed_stamp):
    assert not (tmp_path / "nova_backups").exists()
    bk.create_backup(str(tmp_path))
    assert (tmp_path / "nova_backups").is_dir()
    _write(tmp_path / "nova_backups" / "keep.txt", "x")
    bk.create_backup(str(tmp_path))
    assert (tmp_path / "nova_backups" / "keep.txt").read_text() == "x"


def test_create_creates_missing_config_dir(bk, tmp_path, fixed_stamp):
    cfg = tmp_path / "does" / "not" / "exist"
    out = bk.create_backup(str(cfg))
    assert cfg.is_dir() and os.path.isfile(out)
    assert _names(out) == []


def test_archive_is_owner_only(bk, tmp_path, fixed_stamp):
    _populate(tmp_path)
    out = bk.create_backup(str(tmp_path))
    assert stat.S_IMODE(os.stat(out).st_mode) == 0o600


def test_archive_owner_only_even_with_permissive_umask(bk, tmp_path, fixed_stamp):
    old = os.umask(0)
    try:
        out = bk.create_backup(str(tmp_path))
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(out).st_mode) == 0o600


def test_same_second_archive_gets_a_suffix_and_leaves_the_first(bk, tmp_path, fixed_stamp):
    target = _write(tmp_path / "nova_backups" / "nova-state-20300102-030405.tar.gz",
                    "not an archive at all " * 50)
    os.chmod(target, 0o644)
    _write(tmp_path / "nova.db", "FRESH")
    out = bk.create_backup(str(tmp_path))
    assert out == str(tmp_path / "nova_backups" / "nova-state-20300102-030405-1.tar.gz")
    assert stat.S_IMODE(os.stat(out).st_mode) == 0o600
    assert _names(out) == ["nova.db"]
    assert target.read_text() == "not an archive at all " * 50
    assert len(list((tmp_path / "nova_backups").iterdir())) == 2


def test_archive_holds_all_state_paths_with_relative_names(bk, tmp_path, fixed_stamp):
    _populate(tmp_path)
    out = bk.create_backup(str(tmp_path))
    names = _names(out)
    assert set(names) == {
        "nova", "nova/store.db", "nova/config.json", "nova/docs", "nova/docs/note.md",
        "nova.db", "nova_memory", "nova_memory/index.bin",
        "nova_persona.txt", "nova_routines.yaml",
        ".nova_learned.json", ".nova_ignore_rules.json",
    }
    assert not any(n.startswith("/") or str(tmp_path) in n for n in names)


def test_archive_member_order_follows_state_list(bk, tmp_path, fixed_stamp):
    _populate(tmp_path)
    names = _names(bk.create_backup(str(tmp_path)))
    tops = []
    for n in names:
        top = n.split("/")[0]
        if not tops or tops[-1] != top:
            tops.append(top)
    assert tops == bk._STATE_PATHS
    # within a directory, entries come in sorted order
    nova_kids = [n for n in names if n.startswith("nova/") and n.count("/") == 1]
    assert nova_kids == sorted(nova_kids)


def test_archive_contents_round_trip_byte_for_byte(bk, tmp_path, fixed_stamp):
    _populate(tmp_path)
    out = bk.create_backup(str(tmp_path))
    with tarfile.open(out, "r:gz") as tar:
        assert tar.extractfile("nova/docs/note.md").read() == b"NOTE"
        assert tar.extractfile("nova_routines.yaml").read() == b"routines: []"


def test_archive_excludes_everything_else(bk, tmp_path, fixed_stamp):
    _populate(tmp_path)
    _write(tmp_path / ".nova_learned.json", "{}")
    _write(tmp_path / "configuration.yaml", "x: 1")
    _write(tmp_path / "secrets.yaml", "pw: y")
    _write(tmp_path / "nova_extra.txt", "z")
    _write(tmp_path / "nova_backups" / "nova-state-19990101-000000.tar.gz", "old")
    names = _names(bk.create_backup(str(tmp_path)))
    for bad in ("configuration.yaml", "secrets.yaml",
                "nova_extra.txt", "nova_backups"):
        assert not any(n == bad or n.startswith(bad + "/") for n in names)


def test_missing_state_paths_are_skipped(bk, tmp_path, fixed_stamp):
    _write(tmp_path / "nova_persona.txt", "P")
    assert _names(bk.create_backup(str(tmp_path))) == ["nova_persona.txt"]


def test_empty_state_still_writes_valid_archive(bk, tmp_path, fixed_stamp):
    out = bk.create_backup(str(tmp_path))
    assert _names(out) == []


def test_state_path_may_be_file_or_directory(bk, tmp_path, fixed_stamp):
    _write(tmp_path / "nova", "a plain file named nova")
    (tmp_path / "nova.db").mkdir()
    _write(tmp_path / "nova.db" / "inner", "i")
    names = _names(bk.create_backup(str(tmp_path)))
    assert names == ["nova", "nova.db", "nova.db/inner"]


# ── live SQLite databases ────────────────────────────────────────────────────

def _live_database(path: Path, rows: int = 50) -> sqlite3.Connection:
    """A database in write-ahead mode that is still open, with its rows only
    in the -wal file, as Nova's databases are while it runs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.executemany("INSERT INTO t VALUES (?)", [(n,) for n in range(rows)])
    conn.commit()
    return conn


def _rows_in(archive: str, member: str, tmp_path: Path) -> int:
    with tarfile.open(archive, "r:gz") as tar:
        data = tar.extractfile(member).read()
    copy = tmp_path / "extracted.db"
    copy.write_bytes(data)
    with sqlite3.connect(copy) as conn:
        return conn.execute("SELECT COUNT(*) FROM t").fetchone()[0]


def test_a_live_database_is_backed_up_as_one_consistent_file(bk, tmp_path, fixed_stamp):
    """A raw copy of a database that is being written can be torn, and its
    -wal and -shm files are copied at other moments than the database."""
    conn = _live_database(tmp_path / "nova" / "patterns.db")
    try:
        out = bk.create_backup(str(tmp_path))
    finally:
        conn.close()
    names = _names(out)
    assert "nova/patterns.db" in names
    assert not [n for n in names if n.endswith(("-wal", "-shm"))]
    assert _rows_in(out, "nova/patterns.db", tmp_path) == 50


class _Hass:
    """Just what Home Assistant's backup hooks use."""

    def __init__(self, root: Path):
        self.config = type("C", (), {"path": lambda _self, *p: str(root.joinpath(*p))})()

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)


async def test_database_side_files_stay_while_home_assistant_backs_up(bk, tmp_path):
    """The Supervisor copies <config>/nova file by file and skips -shm files
    only at the top of the config folder. On 13 Dec 2026 a Nova connection
    closed mid-copy, SQLite deleted patterns.db-shm, and the backup failed."""
    db = tmp_path / "nova" / "patterns.db"
    conn = _live_database(db)
    hass = _Hass(tmp_path)
    await bk.async_pre_backup(hass)
    conn.close()  # Nova's own last connection closes during the backup
    assert Path(f"{db}-shm").exists() and Path(f"{db}-wal").exists()
    await bk.async_post_backup(hass)
    assert not Path(f"{db}-shm").exists()


def test_a_state_path_that_is_a_database_is_backed_up_the_same_way(bk, tmp_path, fixed_stamp):
    conn = _live_database(tmp_path / "nova.db", rows=7)
    try:
        out = bk.create_backup(str(tmp_path))
    finally:
        conn.close()
    assert _names(out) == ["nova.db"]
    assert _rows_in(out, "nova.db", tmp_path) == 7


@pytest.mark.parametrize("content", [b"not a database at all", b"K", b""],
                         ids=["text", "one byte", "empty"])
def test_a_file_that_is_not_a_database_is_still_copied_as_it_is(
        bk, tmp_path, fixed_stamp, content):
    """SQLite would turn a file of one byte, or none, into a blank database."""
    (tmp_path / "nova").mkdir()
    (tmp_path / "nova" / "odd.db").write_bytes(content)
    out = bk.create_backup(str(tmp_path))
    with tarfile.open(out, "r:gz") as tar:
        assert tar.extractfile("nova/odd.db").read() == content


def test_restore_clears_a_stale_wal_before_the_restored_database(bk, tmp_path, fixed_stamp):
    """A leftover -wal from the database being replaced must not be applied to
    the restored one."""
    conn = _live_database(tmp_path / "nova" / "patterns.db", rows=3)
    try:
        bk.create_backup(str(tmp_path))
    finally:
        conn.close()
    (tmp_path / "nova" / "patterns.db").unlink()
    _write(tmp_path / "nova" / "patterns.db-wal", "STALE WAL FROM ANOTHER DATABASE")
    _write(tmp_path / "nova" / "patterns.db-shm", "STALE SHM")
    bk.restore_backup(str(tmp_path))
    assert not (tmp_path / "nova" / "patterns.db-wal").exists()
    assert not (tmp_path / "nova" / "patterns.db-shm").exists()
    with sqlite3.connect(tmp_path / "nova" / "patterns.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3


def test_top_level_symlink_is_backed_up_as_its_target(bk, tmp_path, fixed_stamp):
    # 8.49.12: a state path that is itself a link (a data folder on another
    # disk) is trusted and archived as what it points to.
    real = tmp_path / "elsewhere"
    _write(real / "big.db", "DATA")
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    os.symlink(real, cfg / "nova")
    out = bk.create_backup(str(cfg))
    assert _names(out) == ["nova", "nova/big.db"]


def test_dangling_top_level_symlink_is_skipped(bk, tmp_path, fixed_stamp):
    os.symlink(tmp_path / "gone", tmp_path / "nova.db")
    assert _names(bk.create_backup(str(tmp_path))) == []


def test_nested_symlink_kept_as_symlink(bk, tmp_path, fixed_stamp):
    _write(tmp_path / "nova" / "real.txt", "R")
    os.symlink("real.txt", tmp_path / "nova" / "alias.txt")
    out = bk.create_backup(str(tmp_path))
    with tarfile.open(out, "r:gz") as tar:
        m = tar.getmember("nova/alias.txt")
    assert m.issym() and m.linkname == "real.txt"


def test_write_failure_propagates_and_leaves_no_file(bk, tmp_path, fixed_stamp, monkeypatch):
    _populate(tmp_path)

    class Boom(OSError):
        pass

    def broken_add(self, *a, **k):
        raise Boom("cannot read")

    monkeypatch.setattr(tarfile.TarFile, "add", broken_add)
    with pytest.raises(Boom):
        bk.create_backup(str(tmp_path))
    assert list((tmp_path / "nova_backups").iterdir()) == []


# ── restore_backup: choosing the archive ────────────────────────────────────

def test_restore_without_archives_raises_with_folder_in_message(bk, tmp_path):
    with pytest.raises(FileNotFoundError) as err:
        bk.restore_backup(str(tmp_path))
    assert str(err.value) == "no Nova backups found in " + os.path.join(
        str(tmp_path), "nova_backups")
    assert not (tmp_path / "nova_backups").exists()


def test_restore_with_empty_backup_folder_raises(bk, tmp_path):
    (tmp_path / "nova_backups").mkdir()
    _write(tmp_path / "nova_backups" / "other.tar.gz", "x")
    _write(tmp_path / "nova_backups" / "nova-state-1.tgz", "x")
    with pytest.raises(FileNotFoundError):
        bk.restore_backup(str(tmp_path))




def test_restore_newest_file_wins_whatever_its_name(bk, tmp_path):
    bdir = tmp_path / "nova_backups"
    _make_tgz(bdir / "nova-state-20991231-235959.tar.gz",
              [("nova_persona.txt", b"stamp", 0o644, None)])
    odd = _make_tgz(bdir / "nova-state-zzz.tar.gz", [("nova_persona.txt", b"odd", 0o644, None)])
    assert bk.restore_backup(str(tmp_path)) == str(odd)
    assert (tmp_path / "nova_persona.txt").read_text() == "odd"


def test_restore_none_means_latest(bk, tmp_path):
    arc = _make_tgz(tmp_path / "nova_backups" / "nova-state-20200101-000000.tar.gz",
                    [("nova_persona.txt", b"1", 0o644, None)])
    assert bk.restore_backup(str(tmp_path), None) == str(arc)


def test_restore_relative_name_resolves_in_backup_folder(bk, tmp_path):
    bdir = tmp_path / "nova_backups"
    _make_tgz(bdir / "nova-state-20990101-000000.tar.gz",
              [("nova_persona.txt", b"newest", 0o644, None)])
    chosen = _make_tgz(bdir / "custom-name.tar.gz", [("nova_persona.txt", b"chosen", 0o644, None)])
    used = bk.restore_backup(str(tmp_path), "custom-name.tar.gz")
    assert used == os.path.join(str(bdir), "custom-name.tar.gz") == str(chosen)
    assert (tmp_path / "nova_persona.txt").read_text() == "chosen"


def test_restore_relative_subpath_joined_literally(bk, tmp_path):
    _make_tgz(tmp_path / "nova_backups" / "sub" / "a.tar.gz", [("nova_persona.txt", b"s", 0o644, None)])
    used = bk.restore_backup(str(tmp_path), "sub/a.tar.gz")
    assert used == os.path.join(str(tmp_path), "nova_backups", "sub/a.tar.gz")


def _archive_outside(tmp_path: Path, how: str) -> tuple[Path, str]:
    """A config folder and an archive argument that leads out of its
    backups folder: up with .., by a full path, or through a link."""
    cfg = tmp_path / "cfg"
    (cfg / "nova_backups").mkdir(parents=True)
    arc = _make_tgz(tmp_path / "far" / "away.tar.gz",
                    [("nova_persona.txt", b"ESCAPED", 0o644, None)])
    if how == "dotdot":
        return cfg, "../../far/away.tar.gz"
    if how == "absolute":
        return cfg, str(arc)
    os.symlink(arc, cfg / "nova_backups" / "linked.tar.gz")
    return cfg, "linked.tar.gz"


@pytest.mark.parametrize("how", ["dotdot", "absolute", "link"])
def test_restore_refuses_an_archive_outside_the_backup_folder(bk, tmp_path, how):
    cfg, archive = _archive_outside(tmp_path, how)
    with pytest.raises(ValueError, match="not in the Nova backups folder"):
        bk.restore_backup(str(cfg), archive)
    assert not (cfg / "nova_persona.txt").exists()


def test_restore_accepts_a_full_path_inside_the_backup_folder(bk, tmp_path):
    arc = _make_tgz(tmp_path / "nova_backups" / "mine.tar.gz",
                    [("nova_persona.txt", b"A", 0o644, None)])
    assert bk.restore_backup(str(tmp_path), str(arc)) == str(arc)
    assert (tmp_path / "nova_persona.txt").read_text() == "A"


def test_restore_follows_a_backup_folder_that_is_itself_a_link(bk, tmp_path):
    store = tmp_path / "usb" / "backups"
    _make_tgz(store / "nova-state-20200101-000000.tar.gz",
              [("nova_persona.txt", b"FROM USB", 0o644, None)])
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    os.symlink(store, cfg / "nova_backups")
    bk.restore_backup(str(cfg))
    assert (cfg / "nova_persona.txt").read_text() == "FROM USB"


def test_restore_missing_named_archive_reports_resolved_path(bk, tmp_path):
    with pytest.raises(FileNotFoundError) as err:
        bk.restore_backup(str(tmp_path), "nope.tar.gz")
    expected = os.path.join(str(tmp_path), "nova_backups", "nope.tar.gz")
    assert err.value.args == (expected,)
    assert str(err.value) == expected


def test_restore_missing_absolute_archive_reports_it(bk, tmp_path):
    missing = str(tmp_path / "nova_backups" / "missing.tar.gz")
    with pytest.raises(FileNotFoundError) as err:
        bk.restore_backup(str(tmp_path), missing)
    assert str(err.value) == missing


# ── restore_backup: extraction ──────────────────────────────────────────────

def test_round_trip_restores_deleted_state(bk, tmp_path):
    _populate(tmp_path)
    made = bk.create_backup(str(tmp_path))
    for p in ("nova/store.db", "nova/docs/note.md", "nova.db", "nova_memory/index.bin",
              "nova_persona.txt"):
        os.remove(tmp_path / p)
    assert bk.restore_backup(str(tmp_path)) == made
    assert (tmp_path / "nova" / "store.db").read_text() == "STORE"
    assert (tmp_path / "nova" / "docs" / "note.md").read_text() == "NOTE"
    assert (tmp_path / "nova.db").read_text() == "KEYWORDS"
    assert (tmp_path / "nova_memory" / "index.bin").read_text() == "VECTORS"
    assert (tmp_path / "nova_persona.txt").read_text() == "PERSONA"


def test_restore_overwrites_but_never_deletes(bk, tmp_path):
    _write(tmp_path / "nova" / "a.txt", "old-a")
    made = bk.create_backup(str(tmp_path))
    _write(tmp_path / "nova" / "a.txt", "changed-a")
    _write(tmp_path / "nova" / "stray.txt", "stray")
    bk.restore_backup(str(tmp_path), made)
    assert (tmp_path / "nova" / "a.txt").read_text() == "old-a"
    assert (tmp_path / "nova" / "stray.txt").read_text() == "stray"


@pytest.mark.parametrize("bad", [
    "configuration.yaml",            # not Nova state
    "/nova_persona.txt",             # a full path
    "../escape.txt",                 # climbs out
    "nova/../configuration.yaml",    # climbs out from inside Nova state
])
def test_restore_refuses_an_archive_with_members_outside_state_list(bk, tmp_path, bad):
    """One member that is not Nova state refuses the whole archive, and
    nothing is written, the good members before it included."""
    arc = _make_tgz(tmp_path / "nova_backups" / "nova-state-20200101-000000.tar.gz", [
        ("nova_persona.txt", b"RESTORED", 0o644, None),
        (bad, b"replaced: true", 0o644, None),
    ])
    _write(tmp_path / "configuration.yaml", "original: true")
    with pytest.raises(ValueError, match="not Nova state"):
        bk.restore_backup(str(tmp_path), str(arc))
    assert (tmp_path / "configuration.yaml").read_text() == "original: true"
    assert not (tmp_path / "nova_persona.txt").exists()
    assert not (tmp_path.parent / "escape.txt").exists()


def test_restore_refusal_happens_before_any_side_file_is_deleted(bk, tmp_path):
    arc = _make_tgz(tmp_path / "nova_backups" / "nova-state-20200101-000000.tar.gz", [
        ("nova.db", b"DB", 0o644, None),
        ("configuration.yaml", b"replaced: true", 0o644, None),
    ])
    _write(tmp_path / "nova.db-wal", "WAL OF THE LIVE DATABASE")
    with pytest.raises(ValueError):
        bk.restore_backup(str(tmp_path), str(arc))
    assert (tmp_path / "nova.db-wal").read_text() == "WAL OF THE LIVE DATABASE"


def test_restore_refuses_absolute_symlink_member(bk, tmp_path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    arc = _make_tgz(cfg / "nova_backups" / "a.tar.gz",
                    [("nova/link", None, 0o777, "/etc/hostname")])
    with pytest.raises(tarfile.AbsoluteLinkError):
        bk.restore_backup(str(cfg), str(arc))
    assert not os.path.lexists(cfg / "nova" / "link")


def test_linked_state_folder_restores_as_a_folder_without_the_link(bk, tmp_path, fixed_stamp):
    # 8.49.12: with the link gone (a new machine), the folder comes back as
    # a plain folder in the config directory.
    real = tmp_path / "elsewhere"
    _write(real / "data.db", "D")
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    os.symlink(real, cfg / "nova")
    _write(cfg / "nova.db", "K")
    made = bk.create_backup(str(cfg))
    os.remove(cfg / "nova")
    os.remove(cfg / "nova.db")
    bk.restore_backup(str(cfg), made)
    assert (cfg / "nova.db").read_text() == "K"
    assert not os.path.islink(cfg / "nova")
    assert (cfg / "nova" / "data.db").read_text() == "D"


def test_restore_clears_group_other_write(bk, tmp_path):
    cfg = tmp_path / "cfg"
    arc = _make_tgz(cfg / "nova_backups" / "a.tar.gz", [
        ("nova_persona.txt", b"w", 0o666, None),
        ("nova_routines.yaml", b"t", 0o600, None),
    ])
    bk.restore_backup(str(cfg), str(arc))
    assert stat.S_IMODE(os.stat(cfg / "nova_persona.txt").st_mode) == 0o644
    assert stat.S_IMODE(os.stat(cfg / "nova_routines.yaml").st_mode) == 0o600


def test_restore_uses_data_filter(bk, tmp_path, monkeypatch):
    cfg = tmp_path / "cfg"
    arc = _make_tgz(cfg / "nova_backups" / "a.tar.gz", [("nova_persona.txt", b"f", 0o644, None)])
    calls = []
    real = tarfile.TarFile.extractall

    def spy(self, path=".", *a, **k):
        calls.append((str(path), a, dict(k)))
        return real(self, path, *a, **k)

    monkeypatch.setattr(tarfile.TarFile, "extractall", spy)
    bk.restore_backup(str(cfg), str(arc))
    assert calls == [(str(cfg), (), {"filter": "data"})]




def test_restore_non_gzip_archive_raises_read_error(bk, tmp_path):
    bad = _write(tmp_path / "nova_backups" / "nova-state-20200101-000000.tar.gz", "junk" * 40)
    with pytest.raises(tarfile.ReadError):
        bk.restore_backup(str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["nova_backups"]
    assert bad.exists()


def test_restore_directory_as_archive_raises_os_error(bk, tmp_path):
    (tmp_path / "nova_backups" / "dir.tar.gz").mkdir(parents=True)
    with pytest.raises(OSError):
        bk.restore_backup(str(tmp_path), "dir.tar.gz")


def test_failed_backup_does_not_shadow_the_last_good_one(bk, tmp_path, monkeypatch):
    _populate(tmp_path)
    monkeypatch.setattr(time, "strftime", lambda fmt, *a: "20200101-000000")
    good = bk.create_backup(str(tmp_path))

    def broken_add(self, *a, **k):
        raise OSError("disk went away")

    with monkeypatch.context() as m:
        m.setattr(time, "strftime", lambda fmt, *a: "20200101-000001")
        m.setattr(tarfile.TarFile, "add", broken_add)
        with pytest.raises(OSError):
            bk.create_backup(str(tmp_path))
    assert bk.restore_backup(str(tmp_path)) == good


# ── failed backups, names, restore order and links ────────────────────────────

def _make_tgz_bf(path: Path, name: str, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return path


def test_failed_backup_leaves_no_file_and_keeps_existing_archive(bk, tmp_path, monkeypatch):
    # 8.49.10 wrote straight to the final name and left a partial archive,
    # which then overwrote (same second) or outranked (later) the good one.
    _write(tmp_path / "nova.db", "GOOD")
    monkeypatch.setattr(time, "strftime", lambda fmt, *a: "20300102-030405")
    good = bk.create_backup(str(tmp_path))
    good_bytes = Path(good).read_bytes()

    def broken_add(self, *a, **k):
        raise OSError("disk went away")

    monkeypatch.setattr(tarfile.TarFile, "add", broken_add)
    with pytest.raises(OSError, match="disk went away"):
        bk.create_backup(str(tmp_path))
    assert os.listdir(tmp_path / "nova_backups") == [os.path.basename(good)]
    assert Path(good).read_bytes() == good_bytes


def test_learned_aliases_and_ignore_rules_are_backed_up(bk, tmp_path):
    # 8.49.10 left both config-root files out of the archive.
    _write(tmp_path / ".nova_learned.json", '{"alias": "x"}')
    _write(tmp_path / ".nova_ignore_rules.json", '{"rules": []}')
    made = bk.create_backup(str(tmp_path))
    os.remove(tmp_path / ".nova_learned.json")
    os.remove(tmp_path / ".nova_ignore_rules.json")
    bk.restore_backup(str(tmp_path), made)
    assert (tmp_path / ".nova_learned.json").read_text() == '{"alias": "x"}'
    assert (tmp_path / ".nova_ignore_rules.json").read_text() == '{"rules": []}'


def test_type_error_is_not_retried_without_the_data_filter(bk, tmp_path, monkeypatch):
    # 8.49.10 retried extractall with no filter after any TypeError.
    arc = _make_tgz_bf(tmp_path / "nova_backups" / "a.tar.gz", "nova_persona.txt", b"f")
    calls = []

    def raising(self, path=".", *a, **k):
        calls.append(dict(k))
        raise TypeError("internal error")

    monkeypatch.setattr(tarfile.TarFile, "extractall", raising)
    with pytest.raises(TypeError, match="internal error"):
        bk.restore_backup(str(tmp_path), str(arc))
    assert calls == [{"filter": "data"}]


def test_same_second_backups_get_distinct_names(bk, tmp_path, monkeypatch):
    # 8.49.10 gave both the same name, so the second replaced the first.
    monkeypatch.setattr(time, "strftime", lambda fmt, *a: "20300102-030405")
    _write(tmp_path / "nova.db", "FIRST")
    first = bk.create_backup(str(tmp_path))
    _write(tmp_path / "nova.db", "SECOND")
    second = bk.create_backup(str(tmp_path))
    assert first != second
    with tarfile.open(first, "r:gz") as tar:
        assert tar.extractfile("nova.db").read() == b"FIRST"
    with tarfile.open(second, "r:gz") as tar:
        assert tar.extractfile("nova.db").read() == b"SECOND"
    assert os.path.basename(second).startswith("nova-state-20300102-030405")
    assert second.endswith(".tar.gz")


def test_restore_picks_newest_by_modification_time(bk, tmp_path):
    # 8.49.10 picked the greatest name, not the newest file.
    bdir = tmp_path / "nova_backups"
    older = _make_tgz_bf(bdir / "nova-state-20991231-235959.tar.gz", "nova_persona.txt", b"older")
    newer = _make_tgz_bf(bdir / "nova-state-20200101-000000.tar.gz", "nova_persona.txt", b"newer")
    os.utime(older, (1_000_000, 1_000_000))
    os.utime(newer, (2_000_000, 2_000_000))
    assert bk.restore_backup(str(tmp_path)) == str(newer)
    assert (tmp_path / "nova_persona.txt").read_text() == "newer"


def test_symlink_outside_nova_data_is_skipped_with_warning(bk, tmp_path, caplog):
    # 8.49.10 archived any symlink as a link, including one to outside data.
    outside = _write(tmp_path / "outside" / "secret.txt", "SECRET")
    inside = _write(tmp_path / "cfg" / "nova" / "real.txt", "REAL")
    cfg = tmp_path / "cfg"
    os.symlink(outside, cfg / "nova" / "out_link")
    os.symlink("real.txt", cfg / "nova" / "in_link")
    with caplog.at_level(logging.WARNING):
        made = bk.create_backup(str(cfg))
    with tarfile.open(made, "r:gz") as tar:
        names = tar.getnames()
        assert tar.getmember("nova/in_link").issym()
    assert "nova/out_link" not in names
    assert "nova/real.txt" in names
    assert any("nova/out_link" in r.getMessage() for r in caplog.records
               if r.levelno == logging.WARNING)
    assert inside.read_text() == "REAL"


def test_kept_link_with_a_full_path_target_restores(bk, tmp_path):
    # 8.49.11 kept the full path, and restore's data filter refused it.
    cfg = tmp_path / "cfg"
    _write(cfg / "nova" / "real.txt", "REAL")
    (cfg / "nova" / "sub").mkdir()
    os.symlink(cfg / "nova" / "real.txt", cfg / "nova" / "sub" / "abs_link")
    made = bk.create_backup(str(cfg))
    with tarfile.open(made, "r:gz") as tar:
        assert tar.getmember("nova/sub/abs_link").linkname == "../real.txt"
    os.remove(cfg / "nova" / "sub" / "abs_link")
    bk.restore_backup(str(cfg), made)
    assert os.path.islink(cfg / "nova" / "sub" / "abs_link")
    assert (cfg / "nova" / "sub" / "abs_link").read_text() == "REAL"


def test_data_folder_that_is_a_link_is_backed_up_and_restored(bk, tmp_path):
    # 8.49.11 skipped a state folder that is itself a link to another disk.
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    store = _write(tmp_path / "other_disk" / "memory" / "facts.txt", "KEPT").parent
    os.symlink(store, cfg / "nova_memory")
    made = bk.create_backup(str(cfg))
    with tarfile.open(made, "r:gz") as tar:
        assert tar.extractfile("nova_memory/facts.txt").read() == b"KEPT"
    (store / "facts.txt").write_text("CHANGED")
    bk.restore_backup(str(cfg), made)
    assert os.path.islink(cfg / "nova_memory")
    assert (store / "facts.txt").read_text() == "KEPT"


def test_restore_through_a_linked_folder_stays_inside_it(bk, tmp_path):
    # A member that climbs out of a linked folder is refused before
    # anything is extracted, instead of landing beside it.
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    store = tmp_path / "other_disk" / "memory"
    store.mkdir(parents=True)
    os.symlink(store, cfg / "nova_memory")
    arc = _make_tgz_bf(cfg / "nova_backups" / "a.tar.gz", "nova_memory/../beside.txt", b"x")
    with pytest.raises(ValueError, match="not Nova state"):
        bk.restore_backup(str(cfg), str(arc))
    assert not (tmp_path / "other_disk" / "beside.txt").exists()
