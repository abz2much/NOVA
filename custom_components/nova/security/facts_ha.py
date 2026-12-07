"""Security watch: facts read from Home Assistant itself.

Every reader only reads. None of them writes to Home Assistant, a registry
or an entity's options. Each reader is guarded: when it fails, or Home
Assistant is not ready, its fact is None, which means "not checked".
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Callable

_LOGGER = logging.getLogger(__name__)

NOVA_DOMAIN = "nova"
SENSITIVE_DOMAINS = ("lock", "alarm_control_panel")
ENTRY_COVER_CLASSES = ("door", "garage", "gate")
SECURITY_DOMAINS = ("lock", "alarm_control_panel", "camera")
ROUTER_PLATFORMS = ("fritz", "unifi", "eero", "asuswrt", "tplink_omada",
                    "keenetic_ndms2", "mikrotik", "netgear", "freebox", "upnp")
DISCOVERY_SOURCES = ("ssdp", "zeroconf", "dhcp", "homekit")
LOGIN_NOTIFICATION_ID = "http-login"

LABEL_LIMIT = 64
_ENTRY_WORDS = re.compile(r"\b(?:door|garage|gate)s?\b")


def clean_label(value: Any) -> str:
    """A name fit to store and show: single spaces, at most 64 characters.

    None or blank text gives "".
    """
    if value is None:
        return ""
    return " ".join(str(value).split())[:LABEL_LIMIT]


# ── shared registry helpers ─────────────────────────────────────────────────

def _entity_registry(hass):
    from homeassistant.helpers import entity_registry as er
    return er.async_get(hass)


def _registry_class(entry) -> str | None:
    if entry is None:
        return None
    return entry.device_class or entry.original_device_class


def device_class_of(hass, entity_id: str, entry=None) -> str | None:
    """The device class from the state, else from the registry entry."""
    state = hass.states.get(entity_id)
    if state is not None and state.attributes.get("device_class"):
        return state.attributes.get("device_class")
    return _registry_class(entry)


def _is_entry_cover(hass, entity_id: str, entry) -> bool:
    """A cover that opens a way into the home: door, garage or gate.

    Any of its device classes (state or registry) can say so. Failing that,
    the words in its entity id or name count, whatever its class: a garage
    door set up as a shutter is still a garage door.
    """
    state = hass.states.get(entity_id)
    classes = {state.attributes.get("device_class") if state is not None else None}
    if entry is not None:
        classes |= {entry.device_class, entry.original_device_class}
    if {str(c) for c in classes if c} & set(ENTRY_COVER_CLASSES):
        return True
    name = state.attributes.get("friendly_name") if state is not None else None
    if not name and entry is not None:
        name = entry.name or entry.original_name
    text = f"{entity_id.split('.', 1)[-1]} {name or ''}".replace("_", " ").lower()
    return bool(_ENTRY_WORDS.search(text))


def sensitive_ids(hass) -> list:
    """Entities that lock, arm or open part of the home, sorted.

    Locks and alarm panels, entry covers, switches on an entry cover's
    device, and any group that holds one of these at any depth.
    """
    registry = _entity_registry(hass)
    entries = {e.entity_id: e for e in registry.entities.values()}
    states = {s.entity_id: s for s in hass.states.async_all()}
    found: set[str] = set()
    cover_devices: set[str] = set()
    for entity_id in set(states) | set(entries):
        domain = entity_id.split(".", 1)[0]
        entry = entries.get(entity_id)
        if domain in SENSITIVE_DOMAINS:
            found.add(entity_id)
        elif domain == "cover" and _is_entry_cover(hass, entity_id, entry):
            found.add(entity_id)
            if entry is not None and entry.device_id:
                cover_devices.add(entry.device_id)
    for entry in entries.values():
        if entry.domain == "switch" and entry.device_id in cover_devices:
            found.add(entry.entity_id)
    groups = {eid: [m for m in s.attributes.get("entity_id") if isinstance(m, str)]
              for eid, s in states.items()
              if isinstance(s.attributes.get("entity_id"), list)}
    grew = True
    while grew:
        grew = False
        for eid, members in groups.items():
            if eid not in found and any(m in found for m in members):
                found.add(eid)
                grew = True
    return sorted(found)


# ── auth ────────────────────────────────────────────────────────────────────

def _epoch(value) -> float | None:
    try:
        return float(value.timestamp())
    except (AttributeError, TypeError, ValueError, OSError):
        return None


async def read_auth(hass) -> tuple[list | None, list | None]:
    """Users and refresh tokens, without any token value or address."""
    try:
        users = await hass.auth.async_get_users()
    except Exception as exc:
        _LOGGER.debug("security watch: users not read: %s", exc)
        return None, None
    try:
        user_rows = [{"id": str(u.id), "name": clean_label(u.name),
                      "is_admin": bool(u.is_admin), "active": bool(u.is_active),
                      "system": bool(u.system_generated)} for u in users]
    except Exception as exc:
        _LOGGER.debug("security watch: users not read: %s", exc)
        user_rows = None
    try:
        token_rows = [{"id": str(t.id), "user_id": str(u.id), "type": str(t.token_type),
                       "client_name": clean_label(t.client_name),
                       "created": _epoch(t.created_at)}
                      for u in users for t in list(u.refresh_tokens.values())]
    except Exception as exc:
        _LOGGER.debug("security watch: tokens not read: %s", exc)
        token_rows = None
    return user_rows, token_rows


# ── synchronous readers ─────────────────────────────────────────────────────

def _read_failed_login(hass) -> bool:
    notices = hass.data.get("persistent_notification")
    return bool(notices) and LOGIN_NOTIFICATION_ID in notices


def _default_exposed(hass, entity_id: str, entry, consts) -> bool:
    """Home Assistant's own default, worked out without saving it."""
    if hass.states.get(entity_id) is None:
        return False
    if entry is not None and (entry.entity_category is not None or entry.hidden_by is not None):
        return False
    domain = entity_id.split(".", 1)[0]
    if domain in consts["domains"]:
        return True
    dclass = device_class_of(hass, entity_id, entry)
    if domain == "binary_sensor":
        return dclass in consts["binary_sensor"]
    if domain == "sensor":
        return dclass in consts["sensor"]
    return False


