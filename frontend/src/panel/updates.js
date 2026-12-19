  // ── Needs you: store updates waiting for an administrator (9.15.0) ──
  // Administrators only: for anyone else the box is not drawn and the list
  // is never asked for. Install and Restart run as the signed-in
  // administrator; Restart asks first.
  _htmlUpdates() {
    if (!this._repairsAdmin()) return "";
    return `<div class="needs-kind" data-needs-kind="updates" id="needsUpdates"><div class="panel" id="updatesPanel" hidden></div></div>`;
  }

  async _fetchUpdates() {
    if (!this._hass || !this._repairsAdmin() || this._updatesPending) return;
    this._updatesPending = true;
    try {
      const res = await this._hass.callWS({ type: "nova/updates_list" });
      this._updates = { updates: res?.updates || [], restart: res?.restart || [] };
    } catch (_) {
      this._updates = { updates: [], restart: [] };   // quiet: a background fetch; the box stays hidden
    } finally {
      this._updatesPending = false;
    }
    this._renderUpdates();
    this._emptyStatesUpdate();
    this._badgeUpdate();
  }

  _renderUpdates() {
    const panel = this.shadowRoot?.getElementById("updatesPanel");
    if (!panel) return;
    const list = this._updates?.updates || [];
    const restart = this._updates?.restart || [];
    panel.hidden = !list.length && !restart.length;
    if (panel.hidden) return;
    const rows = list.map(u => {
      const url = typeof u.release_url === "string" && /^https?:\/\//i.test(u.release_url.trim()) ? u.release_url.trim() : "";
      const notes = url
        ? `<a class="mode-chip" href="${this._esc(url)}" target="_blank" rel="noopener">${this._esc(this._tx("Release notes"))}</a>` : "";
      return `
          <div class="update-row">
            <div class="stub-body"><b>${this._esc(u.name || "")}</b> ${this._esc(u.installed || "")} → ${this._esc(u.latest || "")}: ${this._esc(u.summary || "")}</div>
            <div class="mode-grid"><button class="mode-chip" data-update-install="${this._esc(u.entity_id)}" data-update-latest="${this._esc(u.latest)}">${this._esc(this._tx("Install"))}</button>${notes}</div>
          </div>`;
    }).join("");
    const waiting = restart.length ? `
          <div class="update-row">
            <div class="stub-body">${this._esc(this._t("Restart Home Assistant to finish {names}", { names: restart.join(", ") }))}</div>
            <div class="mode-grid"><button class="mode-chip danger" data-update-restart="1">${this._esc(this._tx("Restart"))}</button></div>
          </div>` : "";
    this._setHtml(panel, `
          <div class="panel-head"><div class="panel-title">Updates</div><div class="panel-meta">${this._esc(String(list.length))}</div></div>
          ${rows}${waiting}`);
    panel.querySelectorAll("[data-update-install]").forEach(btn => btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const res = await this._hass.callWS({ type: "nova/updates_install",
          entity_id: btn.getAttribute("data-update-install"), latest: btn.getAttribute("data-update-latest") });
        const outcome = res?.outcome;
        if (outcome === "installed") this._notice(this._tx("Installed."));
        else if (outcome === "changed") this._notice(this._tx("That update changed; the list is refreshed."));
        else if (outcome === "running") this._notice(this._tx("Still installing."));
        else this._fail({ message: outcome }, "nova/updates_install");
        await this._fetchUpdates();
      } catch (err) {
        this._fail(err, "nova/updates_install");
        btn.disabled = false;
      }
    }));
    panel.querySelector("[data-update-restart]")?.addEventListener("click", async (e) => {
      if (!window.confirm(this._tx("Restart Home Assistant now?"))) return;
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        const outcome = (await this._hass.callWS({ type: "nova/updates_restart" }))?.outcome || "";
        if (outcome === "restarting") this._notice(this._tx("Restarting Home Assistant."));
        else if (outcome === "stale") this._notice(this._tx("Nothing waits for a restart."));
        else this._fail({ message: outcome }, "nova/updates_restart");
        await this._fetchUpdates();
      } catch (err) {
        this._fail(err, "nova/updates_restart");
        btn.disabled = false;
      }
    });
  }
