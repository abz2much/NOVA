  // ── Needs you: store updates waiting for an administrator (9.15.0) ──
  // Administrators only: for anyone else the box is not drawn and the list
  // is never asked for. Open update shows Home Assistant's own dialog, which
  // installs it.
  _htmlUpdates() {
    if (!this._repairsAdmin()) return "";
    return `<div class="needs-kind" data-needs-kind="updates" id="needsUpdates"><div class="panel" id="updatesPanel" hidden></div></div>`;
  }

  async _fetchUpdates() {
    if (!this._hass || !this._repairsAdmin() || this._updatesPending) return;
    this._updatesPending = true;
    try {
      const res = await this._hass.callWS({ type: "nova/updates_list" });
      this._updates = { updates: res?.updates || [] };
    } catch (_) {
      this._updates = { updates: [] };   // quiet: a background fetch; the box stays hidden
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
    panel.hidden = !list.length;
    if (panel.hidden) return;
    const named = (label, u) => `aria-label="${this._esc(`${this._tx(label)}: ${u.name || ""}`)}"`;   // i18n-ok: built with _tx
    const rows = list.map(u => {
      const url = typeof u.release_url === "string" && /^https?:\/\//i.test(u.release_url.trim()) ? u.release_url.trim() : "";
      const notes = url
        ? `<a class="mode-chip" href="${this._esc(url)}" target="_blank" rel="noopener" ${named("Release notes", u)}>${this._esc(this._tx("Release notes"))}</a>` : "";
      return `
          <div class="update-row">
            <div class="stub-body"><b>${this._esc(u.name || "")}</b> ${this._esc(u.installed || "")} → ${this._esc(u.latest || "")}: ${this._esc(u.summary || "")}</div>
            <div class="mode-grid"><button class="mode-chip" data-update-open="${this._esc(u.entity_id)}" ${named("Open update", u)}>${this._esc(this._tx("Open update"))}</button>${notes}</div>
          </div>`;
    }).join("");
    this._setHtml(panel, `
          <div class="panel-head"><div class="panel-title">Updates</div><div class="panel-meta">${this._esc(String(list.length))}</div></div>
          ${rows}`);
    panel.querySelectorAll("[data-update-open]").forEach(btn => btn.addEventListener("click", () => {
      this.dispatchEvent(new CustomEvent("hass-more-info", {
        detail: { entityId: btn.getAttribute("data-update-open") }, bubbles: true, composed: true }));
    }));
  }
