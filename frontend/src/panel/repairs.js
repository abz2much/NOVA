  // ── Needs you: Home Assistant repairs, explained (9.13.0) ──
  // Administrators only, as Home Assistant's own Repairs page: for anyone
  // else the box is not drawn and the list is never asked for.
  static REPAIR_OPTION = { remove: "Remove", ignore: "Keep it" };

  _repairsAdmin() { return !!this._hass?.user?.is_admin; }

  _htmlRepairs() {
    if (!this._repairsAdmin()) return "";
    return `<div class="needs-kind" data-needs-kind="repairs" id="needsRepairs"><div class="panel" id="repairsPanel" hidden></div></div>`;
  }

  async _fetchRepairs() {
    if (!this._hass || !this._repairsAdmin() || this._repairsPending) return;
    this._repairsPending = true;
    try {
      this._repairs = (await this._hass.callWS({ type: "nova/repairs_list" }))?.repairs || [];
    } catch (_) {
      this._repairs = [];   // quiet: a background fetch; the box stays hidden
    } finally {
      this._repairsPending = false;
    }
    this._renderRepairs();
    this._emptyStatesUpdate();
    this._badgeUpdate();
  }

  _renderRepairs() {
    const panel = this.shadowRoot?.getElementById("repairsPanel");
    if (!panel) return;
    const list = this._repairs || [];
    panel.hidden = !list.length;
    if (!list.length) return;
    const rows = list.map(r => {
      const attrs = `data-repair-domain="${this._esc(r.domain)}" data-repair-issue="${this._esc(r.issue_id)}" data-repair-hash="${this._esc(r.hash)}"`;
      const approve = (r.offers || []).includes("approve") ? (r.options || []).map(o =>
        `<button class="mode-chip${o === "remove" ? " danger" : ""}" data-repair-approve="${this._esc(o)}" ${attrs}>${this._esc(this._tx(NovaPanel.REPAIR_OPTION[o] || o))}</button>`).join("") : "";
      const ignore = (r.offers || []).includes("ignore")
        ? `<button class="mode-chip" data-repair-ignore="1" ${attrs}>Ignore</button>` : "";
      return `
          <div class="repair-row">
            <div class="stub-body"><b>${this._esc(r.title || "")}</b>: ${this._esc(r.explanation || "")}</div>
            <div class="mode-grid">${approve}${ignore}<a class="mode-chip" href="/config/repairs">${this._esc(this._tx("Open Repairs"))}</a></div>
          </div>`;
    }).join("");
    this._setHtml(panel, `
          <div class="panel-head"><div class="panel-title">Repairs</div><div class="panel-meta">${this._esc(String(list.length))}</div></div>
          ${rows}`);
    const act = (btn, type, extra, ask) => btn.addEventListener("click", async () => {
      if (ask && !window.confirm(this._tx("Run this fix? Home Assistant changes the item it names."))) return;
      btn.disabled = true;
      try {
        const res = await this._hass.callWS({ type, domain: btn.getAttribute("data-repair-domain"),
          issue_id: btn.getAttribute("data-repair-issue"), hash: btn.getAttribute("data-repair-hash"), ...extra });
        const outcome = res?.outcome;
        if (outcome === "fixed" || outcome === "ignored") this._notice(this._tx("Done."));
        else if (outcome === "stale") this._notice(this._tx("That repair was already handled."));
        else this._fail({ message: outcome }, type);
        await this._fetchRepairs();
      } catch (err) {
        this._fail(err, type);
        btn.disabled = false;
      }
    });
    panel.querySelectorAll("[data-repair-approve]").forEach(b =>
      act(b, "nova/repairs_approve", { option: b.getAttribute("data-repair-approve") },
        b.getAttribute("data-repair-approve") === "remove"));   // Keep it only ignores
    panel.querySelectorAll("[data-repair-ignore]").forEach(b => act(b, "nova/repairs_ignore", {}, false));
  }
