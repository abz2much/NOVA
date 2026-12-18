"""The security watch's checks and the runner. Each check names the facts it
needs; a home that cannot supply one is told the check did not run."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..comms import _local
from .models import SEVERITY_RANK, Check, Ctx, Finding

_LOGGER = logging.getLogger(__name__)

DAY = 86400.0
LONG_LIVED = "long_lived_access_token"
# Apps that give shell, file or database access when reachable.
_HIGH_RISK_ADDONS = ("ssh", "terminal", "samba", "smb", "mariadb", "mysql",
                     "postgres", "mongodb", "influxdb", "database")
_CLOUD_ASSISTANTS = {"cloud.alexa": "Alexa", "cloud.google_assistant": "Google Assistant"}


def _few(items, limit: int = 3) -> str:
    items = list(items)
    shown = ", ".join(str(i) for i in items[:limit])
    return shown + (f" and {len(items) - limit} more" if len(items) > limit else "")


# ── Phase 1: Home Assistant ─────────────────────────────────────────────────

def _voice_unlock(facts, ctx):
    agents = facts["assist_agents_outside_nova"]
    exposed = (facts["exposed_sensitive"] or {}).get("conversation") or []
    if not agents or not exposed:
        return []
    return [Finding(
        "voice_unlock_without_nova", "assist", "high",
        "A voice assistant can unlock or open things without Nova's confirmation",
        f"{_few(exposed)} can be reached from a voice pipeline that uses "
        f"{_few(agents)} instead of Nova.",
        "In Settings, Voice assistants, set each pipeline's conversation agent "
        "to Nova, or stop exposing locks, alarms and garage doors to Assist.")]


def _cloud_exposed(facts, ctx):
    # Alexa and Google Assistant reach Home Assistant only through Home
    # Assistant Cloud. Logged out, nothing exposed there can be used.
    if facts.get("cloud_logged_in") is False:
        return []
    out = []
    for assistant, label in _CLOUD_ASSISTANTS.items():
        ids = (facts["exposed_sensitive"] or {}).get(assistant) or []
        if ids:
            out.append(Finding(
                "sensitive_entity_exposed", assistant, "high",
                f"Locks, alarms or garage doors are exposed to {label}",
                f"{_few(ids)} can be controlled through {label}, which skips "
                "Nova's confirmation.",
                f"In Settings, Voice assistants, {label}, stop exposing these."))
    return out


def _new_admin_or_token(facts, ctx):
    known_users = ctx.known.get("users") or set()
    known_tokens = ctx.known.get("tokens") or set()
    out = []
    for u in facts["auth_users"]:
        if u["id"] not in known_users and u.get("is_admin") and not u.get("system"):
            out.append(Finding(
                "new_admin_or_token", "user:" + u["id"], "high",
                f"New administrator account: {u.get('name') or 'unnamed'}",
                "An administrator account was added to Home Assistant.",
                "If you did not add it, remove it in Settings, People, Users.",
                standing=False))
    for t in facts["auth_tokens"]:
        if t["id"] not in known_tokens and t.get("type") == LONG_LIVED:
            out.append(Finding(
                "new_admin_or_token", "token:" + t["id"], "high",
                f"New long-lived access token: {t.get('client_name') or 'unnamed'}",
                "A long-lived token gives full access to Home Assistant.",
                "If you did not create it, delete it from your profile's Security tab.",
                standing=False))
    return out


def _old_tokens(facts, ctx):
    days = int(ctx.settings.get("security_token_age_days", 90) or 90)
    old = [t for t in facts["auth_tokens"]
           if t.get("type") == LONG_LIVED and t.get("created")
           and (ctx.now - float(t["created"])) / DAY > days]
    if not old:
        return []
    return [Finding(
        "long_lived_token_old", "tokens", "low",
        f"{len(old)} long-lived token(s) older than {days} days",
        "Old tokens are often forgotten: " + _few(t.get("client_name") or "unnamed" for t in old) + ".",
        "Delete the ones you no longer use from your profile's Security tab.")]


def _failed_logins(facts, ctx):
    if not facts["failed_login"]:
        return []
    return [Finding(
        "failed_logins", "http-login", "medium",
        "Someone failed to log in to Home Assistant",
        "Home Assistant raised its failed-login notice.",
        "Check the notice for the address. If it was not you, change your password.",
        standing=False)]


def _remote_ui(facts, ctx):
    if not facts["cloud_remote_ui"]:
        return []
    return [Finding(
        "cloud_remote_ui_on", "remote", "low",
        "Home Assistant is reachable from the internet through Home Assistant Link",
        "This is often wanted. Make sure every account has a strong password and two-factor login.",
        "Turn off Remote access in Settings, Home Assistant Link if you do not use it.")]


def _addons_known(facts):
    return [a for a in facts["addons"] if a.get("running") and a.get("info_known")]


def _addon_ports(facts, ctx):
    exposed = [a for a in _addons_known(facts) if a.get("ports")]
    if not exposed:
        return []
    high = any(any(h in f"{a['slug']} {a.get('name', '')}".lower() for h in _HIGH_RISK_ADDONS)
               for a in exposed)
    return [Finding(
        "addon_exposed_port", "addons", "high" if high else "medium",
        f"{len(exposed)} app(s) listen on the host's network ports",
        _few(f"{a.get('name') or a['slug']} ({', '.join(str(p) for p in a['ports'])})"
             for a in exposed) + ".",
        "Turn off host ports you do not need in each app's Configuration tab, under Network.")]


def _addon_unprotected(facts, ctx):
    bad = [a for a in _addons_known(facts) if not a.get("protected", True)]
    if not bad:
        return []
    return [Finding(
        "addon_unprotected", "addons", "high",
        f"Protection mode is off for {_few(a.get('name') or a['slug'] for a in bad)}",
        "Without protection mode an app can control the host.",
        "Turn Protection mode back on in the app's Info tab.")]


def _webhooks(facts, ctx):
    ids = facts["public_webhooks"]
    if not ids:
        return []
    return [Finding(
        "webhook_public", "webhooks", "medium",
        f"{len(ids)} automation webhook(s) accept calls from the internet",
        _few(ids) + ".",
        "Set the webhook trigger to local only unless something outside your home needs it.")]


def _trusted_networks(facts, ctx):
    if not facts["trusted_networks_bypass"]:
        return []
    return [Finding(
        "trusted_networks_bypass_login", "auth", "medium",
        "Trusted networks let people in without a password",
        "allow_bypass_login is on for the trusted_networks login provider.",
        "Turn off allow_bypass_login in configuration.yaml.")]


def _http(facts, ctx):
    http = facts["http"]
    ban, threshold = http.get("ip_ban_enabled"), http.get("threshold")
    if ban is None:
        return []
    if ban and isinstance(threshold, int) and threshold >= 1:
        return []
    if not ban:
        return [Finding(
            "ip_ban_off", "http", "medium",
            "Repeated wrong passwords are never blocked",
            "IP banning after failed logins is off.",
            "In Settings > System > Network, open IP banning, turn on Enable IP banning, turn off Unlimited login attempts and set Login attempts before ban to 5.")]
    return [Finding(
        "ip_ban_off", "http", "low",
        "No login-attempt limit is set, so IP banning never triggers",
        "IP banning is on but login_attempts_threshold is not set.",
        "In Settings > System > Network, open IP banning, turn off Unlimited login attempts and set Login attempts before ban to 5.")]


def _discovered(facts, ctx):
    return [Finding(
        "discovered_unconfigured_device", f"{d['handler']}:{d.get('title') or ''}", "low",
        f"New device found on your network: {d.get('title') or d['handler']}",
        f"Home Assistant discovered it by {d.get('source')}.",
        "If you do not recognise it, check your network. Otherwise add or ignore it in Settings, Devices.",
        standing=False) for d in facts["discovered_flows"]]


def _updates(facts, ctx):
    pending = [u["entity_id"] for u in facts["updates"] if u.get("on") and u.get("security")]
    if not pending:
        return []
    return [Finding(
        "security_update_pending", "updates", "medium",
        f"{len(pending)} update(s) waiting for a lock, alarm or camera",
        _few(pending) + ".",
        "Install them in Settings, Updates.")]


def _offline(facts, ctx):
    # The text names when it went, not for how long, so it reads the same on
    # every run and "Snooze always" holds.
    limit = int(ctx.settings.get("security_offline_minutes", 30) or 30)
    return [Finding(
        "security_device_offline", eid, "high",
        f"{eid} is unavailable",
        f"Offline since {_local(datetime.fromtimestamp(float(since), timezone.utc)):%-d %b, %H:%M}. "
        "A lock, alarm panel or camera that is offline cannot protect the home.",
        "Check its power and connection.",
        standing=False)
        for eid, since in sorted(facts["security_unavailable"].items())
        if (ctx.now - float(since)) // 60 >= limit]


# ── Phase 2: radios ─────────────────────────────────────────────────────────

# zwave_js_server SecurityClass values.
_ZW_CLASS = {-1: "no security", 0: "S2 Unauthenticated", 1: "S2 Authenticated",
             2: "S2 Access Control", 7: "S0"}
_ZW_WEAK = {-1, 7}


def _zwave_insecure(facts, ctx):
    devices = {d["id"]: d for d in facts["radio_devices"] or []}
    out = []
    for dev_id, cls in sorted(facts["zwave_nodes"].items()):
        if cls is None or int(cls) not in _ZW_WEAK:
            continue
        dev = devices.get(dev_id, {})
        sensitive = bool(dev.get("sensitive"))
        name = dev.get("name") or dev_id
        out.append(Finding(
            "zwave_insecure_security_class", dev_id, "high" if sensitive else "low",
            f"{name} joined Z-Wave with {_ZW_CLASS[int(cls)]}",
            "S0 and unsecured Z-Wave can be listened to or replayed nearby."
            + (" This device locks or opens part of the home." if sensitive else ""),
            "Exclude and include it again with S2 security.",
            device_key=""))
    return out


def _zwave_inclusion(facts, ctx):
    if not facts["zwave_inclusion_active"]:
        return []
    return [Finding("zwave_inclusion_active", "zwave", "medium",
                    "Z-Wave is accepting new devices",
                    "While inclusion is on, a nearby device can join your network.",
                    "Stop inclusion in the Z-Wave JS integration if you are not adding a device.")]


def _permit_join(facts, ctx):
    switches = facts["z2m_permit_join"]
    if not switches:
        return []
    return [Finding("zigbee_permit_join_open", "z2m", "high" if ctx.away else "medium",
                    "Zigbee is accepting new devices",
                    "Zigbee2MQTT permit join is on" + (" while nobody is home." if ctx.away else "."),
                    "Turn permit join off in Zigbee2MQTT if you are not adding a device.")]


def _zha_permit_join(facts, ctx):
    return []          # never observable; the check exists to be reported as not run


def _radio_new(facts, ctx):
    known = ctx.known.get("radio") or {}
    learned = ctx.known.get("radio_protocols") or set()
    out = []
    for d in facts["radio_devices"]:
        if d["id"] in known or d["protocol"] not in learned:
            continue
        out.append(Finding(
            "radio_new_device_joined", d["id"], "medium" if (ctx.away or ctx.night) else "low",
            f"New {d['protocol'].capitalize()} device joined: {d.get('name') or 'unnamed'}",
            " ".join(x for x in (d.get("maker"), d.get("model")) if x),
            "If you did not add it, remove it from the integration.",
            standing=False))
    return out


def _coordinator_updates(facts, ctx):
    ids = facts["coordinator_updates"]
    if not ids:
        return []
    return [Finding("radio_coordinator_update_pending", "coordinators", "low",
                    "Firmware is waiting for a Zigbee, Z-Wave or Bluetooth stick",
                    _few(ids) + ".", "Install it in Settings, Updates.")]


# ── Phase 3: the network ────────────────────────────────────────────────────

UNKNOWN_WINDOW_DAYS = 7     # an unknown device is shown (and can be trusted) this long


def _unknown_clients(facts, ctx):
    """Untrusted clients first seen after their router integration was learned, past the
    grace period and within the last week, each with its inventory row."""
    known = ctx.known.get("router") or {}
    boots = ctx.known.get("router_bootstrapped_at") or {}
    grace = 60 * float(ctx.settings.get("security_unknown_grace_minutes", 5) or 0)
    out = []
    for c in facts["router_clients"]:
        row = known.get(c["key"]) or {}
        if c.get("trusted_by_registry") or row.get("trusted"):
            continue
        boot = boots.get(c.get("integration") or "unknown")
        if boot is None:
            continue          # its router integration is not learned yet
        first = float(row.get("first_seen") or ctx.now)
        age = ctx.now - first
        if first <= float(boot) or age < grace or age > UNKNOWN_WINDOW_DAYS * DAY:
            continue
        out.append((c, row))
    return out


def _unknown_device(facts, ctx):
    known = ctx.known.get("router") or {}
    out = []
    for c, row in _unknown_clients(facts, ctx):
        name = c.get("name") or f"{c.get('maker') or 'Unknown'} device"
        older = {r.get("name") for k, r in known.items()
                 if k != c["key"] and float(r.get("first_seen") or 0) < float(row.get("first_seen") or 0)}
        rotated = c.get("randomized") and c.get("name") in older
        severity = "low" if rotated else ("high" if (ctx.away or ctx.night) else "medium")
        details = [x for x in (c.get("maker") if c.get("name") else None,
                               "guest Wi-Fi" if c.get("is_guest") else None) if x]
        detail = (f"{name} ({', '.join(details)})" if details else name)
        if not c.get("connected"):
            detail += ", not connected now"
        if rotated:
            detail += ". It looks like a known device with a new private address."
        out.append(Finding(
            "unknown_device_joined", c["key"], severity,
            f"New device on your network: {name}", detail,
            "If you know it, tap Trust. If not, block it in your router.",
            standing=False, device_key=c["key"]))
    return out


def _guest_present(facts, ctx):
    if ctx.away is not True or not ctx.known.get("people_tracked"):
        return []
    known = ctx.known.get("router") or {}
    guests = [c for c in facts["router_clients"]
              if c.get("is_guest") and c.get("connected", True)
              and not c.get("trusted_by_registry")
              and not (known.get(c["key"]) or {}).get("trusted")
              and ctx.now - float((known.get(c["key"]) or {}).get("first_seen") or ctx.now) >= DAY]
    if not guests:
        return []
    return [Finding("guest_client_present", "guests", "medium",
                    "Devices are on your guest Wi-Fi while nobody is home",
                    _few(c.get("name") or "unnamed" for c in guests) + ".",
                    "If you do not expect visitors, check the guest network.")]


def _port_forwards(facts, ctx):
    ids = facts["unifi_port_forwards"]
    if not ids:
        return []
    return [Finding("port_forward_active", "unifi", "medium",
                    f"{len(ids)} port forward(s) open your network to the internet",
                    _few(ids) + ".", "Turn off the ones you no longer need in UniFi.")]


def _router_updates(facts, ctx):
    ids = facts["router_updates"]
    if not ids:
        return []
    return [Finding("router_update_pending", "router", "medium",
                    "A firmware update is waiting for your router",
                    _few(ids) + ".", "Install it in Settings, Updates or your router's app.")]


def _upnp_on(facts, ctx):
    if facts["upnp"].get("enabled") is not True:
        return []
    return [Finding("upnp_enabled", "upnp", "medium",
                    "UPnP is on: devices can open ports on your router by themselves",
                    "Your router answers UPnP requests.",
                    "Turn UPnP off in your router unless a device needs it.")]


def _mappings_added(facts, ctx):
    now_count = facts["upnp"].get("port_mappings")
    before = (ctx.known.get("meta") or {}).get("port_mappings")
    if now_count is None or before is None or int(now_count) <= int(before):
        return []
    return [Finding("upnp_port_mapping_added", f"{before}-{now_count}", "low",
                    "A device opened a new port on your router",
                    f"UPnP port mappings went from {before} to {now_count}.",
                    "Check your router's UPnP table for the new mapping.", standing=False)]


def _public_ip(facts, ctx):
    key = facts["upnp"].get("public_ip_key")
    before = (ctx.known.get("meta") or {}).get("public_ip_key")
    if not key or not before or key == before:
        return []
    return [Finding("public_ip_changed", key, "low",
                    "Your home's public internet address changed",
                    "Remote access that relies on a fixed address may stop working.",
                    "No action needed unless remote access breaks.", standing=False)]


# Titles without names, for callers who are not administrators.
GENERIC_TITLES = {
    "voice_unlock_without_nova": "A voice assistant can unlock things without Nova",
    "sensitive_entity_exposed": "Locks or doors are exposed to a cloud voice assistant",
    "new_admin_or_token": "A new administrator account or access token",
    "long_lived_token_old": "Old long-lived access tokens",
    "failed_logins": "Failed logins to Home Assistant",
    "cloud_remote_ui_on": "Remote access through Home Assistant Link is on",
    "addon_exposed_port": "Apps listen on network ports",
    "addon_unprotected": "An app has protection mode off",
    "webhook_public": "Automation webhooks accept calls from the internet",
    "trusted_networks_bypass_login": "Trusted networks skip the password",
    "ip_ban_off": "Failed logins are not blocked",
    "discovered_unconfigured_device": "A new device was found on the network",
    "security_update_pending": "Updates waiting for security devices",
    "security_device_offline": "A security device is offline",
    "zwave_insecure_security_class": "A Z-Wave device joined without strong security",
    "zwave_inclusion_active": "Z-Wave is accepting new devices",
    "zigbee_permit_join_open": "Zigbee is accepting new devices",
    "zha_permit_join_open": "Zigbee is accepting new devices",
    "radio_new_device_joined": "A new radio device joined",
    "radio_coordinator_update_pending": "Firmware waiting for a radio stick",
    "unknown_device_joined": "A new device joined the network",
    "guest_client_present": "Guest Wi-Fi in use while nobody is home",
    "port_forward_active": "Port forwards are open",
    "router_update_pending": "Router firmware update waiting",
    "upnp_enabled": "UPnP is on",
    "upnp_port_mapping_added": "A device opened a port on the router",
    "public_ip_changed": "The home's public address changed",
}


# Why a check could not run, by the fact it needed ("error" when the check
# itself failed). Shown in the panel's "Not checked" list; the panel has the
# same English in security-watch.js so it can be translated, and a test
# keeps the two identical.
_READ_ZWAVE = "Nova couldn't read Z-Wave JS. It may still be starting"
_READ_AUTH = "Nova couldn't read Home Assistant's users and tokens"
NOT_CHECKED_REASONS = {
    "upnp": "The UPnP/IGD integration isn't set up or isn't running in Home Assistant. "
            "That's expected if UPnP is off on your router",
    "router_clients": "No device tracker in Home Assistant reports connected devices. "
                      "If your router's integration is set up, check that its device trackers are enabled",
    "upnp_port_mappings": "The UPnP/IGD sensor Number of port mapping entries (IPv4) is off. "
                          "Home Assistant turns it off by default. Turn it on in the UPnP/IGD integration to check this",
    "router_guest_wifi": "Your router's integration doesn't report which devices are on guest Wi-Fi. "
                         "UniFi Network does",
    "router_updates": "No router integration in Home Assistant reports firmware updates that Nova can read",
    "unifi_port_forwards": "Nova reads port forwards only from the UniFi Network integration, and Home "
                           "Assistant has no UniFi port forward switches. Other routers' port forwards aren't checked",
    "addons": "Apps need Home Assistant OS or a Supervised install, or Nova couldn't read the app list",
    "zha_permit_join": "Nova can't tell whether ZHA is accepting new devices",
    "zwave_nodes": _READ_ZWAVE,
    "zwave_inclusion_active": _READ_ZWAVE,
    "z2m_permit_join": "Nova couldn't read Zigbee2MQTT's permit join switch in Home Assistant",
    "radio_devices": "Nova couldn't read Home Assistant's device list",
    "coordinator_updates": "Nova couldn't read Home Assistant's devices or updates",
    "auth_users": _READ_AUTH,
    "auth_tokens": _READ_AUTH,
    "failed_login": "Nova couldn't read Home Assistant's login notices",
    "exposed_sensitive": "Nova couldn't read what's exposed to voice assistants",
    "assist_agents_outside_nova": "Nova couldn't read your voice assistant settings",
    "cloud_remote_ui": "Nova couldn't read the remote access settings",
    "http": "Nova couldn't read Home Assistant's login protection settings",
    "trusted_networks_bypass": "Nova couldn't read Home Assistant's login settings",
    "public_webhooks": "Nova couldn't read your automations",
    "discovered_flows": "Nova couldn't read newly discovered devices",
    "updates": "Nova couldn't read Home Assistant's updates",
    "security_unavailable": "Nova couldn't read your security devices",
    "error": "This check hit an error. Nova runs it again every five minutes",
}


def not_checked_rows(not_checked) -> list[dict]:
    """[(check id, missing fact or "error")] as the rows the panel and the
    assistant read: the key, and the reason in plain English."""
    return [{"check": c, "missing": k,
             "reason": NOT_CHECKED_REASONS.get(k, "needs " + str(k))}
            for c, k in not_checked]


def _c(cid, needs, fn, family="ha"):
    return Check(cid, family, frozenset(needs), fn)


CHECKS: tuple = (
    _c("voice_unlock_without_nova", {"assist_agents_outside_nova", "exposed_sensitive"}, _voice_unlock),
    _c("sensitive_entity_exposed", {"exposed_sensitive"}, _cloud_exposed),
    _c("new_admin_or_token", {"auth_users", "auth_tokens"}, _new_admin_or_token),
    _c("long_lived_token_old", {"auth_tokens"}, _old_tokens),
    _c("failed_logins", {"failed_login"}, _failed_logins),
    _c("cloud_remote_ui_on", {"cloud_remote_ui"}, _remote_ui),
    _c("addon_exposed_port", {"addons"}, _addon_ports),
    _c("addon_unprotected", {"addons"}, _addon_unprotected),
    _c("webhook_public", {"public_webhooks"}, _webhooks),
    _c("trusted_networks_bypass_login", {"trusted_networks_bypass"}, _trusted_networks),
    _c("ip_ban_off", {"http"}, _http),
    _c("discovered_unconfigured_device", {"discovered_flows"}, _discovered),
    _c("security_update_pending", {"updates"}, _updates),
    _c("security_device_offline", {"security_unavailable"}, _offline),
    _c("zwave_insecure_security_class", {"zwave_nodes"}, _zwave_insecure, "radio"),
    _c("zwave_inclusion_active", {"zwave_inclusion_active"}, _zwave_inclusion, "radio"),
    _c("zigbee_permit_join_open", {"z2m_permit_join"}, _permit_join, "radio"),
    _c("zha_permit_join_open", {"zha_permit_join"}, _zha_permit_join, "radio"),
    _c("radio_new_device_joined", {"radio_devices"}, _radio_new, "radio"),
    _c("radio_coordinator_update_pending", {"coordinator_updates"}, _coordinator_updates, "radio"),
    _c("unknown_device_joined", {"router_clients"}, _unknown_device, "network"),
    _c("guest_client_present", {"router_clients", "router_guest_wifi"}, _guest_present, "network"),
    _c("port_forward_active", {"unifi_port_forwards"}, _port_forwards, "network"),
    _c("router_update_pending", {"router_updates"}, _router_updates, "network"),
    _c("upnp_enabled", {"upnp"}, _upnp_on, "network"),
    _c("upnp_port_mapping_added", {"upnp", "upnp_port_mappings"}, _mappings_added, "network"),
    _c("public_ip_changed", {"upnp"}, _public_ip, "network"),
)


def run_checks(facts: dict, ctx: Ctx, families: set,
               catalogue: tuple | None = None) -> tuple[list, list]:
    """Run every check of an enabled family. Returns (findings worst first,
    [(check id, the first missing fact or "error")] for the checks that
    could not run)."""
    found: list[Finding] = []
    skipped: list[tuple[str, str]] = []
    for check in (CHECKS if catalogue is None else catalogue):
        if check.family not in families:
            continue
        missing = sorted(k for k in check.needs if facts.get(k) is None)
        if missing:
            skipped.append((check.id, missing[0]))
            continue
        try:
            found.extend(check.fn(facts, ctx) or [])
        except Exception as exc:
            _LOGGER.debug("security check %s failed: %s", check.id, exc)
            skipped.append((check.id, "error"))
    found.sort(key=lambda f: (SEVERITY_RANK.get(f.severity, 9), f.check, f.key))
    return found, skipped