def _read_exposed(hass) -> dict | None:
    """Sensitive entities each voice assistant can reach.

    Never calls Home Assistant's should-expose helper: it saves a default
    into the entity's options.
    """
    from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
    from homeassistant.components.homeassistant.exposed_entities import (
        DEFAULT_EXPOSED_BINARY_SENSOR_DEVICE_CLASSES,
        DEFAULT_EXPOSED_DOMAINS,
        DEFAULT_EXPOSED_SENSOR_DEVICE_CLASSES,
        KNOWN_ASSISTANTS,
    )
    store = hass.data.get(DATA_EXPOSED_ENTITIES)
    if store is None:
        return None
    consts = {"domains": DEFAULT_EXPOSED_DOMAINS,
              "binary_sensor": DEFAULT_EXPOSED_BINARY_SENSOR_DEVICE_CLASSES,
              "sensor": DEFAULT_EXPOSED_SENSOR_DEVICE_CLASSES}
    registry = _entity_registry(hass)
    legacy = getattr(store, "entities", None) or {}
    targets = sensitive_ids(hass)
    out: dict[str, list] = {}
    for assistant in KNOWN_ASSISTANTS:
        expose_new = bool(store.async_get_expose_new_entities(assistant))
        exposed = []
        for entity_id in targets:
            entry = registry.async_get(entity_id)
            if entry is not None:
                options = entry.options.get(assistant) or {}
            else:
                held = legacy.get(entity_id)
                options = (held.assistants.get(assistant) or {}) if held is not None else {}
            if "should_expose" in options:
                shown = bool(options["should_expose"])
            else:
                shown = expose_new and _default_exposed(hass, entity_id, entry, consts)
            if shown:
                exposed.append(entity_id)
        out[assistant] = sorted(exposed)
    return out


def _read_assist_agents(hass) -> list:
    """Conversation engines Assist pipelines use that are not Nova's."""
    if "assist_pipeline" not in hass.config.components:
        return []
    from homeassistant.components.assist_pipeline import async_get_pipelines
    registry = _entity_registry(hass)
    nova = {e.entity_id for e in registry.entities.values()
            if e.domain == "conversation" and e.platform == NOVA_DOMAIN}
    engines = {p.conversation_engine for p in async_get_pipelines(hass)
               if p.conversation_engine}
    return sorted(str(e) for e in engines if e not in nova)


def _read_cloud(hass) -> bool | None:
    """Whether Home Assistant Cloud's remote access is on and logged in."""
    if "cloud" not in hass.config.components:
        return False
    cloud = hass.data.get("cloud")
    if cloud is None:
        return None
    return bool(cloud.client.prefs.remote_enabled and cloud.is_logged_in)


def _read_cloud_login(hass) -> bool | None:
    """Whether Home Assistant Cloud is logged in. None when it cannot be read."""
    if "cloud" not in hass.config.components:
        return False
    cloud = hass.data.get("cloud")
    if cloud is None:
        return None
    return bool(cloud.is_logged_in)


def _read_http(hass) -> dict | None:
    """IP banning as the running HTTP server has it."""
    app = getattr(getattr(hass, "http", None), "app", None)
    if app is None:
        return None
    from homeassistant.components.http.ban import KEY_BAN_MANAGER, KEY_LOGIN_THRESHOLD
    threshold = app.get(KEY_LOGIN_THRESHOLD, -1)
    return {"ip_ban_enabled": KEY_BAN_MANAGER in app,
            "threshold": int(threshold) if threshold is not None else -1}


def _read_trusted_networks(hass) -> bool:
    for provider in hass.auth.auth_providers:
        if provider.type == "trusted_networks" and \
                provider.config.get("allow_bypass_login") is True:
            return True
    return False


