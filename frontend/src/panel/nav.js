
  // ─── Places (9.0.0) ─────────────────────────────────────────────────────
  // Eight places replace the ten tabs. Each place shows some of the page
  // parts the tabs used to show; `_currentTab` holds the place id, and code
  // that used to ask "is this tab open?" asks `_shows(part)` instead.
  // One <nav> serves as the side rail on wide screens and the bottom bar on
  // phones; the CSS decides which.
  static PLACES = [
    { id: "home", label: "Home", group: "home", path: "", parts: ["dashboard"] },
    { id: "security", label: "Security", group: "home", path: "security", parts: ["intrusion", "faces", "camera_watch", "security_watch"] },
    { id: "energy", label: "Energy", group: "home", path: "energy", parts: ["energy"] },
    { id: "needs", label: "Needs you", group: "nova", path: "needs-you", parts: ["suggestions", "memory"] },
    { id: "chat", label: "Chat", group: "nova", path: "chat", parts: ["chat"] },
    { id: "activity", label: "Activity", group: "nova", path: "activity", parts: ["logs", "feed"] },
    { id: "knowledge", label: "Knowledge", group: "nova", path: "knowledge", parts: ["memory", "automations", "goals"] },
    { id: "setup", label: "Setup", group: "setup", path: "setup", parts: ["settings", "diagnostics"] },
    { id: "menu", label: "Menu", group: "menu", path: "menu", parts: ["menu"] },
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

  // The place an address names: the first part of the path after the
  // panel's own address. Unknown or empty opens Home. `view` comes from
  // ?view= and picks Activity's log view.
  _placeFromRoute(route) {
    const seg = String(route?.path || "").replace(/^\/+/, "").split(/[/?#]/)[0];
    const place = NovaPanel.PLACES.find(p => p.path === seg && seg) || NovaPanel.PLACES[0];
    let view = null;
    try { view = new URLSearchParams(window.location.search).get("view"); } catch (_) { view = null; }
    return { id: place.id, view };
  }

  _placeHref(id, view) {
    const prefix = String(this._route?.prefix || "/nova").replace(/\/+$/, "");
    const path = (NovaPanel.PLACES.find(p => p.id === id) || NovaPanel.PLACES[0]).path;
    return (path ? `${prefix}/${path}` : prefix) + (view ? `?view=${encodeURIComponent(view)}` : "");
  }

  // Home Assistant tells the panel its address on every navigation,
  // including Back, Forward and a refresh.
  _routeChanged() {
    const { id, view } = this._placeFromRoute(this._route);
    // Activity's view lives in the address; none means Nova's feed (9.1.0).
    const viewChanged = id === "activity" && (view || "feed") !== this._logViewNow();
    if (id === "activity") this._logView = view || "feed";
    if (!this._renderedOnce) { this._currentTab = id; return; }
    if (id !== this._currentTab) this._goPlace(id);
    else if (viewChanged) this._render();
  }

  // The one way to change place. `push` is for a user's tap: the address
  // changes and focus moves to the new place's heading. The address is
  // swapped in place, not added to the history (9.6.2), so one Back
  // leaves Nova however many places you opened.
  _goPlace(id, opts = {}) {
    const place = NovaPanel.PLACES.find(p => p.id === id) || NovaPanel.PLACES[0];
    const href = this._placeHref(place.id, opts.view);
    let here = "";
    try { here = window.location.pathname + window.location.search; } catch (_) { here = ""; }
    if (opts.push && href !== here) {
      try {
        window.history.replaceState(null, "", href);
        window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
      } catch (err) { this._fail(err, "change address"); }
    }
    if (place.id === this._currentTab && !opts.force) return;
    if (this._currentTab) {
      this._placeScroll = this._placeScroll || {};
      this._placeScroll[this._currentTab] = window.scrollY || window.pageYOffset || 0;
    }
    if (this._cameraInterval) { clearInterval(this._cameraInterval); this._cameraInterval = null; }
    this._stopEnergyFlowPoll();
    this._flowPrevStates = null;
    this._todayAt = 0;
    this._outlookAt = 0;
    this._camOpen = false;
    this._currentTab = place.id;
    this._render();
    const y = (this._placeScroll || {})[place.id] || 0;
    try { window.scrollTo(0, y); } catch (_) { /* no scrolling here (tests) */ }
    if (opts.push) this.shadowRoot?.querySelector("h1.place-title")?.focus();
  }

  _placeIcon(id) {
    return `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${NovaPanel.PLACE_ICONS[id] || ""}</svg>`;
  }

  _placeLinkHtml(p, extra = "", bar = false, value = false) {
    const on = p.id === this._currentTab;
    const mark = p.id === "needs" ? '<span class="nav-badge" aria-hidden="true" hidden></span>'
      : NovaPanel.DOT_PLACES.includes(p.id) ? '<span class="nav-dot" aria-hidden="true" hidden></span>' : "";
    return `<a class="nav-tab${extra}" data-tab="${p.id}"${bar ? ' data-bar="1"' : ""} href="${this._esc(this._placeHref(p.id))}"${on ? ' aria-current="page"' : ""}>${this._placeIcon(p.id)}<span class="nav-label">${this._esc(p.label)}</span>${value ? '<span class="nav-value"></span>' : mark}</a>`;
  }

  // ─── Badges (9.0.0) ───────────────────────────────────────────────────
  // Needs you shows how many things wait for a yes. Security, Setup and the
  // phone's Menu show a dot when they need a look. All from the panel data
  // the page already polls; Setup's dot from a Setup Doctor result once
  // one is fetched (by the welcome card, Needs you or Setup's Health).
  static DOT_PLACES = ["security", "setup", "menu"];
  static MENU_PLACES = ["energy", "activity", "knowledge", "setup"];

  _placeDots(d) {
    const states = this._hass?.states || {};
    const alarm = (d?.config?.alarm_panels || []).some(p => states[p?.entity_id]?.state === "triggered");
    const dots = {
      security: d?.intrusion?.active === true || alarm,
      setup: this._setupProblems().length > 0,
    };
    dots.menu = NovaPanel.MENU_PLACES.some(id => dots[id] === true);
    return dots;
  }

  _badgeUpdate() {
    const root = this.shadowRoot;
    const d = this._liveData || {};
    const count = this._needsCounts().all;   // the same count as Needs you's summary (9.1.0)
    const dots = this._placeDots(d);
    root?.querySelectorAll(".nav-tab[data-tab]").forEach(a => {
      const id = a.getAttribute("data-tab");
      const place = this._tx(this._place(id).label);
      const badge = a.querySelector(".nav-badge");
      const dot = a.querySelector(".nav-dot");
      let label = null;
      if (badge) {
        badge.hidden = count < 1;
        badge.textContent = count > 9 ? "9+" : String(count);   // i18n-ok: a number
        if (count > 0) label = this._t("{place}, {count} waiting", { place, count });
      }
      if (dot) {
        dot.hidden = !dots[id];
        if (dots[id]) label = this._t("{place}, needs a look", { place });
      }
      if (label) a.setAttribute("aria-label", label); else a.removeAttribute("aria-label");   // i18n-ok: built with _t above
    });
    // The phone's Menu (9.1.0): Energy's figure as it orbits Nova, and
    // Setup Doctor's problems.
    const energyValue = root?.querySelector('.menu-list .nav-tab[data-tab="energy"] .nav-value');
    if (energyValue) this._setText(energyValue, this._orbitEnergy ? ((this._orbitValues(this._orbitEnergy).energy || [])[0] || "") : "");
    const setupValue = root?.querySelector('.menu-list .nav-tab[data-tab="setup"] .nav-value');
    const problems = this._setupProblems().length;
    if (setupValue) this._setText(setupValue, problems ? this._t(problems === 1 ? "{count} problem" : "{count} problems", { count: problems }) : "");
    // Say so once each time the count goes up, not on every poll, and not
    // for what was already waiting when the page opened.
    if (this._needsSeen !== undefined && count > this._needsSeen) {
      this._notice(this._t(count === 1 ? "{count} thing needs you" : "{count} things need you", { count }));
    }
    this._needsSeen = count;
  }

  // The phone's bottom bar, in its own order (9.0.0). It is a second
  // <nav> rather than the rail restyled, so the order a screen reader or a
  // keyboard follows is the order on screen. CSS shows one of the two.
  static BAR = ["home", "needs", "chat", "security", "menu"];

  _navHtml() {
    const places = NovaPanel.PLACES;
    const groups = NovaPanel.PLACE_GROUPS.map(([g, label]) => `
          <div class="place-group">${this._esc(label)}</div>${places.filter(p => p.group === g).map(p => this._placeLinkHtml(p)).join("")}`).join("");
    const setup = places.find(p => p.id === "setup");
    return `
        <nav class="place-nav" aria-label="Nova">
          <div class="rail-brand"><div class="brand-mark"></div><span class="brand-name">Nova</span></div>${groups}
          ${this._placeLinkHtml(setup, " nav-tab-apart")}
        </nav>`;
  }

  // The phone bar comes after the page, so it is read last.
  _barHtml() {
    const bar = NovaPanel.BAR.map(id => this._placeLinkHtml(this._place(id), id === "menu" ? " nav-tab-menu" : "", true)).join("");
    return `
        <nav class="place-bar" aria-label="Nova">${bar}</nav>`;
  }

  // The phone bar's rules, once inside the narrow-screen media query and
  // once under .wrap.narrow (Home Assistant's own narrow flag). `s` scopes
  // every selector.
  _phoneBarCss(s) {
    return `
        ${s}.place-shell{grid-template-columns:minmax(0,1fr)}
        ${s}.place-nav{display:none}
        ${s}.place-bar{position:fixed;left:0;right:0;bottom:0;z-index:15;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:2px;
          padding:6px 6px calc(6px + env(safe-area-inset-bottom));background:var(--surface);
          border-top:1px solid color-mix(in srgb,var(--glass) 22%,transparent);box-shadow:0 -8px 24px color-mix(in srgb,var(--shadow) 30%,transparent)}
        ${s}.place-bar .nav-tab{flex-direction:column;justify-content:center;gap:2px;min-height:52px;padding:6px 2px;font-size:var(--t-cap);text-align:center}
        ${s}.place-bar .nav-tab[aria-current="page"]{background:none;box-shadow:none;color:var(--gold)}
        ${s}.place-bar .nav-badge{position:absolute;top:2px;left:calc(50% + 4px);margin:0}
        ${s}.place-bar .nav-dot{position:absolute;top:6px;left:calc(50% + 8px);margin:0}
        ${s}.place-main{padding-bottom:calc(76px + env(safe-area-inset-bottom))}
        ${s}.place-col{padding:16px 14px 12px}
        ${s}.topbar .brand-mark{display:block}
        ${s}.nova-notice{bottom:calc(80px + env(safe-area-inset-bottom))}`;
  }

  // Menu: on a phone, the places that are not in the bar, grouped as in
  // the rail. A full page, so it also works from its address on a wide
  // screen.
  // Menu's Energy figure: read when Menu opens, at most once a minute.
  async _menuEnergyRead() {
    if (this._orbitEnergy && this._orbitEnergyAt && Date.now() - this._orbitEnergyAt < 60000) { this._badgeUpdate(); return; }
    this._orbitEnergyAt = Date.now();
    try { this._orbitEnergy = await this._presentEnergyData(); }
    catch (_) { this._orbitEnergy = null; }   // quiet: no figure, the row shows its name only
    this._badgeUpdate();
  }

  _htmlMenu() {
    const inMenu = NovaPanel.MENU_PLACES;
    const groups = NovaPanel.PLACE_GROUPS.map(([g, label]) => {
      const items = NovaPanel.PLACES.filter(p => p.group === g && inMenu.includes(p.id));
      return items.length ? `
          <div class="place-group">${this._esc(label)}</div>${items.map(p => this._placeLinkHtml(p, "", false, p.id === "energy")).join("")}` : "";
    }).join("");
    return `
        <div class="panel menu-list">
          <div class="panel-head"><div class="panel-title">Menu</div></div>${groups}
          ${this._placeLinkHtml(this._place("setup"), " nav-tab-apart", false, true)}
        </div>`;
  }

  // Every place but Home sits in one .grid, so the spacing between cards is
  // the same everywhere (9.0.0). Home keeps its hero, its cards below it.
  _placeBodyHtml() {
    return this._currentTab === "home" || !NovaPanel.PLACES.some(p => p.id === this._currentTab)
      ? this._htmlDashboard() : `<div class="grid">${this._placeInnerHtml()}</div>`;
  }

  _placeInnerHtml() {
    switch (this._currentTab) {
      case "security": return this._htmlSecurity();
      case "energy": return this._htmlEnergy();
      case "needs": return this._htmlNeeds();
      case "chat": return this._htmlChat();
      case "activity": return this._htmlActivity();
      case "knowledge": return this._htmlKnowledge();
      case "setup": return this._htmlSetup();
      case "menu": return this._htmlMenu();
      default: return this._htmlDashboard();
    }
  }

  _htmlSecurity() { return this._securityEmptyHtml() + this._securityWatchHtml() + this._htmlIntrusion() + this._cameraWatchHtml() + this._htmlFaces(); }

  _securityEmptyHtml() {
    return `
        <div class="panel" id="securityEmpty" hidden>
          <div class="stub-body">No alarm or cameras set up yet.</div>
          <div class="mode-grid">
            <button class="mode-chip settings-jump" data-settings-title="Security Alarm">Set up an alarm</button>
            <button class="mode-chip settings-jump" data-settings-title="Cameras">Add cameras</button>
          </div>
        </div>`;
  }

  // The empty-state cards (9.0.0) show only once there is data to say a
  // place is empty, and leave as soon as something arrives. Called after
  // each poll and after each list Nova fetches on its own.
  _emptyStatesUpdate() {
    const root = this.shadowRoot;
    const live = this._liveData;
    if (!root || !live) return;
    const show = (id, on) => { const el = root.getElementById(id); if (el) el.hidden = !on; };
    const cfg = live.config || {};
    show("securityEmpty", !(cfg.alarm_panels || []).length && !(cfg.cameras || []).length);
    show("needsEmpty", !this._needsCounts().all && !this._setupProblems().length);
    this._needsHeadUpdate();
    const n = v => Number(v) || 0;
    show("knowledgeEmpty", this._knowledgeLoaded && !n(this._knowledge?.facts?.length) && !n(live.goals?.length));
  }
  // Needs you (9.1.0): a summary card with a filter per kind, then each
  // kind in its own box so a filter can hide the others, then Setup
  // Doctor's problems.
  _htmlNeeds() {
    return `
        <div class="panel" id="needsHead" hidden>
          <div class="panel-head"><div class="panel-title">Needs you</div><div class="panel-meta" id="needsHeadCount"></div></div>
          <div class="stub-body">Everything waiting for your yes: automation suggestions, facts Nova wants to remember, and links between things. Nothing here is used until you say so.</div>
          <div class="mode-grid" id="needsFilters"></div>
        </div>`
      + `<div class="panel" id="needsEmpty" hidden><div class="stub-body">All clear</div></div>`
      + `<div class="needs-kind" data-needs-kind="suggestions" id="needsSuggestions">${this._htmlLearnedOpportunities()}</div>`
      + this._htmlRepairs()
      + this._htmlUpdates()
      + `<div class="needs-kind" data-needs-kind="facts">${this._htmlPendingFacts()}</div>`
      + `<div class="needs-kind" data-needs-kind="links">${this._htmlPendingRelations()}</div>`
      + `<div class="needs-kind" data-needs-kind="doctor"><div class="panel" id="needsDoctor" hidden></div></div>`;
  }

  // Setup Doctor's checks that need a look: the same ones that light Setup's dot.
  _setupProblems() {
    return (this._setupHealth?.checks || []).filter(c => c?.status === "warn" || c?.status === "down");
  }

  // How many of each kind wait: from the lists once fetched, else the poll.
  _needsCounts() {
    const live = this._liveData || {};
    const n = v => Number(v) || 0;
    const suggestions = n(live.suggestions?.length);
    const facts = this._knowledgeLoaded ? n(this._knowledge?.pending?.length) : n(live.knowledge?.pending);
    const links = this._relationsLoaded ? n(this._relations?.pending?.length) : n(live.knowledge?.relations?.pending);
    const repairs = this._repairsAdmin() ? n(this._repairs?.length) : 0;
    // A waiting restart is one more thing to say yes to.
    const updates = this._repairsAdmin()
      ? n(this._updates?.updates?.length) + (this._updates?.restart?.length ? 1 : 0) : 0;
    return { suggestions, repairs, updates, facts, links, all: suggestions + repairs + updates + facts + links };
  }

  // The summary card, its filters and the Setup Doctor card, after each poll.
  _needsHeadUpdate() {
    const root = this.shadowRoot;
    const head = root?.getElementById("needsHead");
    if (!head || !this._liveData) return;
    const c = this._needsCounts();
    head.hidden = c.all < 1;
    this._setText(root.getElementById("needsHeadCount"), this._t("{count} to review", { count: c.all }));
    if (this._needsFilter && this._needsFilter !== "all" && !c[this._needsFilter]) this._needsFilter = "all";
    const f = this._needsFilter || "all";
    const label = {
      all: this._t("All {count}", { count: c.all }),
      suggestions: this._t("Suggestions {count}", { count: c.suggestions }),
      repairs: this._t("Repairs {count}", { count: c.repairs }),
      updates: this._t("Updates {count}", { count: c.updates }),
      facts: this._t("Facts {count}", { count: c.facts }),
      links: this._t("Links {count}", { count: c.links }),
    };
    const chips = ["all", "suggestions", "repairs", "updates", "facts", "links"].filter(k => k === "all" || c[k] > 0)
      .map(k => `<button class="mode-chip${k === f ? " mode-chip-on" : ""}" data-needs-filter="${k}">${this._esc(label[k])}</button>`).join("");
    this._setHtml(root.getElementById("needsFilters"), chips);
    root.querySelectorAll(".needs-kind").forEach(k => { k.hidden = f !== "all" && k.getAttribute("data-needs-kind") !== f; });
    const doc = root.getElementById("needsDoctor");
    const problems = this._setupProblems();
    if (doc) {
      doc.hidden = !problems.length;
      if (problems.length) {
        const rows = problems.map(p => `<div class="stub-body"><b>${this._esc(p.name || p.key || "")}</b>: ${this._esc(p.detail || "")}${
          p.suggested_fix ? ` — ${this._esc(p.suggested_fix)}` : ""}</div>`).join("");
        this._setHtml(doc, `
          <div class="panel-head"><div class="panel-title">Setup Doctor</div><div class="panel-meta">${this._tHtml(problems.length === 1 ? "{count} problem" : "{count} problems", { count: problems.length })}</div></div>
          ${rows}
          <div class="mode-grid"><button class="mode-chip" id="needsDoctorOpen">Open in Setup</button></div>`);
      }
    }
  }

  // Needs you's filters and its Setup Doctor button, wired once per render.
  _wireNeeds() {
    const root = this.shadowRoot;
    root.getElementById("needsFilters")?.addEventListener("click", e => {
      const b = e.target.closest("[data-needs-filter]");
      if (!b) return;
      this._needsFilter = b.getAttribute("data-needs-filter");
      this._needsHeadUpdate();
    });
    root.getElementById("needsDoctor")?.addEventListener("click", e => {
      if (!e.target.closest("#needsDoctorOpen")) return;
      this._settingsSection = "health";
      this._settingsSearch = "";
      this._goPlace("setup", { push: true });
    });
    // Setup Doctor runs once if nothing has run it yet; it only reads.
    if (this._hass && !this._setupHealth && !this._needsHealthPending) {
      this._needsHealthPending = true;
      this._hass.callWS({ type: "nova/get_setup_health" })
        .then(res => { this._setupHealth = res; },
              err => { this._setupHealth = { error: true, unauthorized: err?.code === "unauthorized" }; })
        .finally(() => { this._needsHealthPending = false; this._emptyStatesUpdate(); this._badgeUpdate(); });
    }
  }
  // Only the suggestions box: the rest of Needs you keeps what is typed in it.
  _redrawSuggestions() {
    const box = this.shadowRoot?.getElementById("needsSuggestions");
    if (!box) { this._render(); return; }
    this._setHtml(box, this._htmlLearnedOpportunities());
    this._wireSuggestions(box);
    this._emptyStatesUpdate();
  }
  // Facts and relations waiting for a yes are fetched when the page opens.
  // When the poll's count of them changes while the page is open, fetch the
  // lists again, so the page and the badge agree.
  _needsListsRefresh() {
    const k = this._liveData?.knowledge || {};
    const n = v => Number(v) || 0;
    const sig = `${n(k.pending)}/${n(k.relations?.pending)}`;
    const was = this._needsCountSig;
    this._needsCountSig = sig;
    if (was === undefined || was === sig || !this._shows("memory")) return;
    if (this._knowledgeLoaded) this._fetchKnowledge();
    if (this._relationsLoaded) this._fetchRelations();
  }
  _htmlActivity() {
    const view = this._logViewNow();
    return this._activityHeadHtml() + (view === "feed" ? this._novaFeedHtml()
      : view === "intrusion" ? this._htmlIntrusionLog() : this._htmlLogs());
  }
  // Knowledge's top card (9.1.0): a chip for each part, which brings it into view.
  _knowledgeJumpHtml() {
    return `
        <div class="panel" id="knowledgeJump">
          <div class="panel-head"><div class="panel-title">Knowledge</div></div>
          <div class="mode-grid">
            <button class="mode-chip" data-jump="knowWhat">What Nova Knows</button>
            <button class="mode-chip" data-jump="newRelationsPanel">Relations</button>
            <button class="mode-chip" data-jump="knowRoutines">Person Routines</button>
            <button class="mode-chip" data-jump="goalsPanel">Goals</button>
            <button class="mode-chip" data-jump="knowAutomations">Automations</button>
          </div>
        </div>`;
  }
  _htmlKnowledge() {
    return this._knowledgeJumpHtml() + `<div class="panel" id="knowledgeEmpty" hidden><div class="stub-body">Nova learns from what you tell it and from how your home runs. Teach it a fact below, or add a goal.</div></div>`
      + this._htmlKnowledgeLists()
      + `<div class="place-pair">${this._goalsHtml()}<div class="place-stack" id="knowAutomations" tabindex="-1">${this._htmlAutomationsSection()}</div></div>`;
  }

  // True while Setup shows its Health & Diagnostics section.
  _setupHealthOpen() {
    return this._currentTab === "setup" && this._settingsSection === "health" && !this._settingsSearch;
  }

  // Setup: the settings, plus sections that are not settings cards (Health
  // & Diagnostics), shown when their entry in the settings list is chosen.
  _htmlSetup() {
    const on = k => !this._settingsSearch && this._settingsSection === k;
    return `${this._htmlSettings()}
        <div class="setup-extra" data-setup-section="health"${on("health") ? "" : " hidden"}>${on("health") ? `<div class="grid">${this._cognitiveCoreHtml()}</div>${this._htmlDiagnostics()}` : ""}</div>
        <div class="setup-extra" data-setup-section="muted"${on("muted") ? "" : " hidden"}>${on("muted") ? `<div class="grid">${this._mutedHtml()}</div>` : ""}</div>`;
  }
