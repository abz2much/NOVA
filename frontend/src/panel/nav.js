
  // ─── Places (9.0.0) ─────────────────────────────────────────────────────
  // Eight places replace the ten tabs. Each place shows some of the page
  // parts the tabs used to show; `_currentTab` holds the place id, and code
  // that used to ask "is this tab open?" asks `_shows(part)` instead.
  // One <nav> serves as the side rail on wide screens and the bottom bar on
  // phones; the CSS decides which.
  static PLACES = [
    { id: "home", label: "Home", group: "home", path: "", parts: ["dashboard"] },
    { id: "security", label: "Security", group: "home", path: "security", parts: ["intrusion", "faces"] },
    { id: "energy", label: "Energy", group: "home", path: "energy", parts: ["energy"] },
    { id: "needs", label: "Needs you", group: "nova", path: "needs-you", parts: ["suggestions", "memory"] },
    { id: "chat", label: "Chat", group: "nova", path: "chat", parts: ["chat"] },
    { id: "activity", label: "Activity", group: "nova", path: "activity", parts: ["logs"] },
    { id: "knowledge", label: "Knowledge", group: "nova", path: "knowledge", parts: ["memory", "suggestions"] },
    { id: "setup", label: "Setup", group: "setup", path: "setup", parts: ["settings", "diagnostics"] },
    { id: "menu", label: "Menu", group: "menu", path: "menu", parts: [] },
  ];
  static PLACE_GROUPS = [["home", "Home"], ["nova", "Nova"]];
  static PLACE_ICONS = {
    home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
    security: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
    energy: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
    needs: '<path d="M4 4h16v12H8l-4 4z"/><path d="M12 7v4M12 13.5v.5"/>',
    chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
    activity: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    knowledge: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 21V5"/>',
    setup: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  };

  _place(id) {
    return NovaPanel.PLACES.find(p => p.id === (id || this._currentTab)) || NovaPanel.PLACES[0];
  }

  // True when the current place shows this page part.
  _shows(part) {
    return this._place().parts.includes(part);
  }

  // The one way to change place.
  _goPlace(id, opts = {}) {
    const place = NovaPanel.PLACES.find(p => p.id === id) || NovaPanel.PLACES[0];
    if (place.id === this._currentTab && !opts.force) return;
    if (this._cameraInterval) { clearInterval(this._cameraInterval); this._cameraInterval = null; }
    this._stopEnergyFlowPoll();
    this._flowPrevStates = null;
    this._todayAt = 0;
    this._outlookAt = 0;
    this._camOpen = false;
    this._currentTab = place.id;
    this._render();
  }

  _placeIcon(id) {
    return `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${NovaPanel.PLACE_ICONS[id] || ""}</svg>`;
  }

  _placeLinkHtml(p, extra = "") {
    const on = p.id === this._currentTab;
    return `<a class="nav-tab${extra}" data-tab="${p.id}" href="#${p.path}"${on ? ' aria-current="page"' : ""}>${this._placeIcon(p.id)}<span class="nav-label">${this._esc(p.label)}</span></a>`;
  }

  _navHtml() {
    const places = NovaPanel.PLACES;
    const groups = NovaPanel.PLACE_GROUPS.map(([g, label]) => `
          <div class="place-group">${this._esc(label)}</div>${places.filter(p => p.group === g).map(p => this._placeLinkHtml(p)).join("")}`).join("");
    const setup = places.find(p => p.id === "setup");
    return `
        <nav class="place-nav" aria-label="Nova">${groups}
          ${this._placeLinkHtml(setup, " nav-tab-apart")}
        </nav>`;
  }

  _placeBodyHtml() {
    switch (this._currentTab) {
      case "security": return this._htmlSecurity();
      case "energy": return this._htmlEnergy();
      case "needs": return this._htmlNeeds();
      case "chat": return this._htmlChat();
      case "activity": return this._htmlActivity();
      case "knowledge": return this._htmlKnowledge();
      case "setup": return this._htmlSetup();
      default: return this._htmlDashboard();
    }
  }

  _htmlSecurity() { return this._htmlIntrusion() + this._htmlFaces(); }
  _htmlNeeds() { return this._htmlSuggestions(); }
  _htmlActivity() { return this._htmlLogs(); }
  _htmlKnowledge() { return this._htmlMemory(); }

  // Setup: the settings, plus sections that are not settings cards (Health
  // & Diagnostics), shown when their entry in the settings list is chosen.
  _htmlSetup() {
    const on = k => !this._settingsSearch && this._settingsSection === k;
    return `${this._htmlSettings()}
        <div class="setup-extra" data-setup-section="health"${on("health") ? "" : " hidden"}>${on("health") ? this._htmlDiagnostics() : ""}</div>`;
  }
