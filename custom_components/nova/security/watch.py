"""One run of the security watch: collect facts, run the checks, compare with
what is known, and send at most one phone message.

The first sight of a source (accounts, radios, the router) is learned
quietly and reported in one summary. After that, event findings alert once
and standing ones at most once a day. What was alerted is written down only
when the message reached a phone, so a held message (quiet hours, mute) is
tried again on the next run. Nothing here changes Home Assistant."""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Callable, Optional

from . import checks as _checks
from .models import FAMILIES, SEVERITY_RANK, Ctx, Report
from .pseudonym import key_for

_LOGGER = logging.getLogger(__name__)

DAY = 86400.0
STARTUP_GRACE = 1800.0      # after a start, nothing is marked resolved for this long
RETRY_AFTER = 3600.0
# Snoozed for good ("Snooze always"): an end no clock reaches. A snooze ending at 0 is no snooze.
ALWAYS_UNTIL = 1e12
# Checks renamed since they first shipped: old id -> new id. What was stored
# or switched off under the old id carries over.
RENAMED = {"http_proxy_misconfigured": "ip_ban_off"}


def fingerprint(finding) -> str:
    """What a finding covers, as a short hash: its severity, title and
    detail. A snooze for good ends when this changes (a new webhook, one
    more old token), so only what was accepted stays quiet."""
    text = "\x1f".join((finding.severity, finding.title, finding.detail))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def snooze_until(now: float, days: Optional[float]) -> float:
    """When a snooze of this many days ends: None is always, 0 is off."""
    if days is None:
        return ALWAYS_UNTIL
    return now + days * DAY if days > 0 else 0.0        # a send no phone took is tried again after this long
TITLE = "Nova security"
TRUST_PREFIX = "NOVA_SEC_TRUST_"
SNOOZE_PREFIX = "NOVA_SEC_SNOOZE_"
UNKNOWN_CHECK = "unknown_device_joined"
_FAMILY_SETTING = {"ha": "security_watch_ha", "radio": "security_watch_radio",
                   "network": "security_watch_network"}


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def read_context(hass) -> dict:
    """Who is home and whether it is the household's quiet hours. away is
    None when nobody is tracked ("nobody home" needs a tracked person)."""
    out: dict = {"away": None, "night": False, "people_tracked": 0}
    try:
        people = hass.states.async_all("person")
        out["people_tracked"] = len(people)
        if people:
            out["away"] = not any(p.state == "home" for p in people)
    except Exception as exc:
        _LOGGER.debug("security watch: presence not read: %s", exc)
    try:
        from ..delivery import in_quiet_hours
        out["night"] = bool(in_quiet_hours(hass))
    except Exception as exc:
        _LOGGER.debug("security watch: quiet hours not read: %s", exc)
    return out


def _sources(facts: dict) -> list:
    """The sources a first sight of which is learned quietly."""
    out = []
    if facts.get("auth_users") is not None:
        out.append("auth")
    for protocol in facts.get("radio_present") or []:
        out.append("radio:" + protocol)
    # Each router integration is its own source, so one added later is
    # learned quietly instead of reporting every device it sees.
    for integration in sorted({c.get("integration") or "unknown"
                               for c in facts.get("router_clients") or []}):
        out.append("router:" + integration)
    return out


_SOURCE_LABEL = {"auth": "Home Assistant's accounts", "radio:zigbee": "Zigbee",
                 "radio:zwave": "Z-Wave", "radio:matter": "Matter"}


def checks_off(settings: dict) -> set:
    """The check ids switched off in Setup. The panel saves a JSON list."""
    value = settings.get("security_checks_off")
    if isinstance(value, str):
        try:
            import json
            value = json.loads(value)
        except ValueError:
            return set()
    if not isinstance(value, list):
        return set()
    return {RENAMED.get(v, v) for v in value if isinstance(v, str)}


def _source_label(source: str) -> str:
    if source.startswith("router:"):
        return "the devices " + source.split(":", 1)[1] + " sees on your network"
    return _SOURCE_LABEL.get(source, source.split(":", 1)[-1])


