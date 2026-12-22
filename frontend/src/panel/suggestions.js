  // ─── Suggestions ──────────────────────────────────────────────────────
  // Ported from Classic's own Suggestions tab. Data rides on the same
  // nova/get_panel_data payload the dashboard already polls (d.suggestions)
  // — no separate fetch. Dismiss dims the card in place rather than removing
  // it or re-fetching, matching Classic's own lightweight pattern.
  static SUGGESTION_TYPE_LABEL = {
    time_routine: "Daily routine", sequence: "Action sequence",
    repeated_command: "Repeated command", temp_pref: "Temperature",
    presence: "Presence", numeric_trigger: "Sensor threshold",
    away_waste: "Saves energy",
  };

  // Needs you (9.0.0): today's suggestions. The automation lists live in
  // Knowledge; Analyze Now is on Home's Quick Actions.
  _htmlLearnedOpportunities() {
    const sugs = this._data()?.suggestions || [];
    // Nothing to review: Needs you shows its one empty card instead (9.0.0).
    if (!sugs.length) return "";
    const rows = sugs.map(s => {
      const pct = Math.round((s.confidence || 0) * 100);
      const confColor = pct >= 80 ? "var(--good)" : pct >= 55 ? "var(--warn)" : "var(--ink-faint)";
      const label = NovaPanel.SUGGESTION_TYPE_LABEL[s.pattern_type] || "Learned pattern";
      const evidence = (s.evidence || []).map(e => `<li>${this._esc(e)}</li>`).join("");
      const chips = (s.entity_labels && s.entity_labels.length) ? s.entity_labels : (s.entities || []);
      const entities = chips.length
        ? `<div class="mode-grid">${chips.map(e => `<span class="area-cap" style="width:auto;padding:3px 8px;font-size:var(--t-sm)">${this._esc(e)}</span>`).join("")}</div>`
        : "";
      const match = s.automation_match || {};
      // The backend names the automations it matched in match.matches.
      const matched = (match.matches || [])[0] || {};
      const matchName = matched.name || matched.entity_id || "an existing automation";
      let overlap = "";
      if (match.status === "possible_overlap") {
        overlap = `<div class="stub-body" style="color:var(--warn)">⚠ Possible overlap with <b>${this._esc(matchName)}</b>. Review both before creating this automation.</div>`;
      } else if (match.status === "unknown_overlap") {
        overlap = `<div class="stub-body" style="color:var(--warn)">⚠ ${(match.matches || []).length ? `<b>${this._esc(matchName)}</b> may control the same device, but Nova cannot fully compare its blueprint or template.` : "Nova cannot fully compare this automation's template or blueprint with existing automations."}</div>`;
      } else if (match.status === "inventory_unavailable") {
        overlap = `<div class="stub-body" style="color:var(--warn)">⚠ Nova could not check existing automations. Review Home Assistant before creating this one.</div>`;
      }
      // What the card is showing (the automation's text, a message) is kept
      // here, so a redraw while someone copies it doesn't take it away.
      const kept = (this._sugShown || {})[s.id] || {};
      return `
        <div class="panel new-sug" data-sug-id="${s.id}">
          <div class="panel-head">
            <div class="panel-title">${this._esc(label)}</div>
            <div class="panel-meta" style="color:${confColor}">${this._tHtml("{percent}% confident", { percent: pct })}</div>
          </div>
          ${s.why_headline ? `<div class="stub-body"><b>${this._esc(s.why_headline)}</b></div>` : ""}
          <div class="stub-body">${this._esc(s.description)}</div>
          ${overlap}
          ${evidence ? `<div class="mode-bind-head">What Nova observed</div><ul style="margin:0 0 10px;padding-left:18px;font-size:var(--t-sm);color:var(--ink-dim);line-height:1.6">${evidence}</ul>` : ""}
          ${entities}
          <div class="cfg-row"><span class="toggle-desc">${this._tHtml("seen {count}× in 30 days", { count: s.count || "?" })}</span></div>
          <div class="stub-body new-sug-status" role="status" style="color:var(--warn)">${this._esc(kept.note || "")}</div>
          <div class="mode-grid">
            <button class="mode-chip new-sug-open">Copy and open editor</button>
            <button class="mode-chip new-sug-dismiss">✕ Dismiss</button>
            <button class="mode-chip new-sug-yaml-btn">⌄ See the automation</button>
          </div>
          <textarea class="new-sug-yaml" id="sug-yaml-${s.id}"${kept.yaml ? "" : " hidden"} rows="${(kept.yaml || "").split("\n").length}" readonly spellcheck="false" aria-label="Automation" style="width:100%;box-sizing:border-box;resize:vertical;font-family:var(--font-mono);font-size:var(--t-cap);color:var(--ink-dim);background:var(--surface-2);border:1px solid var(--line-soft);border-radius:var(--r-ctl);padding:10px;margin-top:8px">${this._esc(kept.yaml || "")}</textarea>
        </div>`;
    }).join("");
    return `
      <div class="panel">
        <div class="panel-head">
          <div class="panel-title">Learned Opportunities</div>
          <div class="panel-meta">${this._tHtml(sugs.length === 1 ? "{count} suggestion to review" : "{count} suggestions to review", { count: sugs.length })}</div>
        </div>
        <div class="stub-body">Automations Nova has learned from watching your routines. Nova never adds them itself: copy one into Home Assistant's automation editor and save it there, or dismiss it.</div>
      </div>
      ${rows}`;
  }

  // Knowledge (9.0.0): what Nova created, then the two long lists, folded.
  _htmlAutomationsSection() {
    return `${this._htmlAutomationTrials()}
      ${this._htmlFilteredSuggestions()}
      ${this._htmlAutomationInventory()}`;
  }

  // A list that starts closed: a button with the title and the item count,
  // and a body. Open state lasts for the page's life, so redraws keep it.
  _foldHtml(id, title, count, body) {
    const open = !!(this._folds && this._folds[id]);
    return `
      <div class="panel fold">
        <button type="button" class="fold-head" data-fold="${id}" aria-expanded="${open}" aria-controls="fold-${id}">
          <span class="panel-title">${this._esc(title)}</span> <span class="panel-meta">(${count})</span>
          <svg class="fold-chev" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
        </button>
        <div class="fold-body" id="fold-${id}"${open ? "" : " hidden"}>${body}</div>
      </div>`;
  }

  _wireFolds() {
    this.shadowRoot.querySelectorAll(".fold-head[data-fold]").forEach(head => head.addEventListener("click", () => {
      const id = head.getAttribute("data-fold");
      this._folds = this._folds || {};
      this._folds[id] = !this._folds[id];
      head.setAttribute("aria-expanded", String(this._folds[id]));
      const body = this.shadowRoot.getElementById(`fold-${id}`);
      if (body) body.hidden = !this._folds[id];
    }));
  }

  // Suggestions the AI review turned down (v7.126.0). They are never
  // suggested again; "Suggest anyway" brings one back for you to decide.
  _htmlFilteredSuggestions() {
    const items = this._data()?.suggestions_filtered || [];
    if (!items.length) return "";
    const rows = items.map(f => `
      <div class="cfg-row new-sug-filtered" data-sug-id="${f.id}" style="align-items:flex-start;gap:10px">
        <div style="flex:1">
          <div class="stub-body" style="margin:0">${this._esc(f.description || "")}</div>
          <div class="toggle-desc">Rejected: ${this._esc(f.reason || "no reason given")}${f.model ? ` (${this._esc(f.model)})` : ""}</div>
        </div>
        <button class="mode-chip new-sug-restore">Suggest anyway</button>
      </div>`).join("");
    return this._foldHtml("automations-filtered", "Filtered by AI review", items.length, `
        <div class="stub-body">These learned patterns were checked by the Suggestion Review model and turned down, so Nova won't suggest them again. Bring one back if you think the review got it wrong.</div>
        ${rows}`);
  }

  _htmlAutomationInventory() {
    const result = this._automationInventory;
    if (result === null) {
      return `
        <div class="panel">
          <div class="panel-head"><div class="panel-title">Existing Home Assistant Automations</div></div>
          <div class="stub-body">Couldn't load Home Assistant automations. Nova will not assume the list is empty.</div>
        </div>`;
    }
    if (result === undefined) {
      return `
        <div class="panel">
          <div class="panel-head"><div class="panel-title">Existing Home Assistant Automations</div></div>
          <div class="stub-body">Loading the automation inventory…</div>
        </div>`;
    }
    const automations = result.automations || [];
    if (!result.available) {
      return `
        <div class="panel">
          <div class="panel-head"><div class="panel-title">Existing Home Assistant Automations</div></div>
          <div class="stub-body">Nova's automation inventory is unavailable. Suggestions will be marked for manual review instead of assuming nothing exists.</div>
        </div>`;
    }
    if (!automations.length) {
      return `
        <div class="panel">
          <div class="panel-head"><div class="panel-title">Existing Home Assistant Automations</div><div class="panel-meta">0 found</div></div>
          <div class="stub-body">Home Assistant currently reports no loaded automations.</div>
        </div>`;
    }
    const rows = automations.map(a => {
      const status = a.enabled ? "enabled" : "disabled";
      const scope = a.understanding === "full" ? "fully understood"
        : a.understanding === "partial" ? "blueprint · partial comparison"
        : "metadata only";
      const triggered = a.last_triggered
        ? new Date(a.last_triggered).toLocaleString() : "never";
      const origin = a.origin === "nova" ? "created by Nova" : "existing";
      return `
        <div class="cfg-row">
          <label>${this._esc(a.name || a.entity_id)}</label>
          <span class="toggle-desc">${this._tHtml("{status} · {origin} · {scope} · last triggered {when}", { status: this._esc(status), origin: this._esc(origin), scope: this._esc(scope), when: this._esc(triggered) })}</span>
        </div>`;
    }).join("");
    return this._foldHtml("automations-existing", "Existing Home Assistant Automations", automations.length, `
        <div class="stub-body">Nova uses this read-only inventory to avoid relearning routines Home Assistant already handles. It refreshes at startup and whenever automations are reloaded.</div>
        ${rows}`);
  }

  // ─── Automation probation (Phase 3) ──────────────────────────────────────
  // Adding a suggestion only means it was ACCEPTED — this section shows
  // what's actually been observed running since, entirely separate from that
  // acceptance. Run counts come from Home Assistant's own automation_triggered
  // event; "Working"/"Needs adjustment" is manual feedback only, never inferred.

  _htmlAutomationTrials() {
    const trials = this._automationTrials;
    if (trials === null) {
      return `
        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">Created by Nova</div>
          </div>
          <div class="stub-body">Couldn't load installed automations.</div>
        </div>`;
    }
    if (!trials || !trials.length) {
      return `
        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">Created by Nova</div>
          </div>
          <div class="stub-body">No tracked automations</div>
        </div>`;
    }
    const rows = trials.map(t => {
      const when = t.last_run ? new Date(t.last_run * 1000).toLocaleString() : "never";
      const outcome = t.manual_outcome
        ? `<span class="toggle-desc">${t.manual_outcome === "working" ? "Feedback: Working" : "Feedback: Needs adjustment"}</span>`
        : "";
      return `
        <div class="cfg-row">
          <label>${this._esc(t.name)}</label>
          <span class="toggle-desc">${this._tHtml("ran {count}× · last {when}", { count: t.run_count || 0, when: this._esc(when) })}</span>
        </div>
        <div class="mode-grid" data-trial-id="${t.id}">
          <button class="mode-chip new-trial-fb" data-verdict="working">Working</button>
          <button class="mode-chip new-trial-fb" data-verdict="needs_adjustment">Needs adjustment</button>
        </div>
        <div class="cfg-row">${outcome}</div>`;
    }).join("");
    return `
      <div class="panel">
        <div class="panel-head">
          <div class="panel-title">Created by Nova</div>
          <div class="panel-meta">${this._tHtml("{count} tracked", { count: trials.length })}</div>
        </div>
        <div class="stub-body">These are the suggestions you added in the automation editor. Adding one isn't proof it works. This shows what's actually been observed running. "Working" and "Needs adjustment" are your own call, not Nova's.</div>
        ${rows}
      </div>`;
  }

  async _fetchAutomationTrials() {
    if (!this._hass) return;
    try {
      const result = await this._hass.callWS({ type: "nova/list_automation_trials" });
      this._automationTrials = result.trials || [];
    } catch (_) { this._automationTrials = null; }
    if (this._shows("automations")) this._render();
  }

  async _fetchAutomationInventory() {
    if (!this._hass) return;
    try {
      this._automationInventory = await this._hass.callWS({
        type: "nova/list_automation_inventory",
      });
    } catch (_) { this._automationInventory = null; }
    if (this._shows("automations")) this._render();
  }

  async _submitAutomationTrialFeedback(trialId, verdict) {
    if (!this._hass) return;
    try {
      await this._hass.callWS({ type: "nova/automation_trial_feedback", trial_id: trialId, verdict });
      this._fetchAutomationTrials();
    } catch (err) {
      this._fail(err, "automation trial feedback");
    }
  }

  // Copy text that is still on its way. True once it is on the clipboard,
  // false when the browser has no clipboard here (plain http) or refuses.
  async _copyLater(text) {
    try {
      const blob = text.then(t => new Blob([t], { type: "text/plain" }));
      blob.catch(() => {});   // quiet: the caller reads the same failure itself
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
      return true;
    } catch (_) { return false; }
  }

  // Home Assistant's own message, because this page closes with the editor open.
  _openAutomationEditor() {
    this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: {
      message: this._tx("Copied. Paste it into the editor, then save. On a phone, choose Edit in YAML, select everything, then paste."),
      duration: 10000,
    } }));
    window.history.pushState(null, "", "/config/automation/edit/new");
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _wireSuggestions(scope) {
    const root = scope || this.shadowRoot;
    root.querySelectorAll(".new-sug").forEach(card => {
      const sid = parseInt(card.getAttribute("data-sug-id"), 10);
      const box = card.querySelector(".new-sug-yaml");
      const keep = (what) => {
        this._sugShown = this._sugShown || {};
        this._sugShown[sid] = { ...this._sugShown[sid], ...what };
      };
      const show = (yaml) => {
        keep({ yaml });
        say("");
        box.value = yaml;
        box.rows = yaml.split("\n").length;
        box.hidden = !yaml;
      };
      const say = (note) => {
        keep({ note });
        this._setText(card.querySelector(".new-sug-status"), note);
      };
      // One action at a time: the card's buttons rest while it runs, and
      // stay off when it returns true (the suggestion is settled).
      const run = (where, fn) => async (e) => {
        if (!this._hass || isNaN(sid)) return;
        const used = e.currentTarget;
        const buttons = card.querySelectorAll("button");
        buttons.forEach(b => b.disabled = true);
        let settled = false;
        try { settled = await fn(); } catch (err) { this._fail(err, where); }
        if (settled) return;
        buttons.forEach(b => b.disabled = false);
        // A browser drops focus from a disabled button: give it back.
        if (document.activeElement === document.body) used.focus();
      };
      const askYaml = () => this._hass.callWS({ type: "nova/suggestion_yaml", suggestion_id: sid });
      const refused = (res) => say(`⚠ ${res.reason}`);
      card.querySelector(".new-sug-open")?.addEventListener("click", run("suggestion copy", async () => {
        const asked = askYaml();
        // Started in the click itself, before any wait: Safari may refuse a
        // copy made later.
        const copying = this._copyLater(asked.then(res => {
          if (!res.ok) throw new Error("nothing to copy");
          return res.yaml;
        }));
        const res = await asked;
        if (!res.ok) { refused(res); return; }
        if (await copying) { this._openAutomationEditor(); return; }
        show(res.yaml);
        box.focus();
        box.select();
        say(this._tx("Copy this, then add it in the automation editor"));
      }));
      card.querySelector(".new-sug-dismiss")?.addEventListener("click", run("suggestion dismiss", async () => {
        const res = await this._hass.callWS({ type: "nova/suggestion_action", suggestion_id: sid, action: "dismiss" });
        if (res && res.ok) { card.style.opacity = "0.35"; return true; }
        say(`⚠ ${this._tx("Could not dismiss this suggestion. Try again.")}`);
      }));
      card.querySelector(".new-sug-yaml-btn")?.addEventListener("click", run("suggestion automation", async () => {
        if (!box.hidden) { show(""); return; }
        const res = await askYaml();
        if (!res.ok) { refused(res); return; }
        show(res.yaml);
      }));
    });
    root.querySelectorAll(".new-sug-filtered").forEach(row => {
      const sid = parseInt(row.getAttribute("data-sug-id"), 10);
      const btn = row.querySelector(".new-sug-restore");
      btn?.addEventListener("click", async () => {
        if (!this._hass || isNaN(sid)) return;
        btn.disabled = true;
        let res = null;
        try {
          res = await this._hass.callWS({ type: "nova/suggestion_action", suggestion_id: sid, action: "restore" });
        } catch (err) {
          this._fail(err, "suggestion restore");
        }
        if (res && res.ok) {
          row.style.opacity = "0.35";
          this._setText(btn, "Back in suggestions");
          return;
        }
        btn.disabled = false;
      });
    });
    root.querySelectorAll(".new-trial-fb").forEach(btn => {
      btn.addEventListener("click", () => {
        const group = btn.closest("[data-trial-id]");
        const trialId = parseInt(group?.getAttribute("data-trial-id"), 10);
        if (!isNaN(trialId)) this._submitAutomationTrialFeedback(trialId, btn.getAttribute("data-verdict"));
      });
    });
  }

