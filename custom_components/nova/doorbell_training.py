"""The doorbell log: analysed doorbell events kept as JSON Lines.

Known faces the camera reports are appended here (the Eufy path calls
log_event), and the Nest doorbell's recorded history can be scanned
into it as well (scan_backlog). The panel reads it back through
load_events and stats, and find_patterns looks for visitors who keep
turning up at about the same time of day.

This is not face recognition. It groups only the vision model's category
label (delivery, mail, person and so on) by camera and hour, and reports a
pattern only when it was seen on enough separate days. Identity comes from
recognition.py alone.

The log helpers use the standard library only and never raise into the
caller. Every step of the backlog scan is guarded and reported rather than
raised.
"""
from __future__ import annotations

import json
import logging
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from . import paths

_LOGGER = logging.getLogger(__name__)

# Test overrides. None means the Nova folder and doorbell_log.jsonl in it.
LOG_DIR: Optional[str] = None
LOG_PATH: Optional[str] = None

MAX_RECORDS = 5000          # the log keeps only this many newest records
MAX_AGE_DAYS = 90           # and nothing older than this
_RESULT_TEXT = ("summary", "analysis", "category")

CATEGORY_LABEL = {
    "delivery": "a delivery", "package": "a package drop-off", "mail": "mail",
    "person": "someone", "known_resident": "a resident", "vehicle": "a vehicle",
    "animal": "an animal", "empty": "nothing", "other": "something",
}


def _log_dir() -> str:
    return LOG_DIR or paths.nova_path()


def _log_path() -> str:
    return LOG_PATH or os.path.join(_log_dir(), "doorbell_log.jsonl")


# ── the log ─────────────────────────────────────────────────────────────────

def _utc_stamp() -> str:
    """Now in UTC as a naive ISO time with a trailing Z."""
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z"


def log_event(camera: str, entity_id: str, source: str, result: dict) -> None:
    """Add one analysed event. ``source`` says where the frame came from
    ("live", "event-media", "backlog", "eufy"). The spoken line is kept even
    when announcements were off, so it can be checked later. Never raises."""
    try:
        found = result or {}
        record: dict[str, Any] = {
            "ts": _utc_stamp(),
            "camera": camera,
            "entity_id": entity_id,
            "image_source": source,
        }
        for key in _RESULT_TEXT:
            record[key] = found.get(key, "")
        record["notable"] = bool(found.get("notable", False))
        record["speak"] = found.get("speak") or ""
        os.makedirs(_log_dir(), exist_ok=True)
        with open(_log_path(), "a", encoding="utf-8") as out:
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
        _keep_newest()
    except Exception as err:  # noqa: BLE001 - the log must never break a caller
        _LOGGER.debug("Doorbell log write failed: %s", err)


def _oldest_day() -> str:
    """The first UTC date kept, as YYYY-MM-DD (the log's "ts" is UTC)."""
    return (datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)).strftime("%Y-%m-%d")


def _too_old(line: str, oldest: str) -> bool:
    """A record whose "ts" date is before ``oldest``. Unreadable lines are kept."""
    try:
        stamp = json.loads(line).get("ts")
    except (ValueError, AttributeError):
        return False
    return isinstance(stamp, str) and stamp[:10] < oldest


def _keep_newest() -> None:
    """Cut the file back to the newest MAX_RECORDS lines, none older than
    MAX_AGE_DAYS."""
    try:
        target = _log_path()
        if not os.path.exists(target):
            return
        with open(target, encoding="utf-8") as src:
            lines = src.readlines()
        oldest = _oldest_day()
        kept = [line for line in lines if not _too_old(line, oldest)][-MAX_RECORDS:]
        if len(kept) != len(lines):
            with open(target, "w", encoding="utf-8") as out:
                out.writelines(kept)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Doorbell log trim failed: %s", err)


def load_events(limit: Optional[int] = None) -> list[dict]:
    """The logged events, oldest first; with ``limit``, only the newest that
    many. Blank or unreadable lines are skipped. Never raises."""
    target = _log_path()
    events: list[dict] = []
    oldest = _oldest_day()
    try:
        if not os.path.exists(target):
            return []
        with open(target, encoding="utf-8") as src:
            for raw in src:
                text = raw.strip()
                if not text:
                    continue
                try:
                    event = json.loads(text)
                except ValueError:
                    continue
                stamp = event.get("ts") if isinstance(event, dict) else None
                if isinstance(stamp, str) and stamp[:10] < oldest:
                    continue
                events.append(event)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Doorbell log read failed: %s", err)
        return []
    if limit:
        return events[-limit:]
    return events


def stats() -> dict:
    """Counts for the panel: totals, by category and source, first and last."""
    events = load_events()
    categories: Counter = Counter()
    sources: Counter = Counter()
    for event in events:
        categories[event.get("category", "?")] += 1
        sources[event.get("image_source", "?")] += 1
    return {
        "total": len(events),
        "notable": sum(1 for event in events if event.get("notable")),
        "by_category": dict(categories),
        "by_source": dict(sources),
        "first": events[0]["ts"] if events else None,
        "last": events[-1]["ts"] if events else None,
    }