async def _user_is_admin(hass, user_id: Optional[str]) -> bool:
    if not user_id:
        return False
    try:
        user = await hass.auth.async_get_user(user_id)
    except Exception:
        return False
    return bool(user and user.is_admin)


async def _default_notify(hass, config, payload, **kw) -> list:
    from ..notify_targets import async_send_configured_notifications
    return list(await async_send_configured_notifications(hass, config, payload, **kw) or [])


async def _default_admin_phones(hass) -> list:
    from ..voice_confirm import admin_phone_services
    return ["notify." + s for s in await admin_phone_services(hass)]


def _default_collectors() -> dict:
    from .facts_ha import collect_ha

    async def ha(hass, salt):
        return await collect_ha(hass)
    from .facts_radio import collect_radio

    async def radio(hass, salt):
        return await collect_radio(hass)
    from .facts_router import collect_router

    async def network(hass, salt):
        return await collect_router(hass, salt)
    return {"ha": ha, "radio": radio, "network": network}


class SecurityWatch:
    def __init__(self, hass, inventory, *, deliver: Optional[Callable] = None,
                 collectors: Optional[dict] = None, run_in_executor: Any = "hass",
                 notify: Optional[Callable] = None,
                 is_admin: Optional[Callable] = None,
                 admin_phones: Optional[Callable] = None,
                 has_phone: Optional[Callable] = None) -> None:
        self.hass = hass
        self._admin_phones = admin_phones or _default_admin_phones
        self._renamed = False
        self._has_phone = has_phone or self._phone_configured
        self._notify = notify or _default_notify
        self._is_admin = is_admin or _user_is_admin
        self.inventory = inventory
        self._deliver = deliver
        self._collectors = collectors
        self._executor = run_in_executor
        self.last_report: Optional[Report] = None
        self._started: Optional[float] = None
        self._retry_after = 0.0
        self.last_ctx: Optional[Ctx] = None
        self._context: Callable = read_context

    async def _io(self, fn, *args):
        if self._executor == "hass":
            return await self.hass.async_add_executor_job(fn, *args)
        return fn(*args)

    def _phone_configured(self, req) -> bool:
        """Whether any phone service is chosen. True when it cannot be read,
        so delivery decides."""
        try:
            from ..const import CONF_NOTIFY_SERVICE, CONF_NOTIFY_SERVICES
            from ..delivery import _notify_config
            cfg = _notify_config(self.hass, req)
        except Exception:
            return True
        return bool(cfg.get(CONF_NOTIFY_SERVICES) or cfg.get(CONF_NOTIFY_SERVICE))

    async def _send(self, req, push: Optional[Callable] = None) -> bool:
        deliver: Callable
        if self._deliver is not None:
            deliver = self._deliver
        else:
            from ..delivery import async_deliver
            deliver = async_deliver
        try:
            if push is None:
                outcome = await deliver(self.hass, req)
            else:
                outcome = await deliver(self.hass, req, push=push)
        except Exception as exc:
            _LOGGER.warning("security watch: delivery failed: %s", exc)
            return False
        return bool(getattr(outcome, "pushed", None))

    def _request(self, message: str, urgency: str, dedup_key: str, log_message: str = ""):
        from ..delivery import PUSH_ALWAYS, DeliveryRequest
        return DeliveryRequest(source="security", message=message, urgency=urgency,
                               title=TITLE, push=PUSH_ALWAYS, phone_only=True,
                               dedup_key=dedup_key, log_message=log_message)

    @staticmethod
    def action_token(salt: str) -> str:
        """Eight hex of this install's salt-derived token: a button another
        install (or another Nova feature) sent is never acted on."""
        return key_for(salt, "action", "token")[:8]

    def _button_push(self, req, key: str, salt: str) -> Callable:
        """Delivery's push for a lone unknown device: the same words, with
        Trust and Snooze buttons."""
        token = self.action_token(salt)
        actions = [{"action": f"{TRUST_PREFIX}{token}_{key}", "title": "Trust"},
                   {"action": f"{SNOOZE_PREFIX}{token}_{key}", "title": "Snooze 1 day"}]

        async def push(request_id: str) -> list:
            from ..delivery import _notify_config
            try:
                config = _notify_config(self.hass, req)
            except Exception:
                config = {}
            try:
                admins = set(await self._admin_phones(self.hass))
            except Exception:
                admins = set()
            plain = {"title": req.title, "message": req.message}
            buttons = dict(plain, data={"actions": actions})

            # Only an administrator's tap counts, so only their phones get
            # the buttons; everyone else gets the same words alone.
            def payload_for(service: str) -> dict:
                return dict(buttons if service in admins else plain)
            return await self._notify(self.hass, config, plain, source="security",
                                      request_id=request_id, payload_for=payload_for)
        return push

    async def trust_device(self, key: str) -> bool:
        """Trust a network device. The store is written in the executor; the
        report is changed here, on the event loop."""
        trusted = bool(await self._io(self.inventory.trust, key))
        self._drop(lambda f: f.device_key == key and f.check == UNKNOWN_CHECK)
        return trusted

    async def snooze_finding(self, fid: str, now: float, days: Optional[float] = 1.0) -> None:
        """Snooze one finding for some days, for good (None) or no longer
        (0). The last report moves it between findings and snoozed at once,
        on the event loop; only the store is written in the executor."""
        until = snooze_until(now, days)
        report = self.last_report
        found = []
        if report is not None:
            found = [f for f in report.findings if f.fid == fid]
            found += [f for f, _ in report.snoozed if f.fid == fid]
        # A one-off event (a failed login) can wait a day, never for good:
        # the next one may be an attack.
        if days is None and found and not found[0].standing:
            raise ValueError("A one-off event can only be snoozed for a day.")
        await self._io(self.inventory.snooze, fid, until,
                       fingerprint(found[0]) if days is None and found else "")
        report = self.last_report
        if report is None:
            return
        report.findings = [f for f in report.findings if f.fid != fid]
        report.snoozed = [(f, u) for f, u in report.snoozed if f.fid != fid]
        if found:
            if until > now:
                report.snoozed.append((found[0], until))
            else:
                report.findings.append(found[0])

    def _drop(self, match: Callable) -> None:
        """Take a trusted or snoozed finding off the last report at once,
        so the panel shows the tap worked before the next run."""
        report = self.last_report
        if report is not None:
            report.findings = [f for f in report.findings if not match(f)]

    async def handle_action(self, action: Any, user_id: Optional[str], now: float) -> bool:
        """One phone button tap. Acts only on this install's buttons and only
        for an administrator; anything else is logged and ignored."""
        if not isinstance(action, str):
            return False
        for prefix, kind in ((TRUST_PREFIX, "trust"), (SNOOZE_PREFIX, "snooze")):
            if action.startswith(prefix):
                break
        else:
            return False
        token, _, key = action[len(prefix):].partition("_")
        salt = await self._io(self.inventory.salt)
        if not key or token != self.action_token(salt):
            _LOGGER.info("security watch: button from another install ignored")
            return False
        if not await self._is_admin(self.hass, user_id):
            _LOGGER.info("security watch: %s tap from a non-admin ignored", kind)
            return False
        if kind == "trust":
            return await self.trust_device(key)
        await self.snooze_finding(f"{UNKNOWN_CHECK}:{key}", now)
        return True

    def _collectors_now(self) -> dict:
        return self._collectors if self._collectors is not None else _default_collectors()

    async def _collect(self, families: set, salt: str) -> dict:
        collectors = self._collectors_now()
        facts: dict = {}
        for family in FAMILIES:
            if family not in families or family not in collectors:
                continue
            try:
                facts.update(await collectors[family](self.hass, salt) or {})
            except Exception as exc:
                _LOGGER.debug("security watch: %s collection failed: %s", family, exc)
        return facts

    def _known(self, facts: dict) -> dict:
        inv = self.inventory
        protocols = {p for p in facts.get("radio_present") or []
                     if inv.is_bootstrapped("radio:" + p)}
        return {"users": inv.known_ids("users"), "tokens": inv.known_ids("tokens"),
                "radio_protocols": protocols,
                "radio": {d["key"]: d for d in inv.devices("radio")},
                "router": {d["key"]: d for d in inv.devices("router")},
                "router_bootstrapped_at": {
                    s.split(":", 1)[1]: inv.bootstrapped_at(s)
                    for s in _sources(facts) if s.startswith("router:")},
                "people_tracked": int(facts.get("people_tracked") or 0),
                "meta": {k: v for k, v in (
                    ("public_ip_key", inv.get_meta("public_ip_key")),
                    ("port_mappings", inv.get_meta("port_mappings"))) if v is not None}}

    def _commit_inventory(self, facts: dict, now: float, held: frozenset = frozenset()) -> None:
        """Learn what is there now. A new account, token or radio device
        whose finding is snoozed (``held`` fids) is not learned yet, so it
        is mentioned again when the snooze ends."""
        inv = self.inventory
        new = "new_admin_or_token:"
        if facts.get("auth_users") is not None:
            inv.record_ids("users", [u["id"] for u in facts["auth_users"]
                                     if f"{new}user:{u['id']}" not in held], now)
        if facts.get("auth_tokens") is not None:
            inv.record_ids("tokens", [t["id"] for t in facts["auth_tokens"]
                                      if f"{new}token:{t['id']}" not in held], now)
        if facts.get("radio_devices") is not None:
            inv.upsert_devices("radio", [{"key": d["id"], "name": d.get("name"),
                                          "maker": d.get("maker")}
                                         for d in facts["radio_devices"]
                                         if f"radio_new_device_joined:{d['id']}" not in held],
                               now)
        upnp = facts.get("upnp") or {}
        for key in ("public_ip_key", "port_mappings"):
            if upnp.get(key) is not None:
                inv.set_meta(key, str(upnp[key]))

    def _learn(self, facts: dict, new_sources: list, now: float) -> None:
        """A source seen for the first time after the watch started: only
        its own rows are learned, so other changes in the same run are
        still judged."""
        inv = self.inventory
        if "auth" in new_sources:
            if facts.get("auth_users") is not None:
                inv.record_ids("users", [u["id"] for u in facts["auth_users"]], now)
            if facts.get("auth_tokens") is not None:
                inv.record_ids("tokens", [t["id"] for t in facts["auth_tokens"]], now)
        protocols = {s.split(":", 1)[1] for s in new_sources if s.startswith("radio:")}
        if protocols and facts.get("radio_devices") is not None:
            inv.upsert_devices("radio", [{"key": d["id"], "name": d.get("name"),
                                          "maker": d.get("maker")}
                                         for d in facts["radio_devices"]
                                         if d.get("protocol") in protocols], now)

    def _see_router(self, facts: dict, now: float) -> None:
        """Router clients are written down on every run: their first sight
        starts the grace period, and a known device is never new again."""
        inv = self.inventory
        if facts.get("router_clients") is not None:
            inv.upsert_devices("router", [{"key": c["key"], "name": c.get("name"),
                                           "maker": c.get("maker")}
                                          for c in facts["router_clients"]], now)
            inv.prune_devices("router", now)

    def _offline_since(self, seen: dict) -> dict:
        """When each unavailable device first went, kept across restarts (a
        restart resets Home Assistant's own last_changed). A device back
        online is forgotten."""
        inv = self.inventory
        try:
            stored = json.loads(inv.get_meta("offline_since") or "{}")
        except ValueError:
            stored = {}
        if not isinstance(stored, dict):
            stored = {}
        kept = {eid: min(float(stored.get(eid, since)), float(since))
                for eid, since in seen.items()}
        if kept != stored:
            inv.set_meta("offline_since", json.dumps(kept))
        return kept

    async def run_once(self, settings: dict, now: float) -> Report:
        if not settings.get("security_watch_enabled", True):
            self.last_report = None
            await self._io(self._offline_since, {})   # unwatched: nothing is known
            return Report(run_at=now, quiet=True)
        # A family runs only when it is switched on and this install can read it.
        families = {f for f in FAMILIES if settings.get(_FAMILY_SETTING[f], True)
                    and f in self._collectors_now()}
        inv = self.inventory
        if not self._renamed:
            for old, new in RENAMED.items():
                await self._io(inv.rename_check, old, new)
            self._renamed = True
        salt = await self._io(inv.salt)
        facts = await self._collect(families, salt)
        try:
            facts.update(self._context(self.hass) or {})
        except Exception as exc:
            _LOGGER.debug("security watch: context not read: %s", exc)
        # Not read this run (family off, reader failed): forget what was stored,
        # so a device that came back meanwhile is not reported with an old time.
        seen = facts.get("security_unavailable")
        kept = await self._io(self._offline_since, seen if isinstance(seen, dict) else {})
        if isinstance(seen, dict):
            facts["security_unavailable"] = kept

        sources = _sources(facts)
        new_sources = []
        for source in sources:
            if not await self._io(inv.is_bootstrapped, source):
                new_sources.append(source)
        # The very first sight of everything: learn it all and send one summary.
        first = bool(new_sources) and len(new_sources) == len(sources)
        if first:
            await self._io(self._commit_inventory, facts, now)
        elif new_sources:
            await self._io(self._learn, facts, new_sources, now)
        for source in new_sources:
            if source.startswith("router:"):
                await self._io(inv.mark_bootstrapped, source, now)
        await self._io(self._see_router, facts, now)
        known = await self._io(self._known, facts)
        ctx = Ctx(settings=settings, now=now, away=facts.get("away"),
                  night=bool(facts.get("night")), known=known)
        self.last_ctx = ctx
        off = checks_off(settings)
        catalogue = tuple(c for c in _checks.CHECKS if c.id not in off)
        findings, not_checked = _checks.run_checks(facts, ctx, families, catalogue)
        report = Report(run_at=now, findings=findings, not_checked=not_checked,
                        counts=self._counts(facts, findings), quiet=first)
        self.last_report = report

        state = await self._io(inv.finding_state)
        # A snooze for good covers what was there when it was given. One
        # stored before fingerprints learns it now; one whose finding has
        # changed ends, and the finding counts as new.
        for f in findings:
            st = state.get(f.fid) or {}
            if float(st.get("snoozed_until") or 0) < ALWAYS_UNTIL:
                continue
            fp = fingerprint(f)
            if not st.get("snoozed_print"):
                await self._io(inv.snooze, f.fid, ALWAYS_UNTIL, fp)
            elif st["snoozed_print"] != fp:
                await self._io(inv.snooze, f.fid, 0.0, "")
                state[f.fid] = {}
        # A snoozed finding is listed apart, so the findings are what needs a look.
        held = {f.fid: float((state.get(f.fid) or {}).get("snoozed_until") or 0)
                for f in findings}
        report.findings = [f for f in findings if held[f.fid] <= now]
        report.snoozed = [(f, held[f.fid]) for f in findings if held[f.fid] > now]
        report.counts = self._counts(facts, report.findings)
        ran = {c.id for c in catalogue if c.family in families} - {c for c, _ in not_checked}
        current = {f.fid for f in findings}
        # Just after a start, discovery and device states are still coming
        # back, so a finding missing then has not really gone.
        if self._started is None:
            self._started = now
        if now - self._started >= STARTUP_GRACE:
            gone = [fid for fid, st in state.items()
                    if fid not in current and st.get("resolved") is None
                    and st.get("last_alerted") is not None and fid.split(":", 1)[0] in ran]
            if gone:
                await self._io(inv.mark_resolved, gone, now)

        if first:
            req = self._request(self._summary(report), "low",
                                "security:summary:" + ",".join(new_sources))
            if self._has_phone(req):
                await self._send(req)
            # The summary is informational: the first run is learned whether
            # or not a phone took it, so a home with no phone still starts.
            for source in new_sources:
                await self._io(inv.mark_bootstrapped, source, now)
            await self._io(inv.mark_alerted, sorted(current), now)
            return report
        for source in new_sources:
            if not source.startswith("router:"):
                await self._io(inv.mark_bootstrapped, source, now)

        due = [f for f in findings if self._due(f, state.get(f.fid), now, quiet=ctx.night)]
        waiting = frozenset(f.fid for f, _ in report.snoozed)
        if not due and not new_sources:
            await self._io(self._commit_inventory, facts, now, waiting)
            return report
        # The push names devices and accounts for its own recipient; the
        # activity log, which every panel user can read, gets the name-free
        # titles: security findings stay out of shared records.
        parts, log_parts = [], []
        if due:
            parts.append(_alert_text([f.title for f in due]))
            log_parts.append(_alert_text([_checks.GENERIC_TITLES.get(f.check, f.check)
                                          for f in due]))
        if new_sources:
            text = ("Nova is now also watching "
                    + " and ".join(_source_label(x) for x in new_sources)
                    + "; what is there today was learned quietly.")
            parts.append(text)
            log_parts.append(text)
        urgency = (min((f.severity for f in due), key=lambda x: SEVERITY_RANK[x])
                   if due else "low")
        dedup = "security:" + ",".join(sorted(f.fid for f in due) + new_sources)
        req = self._request(" ".join(parts), urgency, dedup, " ".join(log_parts))
        if not self._has_phone(req):
            # No phone to tell: the Security page shows it, so nothing waits.
            delivered = True
        elif now < self._retry_after:
            return report
        else:
            push = None
            if len(due) == 1 and not new_sources and due[0].check == UNKNOWN_CHECK \
                    and due[0].device_key:
                push = self._button_push(req, due[0].device_key, salt)
            delivered = await self._send(req, push)
        if delivered:
            self._retry_after = 0.0
            await self._io(inv.mark_alerted, [f.fid for f in due], now)
            await self._io(self._commit_inventory, facts, now, waiting)
        else:
            self._retry_after = now + RETRY_AFTER
        return report

    @staticmethod
    def _due(finding, st: Optional[dict], now: float, quiet: bool = False) -> bool:
        """Whether a finding is sent this run. In quiet hours a low finding
        and a daily repeat wait for the morning; a new medium or high one goes at once."""
        if st and (st.get("snoozed_until") or 0) > now:
            return False
        if not st or st.get("last_alerted") is None or st.get("resolved") is not None:
            return not (quiet and finding.severity == "low")
        repeat = finding.standing and now - float(st["last_alerted"]) >= DAY
        return repeat and not quiet

    @staticmethod
    def _counts(facts: dict, findings: list) -> dict:
        users = facts.get("auth_users") or []
        tokens = facts.get("auth_tokens") or []
        counts = {
            "admins": sum(1 for u in users if u.get("is_admin") and u.get("active", True)
                          and not u.get("system")),
            "long_lived_tokens": sum(1 for t in tokens
                                     if t.get("type") == "long_lived_access_token"),
            "network_devices": len(facts.get("router_clients") or []),
            "radio_devices": len(facts.get("radio_devices") or []),
        }
        for sev in ("high", "medium", "low"):
            counts[sev] = sum(1 for f in findings if f.severity == sev)
        return counts

    @staticmethod
    def _summary(report: Report) -> str:
        c = report.counts
        parts = [_plural(c["admins"], "admin account"),
                 _plural(c["long_lived_tokens"], "long-lived token")]
        if c["network_devices"]:
            parts.append(_plural(c["network_devices"], "network device"))
        if c["radio_devices"]:
            parts.append(_plural(c["radio_devices"], "radio device"))
        text = "Nova's security watch is on. It found " + ", ".join(parts) + "."
        found = len(report.findings)
        text += (f" {_plural(found, 'thing')} need{'s' if found == 1 else ''} a look."
                 if found else " Nothing needs a look.")
        if report.not_checked:
            text += f" {_plural(len(report.not_checked), 'check')} could not run."
        return text + " Details are on the Security page."


