  // ─── Energy ───────────────────────────────────────────────────────────
  // Energy Management and Solar on one tab. Energy status is
  // fetched on every entry to the tab, after set_agency and on Refresh. It
  // is not polled. A fetch redraws only #energyStatusBody, never the whole
  // tab: a full _render() would wire the tab again, fetch again and loop. Solar
  // comes from this._solar, which _fetchLiveData already refreshes.
  //
  // The Live panel polls nova/energy_flow every 5 seconds, only while this
  // tab is open and the page is visible. Its flow diagram and the four tiles
  // under it (the diagram's readable text version) are built once here and
  // only ever updated in place. The Outlook panel rides the same timer: it
  // fetches nova/energy_outlook on entry and then at most every 5 minutes.
  _htmlEnergy() {
    const cfg = this._data()?.config || {};
    const e = this._energy || {};
    const tile = (kind, label) => `
            <div class="energy-tile" data-flow="${kind}">
              <dt>${label}</dt>
              <dd class="energy-tile-w">—</dd>
              <dd class="energy-tile-state"></dd>
            </div>`;
    // Today beside Battery, Outlook full width, the settings last.
    return `
        <div class="panel" id="energyLivePanel">
          <div class="panel-head">
            <div class="panel-title">Live</div>
            <div class="panel-meta" id="solarSufficiency">—</div>
          </div>
          <div class="stub-body" id="energyLiveMsg" hidden></div>
          <div class="energy-live-grid">
            <div class="energy-live-main">
              <div class="energy-flow-wrap" id="energyDiagram">${this._energyFlowSvg()}</div>
            </div>
            <div class="energy-live-side">
              <div class="toggle-desc energy-flow-summary" id="solarSummary" hidden></div>
              <dl class="energy-live" id="energyLive">${tile("solar", "Solar")}${tile("house", "House")}${tile("battery", "Battery")}${tile("grid", "Grid")}
              </dl>
            </div>
          </div>
          <div class="sr-only" id="energyLiveAnnounce" role="status" aria-live="polite"></div>
        </div>

        <div class="place-pair">
        <div class="panel" id="energyTodayPanel" hidden>
          <div class="panel-head">
            <div class="panel-title">Today</div>
          </div>
          <div class="stub-body" id="energyTodayMsg" hidden></div>
          <dl class="energy-live energy-today" id="energyToday">${[
            ["solar_kwh", "Solar made"], ["home_kwh", "Home used"],
            ["grid_import_kwh", "Bought from grid"], ["grid_export_kwh", "Sold to grid"],
            ["battery_charged_kwh", "Battery charged"], ["battery_discharged_kwh", "Battery discharged"],
            ["self_sufficiency_pct", "Self sufficiency today"],
          ].map(([key, label]) => `
            <div class="energy-tile" data-today="${key}">
              <dt>${label}</dt>
              <dd class="energy-tile-w">—</dd>
            </div>`).join("")}
          </dl>
        </div>
        <div class="panel" id="energyBatteryPanel" hidden>
          <div class="panel-head">
            <div class="panel-title">Battery</div>
          </div>
          <div class="energy-battery">
            <svg class="battery-tank" id="batteryTank" viewBox="0 0 80 140" role="img" aria-label="Battery: no reading.">
              <rect class="tank-outline" x="4" y="12" width="72" height="124" rx="12"/>
              <rect class="tank-cap" x="28" y="3" width="24" height="9" rx="3"/>
              <rect class="tank-fill" x="10" y="18" width="60" height="112" rx="7" style="--tank-pct:0"/>
            </svg>
            <div class="battery-copy">
              <div class="battery-pct" id="batteryPct">—</div>
              <div class="battery-state" id="batteryState"></div>
              <div class="battery-line" id="batteryStored" hidden></div>
              <div class="battery-line" id="batteryEta" hidden></div>
            </div>
          </div>
        </div>
        </div>

        <div class="panel" id="energyOutlookPanel" hidden>
          <div class="panel-head">
            <div class="panel-title">Outlook</div>
            <div class="panel-meta" id="outlookUpdated"></div>
          </div>
          <div class="stub-body" id="outlookMsg" hidden></div>
          <div class="outlook-strip-wrap" id="outlookStripWrap" hidden>
            <div class="outlook-key" aria-hidden="true"><span class="key-sun">Sun</span><span class="key-soc">Battery</span><span class="key-price">Price</span></div>
            <div class="outlook-chart">
              <svg class="outlook-strip" id="outlookSvg" viewBox="0 0 360 100" preserveAspectRatio="none" role="img" aria-labelledby="outlookTitle outlookDesc">
                <title id="outlookTitle">Energy outlook for the next 36 hours</title>
                <desc id="outlookDesc">No outlook yet.</desc>
                <g class="outlook-bands"></g>
                <path class="outlook-solar" d=""/>
                <polyline class="outlook-soc" points=""/>
                <line class="outlook-now" x1="0" x2="0" y1="0" y2="100"/>
              </svg>
              <div class="outlook-band-labels" aria-hidden="true"></div>
            </div>
            <div class="outlook-ticks" aria-hidden="true"></div>
            <dl class="outlook-rates" id="outlookRates"></dl>
          </div>
          <ul class="outlook-advice" id="outlookAdvice" hidden></ul>
          <div class="outlook-line" id="outlookWindow" hidden></div>
          <div class="outlook-learned" id="outlookLearned" hidden></div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">Energy Management</div>
          </div>
          <div class="stub-body">Whole-home power and the peak. Pick how much Nova may do with your energy devices at the peak: tell you, ask you first, or do it.</div>
          <div class="cfg-row"><button class="mode-chip" id="energyRefresh">⟳ Refresh</button></div>
          <div id="energyStatusBody"><div class="stub-body">Loading…</div></div>
          <div class="cfg-row">
            <label>Peak threshold (kW)</label>
            <input class="cfg-field cfg-num" type="number" id="energyPeakKw" min="0.1" step="0.1" value="${this._esc(this._energyPeakKw(e))}">
          </div>
          <div class="stub-body">Pick the sensor that shows your whole home's power use. Left on guess, Nova looks for one by its name.</div>
          <div class="cfg-row">
            <label>Home load sensor</label>
            <select class="cfg-field" id="energyHomeMeter" data-cfg-key="energy_home_meter_entity">${this._optSelect(this._homeMeterOptions(cfg.energy_home_meter_entity || ""), cfg.energy_home_meter_entity || "")}</select>
          </div>
          <div class="stub-body">Daily solar report cost (optional): if you already track exact electricity cost, point Nova at your own sensor instead of its price × kWh estimate.</div>
          ${this._costFieldHtml("Cost today entity", "energy_cost_today_entity", cfg.energy_cost_today_entity || "")}
          ${this._costFieldHtml("Net cost today entity (optional)", "energy_cost_net_entity", cfg.energy_cost_net_entity || "")}
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">Energy devices</div>
          </div>
          <div class="stub-body">Nova can ease these when the house goes over the peak. Each one starts Off: choose Peak only to let Nova use it. Household appliances are never touched.</div>
          <div id="energyDevices"><div class="stub-body">Loading…</div></div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">Spare sun priority</div>
          </div>
          <div class="stub-body">When there is spare sun, Nova gives it out from the top of this list. Only devices set to Run on spare sun take part.</div>
          <div id="energySunOrder"><div class="stub-body">Loading…</div></div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">Home battery</div>
          </div>
          <div class="stub-body">Follow the outlook: Nova charges the battery from the grid in the cheap window before a dull day, and holds it for the expensive hours. It starts Off.</div>
          <div id="energyBattery"><div class="stub-body">Loading…</div></div>
        </div>
    `;
  }

  // The home load sensor list (8.85.0): "" lets Nova guess by name, then
  // every power sensor (W or kW). A saved pick that no longer exists stays
  // listed and selected, marked not found, so it is never silently dropped.
  _homeMeterOptions(selected) {
    const states = this._hass?.states || {};
    const pairs = Object.keys(states).filter(eid => {
      const a = states[eid].attributes || {};
      const unit = (a.unit_of_measurement || "").toLowerCase();
      return eid.startsWith("sensor.") && (a.device_class === "power" || unit === "w" || unit === "kw");
    }).sort().map(eid => {
      const name = (states[eid].attributes || {}).friendly_name;
      return [eid, name ? `${name} (${eid})` : eid];
    });
    // A saved pick is always listed and selected: marked not found when it
    // is gone, by its name when it exists but isn't power-like.
    if (selected && !pairs.some(([v]) => v === selected)) {
      const name = states[selected] ? ((states[selected].attributes || {}).friendly_name || selected)
        : this._t("{entity} (not found)", { entity: selected });
      pairs.unshift([selected, name]);
    }
    return [["", this._tx("Guess from sensor names")], ...pairs];
  }

  // A cost in money: device_class monetary, or a unit that is a currency on
  // its own. A price per unit (€/kWh) is not a cost. Mirrors
  // solar.is_currency_sensor (8.85.0).
  _isCurrencySensor(state) {
    const a = (state && state.attributes) || {};
    const unit = String(a.unit_of_measurement || "").trim();
    // A rate tagged monetary (GBP/kWh) is still a price, so "/" goes first.
    if (unit.includes("/")) return false;
    if (a.device_class === "monetary") return true;
    if (!unit) return false;
    const symbols = ["€", "$", "£", "¥", "₹", "₩", "₽", "₺", "₪", "₦", "₱", "₫", "₴", "₵", "₸",
      "R", "kr", "zł", "Kč", "Ft", "lei"];
    return symbols.includes(unit) || /^[A-Z]{3}$/.test(unit);
  }

  // One cost field: Nova's estimate first, then every currency sensor. A
  // saved value Nova can't use stays selected, with a warning under it.
  _costFieldHtml(label, key, saved) {
    const states = this._hass?.states || {};
    const pairs = Object.keys(states).filter(eid => this._isCurrencySensor(states[eid])).sort().map(eid => {
      const name = (states[eid].attributes || {}).friendly_name;
      return [eid, name ? `${name} (${eid})` : eid];
    });
    const usable = !saved || this._isCurrencySensor(states[saved]);
    if (saved && !pairs.some(([v]) => v === saved)) {
      const name = states[saved] ? ((states[saved].attributes || {}).friendly_name || saved)
        : this._t("{entity} (not found)", { entity: saved });
      pairs.unshift([saved, name]);
    }
    const options = this._optSelect([["", this._tx("Use Nova's estimate")], ...pairs], saved);
    return `<div class="cfg-row">
            <label>${label}</label>
            <select class="cfg-field" data-cfg-key="${key}">${options}</select>
          </div>${usable ? "" : `
          <div class="stub-body diag-warn">${this._tHtml("Nova can't use this sensor as a cost, so it uses its own estimate.")}</div>`}`;
  }

  _homeMeterLine(e) {
    if (!e.meter) return this._tHtml("No home load sensor found. Pick one below.");
    const meter = this._esc(e.meter);
    return e.meter_source === "picked"
      ? this._tHtml("In use: {meter} (picked in Settings)", { meter })
      : this._tHtml("In use: {meter} (guessed from its name)", { meter });
  }

  // The peak threshold lives in nova/energy's status (peak_watts), not in
  // the panel config, so the field shows it in kW from the last fetch.
  _energyPeakKw(e) {
    const w = Number(e?.peak_watts);
    return Number.isFinite(w) && w > 0 ? String(w / 1000) : "";
  }

  async _fetchEnergyStatus() {
    if (!this._hass) return;
    try {
      this._energy = await this._hass.callWS({ type: "nova/energy", action: "status" });
    } catch (_) { this._energy = { error: true }; }
    this._renderEnergyStatus();
  }

  _energyStatusHtml() {
    const e = this._energy || {};
    if (e.error) {
      return `<div class="stub-body">Couldn't load energy data — restart Home Assistant after updating.</div>`;
    }
    const draw = e.kw == null
      ? `<span class="diag-off">NO METER</span>`
      : `<span class="${e.over_peak ? "diag-warn" : "diag-ok"}">${e.over_peak ? this._tHtml("{kw} kW · OVER PEAK", { kw: e.kw }) : `${e.kw} kW`}</span>`;
    // Fixed labels, so each one is a whole string the translations can match.
    const agencyLabels = { advisory: "Tell me only", opt_in: "Ask first", autonomous: "Do it" };
    const agencyChips = Object.keys(agencyLabels).map(a =>
      `<button class="mode-chip ${a === e.configured_agency ? "mode-chip-on" : ""}" data-agency="${a}">${agencyLabels[a]}</button>`).join("");
    const advice = (e.advice || []).map(a => `<div class="stub-body">${this._esc(a)}</div>`).join("");
    return `
      <div class="cfg-row"><label>Current draw</label>${draw}</div>
      <div class="stub-body" id="energyMeterInUse">${this._homeMeterLine(e)}</div>
      <div class="mode-grid" id="newEnergyAgency">${agencyChips}</div>
      ${advice}`;
  }

  // The energy devices (energy control): what each picker offers. "" lets
  // Nova find it; a saved pick that is gone stays listed, marked not found.
  _energyDeviceOptions(kind, selected) {
    const states = this._hass?.states || {};
    const fits = {
      ev_charger: eid => eid.startsWith("number.")
        && ((states[eid].attributes || {}).unit_of_measurement || "") === "A",
      hot_water: eid => /^(water_heater|switch|climate)\./.test(eid),
      heat_pump: eid => eid.startsWith("climate."),
      ev_switch: eid => eid.startsWith("switch."),
      ev_plugged: eid => eid.startsWith("binary_sensor."),
    }[kind];
    const pairs = Object.keys(states).filter(fits).sort().map(eid => {
      const name = (states[eid].attributes || {}).friendly_name;
      return [eid, name ? `${name} (${eid})` : eid];
    });
    if (selected && !pairs.some(([v]) => v === selected)) {
      pairs.unshift([selected, states[selected] ? selected : this._t("{entity} (not found)", { entity: selected })]);
    }
    return [["", this._tx("Find it for me")], ...pairs];
  }

  _energyDeviceNow(d) {
    if (d.now === "refused") return `<div class="stub-body diag-warn">${this._tHtml("Refused: it shares a device with a camera, alarm, lock or siren.")}</div>`;
    if (d.now === "missing") {
      return `<div class="stub-body">${d.reason === "several fit: pick one"
        ? this._tHtml("Several fit, so Nova won't guess. Pick one above.")
        : this._tHtml("None found. Pick one above if you have one.")}</div>`;
    }
    const entity = this._esc(d.entity_id);
    const using = d.source === "picked"
      ? this._tHtml("In use: {entity} (picked)", { entity })
      : this._tHtml("In use: {entity} (found)", { entity });
    const now = {
      held: this._tHtml("Eased by Nova until the peak passes."),
      sun_running: this._tHtml("Running on spare sun."),
      sun_waiting: this._tHtml("Run on spare sun: Nova starts it when the spare sun covers what it draws."),
      ev_charging: this._tHtml("Charging the car for its mode."),
      ev_waiting: this._tHtml("Waiting: Nova charges the car when its mode says so."),
      ready: this._tHtml("Peak only: Nova eases it when the house goes over the peak."),
      off: this._tHtml("Off: Nova never touches it."),
    }[d.now] || "";
    return `<div class="stub-body">${using}</div><div class="stub-body">${now}</div>`;
  }

  _energyDevicesHtml() {
    const e = this._energy || {};
    if (e.error || !Array.isArray(e.devices)) return `<div class="stub-body">${this._tHtml("Couldn't load the energy devices.")}</div>`;
    const cfg = this._data()?.config || {};
    const keys = { ev_charger: "energy_ev_current_entity", hot_water: "energy_hot_water_entity", heat_pump: "energy_heat_pump_entity" };
    const names = { ev_charger: "Car charger", hot_water: "Hot water", heat_pump: "Heat pump" };
    return e.devices.filter(d => keys[d.kind]).map(d => {
      const key = keys[d.kind];
      const saved = cfg[key] || "";
      const sunKind = d.kind === "hot_water" || d.kind === "heat_pump";
      const modes = [["off", "Off"], ["peak", "Peak only"]].concat(sunKind
        ? [["sun", "Run on spare sun"], ["sun_battery", "Run on spare sun, battery may help"]]
        : [["ev_sun", "Sun"], ["ev_cheap", "Sun + cheap hours"], ["ev_now", "Now"]]);
      const chips = modes.map(([mode, label]) =>
        `<button class="mode-chip ${d.mode === mode ? "mode-chip-on" : ""}" data-device-kind="${d.kind}" data-device-mode="${mode}">${label}</button>`).join("");
      const num = (label, k, fallback, min, max, step) => `
          <div class="cfg-row">
            <label>${label}</label>
            <input class="cfg-field cfg-num" type="number" data-cfg-key="${k}" min="${min}" max="${max}" step="${step}" value="${this._esc(String(cfg[k] ?? fallback))}">
          </div>`;
      const pick = (label, k, kind) => `
          <div class="cfg-row">
            <label>${label}</label>
            <select class="cfg-field" data-cfg-key="${k}">${this._optSelect(this._energyDeviceOptions(kind, cfg[k] || ""), cfg[k] || "")}</select>
          </div>`;
      // Every setting is on the page: the charger's switch and plug sensor,
      // the hot water floor, the heat pump's step and floor.
      const sel = (label, k, options) => `
          <div class="cfg-row">
            <label>${label}</label>
            <select class="cfg-field" data-cfg-key="${k}">${this._optSelect(options, cfg[k] || options[0][0])}</select>
          </div>`;
      const sunRows = !sunKind ? "" : (d.kind === "hot_water"
        ? num("Sun target (°C)", "energy_hot_water_sun_c", 60, 40, 75, 1)
        : num("Sun ceiling (°C)", "energy_heat_pump_sun_max_c", 23, 16, 28, 0.5))
        + num("Run at least (hours a day)", `energy_${d.kind}_run_min_h`, 0, 0, 24, 0.5)
        + num("Run at most (hours a day, 0 for no limit)", `energy_${d.kind}_run_max_h`, 0, 0, 24, 0.5)
        + sel("Finish overnight from", `energy_${d.kind}_overnight`,
          [["off", this._tx("Off")], ["cheap", this._tx("Cheap hours")], ["battery", this._tx("Battery")]]);
      const helpOn = cfg.energy_ev_battery_help !== false && cfg.energy_ev_battery_help !== "false";
      const carRows = `
          <div class="cfg-row">
            <label>Charge by</label>
            <input class="cfg-field" type="time" data-cfg-key="energy_ev_charge_by" value="${this._esc(String(cfg.energy_ev_charge_by || "07:00"))}">
          </div>
          <div class="cfg-row">
            <label>Battery may help the car</label>
            <button class="toggle-btn ${helpOn ? "on" : "off"}" data-cfg-key="energy_ev_battery_help" data-cfg-val="${helpOn ? "false" : "true"}">${helpOn ? "ON" : "OFF"}</button>
          </div>`;
      const coldRow = {
        ev_charger: pick("On/off switch", "energy_ev_switch_entity", "ev_switch")
          + pick("Plugged-in sensor", "energy_ev_plugged_entity", "ev_plugged")
          + num("At least (kWh this plug-in, 0 for none)", "energy_ev_at_least_kwh", 0, 0, 200, 1)
          + num("Up to (kWh this plug-in, 0 for no limit)", "energy_ev_up_to_kwh", 0, 0, 200, 1)
          + carRows
          + num("Lowest current (A)", "energy_ev_min_a", 6, 0, 16, 1)
          + num("Highest current (A, 0 for the charger's own)", "energy_ev_max_a", 0, 0, 80, 1),
        hot_water: num("Never colder than (°C)", "energy_hot_water_min_c", 48, 30, 75, 1),
        heat_pump: num("Lower by (°C)", "energy_heat_pump_step_c", 2, 0.5, 5, 0.5)
          + num("Never lower than (°C)", "energy_heat_pump_floor_c", 16, 10, 25, 0.5),
      }[d.kind] || "";
      return `
        <div class="energy-device" data-device-kind="${d.kind}">
          <div class="mode-bind-head">${names[d.kind]}</div>
          <div class="cfg-row">
            <label>Device</label>
            <select class="cfg-field" data-cfg-key="${key}">${this._optSelect(this._energyDeviceOptions(d.kind, saved), saved)}</select>
          </div>
          <div class="mode-grid">${chips}</div>
          ${this._energyDeviceNow(d)}${coldRow}${sunRows}
        </div>`;
    }).join("");
  }

  // The spare sun priority list: the saved order (a JSON setting may come
  // back as text), the battery row only when the Energy dashboard has one.
  _energySunOrder() {
    let order = (this._data()?.config || {}).energy_sun_order;
    if (typeof order === "string") { try { order = JSON.parse(order); } catch (_) { order = null; } }
    const known = ["battery", "hot_water", "heat_pump"];
    const out = (Array.isArray(order) ? order : known).filter(k => known.includes(k));
    known.forEach(k => { if (!out.includes(k)) out.push(k); });
    const b = this._flow?.battery;
    const noBattery = this._flow?.configured && b && b.w == null && b.pct == null;
    return noBattery ? out.filter(k => k !== "battery") : out;
  }

  _energySunOrderHtml() {
    const cfg = this._data()?.config || {};
    const names = { battery: "Battery", hot_water: "Hot water", heat_pump: "Heat pump" };
    const order = this._energySunOrder();
    const rows = order.map((k, i) => {
      const name = this._tx(names[k]);
      return `
        <div class="cfg-row sun-order-row" data-sun-kind="${k}">
          <span class="sun-order-name">${i + 1}. ${this._esc(name)}</span>
          <span class="sun-order-moves">
            <button class="btn" data-sun-move="up" aria-label="${this._esc(this._t("Move {name} up", { name }))}" ${i === 0 ? "disabled" : ""}>↑</button>
            <button class="btn" data-sun-move="down" aria-label="${this._esc(this._t("Move {name} down", { name }))}" ${i === order.length - 1 ? "disabled" : ""}>↓</button>
          </span>
        </div>`;
    }).join("");
    return `${rows}
        <div class="cfg-row">
          <label>Battery helps only above (%)</label>
          <input class="cfg-field cfg-num" type="number" data-cfg-key="energy_battery_buffer_pct" min="0" max="100" step="5" value="${this._esc(String(cfg.energy_battery_buffer_pct ?? 50))}">
        </div>
        <div class="cfg-row">
          <label>Spare sun before the battery helps (W)</label>
          <input class="cfg-field cfg-num" type="number" data-cfg-key="energy_battery_help_gate_w" min="0" max="10000" step="100" value="${this._esc(String(cfg.energy_battery_help_gate_w ?? 1200))}">
        </div>
        <div class="cfg-row">
          <label>Battery fills first below (%)</label>
          <input class="cfg-field cfg-num" type="number" data-cfg-key="energy_battery_floor_pct" min="0" max="100" step="5" value="${this._esc(String(cfg.energy_battery_floor_pct ?? 30))}">
        </div>`;
  }

  // The home battery: Off or Follow the outlook, its mode select (found or
  // picked) and which of its options means Normal, Charge from the grid
  // and Hold. Every setting is on the page.
  _homeBatteryHtml() {
    const cfg = this._data()?.config || {};
    const b = (this._energy || {}).battery || {};
    const states = this._hass?.states || {};
    const mode = cfg.energy_battery_mode || b.mode || "off";
    const chips = [["off", "Off"], ["outlook", "Follow the outlook"]].map(([m, label]) =>
      `<button class="mode-chip ${mode === m ? "mode-chip-on" : ""}" data-battery-mode="${m}">${label}</button>`).join("");
    const picked = cfg.energy_battery_select_entity || "";
    const selects = Object.keys(states).filter(e => e.startsWith("select.")).sort()
      .map(e => [e, (states[e].attributes || {}).friendly_name ? `${states[e].attributes.friendly_name} (${e})` : e]);
    if (picked && !selects.some(([v]) => v === picked)) selects.unshift([picked, this._t("{entity} (not found)", { entity: picked })]);
    const using = picked || b.entity_id || "";
    const options = ((states[using] || {}).attributes || {}).options || [];
    const opt = (label, key) => {
      const saved = cfg[key] || "";
      const list = [["", this._tx("Not set")]].concat(options.map(o => [o, o]));
      if (saved && !options.includes(saved)) list.push([saved, this._t("{entity} (not found)", { entity: saved })]);
      return `
        <div class="cfg-row">
          <label>${label}</label>
          <select class="cfg-field" data-cfg-key="${key}">${this._optSelect(list, saved)}</select>
        </div>`;
    };
    const now = {
      off: this._tHtml("Off: Nova never touches the battery."),
      missing: this._tHtml("No battery mode select found. Pick one above."),
      normal: this._tHtml("Following the outlook: nothing planned now."),
      charge: this._tHtml("Charging from the grid in the cheap window."),
      hold: this._tHtml("Holding the charge for the expensive hours."),
    }[b.now] || "";
    const found = using ? `<div class="stub-body">${picked
      ? this._tHtml("In use: {entity} (picked)", { entity: this._esc(using) })
      : this._tHtml("In use: {entity} (found)", { entity: this._esc(using) })}</div>` : "";
    return `
        <div class="mode-grid">${chips}</div>
        <div class="cfg-row">
          <label>Battery mode control</label>
          <select class="cfg-field" data-cfg-key="energy_battery_select_entity">${this._optSelect([["", this._tx("Find it for me")]].concat(selects), picked)}</select>
        </div>
        ${found}
        ${opt("Normal option", "energy_battery_option_normal")}
        ${opt("Charge from the grid option", "energy_battery_option_charge")}
        ${opt("Hold option", "energy_battery_option_hold")}
        <div class="stub-body">${now}</div>`;
  }

  _renderHomeBattery() {
    const box = this.shadowRoot?.getElementById("energyBattery");
    if (!box || !this._energy) return;
    this._setHtml(box, this._homeBatteryHtml());
    this._localizeDOM(box);
    box.querySelectorAll(".mode-chip[data-battery-mode]").forEach(btn => {
      btn.addEventListener("click", () => this._saveSetting("energy_battery_mode", btn.getAttribute("data-battery-mode")));
    });
    box.querySelectorAll("select.cfg-field[data-cfg-key]").forEach(sel => {
      sel.addEventListener("change", () => this._saveSetting(sel.getAttribute("data-cfg-key"), sel.value));
    });
  }

  _renderEnergySunOrder() {
    const box = this.shadowRoot?.getElementById("energySunOrder");
    if (!box) return;
    this._setHtml(box, this._energySunOrderHtml());
    this._localizeDOM(box);
    box.querySelectorAll("button[data-sun-move]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const kind = btn.closest("[data-sun-kind]")?.getAttribute("data-sun-kind");
        let order = (this._data()?.config || {}).energy_sun_order;
        if (typeof order === "string") { try { order = JSON.parse(order); } catch (_) { order = null; } }
        const full = ["battery", "hot_water", "heat_pump"];
        const list = (Array.isArray(order) ? order : full).filter(k => full.includes(k));
        full.forEach(k => { if (!list.includes(k)) list.push(k); });
        const shown = this._energySunOrder();
        const i = shown.indexOf(kind);
        const other = shown[btn.getAttribute("data-sun-move") === "up" ? i - 1 : i + 1];
        if (!kind || !other) return;
        const a = list.indexOf(kind), b = list.indexOf(other);
        [list[a], list[b]] = [list[b], list[a]];
        await this._saveSetting("energy_sun_order", JSON.stringify(list));
      });
    });
    box.querySelectorAll("input.cfg-field[data-cfg-key]").forEach(inp => {
      inp.addEventListener("change", async () => {
        await this._saveSetting(inp.getAttribute("data-cfg-key"), inp.value === "" ? null : Number(inp.value));
      });
    });
  }

  // Draws the energy devices card and wires its pickers, mode chips and
  // the hot water field.
  _renderEnergyDevices() {
    const box = this.shadowRoot?.getElementById("energyDevices");
    if (!box || !this._energy) return;
    this._setHtml(box, this._energyDevicesHtml());
    this._localizeDOM(box);
    this._renderEnergySunOrder();
    this._renderHomeBattery();
    box.querySelectorAll("select.cfg-field[data-cfg-key]").forEach(sel => {
      sel.addEventListener("change", async () => {
        await this._saveSetting(sel.getAttribute("data-cfg-key"), sel.value);
        await this._fetchEnergyStatus();
      });
    });
    box.querySelectorAll("input.cfg-field[data-cfg-key]").forEach(inp => {
      inp.addEventListener("change", async () => {
        const value = inp.type === "time" ? inp.value : (inp.value === "" ? null : Number(inp.value));
        await this._saveSetting(inp.getAttribute("data-cfg-key"), value);
      });
    });
    box.querySelectorAll(".toggle-btn[data-cfg-key]").forEach(btn => {
      btn.addEventListener("click", () =>
        this._saveSetting(btn.getAttribute("data-cfg-key"), btn.getAttribute("data-cfg-val") === "true"));
    });
    box.querySelectorAll(".mode-chip[data-device-mode]").forEach(btn => {
      btn.addEventListener("click", async () => {
        if (!this._hass) return;
        try {
          await this._hass.callWS({ type: "nova/energy", action: "set_device_mode",
            kind: btn.getAttribute("data-device-kind"), mode: btn.getAttribute("data-device-mode") });
        } catch (err) {
          this._fail(err, "set the energy device mode");
        }
        await this._fetchEnergyStatus();
      });
    });
  }

  // Redraws only the status box and wires the agency chips inside it.
  _renderEnergyStatus() {
    const root = this.shadowRoot;
    const box = root?.getElementById("energyStatusBody");
    if (!box || !this._energy) return;
    this._setHtml(box, this._energyStatusHtml());
    this._localizeDOM(box);
    box.querySelectorAll("#newEnergyAgency .mode-chip[data-agency]").forEach(btn => {
      btn.addEventListener("click", async () => {
        if (!this._hass) return;
        const agency = btn.getAttribute("data-agency");
        try {
          await this._hass.callWS({ type: "nova/energy", action: "set_agency", agency });
        } catch (err) {
          this._fail(err, "set energy agency");
        }
        await this._fetchEnergyStatus();
      });
    });
    this._renderEnergyDevices();
    // Keep the peak field in step with the latest status, unless it is
    // being edited right now.
    const peak = root.getElementById("energyPeakKw");
    if (peak && root.activeElement !== peak) {
      const kw = this._energyPeakKw(this._energy);
      if (kw) peak.value = kw;
    }
  }

  _wireEnergy() {
    const root = this.shadowRoot;
    root.getElementById("energyRefresh")?.addEventListener("click", () => this._fetchEnergyStatus());
    // Home load sensor (8.85.0): save it, restart the appliance monitor so
    // it watches the new sensor, then show the status from the new pick.
    root.getElementById("energyHomeMeter")?.addEventListener("change", async (ev) => {
      try {
        await this._saveSetting("energy_home_meter_entity", ev.target.value);
        await this._hass.callWS({ type: "nova/reload_appliances" });
      } catch (err) {
        this._fail(err, "save the home load sensor");
      }
      await this._fetchEnergyStatus();
    });
    // The cost fields (8.85.0) save like the Settings tab's selects.
    root.querySelectorAll('select.cfg-field[data-cfg-key^="energy_cost_"]').forEach(sel => {
      sel.addEventListener("change", async () => {
        await this._saveSetting(sel.getAttribute("data-cfg-key"), sel.value);
      });
    });
    // Same autosave as _wireSettings: number inputs save as a Number or null.
    root.querySelectorAll("input.cfg-field[data-cfg-key]").forEach(inp => {
      inp.addEventListener("change", async () => {
        const key = inp.getAttribute("data-cfg-key");
        let value = inp.value;
        if (inp.type === "number") value = (value === "" ? null : Number(value));
        await this._saveSetting(key, value);
      });
    });
    // Shown in kW, saved in watts. Empty or non positive input is ignored
    // and the field goes back to the saved value.
    const peak = root.getElementById("energyPeakKw");
    if (peak) {
      peak.addEventListener("change", async () => {
        const raw = peak.value.trim();
        const kw = Number(raw);
        if (raw === "" || !Number.isFinite(kw) || kw <= 0) {
          peak.value = this._energyPeakKw(this._energy);
          return;
        }
        const watts = Math.round(kw * 1000);
        if (this._energy && !this._energy.error) this._energy.peak_watts = watts;
        await this._saveSetting("energy_peak_watts", watts);
      });
    }
    this._renderSolarPanel();
    if (this._energy) this._renderEnergyStatus();
    this._fetchEnergyStatus();
    if (this._flow) this._renderEnergyFlow();
    if (this._today) this._renderEnergyToday();
    if (this._outlook) this._renderOutlook();
    this._startEnergyFlowPoll();
  }

  // ─── Live readout ─────────────────────────────────────────────────────
  // Flow diagram: House in the centre, Solar upper left, Grid upper right,
  // Battery below. Each line is drawn from its source to the house; data-dir
  // "in" runs the dashes toward the house and "out" reverses the same
  // animation, so a poll never rebuilds a path. Motion, colour and the
  // static midpoint arrow all say the same thing as the node's words.
  _energyFlowSvg() {
    const nodes = {
      solar: { x: 100, y: 84, r: 38, label: "Solar" },
      grid: { x: 540, y: 84, r: 38, label: "Grid" },
      house: { x: 320, y: 150, r: 44, label: "House" },
      battery: { x: 320, y: 300, r: 38, label: "Battery" },
    };
    // Cubic curves from each source to the house: [P0, P1, P2, P3].
    const lines = {
      solar: [[138, 84], [210, 84], [230, 150], [276, 150]],
      grid: [[502, 84], [430, 84], [410, 150], [364, 150]],
      battery: [[320, 262], [320, 240], [320, 216], [320, 194]],
    };
    const icons = {
      solar: '<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
      grid: '<path d="M12 3L7 21M12 3l5 18M8.6 9h6.8M7.4 14h9.2M9.2 9l5.6 5M14.8 9l-5.6 5"/>',
      house: '<path d="M3 11l9-7 9 7M5.5 9.5V20h13V9.5M10 20v-5h4v5"/>',
      battery: '<rect x="3" y="7.5" width="16" height="9" rx="1.5"/><path d="M21 10.5v3M9.5 9.5l-2 3h4l-2 3"/>',
    };
    const flow = (kind) => {
      const [p0, p1, p2, p3] = lines[kind];
      const d = `M${p0[0]} ${p0[1]} C${p1[0]} ${p1[1]} ${p2[0]} ${p2[1]} ${p3[0]} ${p3[1]}`;
      // Midpoint and direction of the curve at t = 0.5, for the arrow.
      const mx = (p0[0] + 3 * p1[0] + 3 * p2[0] + p3[0]) / 8;
      const my = (p0[1] + 3 * p1[1] + 3 * p2[1] + p3[1]) / 8;
      const angle = Math.atan2(p3[1] + p2[1] - p1[1] - p0[1], p3[0] + p2[0] - p1[0] - p0[0]) * 180 / Math.PI;
      return `
            <g class="flow" data-flow="${kind}" data-dir="in" data-state="idle" style="--flow-dur:6s;--flow-w:2">
              <path class="flow-glow" d="${d}"/>
              <path class="flow-line" d="${d}"/>
              <g transform="translate(${mx} ${my}) rotate(${Math.round(angle)})"><polygon class="flow-arrow" points="-6,-5 6,0 -6,5"/></g>
            </g>`;
    };
    const node = (kind) => {
      const n = nodes[kind];
      const side = kind === "battery";
      const tx = side ? n.x + 52 : n.x;
      const anchor = side ? "start" : "middle";
      const ty = kind === "house" ? [66, 96, null]
        : side ? [n.y - 18, n.y + 10, n.y + 36]
        : [n.y + n.r + 28, n.y + n.r + 58, n.y + n.r + 84];
      return `
            <g class="flow-node" data-node="${kind}">
              <circle class="node-ring" cx="${n.x}" cy="${n.y}" r="${n.r}"/>
              <g class="node-icon" transform="translate(${n.x - 16} ${n.y - 16}) scale(1.3333)">${icons[kind]}</g>
              <text class="flow-label" x="${tx}" y="${ty[0]}" text-anchor="${anchor}">${n.label}</text>
              <text class="flow-value" x="${tx}" y="${ty[1]}" text-anchor="${anchor}">—</text>${
                kind === "grid" || kind === "battery"
                  ? `\n              <text class="flow-state" x="${tx}" y="${ty[2]}" text-anchor="${anchor}"></text>` : ""}
            </g>`;
    };
    const b = nodes.battery;
    return `
          <svg class="energy-flow" id="energyFlowSvg" viewBox="0 0 640 360" width="100%" role="img" aria-labelledby="energyFlowTitle energyFlowDesc">
            <title id="energyFlowTitle">Power flow</title>
            <desc id="energyFlowDesc">No reading yet.</desc>${flow("solar")}${flow("grid")}${flow("battery")}
            <circle class="battery-track" cx="${b.x}" cy="${b.y}" r="${b.r + 8}"/>
            <circle class="battery-arc" cx="${b.x}" cy="${b.y}" r="${b.r + 8}" pathLength="100" transform="rotate(-90 ${b.x} ${b.y})" data-pct="none" style="--batt-pct:0"/>${node("solar")}${node("grid")}${node("house")}${node("battery")}
          </svg>`;
  }

  // Watts to animation speed and line width, on one log scale: 50 W or
  // less is the slowest (6 s) and thinnest (2), 8000 W or more the fastest
  // (1.2 s) and thickest (6). Anything else, including no reading, is 50 W.
  _flowLevel(w) {
    const v = Number(w);
    if (!Number.isFinite(v) || v <= 50) return 0;
    if (v >= 8000) return 1;
    return Math.log(v / 50) / Math.log(8000 / 50);
  }

  _flowDuration(w) {
    return Math.round((6 - 4.8 * this._flowLevel(w)) * 100) / 100;
  }

  _flowWidth(w) {
    return Math.round((2 + 4 * this._flowLevel(w)) * 100) / 100;
  }

  // One timer at most: starting always stops the old one first. Leaving the
  // tab, hiding the page and disconnecting stop it. A tick is skipped while
  // a fetch is still in flight.
  _startEnergyFlowPoll() {
    this._stopEnergyFlowPoll();
    if (!this._flowVisListener) {
      this._flowVisListener = () => {
        if (document.visibilityState === "hidden") this._stopEnergyFlowPoll();
        else if (this._shows("energy")) this._startEnergyFlowPoll();
      };
      document.addEventListener("visibilitychange", this._flowVisListener);
    }
    if (!this._shows("energy") || document.visibilityState === "hidden") return;
    this._energyFlowTick();
    this._flowTimer = setInterval(() => this._energyFlowTick(), 5000);
  }

  // One tick of the single Live timer: the status every time, today's
  // totals only when a minute has passed since the last fetch, the outlook
  // only when 5 minutes have (the tab switch resets both, so entering the
  // tab fetches them at once).
  _energyFlowTick() {
    this._fetchEnergyFlow();
    if (Date.now() - (this._todayAt || 0) >= 60000) this._fetchEnergyToday();
    if (Date.now() - (this._outlookAt || 0) >= 300000) this._fetchEnergyOutlook();
  }

  async _fetchEnergyToday() {
    if (!this._hass || this._todayInFlight) return;
    this._todayInFlight = true;
    this._todayAt = Date.now();
    try {
      this._today = await this._hass.callWS({ type: "nova/energy_flow", action: "today" });
    } catch (_) {
      this._today = { error: true };
    } finally {
      this._todayInFlight = false;
    }
    this._renderEnergyToday();
  }

  _energyKwh(v) {
    if (v == null) return "—";
    return `${v < 100 ? Number(v).toFixed(2) : Number(v).toFixed(1)} kWh`;
  }

  // Today and Battery are hidden while Live says the dashboard is not set
  // up or could not be read; Live shows that message.
  _energyLiveNote() {
    const f = this._flow;
    return !!f && (f.error || f.configured === false);
  }

  _renderEnergyToday() {
    const root = this.shadowRoot;
    const panel = root?.getElementById("energyTodayPanel");
    const list = root?.getElementById("energyToday");
    const msg = root?.getElementById("energyTodayMsg");
    const t = this._today;
    if (!panel || !list || !msg || !t) return;
    panel.hidden = this._energyLiveNote() || (t.configured === false && !t.error);
    const note = t.error ? "Couldn't read energy data." : "";
    if (msg.textContent !== note) this._setText(msg, note);
    msg.hidden = !note;
    list.hidden = !!note;
    if (note) return;
    list.querySelectorAll(".energy-tile[data-today]").forEach(tile => {
      const key = tile.getAttribute("data-today");
      const v = t[key];
      const text = key === "self_sufficiency_pct"
        ? (v == null ? "—" : `${Math.round(v)}%`) : this._energyKwh(v);
      const dd = tile.querySelector(".energy-tile-w");
      if (dd && dd.textContent !== text) this._setText(dd, text);
    });
  }

  _energyDuration(min) {
    const h = Math.floor(min / 60);
    const m = min % 60;
    return [h ? `${h} h` : "", m ? `${m} m` : ""].filter(Boolean).join(" ");
  }

  // The Battery panel, in place: tank fill, percentage, state and power,
  // stored energy and the time estimate. Hidden when no battery reads at all.
  _renderEnergyBattery(f) {
    const root = this.shadowRoot;
    const panel = root?.getElementById("energyBatteryPanel");
    const tank = root?.getElementById("batteryTank");
    if (!panel || !tank) return;
    const b = f?.battery || {};
    const none = b.w == null && b.pct == null && !b.state;
    panel.hidden = this._energyLiveNote() || !f || none;
    if (panel.hidden) return;
    const setText = (id, t) => {
      const el = root.getElementById(id);
      if (!el) return;
      if (el.textContent !== t) this._setText(el, t);
      if (el.classList.contains("battery-line")) el.hidden = !t;
    };
    const pct = b.pct != null ? Math.round(b.pct) : null;
    const word = this._energyFlowWord(b.state);
    const power = b.w != null && b.state && b.state !== "idle" ? this._energyFlowWatts(b.w) : "";
    setText("batteryPct", pct != null ? `${pct}%` : "—");
    setText("batteryState", [word, power].filter(Boolean).join(" · "));
    setText("batteryStored", b.stored_kwh != null && b.capacity_kwh != null
      ? this._t("{stored} kWh of {capacity} kWh", {
        stored: Number(b.stored_kwh).toFixed(1), capacity: Number(b.capacity_kwh).toFixed(1) }) : "");
    setText("batteryEta", b.eta_min
      ? this._t(b.eta_to === "full" ? "About {time} to full at this rate" : "About {time} left at this rate",
        { time: this._energyDuration(b.eta_min) }) : "");
    const fill = tank.querySelector(".tank-fill");
    const level = String(pct != null ? Math.max(0, Math.min(100, pct)) : 0);
    if (fill && fill.style.getPropertyValue("--tank-pct") !== level) fill.style.setProperty("--tank-pct", level);
    // Whole sentences for the screen reader; {state} is the backend's own word.
    const active = b.state && b.state !== "idle" && b.w != null;
    const idle = !active && b.state === "idle";
    const label = this._t(pct != null
      ? (active ? "Battery {percent} percent, {state} at {power}." : idle ? "Battery {percent} percent, idle." : "Battery {percent} percent.")
      : (active ? "Battery no reading, {state} at {power}." : idle ? "Battery no reading, idle." : "Battery no reading."),
    { percent: pct, state: b.state, power: active ? this._energyFlowWatts(b.w) : "" });
    if (tank.getAttribute("aria-label") !== label) tank.setAttribute("aria-label", label);   // i18n-ok: built with _t just above
  }

  _stopEnergyFlowPoll() {
    if (this._flowTimer) { clearInterval(this._flowTimer); this._flowTimer = null; }
  }

  async _fetchEnergyFlow() {
    if (!this._hass || this._flowInFlight) return;
    this._flowInFlight = true;
    try {
      this._flow = await this._hass.callWS({ type: "nova/energy_flow", action: "status" });
    } catch (_) {
      this._flow = { error: true };
    } finally {
      this._flowInFlight = false;
    }
    this._renderEnergyFlow();
  }

  _energyFlowWatts(w) {
    if (w == null) return "—";
    return w < 1000 ? `${Math.round(w)} W` : `${(w / 1000).toFixed(2)} kW`;
  }

  _energyFlowWord(state) {
    return this._tx({ charging: "Charging", discharging: "Discharging", importing: "Importing",
      exporting: "Exporting", idle: "Idle" }[state] || "");
  }

  // Changes only the text of the existing tile nodes, never the nodes.
  _renderEnergyFlow() {
    const root = this.shadowRoot;
    const list = root?.getElementById("energyLive");
    const msg = root?.getElementById("energyLiveMsg");
    const diagram = root?.getElementById("energyDiagram");
    if (!list || !msg || !this._flow) return;
    const f = this._flow;
    const note = f.error ? "Couldn't read energy data."
      : f.configured === false ? "Set up solar, battery or grid in Home Assistant's Energy dashboard."
      : "";
    if (msg.textContent !== note) this._setText(msg, note);
    msg.hidden = !note;
    list.hidden = !!note;
    if (diagram) diagram.hidden = !!note;
    this._renderEnergyBattery(f);
    this._renderEnergyToday();
    if (note) return;
    this._renderEnergyDiagram(f);
    const pct = f.battery?.pct;
    const values = {
      solar: [f.solar?.w, ""],
      house: [f.house?.w, ""],
      battery: [f.battery?.w, [this._energyFlowWord(f.battery?.state), pct != null ? `${Math.round(pct)}%` : ""].filter(Boolean).join(" · ")],
      grid: [f.grid?.w, this._energyFlowWord(f.grid?.state)],
    };
    Object.entries(values).forEach(([kind, [w, state]]) => {
      const tile = list.querySelector(`.energy-tile[data-flow="${kind}"]`);
      if (!tile) return;
      const wEl = tile.querySelector(".energy-tile-w");
      const stEl = tile.querySelector(".energy-tile-state");
      const wText = this._energyFlowWatts(w);
      if (wEl && wEl.textContent !== wText) this._setText(wEl, wText);
      if (stEl && stEl.textContent !== state) this._setText(stEl, state);
    });
    this._announceEnergyFlow(f);
  }

  // Updates the diagram in place: text, data-dir, data-state, the two CSS
  // variables and the battery arc. Never rebuilds the SVG, which would
  // restart every animation.
  _renderEnergyDiagram(f) {
    const svg = this.shadowRoot?.getElementById("energyFlowSvg");
    if (!svg) return;
    const setText = (el, t) => { if (el && el.textContent !== t) this._setText(el, t); };
    const setData = (el, k, v) => { if (el && el.getAttribute(k) !== v) el.setAttribute(k, v); };
    const setVar = (el, k, v) => { if (el && el.style.getPropertyValue(k) !== v) el.style.setProperty(k, v); };
    const pct = f.battery?.pct;
    const pctText = pct != null ? `${Math.round(pct)}%` : "";
    const lines = {
      solar: { w: f.solar?.w, state: f.solar?.w != null && f.solar.w >= 20 ? "producing" : "idle", dir: "in" },
      grid: { w: f.grid?.w, state: f.grid?.state || "idle", dir: f.grid?.state === "exporting" ? "out" : "in" },
      battery: { w: f.battery?.w, state: f.battery?.state || "idle", dir: f.battery?.state === "charging" ? "out" : "in" },
    };
    Object.entries(lines).forEach(([kind, l]) => {
      const g = svg.querySelector(`.flow[data-flow="${kind}"]`);
      const idle = l.w == null || l.w < 20 || l.state === "idle";
      setData(g, "data-state", idle ? "idle" : l.state);
      setData(g, "data-dir", l.dir);
      setVar(g, "--flow-dur", `${this._flowDuration(idle ? 0 : l.w)}s`);
      setVar(g, "--flow-w", String(this._flowWidth(idle ? 0 : l.w)));
    });
    const node = (kind) => svg.querySelector(`.flow-node[data-node="${kind}"]`);
    ["solar", "grid", "house", "battery"].forEach(kind => {
      setText(node(kind)?.querySelector(".flow-value"), this._energyFlowWatts(f[kind]?.w));
    });
    setText(node("grid")?.querySelector(".flow-state"), this._energyFlowWord(f.grid?.state));
    setText(node("battery")?.querySelector(".flow-state"),
      [this._energyFlowWord(f.battery?.state), pctText].filter(Boolean).join(" · "));
    const arc = svg.querySelector(".battery-arc");
    setData(arc, "data-pct", pct != null ? String(Math.round(pct)) : "none");
    setVar(arc, "--batt-pct", String(pct != null ? Math.max(0, Math.min(100, pct)) : 0));
    setText(svg.querySelector("#energyFlowDesc"), this._energyFlowSentence(f));
  }

  // The diagram as one plain sentence, for the SVG's desc.
  _energyFlowSentence(f) {
    const say = (w) => w == null ? "no reading"
      : w < 1000 ? `${Math.round(w)} W` : `${(Math.round(w / 100) / 10).toFixed(1)} kW`;
    const pct = f.battery?.pct;
    const bs = f.battery?.state;
    let battery = f.battery?.w == null ? "Battery no reading"
      : bs === "idle" || !bs ? "Battery idle" : `Battery ${bs} at ${say(f.battery.w)}`;
    if (pct != null) battery += `, ${Math.round(pct)} percent`;
    const gs = f.grid?.state;
    const grid = f.grid?.w == null ? "Grid no reading"
      : gs === "idle" || !gs ? "Grid idle" : `Grid ${gs} ${say(f.grid.w)}`;
    return `Solar ${say(f.solar?.w)}. House ${say(f.house?.w)}. ${battery}. ${grid}.`;
  }

  // Speaks only a real change of battery or grid state, never the first
  // load, and the same change at most once a minute.
  _announceEnergyFlow(f) {
    const cur = { battery: f.battery?.state || null, grid: f.grid?.state || null };
    const prev = this._flowPrevStates;
    this._flowPrevStates = cur;
    if (!prev) return;
    if (!this._flowAnnounced) this._flowAnnounced = {};
    const now = Date.now();
    const lines = [];
    ["battery", "grid"].forEach(kind => {
      if (!cur[kind] || !prev[kind] || cur[kind] === prev[kind]) return;
      const key = `${kind}:${prev[kind]}>${cur[kind]}`;
      if (now - (this._flowAnnounced[key] || 0) < 60000) return;
      this._flowAnnounced[key] = now;
      // Whole sentences, so a translation never has to join two words.
      const sentence = {
        battery: { charging: "Battery charging.", discharging: "Battery discharging.",
          importing: "Battery importing.", exporting: "Battery exporting.", idle: "Battery idle." },
        grid: { charging: "Grid charging.", discharging: "Grid discharging.",
          importing: "Grid importing.", exporting: "Grid exporting.", idle: "Grid idle." },
      }[kind][cur[kind]];
      lines.push(sentence ? this._tx(sentence)
        : `${kind === "battery" ? "Battery" : "Grid"} ${this._energyFlowWord(cur[kind]).toLowerCase()}.`);
    });
    const region = this.shadowRoot?.getElementById("energyLiveAnnounce");
    if (region && lines.length) this._setText(region, lines.join(" "));
  }

  // ─── Outlook ──────────────────────────────────────────────────────────
  // The next 36 hours from nova/energy_outlook: price bands, the adjusted
  // solar forecast and the planned battery level, then the advice. The SVG
  // only draws shapes and stretches to the panel's width; every word sits in
  // HTML beside it so text keeps its size on a phone. The rates key under
  // the strip prints each price with its times, so colour is never the only
  // signal. Updated in place, never by _render().

  async _fetchEnergyOutlook() {
    if (!this._hass || this._outlookInFlight) return;
    this._outlookInFlight = true;
    this._outlookAt = Date.now();
    try {
      this._outlook = await this._hass.callWS({ type: "nova/energy_outlook" });
    } catch (_) {
      this._outlook = { error: true, configured: true };
    } finally {
      this._outlookInFlight = false;
    }
    this._renderOutlook();
  }

  // Money in the household's currency through the browser's own locale
  // formatting; a plain number with the code if the currency is unknown.
  _energyMoney(v, currency, digits = 2) {
    if (v == null || !Number.isFinite(Number(v))) return "";
    const n = Number(v);
    if (currency) {
      try {
        return new Intl.NumberFormat(this._resolveUiLang(), {
          style: "currency", currency, minimumFractionDigits: digits, maximumFractionDigits: digits,
        }).format(n);
      } catch (_) { /* unknown code: fall through */ }
    }
    return `${n.toFixed(digits)}${currency ? ` ${currency}` : ""}`;
  }

  // "HH:MM" from the backend's ISO time, which is already in Home
  // Assistant's time zone (the browser's may differ).
  _outlookTime(iso) {
    return typeof iso === "string" && iso.length >= 16 ? iso.slice(11, 16) : "";
  }

  _outlookSetText(el, t) {
    if (el && el.textContent !== t) this._setText(el, t);
  }

  _outlookSetHtml(el, html) {
    if (el && el._novaHtml !== html) { this._setHtml(el, html); el._novaHtml = html; }
  }

  _renderOutlook() {
    const root = this.shadowRoot;
    const panel = root?.getElementById("energyOutlookPanel");
    const o = this._outlook;
    if (!panel || !o) return;
    panel.hidden = o.configured === false && !o.error;
    if (panel.hidden) return;
    const msg = root.getElementById("outlookMsg");
    const wrap = root.getElementById("outlookStripWrap");
    const adviceEl = root.getElementById("outlookAdvice");
    const windowEl = root.getElementById("outlookWindow");
    const learnedEl = root.getElementById("outlookLearned");
    const note = o.error ? "Couldn't read energy data." : (o.messages || []).join(" ");
    this._outlookSetText(msg, note);
    if (msg) msg.hidden = !note;
    this._outlookSetText(root.getElementById("outlookUpdated"),
      o.updated_at ? this._t("Updated {time}", { time: this._outlookTime(o.updated_at) }) : "");

    const points = o.error ? [] : (o.points || []);
    const bands = o.error ? [] : (o.bands || []);
    if (wrap) wrap.hidden = !points.length && !bands.length;
    if (wrap && !wrap.hidden) this._renderOutlookStrip(o, points, bands);

    let adviceHtml = "";
    if (points.length) {
      adviceHtml = (o.advice || []).map(a => `
            <li class="outlook-item" data-kind="${this._esc(a.kind || "")}">
              <div class="outlook-item-title">${this._esc(a.title || "")}</div>
              <div class="stub-body">${this._esc(a.message || "")}</div>${
                a.saving != null ? `\n              <div class="outlook-saving">${this._tHtml("Saves about {amount}", { amount: this._esc(this._energyMoney(a.saving, o.currency)) })}</div>` : ""}
            </li>`).join("") || `<li class="outlook-calm stub-body">Nothing to change right now.</li>`;
    }
    this._outlookSetHtml(adviceEl, adviceHtml);
    if (adviceEl) adviceEl.hidden = !adviceHtml;

    const bw = o.error ? null : o.best_window;
    const bwText = bw ? this._t("Best time for a big appliance: {start} to {end} ({reason})",
      { start: this._outlookTime(bw.start), end: this._outlookTime(bw.end), reason: this._tx(bw.reason) }) : "";
    this._outlookSetText(windowEl, bwText);
    if (windowEl) windowEl.hidden = !bwText;

    const learnedText = o.error ? "" : this._outlookLearned(o.learned || {});
    this._outlookSetText(learnedEl, learnedText);
    if (learnedEl) learnedEl.hidden = !learnedText;
  }

  _outlookLearned(l) {
    const parts = [];
    if (l.tariff_days) parts.push(`Tariff from ${l.tariff_days} days`);
    if (l.load_days) parts.push(`usage from ${l.load_days} days`);
    if (l.forecast_shape && l.forecast_shape !== "none" && l.forecast_factor != null) {
      parts.push(`forecast adjusted by ${Number(l.forecast_factor).toFixed(2)}${
        l.factor_source === "default" ? " (a cautious default until it has more days)" : ""}`);
    }
    if (!parts.length) return "";
    const first = parts.join(", ");
    let text = `${first[0].toUpperCase()}${first.slice(1)}.`;
    if (l.forecast_shape === "estimated") text += " Hourly sun is estimated from the daily forecast.";
    return text;
  }

  // Shapes in the SVG (36 hours across 360 units, plot above, bands below),
  // words in HTML positioned by percentage of the same 36 hours.
  _renderOutlookStrip(o, points, bands) {
    const root = this.shadowRoot;
    const svg = root.getElementById("outlookSvg");
    if (!svg) return;
    const H = 3600000;
    const span = 36;
    const t0 = points.length ? Date.parse(points[0].t) : Math.floor(Date.now() / H) * H;
    const hoursAt = (iso) => (Date.parse(iso) - t0) / H;
    const clamp = (v) => Math.max(0, Math.min(span, v));
    const pct = (h) => `${(clamp(h) / span * 100).toFixed(2)}%`;
    const PLOT_TOP = 6, PLOT_BOTTOM = 70, BAND_TOP = 74;

    const maxSolar = Math.max(0.5, ...points.map(p => Number(p.solar_kwh) || 0));
    const sy = (v) => (PLOT_BOTTOM - (Number(v) || 0) / maxSolar * (PLOT_BOTTOM - PLOT_TOP)).toFixed(1);
    const solarD = points.length
      ? `M0 ${PLOT_BOTTOM} ` + points.map((p, i) => `L${i * 10 + 5} ${sy(p.solar_kwh)}`).join(" ") + ` L${points.length * 10} ${PLOT_BOTTOM} Z`
      : "";
    const solarPath = svg.querySelector(".outlook-solar");
    if (solarPath && solarPath.getAttribute("d") !== solarD) solarPath.setAttribute("d", solarD);

    const socY = (v) => (PLOT_BOTTOM - Math.max(0, Math.min(100, v)) / 100 * (PLOT_BOTTOM - PLOT_TOP)).toFixed(1);
    const soc = points.filter(p => p.soc_pct != null).length === points.length && points.length
      ? points.map((p, i) => `${(i + 1) * 10},${socY(p.soc_pct)}`).join(" ") : "";
    const socLine = svg.querySelector(".outlook-soc");
    if (socLine && socLine.getAttribute("points") !== soc) socLine.setAttribute("points", soc);

    const now = svg.querySelector(".outlook-now");
    const nowX = (clamp((Date.now() - t0) / H) * 10).toFixed(1);
    if (now && now.getAttribute("x1") !== nowX) { now.setAttribute("x1", nowX); now.setAttribute("x2", nowX); }

    const shown = bands.map(b => ({ ...b, h1: clamp(hoursAt(b.start)), h2: clamp(hoursAt(b.end)) }))
      .filter(b => b.h2 > b.h1);
    this._outlookSetHtml(svg.querySelector(".outlook-bands"), shown.map(b =>
      `<rect class="outlook-band" data-label="${this._esc(b.label)}" x="${(b.h1 * 10).toFixed(1)}" y="${BAND_TOP}" width="${((b.h2 - b.h1) * 10).toFixed(1)}" height="${100 - BAND_TOP}"/>`).join(""));
    // A price inside a band only where three hours or more give it room;
    // the rates key below always has every price.
    this._outlookSetHtml(root.querySelector(".outlook-band-labels"), shown.filter(b => b.h2 - b.h1 >= 3).map(b =>
      `<span class="outlook-band-label" style="left:${pct(b.h1)};width:${pct(b.h2 - b.h1)}"><b>${this._esc(this._energyMoney(b.price, o.currency))}</b> ${this._esc(this._outlookTime(b.start))}</span>`).join(""));

    const ticks = [];
    for (let h = 0; h <= span; h++) {
      const iso = points[h]?.t;
      if (iso && Number(iso.slice(11, 13)) % 6 === 0) ticks.push([h, this._outlookTime(iso)]);
    }
    this._outlookSetHtml(root.querySelector(".outlook-ticks"), ticks.map(([h, t]) =>
      `<span${h === 0 ? ' class="tick-start"' : ""} style="left:${pct(h)}">${t}</span>`).join("") + `<span class="tick-now" style="left:${pct((Date.now() - t0) / H)}">Now</span>`);

    // Rates key: one row per price, cheapest first, each with its times
    // (a time range repeated tomorrow is listed once).
    const byPrice = new Map();
    shown.forEach(b => {
      const k = String(b.price);
      if (!byPrice.has(k)) byPrice.set(k, { price: b.price, label: b.label, times: [] });
      const range = `${this._outlookTime(b.start)} to ${this._outlookTime(b.end)}`;
      const row = byPrice.get(k);
      if (!row.times.includes(range)) row.times.push(range);
    });
    const rates = [...byPrice.values()].sort((a, b) => a.price - b.price);
    this._outlookSetHtml(root.getElementById("outlookRates"), rates.map(r => `
              <div class="outlook-rate" data-label="${this._esc(r.label)}"><dt><i class="rate-swatch"></i>${this._esc(this._energyMoney(r.price, o.currency))} ${this._esc(r.label)}</dt><dd>${this._esc(r.times.join(", "))}</dd></div>`).join(""));

    this._outlookSetText(svg.querySelector("#outlookDesc"), this._outlookSentence(o, points, rates));
  }

  // The strip in words, for the SVG's desc.
  _outlookSentence(o, points, rates) {
    const out = [];
    const cheap = rates[0];
    if (cheap && rates.length > 1) {
      out.push(`Cheapest rate ${cheap.times[0]} at ${this._energyMoney(cheap.price, o.currency)}.`);
      const dear = rates[rates.length - 1];
      out.push(`Dearest rate ${dear.times[0]} at ${this._energyMoney(dear.price, o.currency)}.`);
    } else if (cheap) {
      out.push(`One rate all day at ${this._energyMoney(cheap.price, o.currency)}.`);
    }
    const sun = points.reduce((sum, p) => sum + (Number(p.solar_kwh) || 0), 0);
    if (points.length) out.push(`About ${sun.toFixed(1)} kWh of sun expected over the next 36 hours.`);
    const withSoc = points.filter(p => p.soc_pct != null);
    if (withSoc.length) {
      // soc_pct is the level at the end of its hour.
      const low = withSoc.reduce((a, b) => (b.soc_pct < a.soc_pct ? b : a));
      const hhmm = `${String((Number(low.t.slice(11, 13)) + 1) % 24).padStart(2, "0")}:00`;
      out.push(`Battery expected to reach its lowest, ${Math.round(low.soc_pct)} percent, at ${hhmm}.`);
    }
    return out.join(" ") || "No outlook yet.";
  }
