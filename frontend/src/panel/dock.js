
  // ─── The cards the dock used to hold (9.0.0) ───────────────────────────
  // The Command Center dock (8.77.0) is gone: each of its cards now sits in
  // a place, with its ids unchanged so _renderData fills it as before.
  // Home: Ask Nova, Operational Mode beside Quick Actions, and Areas.
  // Security: Camera Watch. Activity: Nova's feed. Knowledge: Goals.
  // Setup: Cognitive Core (Health & Diagnostics) and Muted.

  _askNovaHtml() {
    return `
          <div class="ask-row">
            <div class="ask-nova">
              <input class="cfg-field" id="askNovaInput" maxlength="1000" placeholder="Ask Nova something" aria-label="Ask Nova">
              <button class="mode-chip" id="askNovaSend">Send</button>
            </div>
            <div class="ask-reply" id="askNovaReply" aria-live="polite"></div>
          </div>`;
  }

  // Operational Mode beside Quick Actions (9.1.0), Quick Actions the wider.
  _quickActionsHtml() {
    return `
          <div class="place-pair place-pair-wide">
          <div class="panel" id="operationalModePanel">
            <div class="panel-head"><div class="panel-title">Operational Mode</div></div>
            <div id="operationalModeBody"></div>
          </div>
          <div class="panel">
            <div class="panel-head"><div class="panel-title">Quick Actions</div></div>
            <div class="mode-grid">
              <button class="mode-chip" data-svc="nova.briefing">Briefing</button>
              <button class="mode-chip" data-svc="nova.nap" data-svc-data='{"duration_minutes":30}'>Nap 30m</button>
              <button class="mode-chip" data-svc="nova.nap" data-svc-data='{"duration_minutes":60}'>Nap 60m</button>
              <button class="mode-chip" data-svc="nova.unshush">Unshush All</button>
              <button class="mode-chip" data-svc="nova.observer_status">Status Dump</button>
              <button class="mode-chip" id="qaRunAnalysis">Analyze Now</button>
            </div>
            <div class="toggle-desc" id="qaAnalysisResult" style="margin-top:8px"></div>
          </div>
          </div>`;
  }

  _areasHtml() {
    return `
          <div class="panel">
            <div class="panel-head"><div class="panel-title">Areas</div><div class="panel-meta" id="areasMeta">—</div></div>
            <div class="areas-grid" id="areasGrid"></div>
          </div>`;
  }

  _cognitiveCoreHtml() {
    return `
          <div class="panel">
            <div class="panel-head">
              <div class="panel-title">Cognitive Core</div>
              <div class="panel-meta" id="cognitiveState">—</div>
            </div>
            <div class="metric-grid" id="cognitiveMetrics"></div>
            <div class="toggle-desc" id="cognitiveAnalysis"></div>
          </div>`;
  }

  _cameraWatchHtml() {
    return `
          <div class="panel camera-panel" id="cameraPanel" hidden>
            <div class="camera-head-row">
              <div>
                <div class="panel-title" style="margin-bottom:5px">Camera Watch</div>
                <div class="camera-note">Authenticated snapshots from cameras available to Home Assistant.</div>
              </div>
              <button class="camera-toggle" id="camToggle">Show cameras ▾</button>
            </div>
            <div class="camera-strip" id="camStrip"></div>
          </div>`;
  }

  _mutedHtml() {
    return `
          <div class="panel" id="mutesPanel" hidden>
            <div class="panel-head">
              <div class="panel-title">Muted</div>
              <div class="panel-meta" id="mutesMeta">SAVED</div>
            </div>
            <div id="mutesBody"></div>
          </div>
          <div class="panel mutes-empty"><div class="stub-body">Nothing is muted right now. When you ask Nova to stop announcing something, it is listed here so you can turn it back on.</div></div>`;
  }

  _novaFeedHtml() {
    return `
          <div class="panel">
            <div class="panel-head"><div class="panel-title">Nova feed</div></div>
            <div class="nova-feed" id="novaFeed" role="log"></div>
          </div>`;
  }

  _goalsHtml() {
    return `
          <div class="panel" id="goalsPanel" tabindex="-1">
            <div class="panel-head"><div class="panel-title">Goals</div><div class="panel-meta" id="goalsMeta">—</div></div>
            <div class="goal-list" id="goalList"></div>
            <div class="goal-create">
              <label class="field" for="goalOutcome"><span>Outcome Nova should work toward</span>
                <input class="cfg-field" id="goalOutcome" maxlength="500"></label>
              <button class="mode-chip" id="goalCreate">Add goal</button>
            </div>
            <div class="toggle-desc" id="goalResult"></div>
          </div>`;
  }

  // Ask Nova's buttons, wired after each render of Home.
  _askNovaWire() {
    const root = this.shadowRoot;
    root.getElementById("askNovaSend")?.addEventListener("click", () => this._askNova());
    root.getElementById("askNovaInput")?.addEventListener("keydown", e => { if (e.key === "Enter") this._askNova(); });
    this._askNovaDraw();
  }

  // ── Nova's feed in plain sentences ──
  // One line per row, newest first; a run of changes Nova let pass becomes
  // one quiet line. Rows from before 8.77.0 have no kind and show as written.
  _novaLines() {
    const lines = [];
    for (const e of this._activityData || []) {
      const msg = String(e.msg || "");
      const kind = e.kind || "note";
      const last = lines[lines.length - 1];
      if (kind === "passed") {
        if (last && last.kind === "passed") { last.count += 1; continue; }
        lines.push({ ts: e.ts, kind, count: 1 });
        continue;
      }
      let text = msg;
      if (kind === "spoken") text = this._t("I told you: {msg}", { msg });
      else if (kind === "pushed") text = this._t("I sent to your phone: {msg}", { msg });
      else if (kind === "held") text = this._t("I kept quiet about: {msg}", { msg });
      else if (kind === "checked") text = this._t("I looked into {change}.", { change: msg.replace(/\s*— flagged for reasoning$/, "") });
      else if (kind === "goal") {
        const m = msg.match(/^Goal #\d+ '(.+?)' engaged \(run \d+\): ([\s\S]*)$/);
        if (m) text = this._t("I worked on your goal “{title}”: {result}", { title: m[1], result: m[2] });
      } else if (kind === "followup") {
        const m = msg.match(/^Follow-up #\d+ ran: ([\s\S]+?) → ([\s\S]*)$/);
        if (m) text = this._t("I followed up on “{what}”: {answer}", { what: m[1], answer: m[2] });
      }
      lines.push({ ts: e.ts, kind, text, key: `${e.ts}|${kind}|${msg}` });
    }
    for (const l of lines) {
      if (l.kind !== "passed") continue;
      l.text = l.count === 1 ? this._t("I noticed 1 small change and let it pass.")
        : this._t("I noticed {count} small changes and let them pass.", { count: l.count });
    }
    return lines;
  }

  _novaRender() {
    const root = this.shadowRoot;
    const feed = root?.getElementById("novaFeed");
    const lines = this._novaLines();
    if (feed) {
      this._setHtml(feed, lines.length ? lines.map(l => `
            <div class="nova-row${l.kind === "passed" ? " nova-quiet" : ""}">
              <span class="nova-time">${this._esc(l.ts || "")}</span><span class="nova-dot nova-dot-${this._esc(l.kind)}" aria-hidden="true"></span>
              <span class="nova-text">${this._esc(l.text)}</span>
            </div>`).join("") : `<div class="stub-body">${this._esc(this._t("No activity yet."))}</div>`);
    }
  }

  // ── Ask Nova: the same thread as the Chat tab ──
  async _askNova() {
    const input = this.shadowRoot?.getElementById("askNovaInput");
    const text = String(input?.value || "").trim();
    if (!this._hass || !text || this._chatState().busy) return;
    input.value = "";
    this._askLast = { q: text, a: null };
    this._askNovaDraw();
    const turn = await this._chatAsk(text, () => {});
    this._askLast = { q: text, a: turn };
    this._askNovaDraw();
  }

  _askNovaDraw() {
    const el = this.shadowRoot?.getElementById("askNovaReply");
    if (!el) return;
    const last = this._askLast;
    if (!last) { this._setHtml(el, ""); return; }
    this._setHtml(el, `
            <div class="ask-q">${this._esc(last.q)}</div>
            <div class="ask-a${last.a?.error ? " chat-error" : ""}">${last.a ? this._esc(last.a.text) : this._esc(this._t("Nova is thinking…"))}</div>
            ${last.a ? `<button class="mode-chip" id="askNovaChat">Open chat</button>` : ""}`);
    el.querySelector("#askNovaChat")?.addEventListener("click", () => this._goPlace("chat", { push: true }));
  }