# ── visitor patterns ────────────────────────────────────────────────────────

def _parse_ts(ts: str) -> Optional[datetime]:
    """A logged UTC stamp as a naive datetime, or None when unreadable."""
    try:
        return datetime.fromisoformat(ts[:-1] if ts.endswith("Z") else ts)
    except (ValueError, TypeError, AttributeError):
        return None


def _hours_apart(a: int, b: int) -> int:
    """Distance between two clock hours, going round midnight."""
    gap = abs(a - b) % 24
    return min(gap, 24 - gap)


def _describe(camera: str, category: str, hour: int, days: int, observed: int) -> str:
    label = CATEGORY_LABEL.get(category, category)
    return (f"{label.capitalize()} at {camera}, mostly around {hour:02d}:00 — "
            f"seen on {days} of the last {observed} days")


def find_patterns(
    min_occurrences: int = 3,
    lookback_days: int = 30,
    utc_offset_minutes: int = 0,
) -> list[dict]:
    """Recurring visitors in the log, most regular first (at most eight).

    Events inside the lookback window are grouped by camera and category.
    A group is a pattern when it has at least ``min_occurrences`` events on
    at least that many separate days. Times are moved to local time by
    ``utc_offset_minutes``, which the caller works out. Never raises."""
    try:
        shift = timedelta(minutes=utc_offset_minutes)
        since = datetime.utcnow() + shift - timedelta(days=lookback_days)
        groups: dict[tuple[str, str], list[datetime]] = {}
        for event in load_events():
            when = _parse_ts(event.get("ts", ""))
            if when is None:
                continue
            when += shift
            if when < since:
                continue
            camera = event.get("camera") or event.get("entity_id") or "camera"
            category = event.get("category") or "other"
            groups.setdefault((camera, category), []).append(when)
        if not groups:
            return []

        every = [when for times in groups.values() for when in times]
        span = (max(every).date() - min(every).date()).days + 1
        observed = max(1, min(lookback_days, span))

        found: list[dict[str, Any]] = []
        for (camera, category), times in groups.items():
            days = len({when.date() for when in times})
            if len(times) < min_occurrences or days < min_occurrences:
                continue
            hours = [when.hour for when in times]
            usual = Counter(hours).most_common(1)[0][0]
            close = sum(1 for hour in hours if _hours_apart(hour, usual) <= 1)
            found.append({
                "camera": camera,
                "category": category,
                "occurrences": len(times),
                "distinct_days": days,
                "observed_days": observed,
                "typical_hour": usual,
                "consistency": round(close / len(times), 2),
                "description": _describe(camera, category, usual, days, observed),
            })
        found.sort(key=lambda pattern: pattern["distinct_days"], reverse=True)
        return found[:8]
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Doorbell pattern mining failed: %s", err)
        return []


# ── the Nest backlog ────────────────────────────────────────────────────────

_NO_DEVICES = (
    "Home Assistant lists no Nest camera with recorded events. If the Media "
    "browser shows Nest events, check that the Nest integration is fully loaded."
)


def _why_nothing(found: int, no_image: int) -> str:
    if found and no_image == found:
        return (f"Found {found} event(s) but none yielded an image — clip "
                "thumbnails require ffmpeg transcoding via the Nest store; "
                "check home-assistant.log for transcoder errors.")
    return (f"Found {found} event record(s) but could not extract analysable "
            f"images ({no_image} without media).")


async def scan_backlog(hass, analyze_image: Callable, honorific: str,
                       limit: int = 40) -> dict:
    """Analyse recorded Nest doorbell events into the log.

    ``analyze_image(image_bytes, label)`` comes from the caller. At most
    ``limit`` events are analysed (always at least one). Returns a report
    and never raises; ``reason`` explains a scan that analysed nothing."""
    report: dict[str, Any] = {"ok": False, "devices": 0, "found": 0, "analyzed": 0,
                              "no_image": 0, "errors": [], "reason": ""}
    from . import nest_media
    devices = await nest_media.async_devices(hass)
    report["devices"] = len(devices)
    if not devices:
        report["reason"] = _NO_DEVICES
        return report

    budget = max(1, int(limit))
    for device in devices:
        device_id = device.rsplit("/", 1)[-1]
        if report["analyzed"] >= budget:
            break
        try:
            events = await nest_media.async_events(hass, device)
        except Exception as err:  # noqa: BLE001
            report["errors"].append(f"events:{err}")
            continue
        report["found"] += len(events)
        for content_id, label in events:
            if report["analyzed"] >= budget:
                break
            try:
                image = await nest_media.async_picture(hass, content_id)
                if not image:
                    report["no_image"] += 1
                    continue
                result = await analyze_image(image, label)
                if result and result.get("success"):
                    await hass.async_add_executor_job(
                        log_event, result.get("camera", device_id),
                        f"nest:{device_id}", "backlog", result)
                    report["analyzed"] += 1
            except Exception as err:  # noqa: BLE001
                report["errors"].append(str(err))

    report["ok"] = report["analyzed"] > 0
    if not report["ok"]:
        report["reason"] = _why_nothing(report["found"], report["no_image"])
    report["errors"] = report["errors"][:5]
    return report
