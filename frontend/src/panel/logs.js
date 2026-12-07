  // ─── Logs ─────────────────────────────────────────────────────────────
  // Ported from Classic's own _fetchDebugLog (nova-panel.js) — same single
  // nova/get_debug_log call, same client-side category+search filtering,
  // and the same escaping discipline: e.ts/e.cat/e.msg are log CONTENT
  // (entity names, states, model output can end up in them), so they are
  // attacker/LLM-influenced and go through this._esc() before innerHTML —
  // this is a real fixed-XSS surface in Classic, not decorative caution.
  // Kept in sync with every literal category string passed to nova_log()
  // across the backend (grep `nova_log("` to re-verify). ROUTE/REASON/TTS
  // removed 13 Sept 2026: nothing in the backend logs under those
  // categories any more, so their chips could never match a real entry —
  // caught live when a real "LEARN" entry (used, but missing from both
  // this list and the color map) fell through to a bare "•" bullet with
  // no way to filter for it.
  static LOG_FILTERS = ["all", "CONV", "REPLY", "LOCAL", "LEARN", "AGENT", "AUTO", "MODE", "CONFIG",
    "CLASSIFY", "CAMERA", "ENERGY", "BIO", "OFFER", "SAFETY", "ERROR", "WARNING", "GATE", "DEDUP", "OFFLINE", "VOICE"];
  static LOG_CATEGORIES = {
    CONV: { color: "var(--log-conv)", icon: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>' },
    REPLY: { color: "var(--log-reply)", icon: '<path d="M4 5h16v11H9l-5 4z"/>' },
    LOCAL: { color: "var(--log-local)", icon: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>' },
    LEARN: { color: "var(--log-learn)", icon: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>' },
    AGENT: { color: "var(--gold)", icon: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 8V4M9 14h.01M15 14h.01"/>' },
    AUTO: { color: "var(--log-auto)", icon: '<path d="M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5"/>' },
    MODE: { color: "var(--log-mode)", icon: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>' },
    CONFIG: { color: "var(--log-config)", icon: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>' },
    CLASSIFY: { color: "var(--log-classify)", icon: '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1"/>' },
    CAMERA: { color: "var(--log-camera)", icon: '<path d="M3 8h4l2-3h6l2 3h4v12H3z"/><circle cx="12" cy="13" r="4"/>' },
    ENERGY: { color: "var(--log-energy)", icon: '<path d="M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0zM12 18v4"/>' },
    BIO: { color: "var(--log-bio)", icon: '<path d="M3 12h4l2-5 4 10 2-5h6"/>' },
    OFFER: { color: "var(--log-offer)", icon: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17h.01"/>' },
    SAFETY: { color: "var(--log-safety)", icon: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>' },
    ERROR: { color: "var(--log-error)", icon: '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>' },
    WARNING: { color: "var(--warn)", icon: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>' },
    GATE: { color: "var(--ink-faint)", icon: '<rect x="3" y="8" width="18" height="6"/><path d="M6 14v6M18 14v6"/>' },
    DEDUP: { color: "var(--ink-faint)", icon: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 9l4 6M21 9l-4 6"/>' },
    OFFLINE: { color: "var(--ink-faint)", icon: '<path d="M2 9a15 15 0 0 1 20 0M5 13a10 10 0 0 1 14 0M8.5 16.5a5 5 0 0 1 7 0M12 20h.01M3 3l18 18"/>' },
    VOICE: { color: "var(--log-voice)", icon: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>' },       // Nova Voice ID result (8.36.0)
  };

  // A drawn icon for a log row: the paths of a 24px outline, sized to the
  // text and hidden from screen readers (the category name sits beside it).
  _logIcon(paths) {
    return `<svg class="log-ico" viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;
  }

  // The Activity view showing now (9.1.0): Nova's feed unless one is picked.
  _logViewNow() {
    return this._logView || "feed";
  }

  // Activity's top card (9.1.0): every view, Nova's feed first.
  _activityHeadHtml() {
    const view = this._logViewNow();
    const chip = (id, label) => `<button class="mode-chip new-logview${view === id ? " mode-chip-on" : ""}" data-view="${id}">${label}</button>`;
    return `
        <div class="panel" id="activityHead">
          <div class="panel-head"><div class="panel-title">Activity</div></div>
          <div class="mode-grid">
            ${chip("feed", "Nova feed")}
            ${chip("decisions", "Decisions")}
            ${chip("spoken_history", "Spoken history")}
            ${chip("actions", "Actions")}
            ${chip("intrusion", "Intrusion log")}
            ${chip("system", "System log")}
            ${chip("shadow", "Shadow")}
          </div>
        </div>`;
  }

  _htmlLogs() {
    const filterChips = NovaPanel.LOG_FILTERS.map(f =>
      `<button class="mode-chip new-log-filter${(this._logFilter || "all") === f ? " mode-chip-on" : ""}" data-filter="${f}">${f.toUpperCase()}</button>`).join("");
    const view = this._logViewNow();
    const title = view === "decisions" ? "Decisions" : view === "spoken_history" ? "Spoken History"
      : view === "actions" ? "Actions" : view === "intrusion" ? "Intrusion log" : view === "shadow" ? "New path (shadow)" : "System Log";
    return `
        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">${title}</div>
            <div class="panel-meta">Nova internal</div>
          </div>
          ${view === "decisions" ? this._htmlDecisionsView() : view === "spoken_history" ? this._htmlSpokenHistoryView()
            : view === "actions" ? this._htmlActionsView() : view === "shadow" ? this._htmlShadowView() : view === "intrusion" ? "" : `
          <div class="cfg-row">
            <input id="newLogSearch" class="cfg-field" style="flex:1" type="text" placeholder="search…" autocomplete="off" value="${this._esc(this._logSearch || "")}">
          </div>
          <div class="mode-grid">${filterChips}</div>
          <div class="toggle-desc" id="newLogCount" style="margin:8px 0"></div>
          <div id="newLogEntries" class="new-log-entries">
            <div class="stub-body">Loading…</div>
          </div>`}
        </div>
    `;
  }

  // ─── Spoken History (v7.104.0) ──────────────────────────────────────────
  // The last things Nova actually sent to a speaker — welcome-home,
  // reminders, alerts, briefings, manual tests, confirmed Assist replies,
  // and repeats. Text only, bounded to the last 100, newest first. Always
  // renders its heading; a distinct empty vs. error state, same pattern as
  // Provider Activity/Installed Automations.

  _spokenSourceLabel(source) {
    return {
      welcome: "Welcome", reminder: "Reminder", alert: "Alert",
      briefing: "Briefing", camera: "Camera", manual: "Manual",
      reply: "Reply", repeat: "Repeat", routine: "Routine", scene: "Scene",
      confirm: "Confirmation", followup: "Follow-up",
    }[source] || (source ? source[0].toUpperCase() + source.slice(1) : "Other");
  }

  _speakerLabel(eid) {
    const st = this._hass?.states?.[eid];
    return (st && st.attributes && st.attributes.friendly_name) || eid;
  }

  _htmlSpokenHistoryView() {
    // Static shell only — _fetchSpokenHistory()/_renderSpokenHistoryRows()
    // update #spokenHistoryEntries directly, the same way _fetchDecisions()/
    // _renderDecisionRows() do, so a fetch never has to go through a full
    // _render() (which would re-trigger _wire() and re-fetch, looping).
    // #spokenHistoryMsg shows the outcome of a Repeat, the same inline
    // message line the Faces tab uses (#facesMsg) (8.7.24).
    return `<div class="toggle-desc" id="spokenHistoryMsg" style="margin:4px 0"></div>
      <div id="spokenHistoryEntries"><div class="stub-body">Loading…</div></div>`;
  }

  async _fetchSpokenHistory() {
    if (!this._hass) return;
    try {
      const result = await this._hass.callWS({ type: "nova/get_spoken_history" });
      this._spokenHistory = result.entries || [];
    } catch (_) { this._spokenHistory = null; }
    this._renderSpokenHistoryRows();
  }

  _renderSpokenHistoryRows() {
    const container = this.shadowRoot?.getElementById("spokenHistoryEntries");
    if (!container) return;
    const entries = this._spokenHistory;
    if (entries === null) {
      this._setHtml(container, `<div class="stub-body">Couldn't load spoken history.</div>`);
      return;
    }
    if (!entries || !entries.length) {
      this._setHtml(container, `<div class="stub-body">No spoken messages recorded yet.</div>`);
      return;
    }
    this._setHtml(container, entries.map(e => {
      const when = e.timestamp ? new Date(e.timestamp * 1000).toLocaleString() : "";
      const speakerNames = (e.speakers || []).map(s => this._speakerLabel(s)).join(", ") || "—";
      return `
        <div class="cfg-row">
          <label>${this._esc(this._spokenSourceLabel(e.source))} · ${this._esc(when)}</label>
          <span class="toggle-desc">${this._esc((e.delivery_state || "sent").toUpperCase())}</span>
        </div>
        <div class="stub-body" style="margin:-6px 0 4px">${this._esc(e.text)}</div>
        <div class="cfg-row">
          <span class="toggle-desc">${this._esc(speakerNames)}</span>
          <button class="mode-chip new-spoken-repeat" data-spoken-id="${e.id}">Repeat</button>
        </div>`;
    }).join(""));
    container.querySelectorAll(".new-spoken-repeat").forEach(btn => {
      btn.addEventListener("click", () => {
        const id = parseInt(btn.getAttribute("data-spoken-id"), 10);
        if (!isNaN(id)) this._repeatSpoken(id);
      });
    });
  }

  async _repeatSpoken(spokenId) {
    if (!this._hass) return;
    const msg = this.shadowRoot?.getElementById("spokenHistoryMsg");
    if (msg) this._setText(msg, "");
    try {
      await this._hass.callWS({ type: "nova/repeat_spoken", spoken_id: spokenId });
      this._fetchSpokenHistory();
    } catch (err) {
      // The server's own message, e.g. no_speaker: "The speaker this was
      // said on is not available, so it was not repeated".
      if (msg) this._setText(msg, (err && err.message) || "Could not repeat that.");
    }
  }

  // ─── Actions (Action Audit Log) ─────────────────────────────────────────
  // Actions Nova genuinely attempted or performed — device controls, bulk
  // controls, scene/script/automation execution, safety routines, suggested-
  // automation installation, notifications. Request-level, keyset-paginated:
  // one page is a set of COMPLETE request groups (a bulk action's targets
  // are never split across pages). Strictly read-only — no retry/replay/
  // approve/reject control here, matching Spoken History and Decisions.

  _actionStatusClass(status) {
    return {
      success: "diag-ok", verified: "diag-ok",
      partial: "diag-warn", awaiting: "diag-warn",
      failed: "diag-down", blocked: "diag-down",
    }[status] || "diag-idle";
  }

  _htmlActionsView() {
    // Static shell only — _fetchActions()/_renderActionRows() update
    // #actionEntries directly, same pattern as Spoken History/Decisions, so
    // a fetch never re-triggers a full _render().
    return `
      <div id="actionEntries" class="new-log-entries">
        <div class="stub-body">Loading…</div>
      </div>
      <div class="cfg-row" id="actionLoadMoreRow" hidden>
        <button class="mode-chip" id="newActionLoadMore">Load more</button>
      </div>
    `;
  }

  async _fetchActions(reset = true) {
    if (!this._hass) return;
    if (reset) { this._actions = []; this._actionsCursor = null; }
    const container = this.shadowRoot?.getElementById("actionEntries");
    if (container && reset) this._setHtml(container, `<div class="stub-body">Loading…</div>`);
    try {
      const args = { type: "nova/list_actions", limit: 20 };
      if (!reset && this._actionsCursor) {
        args.cursor_ts = this._actionsCursor.ts;
        args.cursor_request_id = this._actionsCursor.request_id;
      }
      const result = await this._hass.callWS(args);
      const page = result.requests || [];
      this._actions = reset ? page : (this._actions || []).concat(page);
      this._actionsCursor = result.next_cursor || null;
      this._renderActionRows();
    } catch (err) {
      this._actions = null;
      this._renderActionRows();
    }
  }

  _actionLabel(a) {
    return (a.action || "").replace(/_/g, " ");
  }

  _renderActionRows() {
    const container = this.shadowRoot?.getElementById("actionEntries");
    if (!container) return;
    const requests = this._actions;
    if (requests === null) {
      this._setHtml(container, `<div class="new-log-entry-error" style="padding:12px">Couldn't load actions.</div>`);
      const row = this.shadowRoot?.getElementById("actionLoadMoreRow");
      if (row) row.hidden = true;
      return;
    }
    if (!requests || !requests.length) {
      this._setHtml(container, `<div class="stub-body">No actions recorded yet.</div>`);
      const row = this.shadowRoot?.getElementById("actionLoadMoreRow");
      if (row) row.hidden = true;
      return;
    }
    this._setHtml(container, requests.map(r => {
      const when = r.ts_created ? new Date(r.ts_created * 1000).toLocaleString() : "";
      const statusCls = this._actionStatusClass(r.status);
      const requester = r.requested_by_name || r.requested_by_user_id || r.request_device_id || "";
      const targets = r.targets || [];
      const spokenNote = (r.spoken_history_id !== null && r.spoken_history_id !== undefined)
        ? `<span class="toggle-desc" title="Linked Spoken History entry">${this._logIcon('<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M17 8a5 5 0 0 1 0 8"/>')} ${this._tx("spoken")}</span>` : "";
      const targetRows = targets.map(t => {
        const targetName = t.entity_id || [t.domain, t.service].filter(Boolean).join(".") || "—";
        return `
          <div class="cfg-row">
            <label>${this._esc(targetName)}</label>
            <span class="toggle-desc">${this._tHtml("approval: {approval} · execution: {execution}", { approval: this._esc(t.approval_result), execution: this._esc(t.execution_result) })}</span>
          </div>
          ${t.reason_text ? `<div class="stub-body" style="margin:-4px 0 6px;font-size:var(--t-sm)">${this._esc(t.reason_text)}</div>` : ""}`;
      }).join("");
      return `
        <details class="new-log-entry" style="display:block">
          <summary style="cursor:pointer;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="new-log-ts">${this._esc(when)}</span>
            <span class="new-log-cat">${this._esc((r.source || "").toUpperCase())}</span>
            <span class="new-log-msg">${this._esc(this._actionLabel(r))}${requester ? " · " + this._esc(requester) : ""}</span>
            <span class="${statusCls}">${this._esc((r.status || "").toUpperCase())}</span>
            ${spokenNote}
          </summary>
          <div style="margin-top:8px">${targetRows || '<div class="stub-body">No target detail.</div>'}</div>
        </details>`;
    }).join(""));
    const loadMoreRow = this.shadowRoot?.getElementById("actionLoadMoreRow");
    if (loadMoreRow) loadMoreRow.hidden = !this._actionsCursor;
  }

  // ─── New path in shadow (8.48.0) ────────────────────────────────────────
  // Anticipation alerts are judged twice from the same reading: by the
  // current path, which still decides, and by the new convenience path,
  // which only records what it would have done. This view shows each pair
  // with its reasons, asks whether to stop a pattern after two Not helpful
  // ratings in a row, and lets you switch the new path on per pattern once
  // the comparison is long enough. Patterns, messages and reasons are
  // household content, so everything goes through _esc().

  _htmlShadowView() {
    return `
      <div class="toggle-desc" style="margin:8px 0">Nova's anticipation alerts are judged by the current path and, in shadow, by the new one. The new path sends nothing until you switch it on for a pattern.</div>
      <div id="shadowAsks"></div>
      <div class="mode-bind-head">Patterns</div>
      <div id="shadowPatterns" class="new-log-entries"><div class="stub-body">Loading…</div></div>
      <div class="mode-bind-head">Latest verdicts: current vs new</div>
      <div id="shadowRecent" class="new-log-entries"><div class="stub-body">Loading…</div></div>
    `;
  }

  async _fetchShadow() {
    if (!this._hass) return;
    try {
      this._shadow = await this._hass.callWS({ type: "nova/convenience_status" });
      this._renderShadow();
    } catch (err) {
      const c = this.shadowRoot?.getElementById("shadowPatterns");
      if (c) this._setHtml(c, `<div class="new-log-entry-error" style="padding:12px">${this._tHtml("Error loading the comparison: {error}", { error: this._esc(err) })}</div>`);
    }
  }

  _shadowKind(kind) {
    return {
      anticipation_overdue: "Usual activity", anticipation_routine: "Routine start",
      anticipation_departure: "Departure reminder", anticipation_presence: "Comings and goings",
      anticipation_arriving: "Heading home",
    }[kind] || kind || "Pattern";
  }

  // Two routine patterns can share one sentence and differ only by the hour,
  // which is the last part of their key (routine:<who>:<entity>|<state>|<hour>).
  _shadowHour(p, lang) {
    const m = p.kind === "anticipation_routine" && /\|(\d{1,2})$/.exec(String(p.pattern_key || ""));
    const hour = m ? Number(m[1]) : NaN;
    if (!(hour >= 0 && hour <= 23)) return "";
    const time = new Date(2000, 0, 1, hour).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
    return this._tHtml("around {time}", { time: this._esc(time) });
  }

  _renderShadow() {
    const root = this.shadowRoot;
    const data = this._shadow || {};
    const patterns = data.patterns || [];
    // data-slot names the button's place in its row and stays the same when
    // the pattern switches, so keyboard focus survives the redraw.
    const btn = (key, choice, label, slot) =>
      `<button class="mode-chip new-shadow-choice" data-key="${this._esc(key)}" data-slot="${slot}" data-choice="${choice}">${label}</button>`;
    const asks = patterns.filter(p => p.ask_stop);
    const asksEl = root?.getElementById("shadowAsks");
    if (asksEl) this._setHtml(asksEl, asks.map(p => `
      <div class="panel" style="margin:8px 0">
        <div class="toggle-desc">${this._tHtml("You rated the last two of these Not helpful. Stop this pattern? Only this one stops, and you can restart it here.")}</div>
        <div class="cfg-row"><label>${this._esc(this._shadowKind(p.kind))}</label><span>${this._esc(p.example || p.pattern_key)}</span></div>
        <div class="mode-grid">${btn(p.pattern_key, "stop", "Stop it", "ask-stop")}${btn(p.pattern_key, "keep", "Keep it", "ask-keep")}</div>
      </div>`).join(""));
    const pEl = root?.getElementById("shadowPatterns");
    if (pEl) this._setHtml(pEl, patterns.length ? patterns.map(p => {
      const state = p.stopped ? this._tHtml("Stopped by you") : p.active ? this._tHtml("New path decides")
        : p.ready ? this._tHtml("Ready to switch") : this._tHtml("Shadow");
      const actions = [
        p.stopped ? btn(p.pattern_key, "restart", "Restart", "restart") : "",
        p.active ? btn(p.pattern_key, "deactivate", "Back to current", "switch")
          : (p.ready && !p.stopped ? btn(p.pattern_key, "activate", "Switch to new", "switch") : ""),
      ].join("");
      const lang = this._resolveUiLang();
      const meta = [
        this._tHtml("{agree} of {n} verdicts agree", { agree: this._esc(p.agree), n: this._esc(p.decisions) }),
        p.first_ts ? this._tHtml("since {date}", { date: this._esc(new Date(p.first_ts * 1000).toLocaleDateString(lang)) }) : "",
        this._shadowHour(p, lang),
      ].filter(Boolean).join(" · ");
      return `<div class="shadow-row">
          <div class="shadow-main">
            <div class="shadow-head"><span class="shadow-kind">${this._esc(this._shadowKind(p.kind))}</span><span class="shadow-state">${state}</span></div>
            <div class="shadow-msg">${this._esc(p.example || p.pattern_key)}</div>
            <div class="shadow-meta">${meta}</div>
          </div>
          ${actions ? `<div class="shadow-actions">${actions}</div>` : ""}
        </div>`;
    }).join("") + `<div class="toggle-desc" style="margin:8px 0">${this._tHtml("A pattern can switch to the new path after {days} days and {n} comparisons.", { days: this._esc(data.min_days), n: this._esc(data.min_decisions) })}</div>`
      : `<div class="stub-body">No anticipation alerts compared yet.</div>`);
    const rEl = root?.getElementById("shadowRecent");
    const recent = data.recent || [];
    if (rEl) this._setHtml(rEl, recent.length ? recent.map(r => {
      const same = r.actual === r.shadow;
      return `<div class="new-log-entry">
          <span class="new-log-ts">${this._esc(new Date(r.ts * 1000).toLocaleString())}</span>
          <span class="new-log-msg">${this._esc(r.message)}<br>
            <small>${this._tHtml("Current: {v} ({why})", { v: this._esc(r.actual), why: this._esc(r.actual_reason) })}</small><br>
            <small>${this._tHtml("New: {v} ({why})", { v: this._esc(r.shadow), why: this._esc(r.shadow_reason) })}</small></span>
          <span class="${same ? "diag-ok" : "diag-warn"}">${same ? "Agree" : "Differ"}</span>
        </div>`;
    }).join("") : `<div class="stub-body">Nothing yet.</div>`);
    root?.querySelectorAll(".new-shadow-choice").forEach(b => b.addEventListener("click", async () => {
      b.setAttribute("disabled", "disabled");
      try {
        await this._hass.callWS({ type: "nova/convenience_choice",
          pattern_key: b.getAttribute("data-key"), choice: b.getAttribute("data-choice") });
      } catch (err) {
        this._fail(err, "convenience choice");
      }
      this._fetchShadow();
    }));
  }

  // ─── Decisions (Phase 1: decision explanations + feedback) ─────────────
  // A bounded, cursor-paginated browser over Nova's Decision Record store —
  // separate from the System Log above (nova/get_debug_log): these are the
  // structured observation/interpretation/evidence/outcome rows behind
  // nova/get_calibration's aggregate stats, not free-text log lines.

  _htmlDecisionsView() {
    return `
      <div class="cfg-row">
        <button class="mode-chip${this._decisionsUnjudgedOnly ? " mode-chip-on" : ""}" id="newDecUnjudged">Unjudged only</button>
      </div>
      <div class="toggle-desc" id="newDecCount" style="margin:8px 0"></div>
      <div id="decisionEntries" class="new-log-entries">
        <div class="stub-body">Loading…</div>
      </div>
      <div class="cfg-row" id="decisionLoadMoreRow" hidden>
        <button class="mode-chip" id="newDecLoadMore">Load more</button>
      </div>
      <div id="decisionDrawer" class="new-decision-drawer" hidden></div>
    `;
  }

  async _fetchDecisions(reset = true) {
    if (!this._hass) return;
    if (reset) { this._decisions = []; this._decisionsCursor = null; }
    const container = this.shadowRoot?.getElementById("decisionEntries");
    if (container && reset) this._setHtml(container, `<div class="stub-body">Loading…</div>`);
    try {
      const args = { type: "nova/list_decisions", limit: 50, only_unjudged: !!this._decisionsUnjudgedOnly };
      if (!reset && this._decisionsCursor) {
        args.cursor_ts = this._decisionsCursor.ts;
        args.cursor_id = this._decisionsCursor.id;
      }
      const result = await this._hass.callWS(args);
      this._decisions = reset ? (result.decisions || []) : (this._decisions || []).concat(result.decisions || []);
      this._decisionsCursor = result.next_cursor || null;
      this._renderDecisionRows();
    } catch (err) {
      if (container) this._setHtml(container, `<div class="new-log-entry-error" style="padding:12px">${this._tHtml("Error loading decisions: {error}", { error: this._esc(err) })}</div>`);
    }
  }

  _renderDecisionRows() {
    const container = this.shadowRoot?.getElementById("decisionEntries");
    if (!container) return;
    const entries = this._decisions || [];
    const countEl = this.shadowRoot?.getElementById("newDecCount");
    if (countEl) this._setText(countEl, this._t("{count} decision(s) loaded", { count: entries.length }));
    this._setHtml(container, entries.length ? entries.map(d => {
      const outcomeCls = d.outcome === "good" ? "diag-ok" : d.outcome === "wrong" ? "diag-down"
        : d.outcome === "unnecessary" ? "diag-warn" : "diag-idle";
      const outcomeLabel = d.outcome ? d.outcome.toUpperCase() : "UNJUDGED";
      const when = d.ts ? new Date(d.ts * 1000).toLocaleString() : "";
      return `<div class="new-log-entry new-decision-row" data-id="${this._esc(d.id)}" tabindex="0" role="button">
          <span class="new-log-ts">${this._esc(when)}</span>
          <span class="new-log-cat">${this._esc((d.kind || "").toUpperCase())}</span>
          <span class="new-log-msg">${this._esc(d.decision || "")}</span>
          <span class="${outcomeCls}">${this._esc(outcomeLabel)}</span>
        </div>`;
    }).join("") : `<div class="stub-body">No decisions recorded yet.</div>`);
    const loadMoreRow = this.shadowRoot?.getElementById("decisionLoadMoreRow");
    if (loadMoreRow) loadMoreRow.hidden = !this._decisionsCursor;
    container.querySelectorAll(".new-decision-row").forEach(row => {
      const open = () => this._openDecisionDetail(parseInt(row.getAttribute("data-id"), 10));
      row.addEventListener("click", open);
      row.addEventListener("keydown", e => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
      });
    });
  }

  _decisionBlockHtml(label, value) {
    const text = value === null || value === undefined || value === ""
      ? "—" : (typeof value === "object" ? JSON.stringify(value, null, 2) : String(value));
    return `<div class="mode-bind-head">${this._esc(label)}</div>
      <pre class="new-sug-yaml" style="white-space:pre-wrap;font-family:var(--font-mono);font-size:var(--t-cap);color:var(--ink-dim);background:var(--surface-2);border:1px solid var(--line-soft);border-radius:var(--r-ctl);padding:10px;margin:0 0 8px">${this._esc(text)}</pre>`;
  }

  async _openDecisionDetail(id) {
    const drawer = this.shadowRoot?.getElementById("decisionDrawer");
    if (!drawer) return;
    drawer.hidden = false;
    this._setHtml(drawer, `<div class="stub-body">Loading…</div>`);
    try {
      const result = await this._hass.callWS({ type: "nova/get_decision", decision_id: id });
      const d = result.decision || {};
      const judged = !!d.outcome;
      const row = (label, value) => `<div class="cfg-row"><label>${this._esc(label)}</label><span>${this._esc(
        value === null || value === undefined || value === "" ? "—" : String(value))}</span></div>`;
      this._setHtml(drawer, `
        <div class="panel-head"><div class="panel-title" tabindex="-1">${this._tHtml("Decision #{id}", { id: this._esc(d.id) })}</div>
          <button class="mode-chip" id="newDecCloseDrawer">Close</button></div>
        ${row("Route", d.kind)}
        ${row("Decision", d.decision)}
        ${row("Reason", d.reason)}
        ${row("Confidence", d.confidence)}
        ${row("Model", d.model)}
        ${row("Tokens", d.tokens)}
        ${row("Latency (ms)", d.latency_ms)}
        ${row("Outcome", d.outcome)}
        ${this._decisionBlockHtml("Observation", d.observation)}
        ${this._decisionBlockHtml("Interpretation", d.interpretation)}
        ${this._decisionBlockHtml("Evidence", d.evidence)}
        <div class="mode-bind-head">Feedback</div>
        <div class="mode-grid">
          <button class="mode-chip new-dec-fb" data-verdict="good" data-id="${this._esc(d.id)}" ${judged ? "disabled" : ""}>Helpful</button>
          <button class="mode-chip new-dec-fb" data-verdict="unnecessary" data-id="${this._esc(d.id)}" ${judged ? "disabled" : ""}>Unnecessary</button>
          <button class="mode-chip new-dec-fb" data-verdict="wrong" data-id="${this._esc(d.id)}" ${judged ? "disabled" : ""}>Wrong</button>
        </div>
        <div class="toggle-desc" id="newDecFbStatus">${judged ? `Already judged: ${this._esc(d.outcome)}` : ""}</div>
      `);
      // The detail opens below the list, so it is brought into view and
      // takes focus; closing it goes back to the row it came from.
      const title = drawer.querySelector(".panel-title");
      if (title) {
        if (typeof title.scrollIntoView === "function") title.scrollIntoView({ behavior: "smooth", block: "start" });
        title.focus({ preventScroll: true });
      }
      drawer.querySelector("#newDecCloseDrawer")?.addEventListener("click", () => {
        drawer.hidden = true; this._setHtml(drawer, "");
        this.shadowRoot?.querySelector(`.new-decision-row[data-id="${id}"]`)?.focus();
      });
      drawer.querySelectorAll(".new-dec-fb").forEach(btn => {
        btn.addEventListener("click", () => this._submitDecisionOutcome(
          parseInt(btn.getAttribute("data-id"), 10), btn.getAttribute("data-verdict")));
      });
    } catch (err) {
      this._setHtml(drawer, `<div class="new-log-entry-error" style="padding:12px">${this._tHtml("Error loading decision: {error}", { error: this._esc(err) })}</div>`);
    }
  }

  async _submitDecisionOutcome(id, verdict) {
    const statusEl = this.shadowRoot?.getElementById("newDecFbStatus");
    try {
      const result = await this._hass.callWS({ type: "nova/set_decision_outcome", decision_id: id, verdict });
      const disableButtons = () => this.shadowRoot?.querySelectorAll(".new-dec-fb")
        .forEach(b => b.setAttribute("disabled", "disabled"));
      if (result.status === "ok") {
        if (statusEl) this._setText(statusEl, this._t("Recorded: {verdict}", { verdict }));
        disableButtons();
        this._fetchDecisions(true);
      } else if (result.status === "already_judged") {
        if (statusEl) this._setText(statusEl, "This decision was already judged.");
        disableButtons();
      } else {
        if (statusEl) this._setText(statusEl, "Decision not found.");
      }
    } catch (err) {
      if (statusEl) this._setText(statusEl, this._t("Error: {error}", { error: this._esc(err) }));
    }
  }

  // Pure DOM-render step, given an already-fetched entries array — no
  // network I/O. Called both synchronously from cache (_wire(), on
  // re-entering the System Log view) and from _fetchDebugLog()'s network
  // result, so a cached view renders immediately and a background refresh
  // reuses the exact same render path. Keeps the existing signature-based
  // skip (avoids flicker/scroll-jump on the shared 20s poll) — safe now
  // that the container is never left holding a stale "Loading…" shell by
  // the time this runs, cache-rendered or freshly fetched alike.
  _renderDebugLogEntries(entries) {
    const container = this.shadowRoot?.getElementById("newLogEntries");
    if (!container) return;
    if (!entries || !entries.length) {
      this._setHtml(container, `<div class="stub-body">No entries yet. Talk to Nova to generate log entries.</div>`);
      return;
    }
    const cc = NovaPanel.LOG_CATEGORIES;
    const activeFilter = this._logFilter || "all";
    const categoryFiltered = activeFilter === "all" ? entries : entries.filter(e => e.cat === activeFilter);
    const search = (this._logSearch || "").trim().toLowerCase();
    const filtered = search
      ? categoryFiltered.filter(e => (e.msg || "").toLowerCase().includes(search) || (e.cat || "").toLowerCase().includes(search))
      : categoryFiltered;

    const countEl = this.shadowRoot?.getElementById("newLogCount");
    if (countEl) {
      this._setText(countEl, search || activeFilter !== "all"
        ? this._t("{shown} of {total}", { shown: filtered.length, total: entries.length })
        : this._t("{count} entries", { count: entries.length }));
    }

    const ordered = filtered.slice().reverse();

    // Skip the rebuild when nothing changed (same signature trick as
    // Classic) — avoids flicker/scroll-jump on the shared 20s poll. The
    // signature is stamped on the CONTAINER ELEMENT itself (dataset), not
    // kept as component-instance state: _render() tears down and rebuilds
    // #newLogEntries from scratch on every tab/view switch, so a fresh
    // container's dataset is naturally unstamped and this always proceeds
    // to render — instance-level state would instead persist a stale
    // "already rendered" signature across the rebuild and skip the render
    // that was needed to replace the shell's "Loading…" placeholder (the
    // exact bug this replaced).
    const first = ordered[0];
    const last = ordered[ordered.length - 1];
    const sig = ordered.length + "|" + (first ? first.ts + first.msg : "") + "|" + (last ? last.ts + last.msg : "");
    const renderSig = sig + "\0" + activeFilter + "\0" + search;
    if (renderSig === container.dataset.renderSig) {
      return;
    }
    const filterChanged = activeFilter !== container.dataset.renderFilter || search !== container.dataset.renderSearch;
    const nearTop = container.scrollTop < 40;
    const prevTop = container.scrollTop;

    this._setHtml(container, ordered.length ? ordered.map(e => {
      const cat = cc[e.cat] || { color: "var(--ink-dim)", icon: '<circle cx="12" cy="12" r="2"/>' };
      const isError = e.cat === "ERROR" || (e.msg || "").toLowerCase().includes("error") || (e.msg || "").toLowerCase().includes("failed");
      const safeCat = this._esc(e.cat);
      return `<div class="new-log-entry${isError ? " new-log-entry-error" : ""}">
        <span class="new-log-ts">${this._esc(e.ts)}</span>
        <span class="new-log-cat" style="color:${cat.color}">${this._logIcon(cat.icon)} ${safeCat}</span>
        <span class="new-log-msg">${this._esc(e.msg)}</span>
      </div>`;
    }).join("") : `<div class="stub-body">No entries match${search ? ` "${this._esc(search)}"` : ""}${activeFilter !== "all" ? ` in ${activeFilter}` : ""}.</div>`);

    container.dataset.renderSig = renderSig;
    container.dataset.renderFilter = activeFilter;
    container.dataset.renderSearch = search;

    container.scrollTop = (filterChanged || nearTop) ? 0 : prevTop;
  }

  async _fetchDebugLog() {
    if (!this._hass) return;
    // Repeated navigation back into System Log must not pile up concurrent
    // duplicate requests — the in-flight one will render whatever it finds
    // in #newLogEntries when it resolves, same as any other stale-view
    // guard here (container lookup by id, below).
    if (this._debugLogFetchInFlight) return;
    this._debugLogFetchInFlight = true;
    try {
      const result = await this._hass.callWS({ type: "nova/get_debug_log" });
      const entries = result?.entries || [];
      this._debugLogEntries = entries;
      this._renderDebugLogEntries(entries);
    } catch (err) {
      // Fail-open: a background refresh failure must never discard rows
      // already on screen. Only show the error state when there's nothing
      // usable cached to fall back on (a genuine first-load failure).
      if (!this._debugLogEntries || !this._debugLogEntries.length) {
        const c = this.shadowRoot?.getElementById("newLogEntries");
        if (c) this._setHtml(c, `<div class="new-log-entry-error" style="padding:12px">${this._tHtml("Error loading logs: {error}", { error: this._esc(err) })}</div>`);
      } else {
        console.warn("Nova: System Log refresh failed, keeping cached entries", err);   // quiet: background refresh, rows on screen are kept
      }
    } finally {
      this._debugLogFetchInFlight = false;
    }
  }

  _wireLogs() {
    const root = this.shadowRoot;
    root.querySelectorAll(".new-logview").forEach(btn => {
      btn.addEventListener("click", () => {
        this._logView = btn.getAttribute("data-view");
        // The address keeps the view, so a refresh or a shared link opens it.
        try {
          const href = this._placeHref("activity", this._logView === "feed" ? null : this._logView);
          window.history.replaceState(null, "", href);
          window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
        } catch (err) { this._fail(err, "change address"); }
        this._render();
      });
    });
    if (this._logViewNow() === "decisions") {
      const unjudgedBtn = root.getElementById("newDecUnjudged");
      if (unjudgedBtn) {
        unjudgedBtn.addEventListener("click", () => {
          this._decisionsUnjudgedOnly = !this._decisionsUnjudgedOnly;
          this._render();
        });
      }
      const loadMoreBtn = root.getElementById("newDecLoadMore");
      if (loadMoreBtn) loadMoreBtn.addEventListener("click", () => this._fetchDecisions(false));
      return;
    }
    if (this._logViewNow() === "spoken_history") return;
    if (this._logViewNow() === "shadow") return;
    if (this._logViewNow() === "actions") {
      const loadMoreBtn = root.getElementById("newActionLoadMore");
      if (loadMoreBtn) loadMoreBtn.addEventListener("click", () => this._fetchActions(false));
      return;
    }
    root.querySelectorAll(".new-log-filter").forEach(btn => {
      btn.addEventListener("click", () => {
        this._logFilter = btn.getAttribute("data-filter");
        root.querySelectorAll(".new-log-filter").forEach(b => b.classList.toggle("mode-chip-on", b === btn));
        this._fetchDebugLog();
      });
    });
    const logSearch = root.getElementById("newLogSearch");
    if (logSearch) {
      logSearch.addEventListener("input", (e) => {
        clearTimeout(this._logSearchDebounce);
        const val = e.currentTarget.value;
        this._logSearchDebounce = setTimeout(() => {
          this._logSearch = val;
          this._fetchDebugLog();
        }, 200);
      });
    }
  }

