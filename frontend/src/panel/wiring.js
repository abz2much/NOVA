  _wire() {
    const root = this.shadowRoot;
    root.getElementById("novaNotice")?.addEventListener("click", () => {
      this._noticeState = null;
      this._drawNotice();
    });
    const presentCard = root.getElementById("presentCard");
    if (presentCard) {
      presentCard.addEventListener("click", () => this._presentEnd());
      presentCard.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " " || e.key === "Escape") this._presentEnd(); });
    }
    const camToggle = root.getElementById("camToggle");
    if (camToggle) {
      camToggle.addEventListener("click", () => {
        this._camOpen = !this._camOpen;
        this._renderData();
        if (this._camOpen) {
          const refresh = () => (this._data()?.cameras || []).forEach(c =>
            this._refreshCameraSnapshot(c.entity_id));
          refresh();
          if (!this._cameraInterval) this._cameraInterval = setInterval(refresh, 15000);
        } else if (this._cameraInterval) {
          clearInterval(this._cameraInterval);
          this._cameraInterval = null;
        }
      });
    }
    const lockdownBtn = root.getElementById("lockdownControl");
    if (lockdownBtn) lockdownBtn.addEventListener("click", async () => {
      const active = !!this._data()?.lockdown?.active;
      if (!window.confirm(this._tx(active ? "Lift Nova lockdown?" : "Engage Nova lockdown?"))) return;
      lockdownBtn.disabled = true;
      try {
        const res = await this._hass.callWS({ type: "nova/set_lockdown", on: !active });
        if (this._liveData && res?.lockdown) {
          this._liveData.lockdown = res.lockdown;
          if (this._liveData.config) this._liveData.config.lockdown = res.lockdown;
        }
      } catch (err) { this._fail(err, "lockdown change"); }
      lockdownBtn.disabled = false;
      this._renderData();
    });
    // On a phone, Home Assistant's own menu: the way out of Nova.
    root.getElementById("haMenuButton")?.addEventListener("click", () =>
      this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })));
    // The places: the rail, and on a phone the bottom bar.
    root.querySelectorAll(".settings-jump[data-settings-title]").forEach(btn => btn.addEventListener("click", () =>
      this._openSettingsCard(btn.getAttribute("data-settings-title"))));
    root.querySelectorAll(".nav-tab[data-tab]").forEach(link => {
      link.addEventListener("click", e => {
        // Ctrl, Cmd, Shift or a middle click: the browser opens a new tab.
        if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        this._goPlace(link.getAttribute("data-tab"), { push: true });
      });
    });
    root.querySelector(".intrusion-log-link")?.addEventListener("click", e => {
      if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      this._logView = "intrusion";
      this._goPlace("activity", { push: true, view: "intrusion" });
    });
    // Knowledge's chips bring their part into view and move focus to it.
    root.querySelectorAll("[data-jump]").forEach(btn => btn.addEventListener("click", () => {
      const target = root.getElementById(btn.getAttribute("data-jump"));
      if (!target) return;
      const still = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      target.scrollIntoView?.({ behavior: still ? "auto" : "smooth", block: "start" });
      target.focus({ preventScroll: true });
    }));
    root.querySelector(".skip-link")?.addEventListener("click", e => {
      e.preventDefault();
      root.getElementById("placeMain")?.focus();
    });

    if (this._shows("suggestions")) { this._wireNeeds(); this._fetchRepairs(); this._fetchUpdates(); }
    if (this._shows("menu")) this._menuEnergyRead();
    if (this._shows("settings")) this._wireSettings();
    if (this._shows("logs")) {
      this._wireLogs();
      const logView = this._logViewNow();
      if (logView === "feed") { /* drawn from the live data, like Home's latest line */ }
      else if (logView === "decisions") this._fetchDecisions();
      else if (logView === "spoken_history") this._fetchSpokenHistory();
      else if (logView === "actions") this._fetchActions();
      else if (logView === "shadow") this._fetchShadow();
      else if (logView === "intrusion") this._wireIntrusion();
      else {
        // The shell always starts each render on "Loading…" (torn down and
        // rebuilt fresh on every tab/view switch), but the entries fetched
        // last time are still sitting in _debugLogEntries — render them
        // immediately so re-entering System Log shows the cached rows
        // instantly instead of a blocking spinner, then refresh in the
        // background exactly as a first visit would.
        if (this._debugLogEntries) this._renderDebugLogEntries(this._debugLogEntries);
        this._fetchDebugLog();
      }
    }
    if (this._setupHealthOpen()) {
      this._wireDiagnostics();
      if (this._hass && !this._cognitive) {
        this._hass.callWS({ type: "nova/get_cognitive_status" })
          .then(res => { this._cognitive = res; this._renderData(); }, () => { this._cognitive = null; });
      }
    }
    if (this._shows("memory")) { this._wireMemory(); this._fetchKnowledge(); this._fetchPersonRoutines(); }
    if (this._shows("intrusion")) this._wireIntrusion();
    if (this._shows("faces")) this._wireFaces();
    if (this._shows("security_watch")) this._fetchSecurityReport();
    if (this._shows("settings") && root.getElementById("secChecksList")) {
      if (this._secReport?.catalogue) this._renderSecurityChecks();
      else this._fetchSecurityReport();
    }
    if (this._shows("chat")) this._wireChat();
    if (this._shows("energy")) this._wireEnergy();
    if (this._shows("suggestions") || this._shows("automations")) this._wireSuggestions();
    if (this._shows("suggestions")) this._wireAnalyzeButton("sugRunAnalysis", "sugAnalysisResult");
    if (this._shows("automations")) {
      this._wireFolds();
      if (this._automationInventory === undefined) this._fetchAutomationInventory();
      if (this._automationTrials === undefined) this._fetchAutomationTrials();
    }
    if (this._shows("goals")) {
      const createGoal = root.getElementById("goalCreate");
      const goalOutcome = root.getElementById("goalOutcome");
      if (createGoal && goalOutcome) createGoal.addEventListener("click", async () => {
        const outcome = goalOutcome.value.trim();
        if (!outcome) { goalOutcome.focus(); return; }
        createGoal.disabled = true;
        await this._goalAction({ action: "create", outcome });
        goalOutcome.value = "";
        createGoal.disabled = false;
      });
    }
    if (this._shows("dashboard")) {
      this._wireAnalyzeButton("qaRunAnalysis", "qaAnalysisResult");
      root.querySelectorAll(".panel [data-svc]").forEach(btn => {
        if (btn._wired) return;
        btn._wired = true;
        btn.addEventListener("click", async () => {
          const svcAttr = btn.getAttribute("data-svc");
          if (!svcAttr || !this._hass) return;
          const [domain, service] = svcAttr.split(".");
          let data = {};
          const dataAttr = btn.getAttribute("data-svc-data");
          if (dataAttr) {
            try { data = JSON.parse(dataAttr); } catch (_) { data = {}; }
          }
          btn.disabled = true;
          try {
            await this._hass.callService(domain, service, data);
            this._notice(this._tx("Done."));
          } catch (err) {
            this._fail(err, `service ${svcAttr}`);
          } finally {
            btn.disabled = false;
          }
        });
      });
    }
  }

  _wireOnboarding() {
    const root = this.shadowRoot;
    root.getElementById("onboardingDismiss")?.addEventListener("click", async () => {
      for (const ob of [this._liveData?.onboarding, this._liveData?.config?.onboarding]) {
        if (ob) { ob.show = false; ob.dismissed = true; }
      }
      this._renderData();
      try { await this._hass.callWS({ type: "nova/update_config", key: "onboarding_dismissed", value: true }); } catch (_) {}
    });
    root.getElementById("onboardingHello")?.addEventListener("click", async () => {
      if (!this._hass || this._helloState?.busy) return;
      this._helloState = { busy: true };
      this._renderData();
      try {
        const res = await this._hass.callWS({ type: "nova/say_hello" });
        this._helloState = res?.ok ? { reply: res.reply } : { error: res?.error || "Nova didn't reply." };
      } catch (err) {
        this._helloState = { error: err?.code === "unauthorized"
          ? "Say hello needs a Home Assistant admin account."
          : "Couldn't reach Nova — restart Home Assistant after updating." };
      }
      this._renderData();
    });
    root.querySelector(".onboarding-settings")?.addEventListener("click", () => this._goPlace("setup", { push: true }));
    root.querySelectorAll(".onboarding-jump").forEach(btn => btn.addEventListener("click", () =>
      this._openSettingsCard(btn.getAttribute("data-settings-title"))));
  }

  _openSettingsCard(title) {
    // Not via Health: drawing it would fetch the diagnostics for nothing.
    if (this._settingsSection === "health") this._settingsSection = "general";
    this._goPlace("setup", { force: true, push: true });
    const cards = Array.from(this.shadowRoot.querySelectorAll(".settings-card"));
    const needle = String(title || "").toLowerCase();
    const card = cards.find(c => (c.getAttribute("data-search") || "").includes(needle));
    if (!card) return;
    this._settingsSection = card.getAttribute("data-settings-group") || "general";
    this._applySettingsFilter();
    this.shadowRoot.querySelectorAll(".settings-nav-btn").forEach(b =>
      b.classList.toggle("active", b.getAttribute("data-settings-section") === this._settingsSection));
    if (typeof card.scrollIntoView === "function") card.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  _wireSettings() {
    const root = this.shadowRoot;
    this._wireHomeLayout();
    this._wireVoicePhrases();
    this._wireVoiceId();

    root.querySelectorAll(".settings-nav-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const was = this._settingsSection;
        this._settingsSection = btn.getAttribute("data-settings-section");
        this._settingsSearch = "";
        // Health & Diagnostics is not a settings card: draw it (or take it
        // away) with a full redraw.
        if ([was, this._settingsSection].some(k => NovaPanel.SETTINGS_GROUPS.find(g => g.id === k)?.extra)) { this._render(); return; }
        this._applySettingsFilter();
        root.querySelectorAll(".settings-nav-btn").forEach(b =>
          b.classList.toggle("active", b === btn));
        const search = root.getElementById("settingsSearch");
        if (search) search.value = "";
      });
    });

    const search = root.getElementById("settingsSearch");
    if (search) {
      search.addEventListener("input", (e) => {
        this._settingsSearch = e.target.value;
        this._applySettingsFilter();
      });
    }

    // Generic settings autosave — same shape as Classic's own .cfg-field
    // handler: any toggle/select tagged data-cfg-key writes straight
    // through nova/update_config, then a live re-fetch refreshes state.
    root.querySelectorAll(".toggle-btn[data-cfg-key], .mode-chip[data-cfg-key]").forEach(btn => {
      btn.addEventListener("click", async () => {
        await this._saveSetting(btn.getAttribute("data-cfg-key"), btn.getAttribute("data-cfg-val") === "true");
      });
    });
    root.querySelectorAll("select.cfg-field[data-cfg-key]").forEach(sel => {
      sel.addEventListener("change", async () => {
        const key = sel.getAttribute("data-cfg-key");
        await this._saveSetting(key, sel.value);
        if (key === "ui_language") {
          this._uiLangLoaded = null;
          await this._loadUiStrings(true);
        }
      });
    });
    root.querySelectorAll("input.cfg-field[data-cfg-key]:not(.hazard-location-field)").forEach(inp => {
      inp.addEventListener("change", async () => {
        const key = inp.getAttribute("data-cfg-key");
        let value = inp.value;
        if (inp.type === "number") value = (value === "" ? null : Number(value));
        await this._saveSetting(key, value);
      });
    });

    root.querySelectorAll(".person-honorific-select").forEach(sel => {
      sel.addEventListener("change", async () => {
        const customInput = sel.closest(".person-honorific-row")?.querySelector(".person-honorific-custom");
        if (sel.value === "__custom__") {
          if (customInput) { customInput.hidden = false; customInput.focus(); }
          return;  // wait for an actual value before saving anything
        }
        if (customInput) { customInput.hidden = true; customInput.value = ""; }
        const personId = sel.getAttribute("data-person-id");
        const cfg = this._data()?.config || {};
        const overrides = { ...(cfg.person_honorifics || {}) };
        if (sel.value) overrides[personId] = sel.value; else delete overrides[personId];
        await this._saveSetting("person_honorifics", JSON.stringify(overrides));
      });
    });
    root.querySelectorAll(".person-honorific-custom").forEach(inp => {
      inp.addEventListener("change", async () => {
        const personId = inp.getAttribute("data-person-id");
        const cfg = this._data()?.config || {};
        const overrides = { ...(cfg.person_honorifics || {}) };
        const val = inp.value.trim();
        if (val) overrides[personId] = val; else delete overrides[personId];
        await this._saveSetting("person_honorifics", JSON.stringify(overrides));
      });
    });
    this._wireFloorPlanEditor();

    root.querySelectorAll(".new-room-speaker-select").forEach(sel => {
      sel.addEventListener("change", async () => {
        const cfg = this._data()?.config || {};
        const assigned = { ...(cfg.room_speakers || {}) };
        const areaId = sel.getAttribute("data-area-id");
        if (sel.value) assigned[areaId] = sel.value; else delete assigned[areaId];
        await this._saveSetting("room_speakers", JSON.stringify(assigned));
      });
    });
    root.querySelectorAll(".host-health-map-select").forEach(sel => {
      sel.addEventListener("change", async () => {
        const cfg = this._data()?.config || {};
        const mappings = { ...(cfg.host_health_mappings || {}) };
        const metricKey = sel.getAttribute("data-metric-key");
        if (sel.value) mappings[metricKey] = sel.value; else delete mappings[metricKey];
        await this._saveSetting("host_health_mappings", JSON.stringify(mappings));
      });
    });
    root.querySelectorAll(".new-sat-pair-select").forEach(sel => {
      sel.addEventListener("change", async () => {
        const cfg = this._data()?.config || {};
        const pairings = { ...(cfg.satellite_pairings || {}) };
        const satId = sel.getAttribute("data-sat-id");
        if (sel.value) pairings[satId] = sel.value; else delete pairings[satId];
        await this._saveSetting("satellite_pairings", JSON.stringify(pairings));
      });
    });
    root.querySelectorAll(".new-rule-toggle").forEach(btn => {
      btn.addEventListener("click", async () => {
        const ruleId = btn.getAttribute("data-rule-id");
        if (!ruleId) return;
        const current = this._data()?.config?.disabled_sentinel_rules || [];
        const isDisabled = current.includes(ruleId);
        const updated = isDisabled ? current.filter(id => id !== ruleId) : [...current, ruleId];
        await this._saveSetting("disabled_sentinel_rules", JSON.stringify(updated));
      });
    });
    root.querySelectorAll(".new-ann-speaker-toggle").forEach(btn => {
      btn.addEventListener("click", async () => {
        const spkId = btn.getAttribute("data-speaker-id");
        if (!spkId) return;
        const current = this._data()?.config?.announcement_speakers || [];
        const isOn = current.includes(spkId);
        const updated = isOn ? current.filter(id => id !== spkId) : [...current, spkId];
        await this._saveSetting("announcement_speakers", JSON.stringify(updated));
      });
    });
    root.querySelectorAll(".new-doorbell-speaker-toggle").forEach(btn => {
      btn.addEventListener("click", async () => {
        const spkId = btn.getAttribute("data-speaker-id");
        if (!spkId) return;
        let current = this._data()?.config?.doorbell_waiting_speakers || [];
        if (typeof current === "string") {
          try { current = JSON.parse(current); } catch (e) { current = []; } // quiet: a damaged saved list counts as none
        }
        if (!Array.isArray(current)) current = [];
        const updated = current.includes(spkId) ? current.filter(id => id !== spkId) : [...current, spkId];
        await this._saveSetting("doorbell_waiting_speakers", JSON.stringify(updated));
      });
    });
    root.querySelectorAll(".new-notify-service-toggle").forEach(btn => {
      btn.addEventListener("click", async () => {
        const service = btn.getAttribute("data-notify-service");
        if (!service) return;
        const cfg = this._data()?.config || {};
        const current = Array.isArray(this._notifyServicesDraft)
          ? this._notifyServicesDraft
          : (Array.isArray(cfg.notify_services)
            ? cfg.notify_services
            : (cfg.notify_service ? [cfg.notify_service] : []));
        const isOn = current.includes(service);
        const updated = isOn
          ? current.filter(item => item !== service)
          : [...current, service];
        this._notifyServicesDraft = updated;
        this._notifySavePending = (this._notifySavePending || 0) + 1;
        const previous = this._notifySaveQueue || Promise.resolve();
        this._notifySaveQueue = previous.then(() =>
          this._saveSetting("notify_services", JSON.stringify(updated)));
        try {
          await this._notifySaveQueue;
        } finally {
          this._notifySavePending -= 1;
        }
      });
    });
    const generalSpeakerSel = root.querySelector(".new-general-speaker-select");
    if (generalSpeakerSel) {
      generalSpeakerSel.addEventListener("change", async () => {
        await this._saveSetting("general_speaker", generalSpeakerSel.value);
      });
    }

    this._wireAiModels();
    this._wireCameraSettings();

    const dbtScan = root.getElementById("newDbtScan");
    if (dbtScan) {
      dbtScan.addEventListener("click", async () => {
        if (!this._hass) return;
        const limInput = root.getElementById("newDbtLimit");
        let limit = limInput ? parseInt(limInput.value, 10) : 40;
        if (isNaN(limit) || limit < 1) limit = 40;
        try {
          await this._hass.callService("nova", "train_doorbell_backlog", { limit });
          this._notice(this._tx("Done."));
          setTimeout(() => this._fetchLiveData(), 4000);
        } catch (err) {
          this._fail(err, "doorbell backlog scan");
        }
      });
    }

    const sceneClearBtn = root.getElementById("sceneMemoryClear");
    if (sceneClearBtn) {
      sceneClearBtn.addEventListener("click", async () => {
        if (!window.confirm(this._tx("Forget everything scene memory has kept?"))) return;
        try {
          await this._hass.callWS({ type: "nova/clear_scene_memory" });
        } catch (err) {
          this._fail(err, "clearing scene memory");
        }
      });
    }

    const plAddBtn = root.getElementById("newPlAddEntity");
    if (plAddBtn) {
      plAddBtn.addEventListener("click", async () => {
        const inp = root.getElementById("newPlEntityInput");
        const eid = inp && inp.value.trim();
        if (!eid) return;
        if (this._hass && this._hass.states && this._hass.states[eid]) {
          const arr = this._plList();
          if (!arr.includes(eid)) {
            arr.push(eid);
            // Mirror Classic's own _plSave: write the array onto _liveData
            // directly, not just to the backend — otherwise the re-render
            // right after this still shows the pre-save list, since the
            // live-data refetch has no way to know the write landed.
            if (this._liveData && this._liveData.config) this._liveData.config.pattern_include_entities = arr;
            await this._saveSetting("pattern_include_entities", JSON.stringify(arr));
          }
        } else {
          this._notice(this._t("{entity} is not in the list.", { entity: eid }), "error");
        }
      });
    }
    root.querySelectorAll(".new-pl-del").forEach(b => {
      b.addEventListener("click", async () => {
        const arr = this._plList();
        arr.splice(parseInt(b.getAttribute("data-i"), 10), 1);
        if (this._liveData && this._liveData.config) this._liveData.config.pattern_include_entities = arr;
        await this._saveSetting("pattern_include_entities", JSON.stringify(arr));
      });
    });

    const exclAdd = (addId, inpId, key, validate) => {
      const btn = root.getElementById(addId);
      if (!btn) return;
      btn.addEventListener("click", async () => {
        const inp = root.getElementById(inpId);
        const val = inp && inp.value.trim();
        if (!val) return;
        if (validate && !validate(val)) return;
        const arr = this._exclArr((this._data()?.config || {})[key]);
        if (!arr.includes(val)) { arr.push(val); await this._exclSave(key, arr); }
      });
    };
    exclAdd("newExclEntAdd", "newExclEntInput", "excluded_entities", (v) => {
      if (this._hass && this._hass.states && this._hass.states[v]) return true;
      this._notice(this._t("{entity} is not in the list.", { entity: v }), "error");
      return false;
    });
    exclAdd("newAuditSensorAdd", "newAuditSensorInput", "infrastructure_audit_sensors", (v) => {
      if (this._hass && this._hass.states && this._hass.states[v] && /^(binary_)?sensor\./.test(v)) return true;
      this._notice(this._t("{entity} is not in the list.", { entity: v }), "error");
      return false;
    });
    exclAdd("newExemptLockAdd", "newExemptLockInput", "lockdown_exempt_locks", (v) => {
      if (this._hass && this._hass.states && this._hass.states[v] && v.startsWith("lock.")) return true;
      this._notice(this._t("{entity} is not in the list.", { entity: v }), "error");
      return false;
    });
    exclAdd("newExclDomAdd", "newExclDomInput", "excluded_domains", null);
    exclAdd("newExclLabAdd", "newExclLabInput", "excluded_labels", null);
    exclAdd("newDepCalAdd", "newDepCalInput", "departure_excluded_calendars", (v) => {
      if (this._hass && this._hass.states && this._hass.states[v] && v.startsWith("calendar.")) return true;
      this._notice(this._t("{entity} is not in the list.", { entity: v }), "error");
      return false;
    });
    const exclDel = (cls, key) => root.querySelectorAll("." + cls).forEach(b => {
      b.addEventListener("click", async () => {
        const arr = this._exclArr((this._data()?.config || {})[key]);
        arr.splice(parseInt(b.getAttribute("data-i"), 10), 1);
        await this._exclSave(key, arr);
      });
    });
    exclDel("new-excl-ent-del", "excluded_entities");
    exclDel("new-excl-dom-del", "excluded_domains");
    exclDel("new-excl-lab-del", "excluded_labels");
    exclDel("new-dep-cal-del", "departure_excluded_calendars");
    exclDel("new-audit-sensor-del", "infrastructure_audit_sensors");
    exclDel("new-exempt-lock-del", "lockdown_exempt_locks");

    const rateLimitInput = root.getElementById("newObserverRateLimit");
    if (rateLimitInput) {
      rateLimitInput.addEventListener("change", async () => {
        let v = parseInt(rateLimitInput.value, 10);
        if (isNaN(v) || v < 0) v = 0;
        rateLimitInput.value = v;
        await this._rawSaveConfig("classifier_rate_limit", v);
        await this._fetchLiveData();
        if (this._shows("settings")) this._render();
      });
    }

    const vcTest = root.getElementById("newVcTest");
    if (vcTest) {
      vcTest.addEventListener("click", async () => {
        if (!this._hass) return;
        const out = root.getElementById("newVcTestResult");
        vcTest.disabled = true;
        const orig = vcTest.textContent;
        this._setText(vcTest, "▶ PLAYING…");
        if (out) this._setText(out, "Firing announce to your satellite — listen for it…");
        try {
          const res = await this._hass.callWS({ type: "nova/voice_confirm_test" });
          if (out) this._setHtml(out, res.ok
            ? `<span class="diag-ok">✓</span> ${this._esc(res.note || "Announce fired.")} (${this._esc(res.satellite || "")})`
            : `<span class="diag-down">✕</span> ${this._esc(res.note || res.error || "Test failed.")}`);
        } catch (err) {
          if (out) this._setHtml(out, `<span class="diag-down">✕</span> ${this._esc(err?.message || String(err))}`);
        } finally {
          vcTest.disabled = false;
          this._setText(vcTest, orig);
        }
      });
    }

    const briefNow = root.getElementById("newBriefNow");
    if (briefNow) {
      briefNow.addEventListener("click", async () => {
        if (!this._hass) return;
        const cfg = this._data()?.config || {};
        const spk = cfg.announcement_speakers;
        const hasTargets = (Array.isArray(spk) && spk.length > 0) || !!cfg.broadcast_group;
        if (!hasTargets) {
          this._notice(this._tx("Choose announcement speakers first, in Setup → Announcement Speakers."), "error");
          return;
        }
        briefNow.disabled = true;
        const orig = briefNow.textContent;
        this._setText(briefNow, "▶ BRIEFING…");
        try {
          await this._hass.callService("nova", "briefing", { announce: true });
          this._notice(this._tx("Done."));
        } catch (err) {
          this._fail(err, "briefing");
        } finally {
          briefNow.disabled = false;
          this._setText(briefNow, orig);
        }
      });
    }

    // The first visit reads four card statuses. They redraw the tab once,
    // together, not once each: every redraw wipes what is being typed.
    const firstReads = [];
    if (!this._hazFetchedOnce) {
      this._hazFetchedOnce = true;
      firstReads.push(this._fetchHazardStatus({ render: false }));
    }
    if (!this._bioFetchedOnce) {
      this._bioFetchedOnce = true;
      firstReads.push(this._fetchBio({ render: false }));
    }
    if (!this._docLibFetchedOnce) {
      this._docLibFetchedOnce = true;
      firstReads.push(this._fetchDocLibrary({ render: false }), this._fetchVectorBackend({ render: false }));
    }
    if (firstReads.length) {
      Promise.all(firstReads).then(() => { if (this._shows("settings")) this._render(); });
    }
    this._wireDocLibrary();
    const bioToggle = root.getElementById("newBioToggle");
    if (bioToggle) {
      bioToggle.addEventListener("click", async () => {
        if (!this._hass) return;
        const enabling = !(this._bio && this._bio.enabled);
        bioToggle.disabled = true;
        try {
          await this._hass.callWS({ type: "nova/biometrics", action: enabling ? "enable" : "disable" });
        } catch (err) {
          this._fail(err, "wellbeing toggle");
        }
        await this._fetchBio();
      });
    }
    const hazScan = root.getElementById("newHazScan");
    if (hazScan) {
      hazScan.addEventListener("click", async () => {
        if (!this._hass) return;
        const body = root.getElementById("newHazBody");
        hazScan.disabled = true;
        const orig = hazScan.textContent;
        this._setText(hazScan, "⟳ SCANNING…");
        if (body) this._setHtml(body, `<div class="stub-body">Checking the hazard sources that are on…</div>`);
        try {
          const res = await this._hass.callWS({ type: "nova/hazard", action: "scan" });
          if (body) this._setHtml(body, this._renderHazardScan(res));
        } catch (err) {
          if (body) this._setHtml(body, `<div class="stub-body">${this._tHtml("Scan failed: {error}", { error: this._esc(err?.message || String(err)) })}</div>`);
        } finally {
          hazScan.disabled = false;
          this._setText(hazScan, orig);
        }
      });
    }
    // Hazard Monitor (8.8.2): CAP area fields keep their one-entry-per-line
    // contract. Location fields are a pair: the backend saves both, and an
    // empty field deletes the whole override before the card re-renders home.
    root.querySelectorAll("textarea.hazard-list-field[data-list-key]").forEach(area => {
      area.addEventListener("change", async () => {
        const items = area.value.split("\n").map(v => v.trim()).filter(Boolean);
        await this._saveSetting(area.getAttribute("data-list-key"), JSON.stringify(items));
      });
    });
    root.querySelectorAll(".hazard-location-field[data-cfg-key]").forEach(inp => {
      inp.addEventListener("change", async () => {
        const raw = inp.value.trim();
        const value = raw === "" ? "" : Number(raw);
        await this._saveSetting(inp.getAttribute("data-cfg-key"), value);
        await this._fetchHazardStatus();
      });
    });
    root.querySelectorAll("#hazardSources [data-cfg-key], select.cfg-field[data-cfg-key^=\"hazard_\"]").forEach(el => {
      el.addEventListener(el.tagName === "SELECT" ? "change" : "click", () => {
        setTimeout(() => this._fetchHazardStatus(), 50);
      });
    });
    root.querySelectorAll(".settings-card [data-svc]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const svcAttr = btn.getAttribute("data-svc");
        if (!svcAttr || !this._hass) return;
        const [domain, service] = svcAttr.split(".");
        try {
          await this._hass.callService(domain, service, {});
          this._notice(this._tx("Done."));
        } catch (err) {
          this._fail(err, `service ${svcAttr}`);
        }
      });
    });
    this._applySettingsFilter();
  }

  // Diagnostics tab: fetched once per element lifetime (see
  // _fetchDiagnosticsData for why this isn't on the live-data poll), then RUN
  // CHECK re-fetches on demand and the service-test buttons call the same HA
  // services the old Settings card did.
  _wireDiagnostics() {
    const root = this.shadowRoot;
    if (!this._diagFetchedOnce) {
      this._diagFetchedOnce = true;
      this._fetchDiagnosticsData();
    }
    // Presence sensors: draw what we have, refresh at most every 10 seconds
    // (Diagnostics re-renders after each of its own fetches).
    if (this._mmwave) this._renderMmwaveNew();
    if (!this._mmwaveAt || Date.now() - this._mmwaveAt > 10000) {
      this._mmwaveAt = Date.now();
      this._fetchMmwaveNew();
    }
    root.getElementById("newDiagRefresh")?.addEventListener("click", () => this._fetchDiagnosticsData());
    root.querySelectorAll(".diag-panel [data-svc]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const svcAttr = btn.getAttribute("data-svc");
        if (!svcAttr || !this._hass) return;
        const [domain, service] = svcAttr.split(".");
        try {
          await this._hass.callService(domain, service, {});
          this._notice(this._tx("Done."));
        } catch (err) {
          this._fail(err, `service ${svcAttr}`);
        }
      });
    });
    root.getElementById("newDiagCameraRun")?.addEventListener("click", async () => {
      const sel = root.getElementById("newDiagCameraSelect");
      const entity_id = sel ? sel.value : "";
      if (!entity_id || !this._hass) return;
      try {
        await this._hass.callService("nova", "analyze_camera", { entity_id, announce: true });
        this._notice(this._tx("Done."));
      } catch (err) {
        this._fail(err, "camera analyze");
      }
    });
  }

  // Operational Mode on the Command Center (8.0.0). Redrawn only when its own
  // content changed, so the 20 second poll never closes an open menu or the
  // Mode bindings section. Handlers are wired to this block alone: the
  // dashboard never runs the Settings wiring.
  _renderOperationalMode() {
    const body = this.shadowRoot.getElementById("operationalModeBody");
    if (!body) return;
    const html = this._operationalModeCardBody();
    if (body._html === html) return;
    body._html = html;
    this._setHtml(body, html);
    this._wireOperationalMode(body);
  }

  _wireOperationalMode(scope) {
    scope.querySelectorAll(".toggle-btn[data-cfg-key]").forEach(btn => {
      btn.addEventListener("click", async () => {
        await this._saveSetting(btn.getAttribute("data-cfg-key"), btn.getAttribute("data-cfg-val") === "true");
      });
    });
    scope.querySelectorAll("select.cfg-field[data-cfg-key]").forEach(sel => {
      sel.addEventListener("change", async () => {
        await this._saveSetting(sel.getAttribute("data-cfg-key"), sel.value);
      });
    });
    scope.querySelectorAll("input.cfg-field[data-cfg-key]").forEach(inp => {
      inp.addEventListener("change", async () => {
        let value = inp.value;
        if (inp.type === "number") value = (value === "" ? null : Number(value));
        await this._saveSetting(inp.getAttribute("data-cfg-key"), value);
      });
    });
    // Mode chips call nova/mode directly (not update_config).
    scope.querySelectorAll(".mode-chip[data-mode]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const mode = btn.getAttribute("data-mode");
        if (!this._hass || !mode || btn.classList.contains("mode-chip-on")) return;
        try {
          await this._hass.callWS({ type: "nova/mode", action: "set", mode });
        } catch (err) {
          this._fail(err, "set mode");
        }
        await this._fetchLiveData();
      });
    });
    scope.querySelectorAll("[data-lab-area]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-lab-area");
        let cur = this._data()?.config?.lab_areas;
        cur = Array.isArray(cur) ? cur.slice() : [];
        const i = cur.indexOf(id);
        if (i >= 0) cur.splice(i, 1); else cur.push(id);
        await this._saveSetting("lab_areas", JSON.stringify(cur));
      });
    });
    const det = scope.querySelector("details.mode-bindings");
    if (det) det.addEventListener("toggle", () => { this._modeBindingsOpen = det.open; });
  }

  async _saveSetting(key, value) {
    if (!this._hass || !key) return;
    try {
      await this._hass.callWS({ type: "nova/update_config", key, value });
    } catch (err) {
      this._fail(err, `save ${key}`);
    }
    await this._fetchLiveData();
    // Re-render on any tab except the dashboard — a full _render() there
    // would tear down and restart the stellar-core canvas animation for no
    // reason, since the dashboard never calls this helper anyway. Broadened
    // from "settings" only so Intrusion's own cfg-field/toggle-btn fields
    // (which reuse this same generic autosave) actually refresh.
    if (!this._shows("dashboard")) this._render();
  }

  _applySettingsFilter() {
    const root = this.shadowRoot;
    const q = (this._settingsSearch || "").trim().toLowerCase();
    root.getElementById("settingsGrid")?.setAttribute("data-section", q ? "" : this._settingsSection);
    root.querySelectorAll(".settings-card").forEach(card => {
      const matchesGroup = !q && card.getAttribute("data-settings-group") === this._settingsSection;
      const matchesSearch = q && (card.getAttribute("data-search") || "").includes(q);
      card.hidden = !(matchesGroup || matchesSearch);
    });
    root.querySelectorAll(".setup-extra").forEach(box => {
      box.hidden = !!q || box.getAttribute("data-setup-section") !== this._settingsSection;
    });
  }