def _alert_text(titles: list) -> str:
    text = titles[0] + "."
    if len(titles) > 1:
        text += " Also: " + "; ".join(titles[1:4]) + "."
    if len(titles) > 4:
        text += f" And {len(titles) - 4} more on the Security page."
    return text


def report_view(report: Optional[Report], admin: bool) -> dict:
    """The last report for the panel. Names, details and the keys the
    buttons need only for an administrator; everything passes the address
    mask. Others get a fixed, name-free title per check."""
    from .checks import CHECKS, GENERIC_TITLES, not_checked_rows
    # Every check with its name-free title, for Setup's switches.
    catalogue = [{"check": c.id, "family": c.family,
                  "title": GENERIC_TITLES.get(c.id, c.id)} for c in CHECKS]
    if report is None:
        return {"status": "first check still running", "catalogue": catalogue}
    from .redact import redact
    findings = []
    for f in report.findings:
        if admin:
            findings.append({"fid": f.fid, "check": f.check, "severity": f.severity,
                             "title": redact(f.title), "detail": redact(f.detail),
                             "fix": redact(f.fix), "standing": f.standing,
                             "device_key": f.device_key})
        else:
            findings.append({"check": f.check, "severity": f.severity,
                             "title": GENERIC_TITLES.get(f.check, f.check)})
    view = {"checked_at": report.run_at, "quiet": report.quiet,
            "counts": dict(report.counts), "findings": findings,
            "not_checked": not_checked_rows(report.not_checked),
            "catalogue": catalogue}
    if admin:
        view["snoozed"] = [{"fid": f.fid, "check": f.check, "title": redact(f.title),
                            "until": until, "always": until >= ALWAYS_UNTIL}
                           for f, until in report.snoozed]
    return view


