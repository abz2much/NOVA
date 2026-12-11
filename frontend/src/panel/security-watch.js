  // ─── Security checks (9.2.0) ──────────────────────────────────────────
  // The security watch's last report, in Security. Read only, except Trust
  // and Snooze on an unknown network device. The server sends names, fixes
  // and device keys only to an administrator, so a Trust button appears
  // only where the report carries a key.
  static SEC_SEVERITY = { high: "High", medium: "Medium", low: "Low" };
  static SEC_CHIP_CLS = { high: "diag-down", medium: "diag-warn", low: "diag-idle" };
  // The "Not checked" list: each check's name, and why it could not run by
  // the fact it needed. The reasons are the server's own English
  // (security/checks.py NOT_CHECKED_REASONS), kept here so they translate;
  // a test keeps the two identical. Anything unknown shows the server's text.
  static SEC_CHECK_NAMES = {
    ip_ban_off: "IP banning and login attempts threshold",
    trusted_networks_bypass_login: "Trusted networks login bypass",
    cloud_remote_ui_on: "Home Assistant Link remote access",
    failed_logins: "Failed logins",
    new_admin_or_token: "New administrators and long-lived access tokens",
    long_lived_token_old: "Old long-lived access tokens",
    voice_unlock_without_nova: "Locks and doors reachable by voice assistants that don't use Nova",
    sensitive_entity_exposed: "Locks, alarms and doors exposed to Alexa or Google Assistant",
    addon_exposed_port: "App host ports",
    addon_unprotected: "App protection mode",
    webhook_public: "Automation webhook triggers that aren't local only",
    discovered_unconfigured_device: "Devices Home Assistant discovered",
    security_update_pending: "Updates for locks, alarms and cameras",
    security_device_offline: "Lock, alarm and camera availability",
    zwave_insecure_security_class: "Z-Wave security classes",
    zwave_inclusion_active: "Z-Wave inclusion",
    zigbee_permit_join_open: "Zigbee2MQTT permit join",
    zha_permit_join_open: "ZHA permit join",
    radio_new_device_joined: "New Zigbee, Z-Wave and Matter devices",
    radio_coordinator_update_pending: "Zigbee, Z-Wave and Bluetooth adapter firmware",
    unknown_device_joined: "New devices connected to your router",
    guest_client_present: "Guest Wi-Fi while nobody is home (UniFi)",
    port_forward_active: "UniFi port forwards",
    router_update_pending: "Router and network device firmware",
    upnp_enabled: "UPnP/IGD",
    upnp_port_mapping_added: "UPnP/IGD port mappings",
    public_ip_changed: "Public IP address",
  };
  static SEC_NOT_CHECKED_REASONS = {
    upnp: "The UPnP/IGD integration isn't set up or isn't running in Home Assistant. That's expected if UPnP is off on your router",
    router_clients: "No device tracker in Home Assistant reports connected devices. If your router's integration is set up, check that its device trackers are enabled",
    upnp_port_mappings: "The UPnP/IGD sensor Number of port mapping entries (IPv4) is off. Home Assistant turns it off by default. Turn it on in the UPnP/IGD integration to check this",
    router_guest_wifi: "Your router's integration doesn't report which devices are on guest Wi-Fi. UniFi Network does",
    router_updates: "No router integration in Home Assistant reports firmware updates that Nova can read",
    unifi_port_forwards: "Nova reads port forwards only from the UniFi Network integration, and Home Assistant has no UniFi port forward switches. Other routers' port forwards aren't checked",
    addons: "Apps need Home Assistant OS or a Supervised install, or Nova couldn't read the app list",
    zha_permit_join: "Nova can't tell whether ZHA is accepting new devices",
    zwave_nodes: "Nova couldn't read Z-Wave JS. It may still be starting",
    zwave_inclusion_active: "Nova couldn't read Z-Wave JS. It may still be starting",
    z2m_permit_join: "Nova couldn't read Zigbee2MQTT's permit join switch in Home Assistant",
    radio_devices: "Nova couldn't read Home Assistant's device list",
    coordinator_updates: "Nova couldn't read Home Assistant's devices or updates",
    auth_users: "Nova couldn't read Home Assistant's users and tokens",
    auth_tokens: "Nova couldn't read Home Assistant's users and tokens",
    failed_login: "Nova couldn't read Home Assistant's login notices",
    exposed_sensitive: "Nova couldn't read what's exposed to voice assistants",
    assist_agents_outside_nova: "Nova couldn't read your voice assistant settings",
    cloud_remote_ui: "Nova couldn't read the remote access settings",
    http: "Nova couldn't read Home Assistant's login protection settings",
    trusted_networks_bypass: "Nova couldn't read Home Assistant's login settings",
    public_webhooks: "Nova couldn't read your automations",
    discovered_flows: "Nova couldn't read newly discovered devices",
    updates: "Nova couldn't read Home Assistant's updates",
    security_unavailable: "Nova couldn't read your security devices",
    error: "This check hit an error. Nova runs it again every five minutes",
  };

  _securityWatchHtml() {
    return `
        <div class="panel" id="securityWatch">
          <div class="panel-head">
            <div class="panel-title">Security checks</div>
            <div class="panel-meta" id="secWatchMeta">—</div>
          </div>
          <div class="stub-body">Nova checks Home Assistant, your radios and your network every five minutes. It never changes anything it checks.</div>
          <div id="secWatchBody"><div class="stub-body">Loading…</div></div>
        </div>`;
  }

  async _fetchSecurityReport() {
    if (!this._hass) return;
    try {
      this._secReport = await this._hass.callWS({ type: "nova/security_report" });
    } catch (_) {
      this._secReport = { error: true };   // shown on the card below
    }
    this._renderSecurityWatch();
    this._renderSecurityChecks();
  }

  _renderSecurityWatch() {
    const root = this.shadowRoot, body = root?.getElementById("secWatchBody");
    if (!body) return;
    const meta = root.getElementById("secWatchMeta");
    const r = this._secReport || {};
    if (r.error) {
      this._setHtml(body, `<div class="stub-body">Couldn't load — restart Home Assistant after updating.</div>`);
      if (meta) this._setText(meta, "—");
      return;
    }
    if (r.status || r.checked_at == null) {
      this._setHtml(body, `<div class="stub-body">The first check is still running.</div>`);
      if (meta) this._setText(meta, "—");
      return;
    }
    if (meta) this._setHtml(meta, this._tHtml("Checked {time}", {
      time: this._esc(new Date(r.checked_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })) }));
    const findings = r.findings || [];
    const notChecked = r.not_checked || [];
    const quiet = r.quiet ? `<div class="stub-body">This was the first check: Nova learned what is here today and will report changes from now on.</div>` : "";
    const rows = findings.map(f => {
      const cls = NovaPanel.SEC_CHIP_CLS[f.severity] || "diag-idle";
      const label = NovaPanel.SEC_SEVERITY[f.severity] || f.severity;
      const device = f.check === "unknown_device_joined" && f.device_key ? `
              <button class="mode-chip" data-sec-trust="${this._esc(f.device_key)}">Trust</button>
              <button class="mode-chip" data-sec-snooze="${this._esc(f.fid)}">Snooze 1 day</button>` : "";
      // Snooze always (a permanent snooze): asks first.
      // Not on a one-off event such as a failed login: the next one may be
      // an attack, and an event is only sent once anyway.
      const always = f.fid && f.standing !== false ? `
              <button class="mode-chip" data-sec-always="${this._esc(f.fid)}">Snooze always</button>` : "";
      const buttons = device || always ? `
            <div class="mode-grid">${device}${always}
            </div>` : "";
      return `
          <div class="cfg-row sec-finding" style="align-items:flex-start;gap:10px">
            <span class="sec-chip ${cls}">${this._esc(label)}</span>
            <div style="flex:1">
              <div>${this._esc(f.title)}</div>
              ${f.fix ? `<div class="toggle-desc">${this._esc(f.fix)}</div>` : ""}
              ${buttons}
            </div>
          </div>`;
    }).join("");
    const none = findings.length ? "" : `<div class="stub-body">No problems found in the checks that ran.</div>`;
    const notRows = notChecked.map(n => {
      const name = NovaPanel.SEC_CHECK_NAMES[n.check]
        ? this._tx(NovaPanel.SEC_CHECK_NAMES[n.check]) : String(n.check || "").replace(/_/g, " ");
      const reason = NovaPanel.SEC_NOT_CHECKED_REASONS[n.missing]
        ? this._tx(NovaPanel.SEC_NOT_CHECKED_REASONS[n.missing]) : String(n.reason || "");
      return `
          <div class="cfg-row sec-not-row"><label>${this._esc(name)}</label>
            <span class="toggle-desc">${this._esc(reason)}</span></div>`;
    }).join("");
    const fold = notChecked.length ? this._foldHtml("sec-not-checked", this._tx("Not checked"), notChecked.length, notRows) : "";
    // Snoozed findings, administrators only: each can be turned back on.
    const snoozed = r.snoozed || [];
    const snoozedRows = snoozed.map(n => `
          <div class="cfg-row"><label>${this._esc(n.title || "")}</label>
            <button class="mode-chip" data-sec-unsnooze="${this._esc(n.fid)}">Unsnooze</button></div>`).join("");
    const snoozedFold = snoozed.length ? this._foldHtml("sec-snoozed", this._tx("Snoozed"), snoozed.length, snoozedRows) : "";
    this._setHtml(body, quiet + none + rows + snoozedFold + fold);
    this._wireSecurityButtons(body);
  }

  _wireSecurityButtons(body) {
    body.querySelectorAll(".fold-head[data-fold]").forEach(head => head.addEventListener("click", () => {
      const id = head.getAttribute("data-fold");
      this._folds = this._folds || {};
      this._folds[id] = !this._folds[id];
      head.setAttribute("aria-expanded", String(this._folds[id]));
      const fb = this.shadowRoot.getElementById(`fold-${id}`);
      if (fb) fb.hidden = !this._folds[id];
    }));
    const act = (sel, attr, type, field, extra = {}, ask = null) => body.querySelectorAll(sel).forEach(btn => btn.addEventListener("click", async () => {
      if (ask && !ask()) return;
      btn.disabled = true;
      try {
        await this._hass.callWS({ type, [field]: btn.getAttribute(attr), ...extra });
        this._notice(this._tx("Done."));
        await this._fetchSecurityReport();
      } catch (err) {
        this._fail(err, type);
        btn.disabled = false;
      }
    }));
    act("[data-sec-trust]", "data-sec-trust", "nova/security_trust", "key");
    act("[data-sec-snooze]", "data-sec-snooze", "nova/security_snooze", "fid");
    act("[data-sec-always]", "data-sec-always", "nova/security_snooze", "fid", { mode: "always" },
      () => window.confirm(this._tx("Stop reporting this for good? You can turn it back on under Snoozed.")));
    act("[data-sec-unsnooze]", "data-sec-unsnooze", "nova/security_snooze", "fid", { mode: "off" });
  }

  // Setup, Safety: Security Watch. The switches and numbers save through
  // data-cfg-key like Host Health's; the findings themselves are in Security.
  _securityWatchCardBody() {
    const cfg = this._data()?.config || {};
    const on = k => cfg[k] !== false;
    const enabled = on("security_watch_enabled");
    const toggle = (key, label, desc, live) => `
      <div class="cfg-row">
        <label>${label} <span class="toggle-desc">${desc}</span></label>
        <button class="toggle-btn ${on(key) ? "on" : "off"}" data-cfg-key="${key}" data-cfg-val="${on(key) ? "false" : "true"}" ${live ? "" : "disabled"}>${on(key) ? "ON" : "OFF"}</button>
      </div>`;
    const num = (key, label, desc, min, max, dflt) => `
      <div class="cfg-row">
        <label>${label} <span class="toggle-desc">${desc}</span></label>
        <input class="cfg-field cfg-num" type="number" min="${min}" max="${max}" step="1" data-cfg-key="${key}" value="${this._esc(String(cfg[key] ?? dflt))}" ${enabled ? "" : "disabled"}>
      </div>`;
    return `
      <div class="stub-body">The first check learns what is here and sends one summary. After that Nova sends one phone message when something changes, and never speaks it. A problem that stays is sent again once a day, so switch off any check you do not need. The findings are in Security.</div>
      ${toggle("security_watch_enabled", "Security watch", "off: nothing is checked", true)}
      ${toggle("security_watch_ha", "Home Assistant", "accounts, tokens, logins, remote access, apps, updates", enabled)}
      ${toggle("security_watch_radio", "Zigbee, Z-Wave and Matter", "pairing left open, new devices, weak Z-Wave security", enabled)}
      ${toggle("security_watch_network", "Network", "new devices on your router, port forwards, UPnP", enabled)}
      ${num("security_token_age_days", "Token age (days)", "report a long-lived token older than this", 7, 3650, 90)}
      ${num("security_offline_minutes", "Offline (minutes)", "report a lock, alarm or camera offline this long", 5, 1440, 30)}
      ${num("security_unknown_grace_minutes", "New device wait (minutes)", "how long a new network device may stay before it is reported", 1, 120, 5)}
      <div class="mode-bind-head">Checks</div>
      <div id="secChecksList"><div class="stub-body">Loading…</div></div>`;
  }

  // Setup's list of checks, from the report's catalogue: one switch each.
  _renderSecurityChecks() {
    const list = this.shadowRoot?.getElementById("secChecksList");
    const cat = this._secReport?.catalogue;
    if (!list || !Array.isArray(cat)) return;
    const cfg = this._data()?.config || {};
    const off = new Set(Array.isArray(cfg.security_checks_off) ? cfg.security_checks_off : []);
    const familyOn = { ha: cfg.security_watch_ha !== false, radio: cfg.security_watch_radio !== false,
      network: cfg.security_watch_network !== false };
    const live = cfg.security_watch_enabled !== false;
    const heads = { ha: "Home Assistant", radio: "Zigbee, Z-Wave and Matter", network: "Network" };
    const html = ["ha", "radio", "network"].map(fam => {
      const rows = cat.filter(c => c.family === fam).map(c => {
        const on = !off.has(c.check);
        return `
        <div class="cfg-row">
          <label>${this._esc(c.title)}</label>
          <button class="toggle-btn ${on ? "on" : "off"}" data-sec-check="${this._esc(c.check)}" ${live && familyOn[fam] ? "" : "disabled"}>${on ? "ON" : "OFF"}</button>
        </div>`;
      }).join("");
      return rows ? `<div class="toggle-desc">${heads[fam]}</div>${rows}` : "";
    }).join("");
    this._setHtml(list, html);
    list.querySelectorAll("button[data-sec-check]").forEach(btn => btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-sec-check");
      const now = new Set(Array.isArray(cfg.security_checks_off) ? cfg.security_checks_off : []);
      if (now.has(id)) now.delete(id); else now.add(id);
      btn.disabled = true;
      await this._saveSetting("security_checks_off", JSON.stringify([...now].sort()));
    }));
  }