def _read_addons(hass) -> list | None:
    """Installed add-ons from the Supervisor's cached lists. No Supervisor call."""
    from homeassistant.helpers.hassio import is_hassio
    if not is_hassio(hass):
        return None
    from homeassistant.components.hassio import (
        HassioNotReadyError,
        get_addons_info,
        get_addons_list,
    )
    try:
        listed = get_addons_list(hass)
        infos = get_addons_info(hass)
    except HassioNotReadyError:
        return None
    if not isinstance(listed, list) or not isinstance(infos, dict):
        return None
    rows = []
    for item in listed:
        if not isinstance(item, dict) or not item.get("slug"):
            continue
        slug = str(item["slug"])
        info = infos.get(slug)
        known = isinstance(info, dict)
        details: dict = info if isinstance(info, dict) else {}
        network = details.get("network")
        ports = sorted({p for p in (network.values() if isinstance(network, dict) else ())
                        if isinstance(p, int) and not isinstance(p, bool)})
        protected = details.get("protected")
        state = item.get("state") or details.get("state")
        rows.append({
            "slug": slug,
            "name": clean_label(item.get("name") or details.get("name") or slug),
            "ports": ports,
            "protected": protected if isinstance(protected, bool) else True,
            "running": state == "started",
            "info_known": known,
        })
    return rows


def has_public_webhook(config) -> bool:
    """True when an automation config has a webhook trigger that is not local only."""
    if not isinstance(config, dict):
        return False
    triggers = config["triggers"] if "triggers" in config else config.get("trigger")
    if isinstance(triggers, dict):
        triggers = [triggers]
    if not isinstance(triggers, list):
        return False
    for trigger in triggers:
        if not isinstance(trigger, dict):
            continue
        kind = trigger.get("trigger", trigger.get("platform"))
        if kind == "webhook" and trigger.get("local_only") is False:
            return True
    return False


def _read_webhooks(hass) -> list | None:
    if "automation" not in hass.config.components:
        return []
    component = hass.data.get("automation")
    if component is None:
        return None
    found = []
    for entity in list(component.entities):
        triggers = getattr(entity, "_trigger_config", None)
        config = ({"triggers": triggers} if isinstance(triggers, list)
                  else getattr(entity, "raw_config", None))
        if has_public_webhook(config):
            found.append(entity.entity_id)
    return sorted(found)


def _read_discovered(hass) -> list:
    rows = []
    for flow in hass.config_entries.flow.async_progress():
        context = flow.get("context") or {}
        source = context.get("source")
        if source not in DISCOVERY_SOURCES:
            continue
        placeholders = context.get("title_placeholders") or {}
        rows.append({"handler": str(flow.get("handler") or ""), "source": str(source),
                     "title": clean_label(placeholders.get("name"))})
    rows.sort(key=lambda r: (r["handler"], r["title"]))
    return rows


def _read_updates(hass) -> list:
    registry = _entity_registry(hass)
    secure_devices = {e.device_id for e in registry.entities.values()
                      if e.device_id and e.domain in SECURITY_DOMAINS}
    rows = []
    for state in hass.states.async_all("update"):
        entry = registry.async_get(state.entity_id)
        platform = entry.platform if entry is not None else None
        router = platform in ROUTER_PLATFORMS
        security = (not router and entry is not None
                    and entry.device_id is not None and entry.device_id in secure_devices)
        rows.append({"entity_id": state.entity_id, "on": state.state == "on",
                     "router": router, "security": security})
    rows.sort(key=lambda r: r["entity_id"])
    return rows


def _read_unavailable(hass) -> dict:
    now = time.time()
    out = {}
    for state in hass.states.async_all(list(SECURITY_DOMAINS)):
        if state.state != "unavailable":
            continue
        since = _epoch(state.last_changed)
        out[state.entity_id] = int(max(0.0, now - since) // 60) if since is not None else 0
    return out


# Fact key and the name of its reader. Names are looked up when
# collect_sync runs, so a replaced reader is the one used.
_SYNC_READERS: tuple[tuple[str, str], ...] = (
    ("failed_login", "_read_failed_login"),
    ("exposed_sensitive", "_read_exposed"),
    ("assist_agents_outside_nova", "_read_assist_agents"),
    ("cloud_remote_ui", "_read_cloud"),
    ("cloud_logged_in", "_read_cloud_login"),
    ("http", "_read_http"),
    ("trusted_networks_bypass", "_read_trusted_networks"),
    ("addons", "_read_addons"),
    ("public_webhooks", "_read_webhooks"),
    ("discovered_flows", "_read_discovered"),
    ("updates", "_read_updates"),
    ("security_unavailable", "_read_unavailable"),
)


def collect_sync(hass, only: tuple | None = None) -> dict:
    """Run the in-memory readers on the event loop, each guarded."""
    facts: dict[str, Any] = {}
    for key, name in _SYNC_READERS:
        if only is not None and key not in only:
            continue
        reader: Callable[[Any], Any] = globals()[name]
        try:
            facts[key] = reader(hass)
        except Exception as exc:
            _LOGGER.debug("security watch: %s not read: %s", key, exc)
            facts[key] = None
    return facts


async def collect_ha(hass) -> dict:
    """Every Home Assistant fact: auth first, then the in-memory readers."""
    users, tokens = await read_auth(hass)
    facts: dict[str, Any] = {"auth_users": users, "auth_tokens": tokens}
    facts.update(collect_sync(hass))
    return facts