def _inventory(hass):
    """Nova's security store, for when the watch has not run yet."""
    from .inventory import Inventory
    return Inventory()


async def async_trust_key(hass, key: str) -> bool:
    """Trust one network device. Call on the event loop."""
    watch = get_watch(hass)
    if watch is not None:
        return await watch.trust_device(key)
    return bool(await hass.async_add_executor_job(_inventory(hass).trust, key))


async def async_snooze_fid(hass, fid: str, now: float, days: Optional[float] = 1.0) -> None:
    """Snooze one finding for some days, for good (None) or no longer (0).
    Call on the event loop."""
    watch = get_watch(hass)
    if watch is not None:
        await watch.snooze_finding(fid, now, days)
        return
    await hass.async_add_executor_job(_inventory(hass).snooze, fid, snooze_until(now, days))


def _runtime(hass):
    try:
        from ..runtime import domain_runtime
        return domain_runtime(hass)
    except Exception:
        return None


def get_watch(hass) -> Optional[SecurityWatch]:
    rt = _runtime(hass)
    return getattr(rt, "security_watch", None) if rt else None


def ensure_watch(hass, runtime, factory: Optional[Callable] = None) -> Optional[SecurityWatch]:
    """The runtime's watch, built the first time it is needed."""
    if runtime is None:
        return None
    if getattr(runtime, "security_watch", None) is None:
        if factory is not None:
            runtime.security_watch = factory(hass)
        else:
            from .inventory import Inventory
            runtime.security_watch = SecurityWatch(hass, Inventory())
    return runtime.security_watch


def async_listen(hass) -> Callable:
    """Listen for Trust and Snooze taps from setup on, so a tap right after
    a restart counts before the first run. Returns the unsubscribe."""
    try:
        from homeassistant.core import callback
    except ImportError:          # tests without Home Assistant
        def callback(fn):
            return fn

    @callback
    def _on_action(event) -> None:
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith((TRUST_PREFIX, SNOOZE_PREFIX)):
            return
        watch = ensure_watch(hass, _runtime(hass))
        if watch is None:
            return
        import time
        user_id = getattr(getattr(event, "context", None), "user_id", None)
        hass.async_create_task(watch.handle_action(action, user_id, time.time()))
    return hass.bus.async_listen("mobile_app_notification_action", _on_action)


async def scheduled_run(hass, runtime, settings: dict, now: float,
                        factory: Optional[Callable] = None) -> Optional[Report]:
    """The scheduler's five-minute tick: build the watch once per runtime,
    then run it. None when Nova is not loaded."""
    watch = ensure_watch(hass, runtime, factory)
    if watch is None:
        return None
    return await watch.run_once(settings, now)
