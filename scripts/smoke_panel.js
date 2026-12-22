/**
 * Behavioral smoke test for the combined Nova panel (nova-panel).
 *
 * node --check only validates syntax — it can't catch an orphaned stylesheet, a
 * data-contract mismatch, or a camera module that never renders. This renders the
 * real component under jsdom with a realistic nova/get_panel_data payload and
 * asserts the dashboard actually draws: styles, the settings cards, AND the folded-in
 * Camera Watch (live feed + chips from config.cameras + auto-selected stream).
 *
 * Run:  npm install jsdom --no-save && NODE_PATH=node_modules node scripts/smoke_panel.js
 */
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");
// 9.0.0: the ten tabs became eight places. Checks written for a tab open
// the place that now shows it; Diagnostics is Setup's Health section.
const TAB_PLACE = { dashboard: "home", intrusion: "security", faces: "security", suggestions: "needs",
  memory: "knowledge", logs: "activity", settings: "setup", diagnostics: "setup", energy: "energy", chat: "chat" };
const toPlace = (el, tab) => {
  if (tab === "intrusion_log") { el._logView = "intrusion"; return "activity"; }
  if (tab === "diagnostics") el._settingsSection = "health";
  else if (tab === "settings" && el._settingsSection === "health") el._settingsSection = "general";
  return TAB_PLACE[tab] || tab;
};

const COMPONENT = path.resolve(__dirname, "..", "custom_components", "nova", "frontend", "nova-panel.js");
const dom = new JSDOM("<!DOCTYPE html><body></body>", { url: "http://localhost/", pretendToBeVisual: true });
const { window } = dom;
global.window = window; global.document = window.document;
["HTMLElement", "customElements", "Node", "Event", "CustomEvent", "requestAnimationFrame", "cancelAnimationFrame", "FileReader"].forEach(k => { if (window[k]) global[k] = window[k]; });
// jsdom doesn't implement window.confirm (always undefined/falsy) — both
// panels' document-delete flows gate on it, so stub it to auto-confirm.
window.confirm = () => true;
// The learned routines the fake server holds; forgetting one removes it.
let _routinesFake = [
  { id: 1, pattern_type: "time_routine", description: "office light turns on around 07:00 most days when Username is home", confidence: 0.82, occurrences: 9, last_seen: "2026-07-13" },
];
// jsdom's own window.prompt exists but a runtime reassignment (e.g. a test
// setting window.prompt = fn after the component scripts are already
// eval'd) isn't visible to bare `prompt(...)` calls inside that eval'd
// code — a vm/jsdom quirk, not something a test should have to rediscover.
// Define the real stub once, here, before any component script loads, and
// let individual tests drive its answers through this mutable queue instead
// of reassigning window.prompt themselves.
global.__promptQueue = [];
window.prompt = () => (global.__promptQueue.length ? global.__promptQueue.shift() : null);
// Add Room and Outdoor Zone focus the new row's name in the Rooms list:
// type over it there, and pick a type.
const nameNewRoom = (root, name, type) => {
  const f = root.activeElement;
  if (!f || !f.classList.contains("fpn-room-name")) return;
  const ri = f.getAttribute("data-ri");
  f.value = name;
  f.dispatchEvent(new window.Event("change", { bubbles: true }));
  const t = type && root.querySelector(`.fpn-room-type[data-ri="${ri}"]`);
  if (t) { t.value = type; t.dispatchEvent(new window.Event("change", { bubbles: true })); }
};
const _translationFetches = [];
const I18N_DIR = path.resolve(__dirname, "..", "custom_components", "nova", "frontend", "i18n");
const translationFetch = async (url) => {
  _translationFetches.push(String(url));
  const match = String(url).match(/\/i18n\/([a-z0-9-]+)\.json$/i);
  const file = match ? path.join(I18N_DIR, `${match[1].toLowerCase()}.json`) : "";
  if (!file || !fs.existsSync(file)) return { ok: false, json: async () => null };
  return { ok: true, json: async () => JSON.parse(fs.readFileSync(file, "utf8")) };
};
global.fetch = window.fetch = translationFetch;

window.eval(fs.readFileSync(COMPONENT, "utf8"));

// Raw get_panel_data contract: status.*, meta.*, dominant, areas[], config.cameras
const PANEL = {
  status: {
    observer: { state: "RUNNING", level: "live" }, sleep: { state: "ASLEEP", level: "warn" },
    gemini: { state: "READY", level: "live" }, broadcast: { state: "ONLINE", level: "live" },
    notify: { state: "READY", level: "live" }, satellites: { state: "8 / 8", level: "live" },
  },
  meta: { bedrooms: 3, areas_monitored: 14, announcements_today: 0, est_cost: "—", uptime: "6m" },
  dominant: { area_id: "garage", name: "Garage", subtitle: "Occupied · 26s", coord: "#09", temp: "66°", humidity: "52%", lights: "ON", satellite: "—", last_motion: "00:26" },
  areas: [
    { id: "garage", name: "Garage", caps: ["cam", "light"], active: true, bedroom: false, lights_on: 1, lights_total: 1,
      temp: "68°F", humidity: "51%", temp_entity: "sensor.garage_temp", humidity_entity: "sensor.garage_humidity", last_motion: "26s" },
    { id: "backyard", name: "Backyard", caps: ["cam", "mmwave"], active: true, bedroom: false, lights_on: 0, lights_total: 0,
      temp: null, humidity: null, temp_entity: null, humidity_entity: null, last_motion: null },
    { id: "kitchen", name: "Kitchen", caps: ["sat", "spkr"], active: false, bedroom: false, lights_on: 0, lights_total: 0,
      temp: "71°F", humidity: null, temp_entity: "sensor.kitchen_temp", humidity_entity: null, last_motion: "12m" },
    { id: "master_bedroom", name: "Master Bedroom", caps: ["mmwave", "switch", "lock"], active: false, bedroom: true, lights_on: 0, lights_total: 6,
      temp: "72°F", humidity: "48%", temp_entity: "sensor.mb_temp", humidity_entity: "sensor.mb_humidity", last_motion: "1h" },
    { id: "attic", name: "Attic", caps: ["light"], active: false, bedroom: false, lights_on: 0, lights_total: 2,
      temp: null, humidity: null, temp_entity: null, humidity_entity: null, last_motion: null },
    { id: "entry", name: "Entry", caps: ["light", "door"], active: false, bedroom: false, lights_on: 0, lights_total: 3,
      temp: null, humidity: null, temp_entity: null, humidity_entity: null, last_motion: null },
    { id: "network_room", name: "Network Room", caps: ["light", "switch", "alarm", "leak", "climate", "cam"], active: false, bedroom: false, lights_on: 0, lights_total: 1,
      temp: "84°F", humidity: "33%", temp_entity: "sensor.nr_temp", humidity_entity: "sensor.nr_humidity", last_motion: null },
    { id: "roam", name: "Roam", caps: ["spkr", "mmwave", "cam"], active: false, bedroom: false, lights_on: 0, lights_total: 0,
      temp: null, humidity: null, temp_entity: null, humidity_entity: null, last_motion: null },
  ],
  onboarding: { dismissed: false, show: true, done_count: 1, total: 5, steps: [
    { id: "notify", label: "Set an alert destination", hint: "phone", done: true, jump: "Notifications" },
    { id: "cameras", label: "Connect cameras (optional)", hint: "nest", done: false, jump: "Cameras" },
    { id: "voice", label: "Set up voice (optional)", hint: "voice", done: false },
    { id: "banter", label: "Pick a personality level", hint: "wit", done: false },
    { id: "briefings", label: "Turn on daily briefings", hint: "briefings", done: false, jump: "Briefings" },
  ] },
  config: { camera_event_learning: true,
    infrastructure_audit_area: "kitchen",
    host_health_enabled: true, host_health_alerts_enabled: false,
    host_health_recovery_announce: true, host_health_persistence_minutes: 10,
    host_health_cooldown_minutes: 60,
    host_health_mappings: { disk_percent: "sensor.disk_root" },
    host_health_thresholds: {},
    host_health_status: {
      metrics: [
        { key: "cpu_percent", label: "Processor use", recommended: true, status: "mapped", source: "auto", entity_id: "sensor.cpu_use", candidates: [{ entity_id: "sensor.cpu_use", friendly_name: "CPU Use", disabled: false }] },
        { key: "disk_percent", label: "Disk usage", recommended: true, status: "mapped", source: "manual", entity_id: "sensor.disk_root", candidates: [
          { entity_id: "sensor.disk_root", friendly_name: "Disk / Use", disabled: false },
          { entity_id: "sensor.disk_data", friendly_name: "Disk /data Use", disabled: false },
        ] },
        { key: "memory_pressure_some", label: "Memory Pressure Some 60s Average", recommended: true, status: "ambiguous", source: null, entity_id: null, candidates: [
          { entity_id: "sensor.mem_p_a", friendly_name: "Memory Pressure Some A", disabled: false },
          { entity_id: "sensor.mem_p_b", friendly_name: "Memory Pressure Some B", disabled: false },
        ] },
        { key: "cpu_temperature", label: "Processor temperature", recommended: false, status: "disabled", source: null, entity_id: null, candidates: [
          { entity_id: "sensor.cpu_temp", friendly_name: "CPU Temperature", disabled: true },
        ] },
        { key: "swap_percent", label: "Swap usage", recommended: false, status: "missing", source: null, entity_id: null, candidates: [] },
      ],
      snapshot: {
        enabled: true, alerts_enabled: false, overall: "watch",
        available: [
          { key: "cpu_percent", label: "Processor use", value: 42, unit: "%", sample_age_seconds: 30, threshold: 90, over_threshold: false },
        ],
        problems: [],
        persistent_problems: [],
        missing_or_stale: [
          { key: "memory_pressure_some", label: "Memory Pressure Some 60s Average", reason: "ambiguous" },
          { key: "cpu_temperature", label: "Processor temperature", reason: "disabled" },
          { key: "swap_percent", label: "Swap usage", reason: "missing" },
        ],
        newest_sample_ts: "2026-01-01T00:00:00+00:00",
      },
    },
    floor_plan_address: "123 Example St, Springfield IL", banter_level: 2, search_backend: "searxng", searxng_url: "http://sx.local:8080", calendar_tight_gap_min: 20, recognition_source: "frigate", voice_confirm_enabled: true, voice_confirm_mode: "gated", intrusion_response_timeout: 120, cameras: [{ entity_id: "camera.front", name: "Front Door", raw_name: "Front Door", outdoor: false, location_mode: "auto" }, { entity_id: "camera.back", name: "Backyard", raw_name: "Backyard", outdoor: true, location_mode: "auto", own_package_sensors: true }], camera_names: {}, lockdown: { active: false },
    cast_devices: [{ entity_id: "media_player.living_room_speaker", name: "Living Room Speaker" }, { entity_id: "media_player.kitchen_speaker", name: "Kitchen Speaker" }],
    voice_id_uri: "tcp://abc123-nova-voice-id:10350", voice_id_fallback_stt: "stt.faster_whisper",
    voice_id_token_set: true, voice_id_hidden_people: ["person.guest"], voice_id_enrol: { state: "idle" }, voice_id_identity: false,
    voice_id_status: { state: "connected", name: "Nova Voice ID", version: "0.1.0", models: ["tiny-int8"], languages: ["en"], error: "", checked_at: 1, entity_id: "stt.nova_voice_id" },
    stt_entities: [{ entity_id: "stt.faster_whisper", name: "faster-whisper" }],
    speaker_areas: [{ area_id: "living_room", name: "Living Room" }, { area_id: "kitchen", name: "Kitchen" }],
    room_speakers: { living_room: "media_player.living_room_speaker" },
    all_people: [{ entity_id: "person.alex", name: "Alex" }, { entity_id: "person.morgan", name: "Morgan" }],
    person_honorifics: { "person.morgan": "boss", "person.alex": "captain" },
    general_speaker: "media_player.kitchen_speaker",
    satellites: [{ entity_id: "assist_satellite.basement_nova", name: "Basement Nova", area: "Basement" }],
    satellite_pairings: { "assist_satellite.basement_nova": "media_player.living_room_speaker" },
    notify_services_available: ["notify.mobile_app_alex_phone", "notify.mobile_app_morgan_phone"],
    notify_service: "notify.mobile_app_alex_phone",
    sentinel_rules: [
      { id: "door_left_open", desc: "A door has been open for a while" },
      { id: "garage_left_open", desc: "The garage has been open overnight" },
    ],
    disabled_sentinel_rules: ["garage_left_open"],
    // A home with a garage (8.26.0: garage items show only where one exists).
    has_garage: true,
    garage_mode: "auto",
    lockdown_exempt_locks: ["lock.keypad"],
    // ... with a basement and a mapped cellar door (8.27.0).
    basement_mode: "auto",
    home_features: { basement: true, utility: false },
    exit_doors: [{ entity_id: "lock.garden_door", name: "Garden door" }, { entity_id: "binary_sensor.shed_contact", name: "Shed" },
      { entity_id: "binary_sensor.gone_door", name: "Old door" }, { entity_id: "lock.side_door", name: "Side" },
      { entity_id: "cover.patio_door", name: "Patio" }, { entity_id: "binary_sensor.porch_door", name: "Porch" }],
    exit_door_status: [
      { entity_id: "lock.garden_door", name: "Garden door", state: "locked", checks: ["lockdown", "night_sweep"] },
      { entity_id: "binary_sensor.shed_contact", name: "Shed", state: "off", checks: [] },
      { entity_id: "binary_sensor.gone_door", name: "Old door", state: null, checks: [] },
      { entity_id: "lock.side_door", name: "Side", state: "unlocked", checks: ["lockdown", "night_sweep"] },
      { entity_id: "cover.patio_door", name: "Patio", state: "open", checks: ["lockdown", "night_sweep", "intrusion", "world_model"] },
      { entity_id: "binary_sensor.porch_door", name: "Porch", state: "unavailable", checks: ["intrusion", "world_model"] },
    ],
    exit_door_candidates: [{ entity_id: "binary_sensor.back_door", name: "Back Door" }],
    appliance_profile: [{ name: "Dryer", type: "dryer", entity: "", watts: 4200 }],
    memory_stats: { backend: "sqlite-vec", total_memories: 214 },
    output_mutes: { entities: ["light.hall"], categories: ["appliance"], all: true },
    observer_stats: {
      running: true, calls_last_hour: 4, rate_limit: 30, events_24h: 112, flagged_24h: 9,
      spoken_24h: 3, cognition_enabled: true, cog_entities: 88, cog_predictable: 61,
      cog_routines: 14, cog_presence: 2, presence: [{ name: "Alex", zone: "home", gps: true, distance_km: 0 }],
      cog_escalated: 1, local_rate: 92, local_decisions: 103, cloud_calls: 9,
      learned_patterns: 14, llm_breaker: "closed",
    },
    pattern_include_entities: ["binary_sensor.garage_bay_occupied"],
    excluded_entities: ["light.spare_bedroom"], excluded_domains: [], excluded_labels: [],
    departure_excluded_calendars: ["calendar.birthdays"],
    // Sent inside config by the backend (websocket.py _available_labels).
    available_labels: [{ id: "guest_visible", name: "guest_visible" }, { id: "noisy", name: "noisy" }] },
  suggestions: [
    { id: 11, description: "Turn porch light on at 18:00 (6 days running)", confidence: 0.82, count: 6, yaml: "{}",
      pattern_type: "time_routine", entities: ["light.porch"],
      why_headline: "A daily routine around 18:00",
      evidence: ["Observed turning on near 18:00", "Happened 6 times in the last 30 days", "Consistent on about 82% of days"] },
  ],
  suggestions_filtered: [
    { id: 21, pattern_type: "numeric_trigger",
      description: "When Landing goes below 70, Kitchen Light turns on <img src=x onerror=\"window.__xssFiltered=true\">",
      reason: "The landing sensor is in a different room.", model: "gemma4:26b", reviewed_at: "" },
  ],
  doorbell_training: {
    stats: { total: 18, notable: 3, by_source: { nest: 14, frigate: 4 } },
    recent: [
      { ts: "2026-07-13T18:22:00Z", image_source: "nest", category: "package", summary: "Amazon box left at the door", notable: true },
      { ts: "2026-07-13T09:05:00Z", image_source: "frigate", category: "", summary: "Mail carrier, routine delivery", notable: false },
    ],
  },
  goals: [
    { id: 1, title: "Guest prep", outcome: "House ready for guests by Saturday", status: "active",
      steps_done: 2, steps_total: 4, steps: [], next_check_ts: "2026-07-13T20:00:00", deadline_ts: null,
      last_result: "", updated_ts: "2026-07-13T19:00:00" },
    { id: 2, title: "Warm living room", outcome: "Living room at 72°", status: "done",
      steps_done: 1, steps_total: 1, steps: [], next_check_ts: "", deadline_ts: null,
      last_result: "Reached 72°, sir.", updated_ts: "2026-07-13T18:00:00" },
  ],
};
const _subscribedEvents = [];
const _presSubs = [];
const _renameCalls = [];
const _locationCalls = [];
const _sugCalls = [];
let _semanticEnabled = false;
let _activeMode = "normal";
const _listModelCalls = [];
const _endpointTestCalls = [];
const _applyAiCalls = [];
const _goalCalls = [];
const _lockdownCalls = [];
const _cameraSnapshotCalls = [];
const _cameraDiagnosticCalls = [];
const _modeSetCalls = [];
const _serviceCalls = [];
const _docDeleteCalls = [];
const _intrLabelCalls = [];
let _energyAgency = "advisory";
// Energy devices (energy control): a found charger, a picked hot water tank
// refused as a security device, and a heat pump Nova runs on spare sun.
const _deviceModeCalls = [];
const _energyDevices = [
  { kind: "ev_charger", entity_id: "number.garage_charger_current", source: "found", reason: "the only current setting on a device that reads its power", mode: "off", now: "off" },
  { kind: "hot_water", entity_id: "", source: "", reason: "security device", mode: "off", now: "refused" },
  { kind: "heat_pump", entity_id: "climate.heat_pump", source: "found", reason: "", mode: "sun", now: "sun_running" },
];
const _flowCharging = { configured: true, solar: { w: 3200 }, house: { w: 2100 },
  battery: { w: 450, state: "charging", pct: 82 }, grid: { w: 650, state: "exporting" }, direction_source: "totals" };
const _flowDischarging = { configured: true, solar: { w: 0 }, house: { w: 1500 },
  battery: { w: 1200, state: "discharging", pct: 80 }, grid: { w: 300, state: "importing" }, direction_source: "totals" };
const _flowUnconfigured = { configured: false, solar: { w: null }, house: { w: null },
  battery: { w: null, state: null, pct: null }, grid: { w: null, state: null }, direction_source: null };
let _flowResp = _flowCharging;
let _flowCalls = 0;
const _todayFull = { configured: true, solar_kwh: 12.4, grid_import_kwh: 3, grid_export_kwh: 125.43,
  battery_charged_kwh: 4, battery_discharged_kwh: 2.5, home_kwh: 8.5, self_sufficiency_pct: 64.7 };
let _todayResp = _todayFull;
let _todayCalls = 0;
// nova/energy_outlook (8.12.0): generated from energy_outlook.build_outlook
// with the unit tests' household fixtures (19:00, a dull day tomorrow, the
// battery at 30 percent), so the shape is the backend's real one.
const _outlookOk = {"configured":true,"error":false,"status":"ok","currency":"EUR","points":[{"t":"2026-10-14T19:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":1.4,"soc_pct":16.0,"grid_import_kwh":0.0,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":1.4,"cost":0.0},{"t":"2026-10-14T20:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":0.8,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.6,"cost":0.3238},{"t":"2026-10-14T21:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":1.4,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.5666},{"t":"2026-10-14T22:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.2428},{"t":"2026-10-14T23:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1288},{"t":"2026-10-15T00:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0751},{"t":"2026-10-15T01:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0751},{"t":"2026-10-15T02:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-15T03:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-15T04:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-15T05:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-15T06:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1288},{"t":"2026-10-15T07:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1288},{"t":"2026-10-15T08:00:00+01:00","price":0.4047,"solar_kwh":0.076,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.524,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.2123},{"t":"2026-10-15T09:00:00+01:00","price":0.4047,"solar_kwh":0.22,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.38,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1538},{"t":"2026-10-15T10:00:00+01:00","price":0.4047,"solar_kwh":0.345,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.255,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1033},{"t":"2026-10-15T11:00:00+01:00","price":0.4047,"solar_kwh":0.439,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.161,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0652},{"t":"2026-10-15T12:00:00+01:00","price":0.4047,"solar_kwh":0.494,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.106,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0429},{"t":"2026-10-15T13:00:00+01:00","price":0.4047,"solar_kwh":0.505,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.095,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0383},{"t":"2026-10-15T14:00:00+01:00","price":0.4047,"solar_kwh":0.472,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.128,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0519},{"t":"2026-10-15T15:00:00+01:00","price":0.4047,"solar_kwh":0.396,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.204,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0825},{"t":"2026-10-15T16:00:00+01:00","price":0.4047,"solar_kwh":0.285,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.315,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1273},{"t":"2026-10-15T17:00:00+01:00","price":0.4538,"solar_kwh":0.149,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":1.251,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.5675},{"t":"2026-10-15T18:00:00+01:00","price":0.4538,"solar_kwh":0.019,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":1.381,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.6267},{"t":"2026-10-15T19:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":1.4,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.5666},{"t":"2026-10-15T20:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":1.4,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.5666},{"t":"2026-10-15T21:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":1.4,"soc_pct":10.0,"grid_import_kwh":1.4,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.5666},{"t":"2026-10-15T22:00:00+01:00","price":0.4047,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.2428},{"t":"2026-10-15T23:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1288},{"t":"2026-10-16T00:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0751},{"t":"2026-10-16T01:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0751},{"t":"2026-10-16T02:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-16T03:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-16T04:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-16T05:00:00+01:00","price":0.0859,"solar_kwh":0.0,"load_kwh":0.35,"soc_pct":10.0,"grid_import_kwh":0.35,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.0301},{"t":"2026-10-16T06:00:00+01:00","price":0.2146,"solar_kwh":0.0,"load_kwh":0.6,"soc_pct":10.0,"grid_import_kwh":0.6,"grid_export_kwh":0.0,"charge_kwh":0.0,"discharge_kwh":0.0,"cost":0.1288}],"bands":[{"start":"2026-10-14T00:00:00+01:00","end":"2026-10-14T02:00:00+01:00","price":0.2146,"label":"mid"},{"start":"2026-10-14T02:00:00+01:00","end":"2026-10-14T06:00:00+01:00","price":0.0859,"label":"low"},{"start":"2026-10-14T06:00:00+01:00","end":"2026-10-14T08:00:00+01:00","price":0.2146,"label":"mid"},{"start":"2026-10-14T08:00:00+01:00","end":"2026-10-14T17:00:00+01:00","price":0.4047,"label":"high"},{"start":"2026-10-14T17:00:00+01:00","end":"2026-10-14T19:00:00+01:00","price":0.4538,"label":"high"},{"start":"2026-10-14T19:00:00+01:00","end":"2026-10-14T23:00:00+01:00","price":0.4047,"label":"high"},{"start":"2026-10-14T23:00:00+01:00","end":"2026-10-15T02:00:00+01:00","price":0.2146,"label":"mid"},{"start":"2026-10-15T02:00:00+01:00","end":"2026-10-15T06:00:00+01:00","price":0.0859,"label":"low"},{"start":"2026-10-15T06:00:00+01:00","end":"2026-10-15T08:00:00+01:00","price":0.2146,"label":"mid"},{"start":"2026-10-15T08:00:00+01:00","end":"2026-10-15T17:00:00+01:00","price":0.4047,"label":"high"},{"start":"2026-10-15T17:00:00+01:00","end":"2026-10-15T19:00:00+01:00","price":0.4538,"label":"high"},{"start":"2026-10-15T19:00:00+01:00","end":"2026-10-15T23:00:00+01:00","price":0.4047,"label":"high"},{"start":"2026-10-15T23:00:00+01:00","end":"2026-10-16T02:00:00+01:00","price":0.2146,"label":"mid"},{"start":"2026-10-16T02:00:00+01:00","end":"2026-10-16T06:00:00+01:00","price":0.0859,"label":"low"},{"start":"2026-10-16T06:00:00+01:00","end":"2026-10-16T08:00:00+01:00","price":0.2146,"label":"mid"},{"start":"2026-10-16T08:00:00+01:00","end":"2026-10-16T17:00:00+01:00","price":0.4047,"label":"high"},{"start":"2026-10-16T17:00:00+01:00","end":"2026-10-16T19:00:00+01:00","price":0.4538,"label":"high"},{"start":"2026-10-16T19:00:00+01:00","end":"2026-10-16T23:00:00+01:00","price":0.4047,"label":"high"},{"start":"2026-10-16T23:00:00+01:00","end":"2026-10-17T00:00:00+01:00","price":0.2146,"label":"mid"}],"advice":[{"kind":"cheap_topup","key":"cheap_topup:2026-10-14","level":"suggest","title":"Cheap window top up","message":"Tomorrow looks dull, about 3.4 kWh of sun against your usual 17 kWh of use. Charging about 9.0 kWh between 02:00 and 06:00 would save around 2.35.","when":"2026-10-15T02:00:00+01:00","kwh":9.0,"saving":2.35},{"kind":"high_use_today","key":"high_use_today:2026-10-14","level":"info","title":"High usage","message":"The home has used 20.0 kWh so far today. By this time it usually uses about 11.5 kWh.","when":"2026-10-14T19:00:00+01:00","kwh":8.5,"saving":null}],"best_window":{"start":"2026-10-15T02:00:00+01:00","end":"2026-10-15T04:00:00+01:00","reason":"cheapest rate","price":0.0859},"messages":[],"learned":{"tariff_days":7,"load_days":21,"forecast_factor":0.85,"factor_source":"default","forecast_shape":"hourly"},"updated_at":"2026-10-14T19:00:00+01:00"};
const _outlookLearning = { ..._outlookOk, status: "learning", points: [], advice: [], best_window: null,
  messages: ["Learning your usual usage: 3 of 7 days."], learned: { ..._outlookOk.learned, load_days: 3 } };
const _outlookFlat = { ..._outlookOk, status: "flat", advice: [], best_window: null,
  bands: [{ start: _outlookOk.bands[0].start, end: _outlookOk.bands[_outlookOk.bands.length - 1].end, price: 0.3, label: "low" }],
  points: _outlookOk.points.map(p => ({ ...p, price: 0.3 })),
  messages: ["Your tariff has one price all day, so there is no cheaper time to move use to."],
  learned: { ..._outlookOk.learned, tariff_days: 7 } };
const _outlookNoForecast = { ..._outlookOk, status: "no_forecast", advice: [],
  points: _outlookOk.points.map(p => ({ ...p, solar_kwh: 0 })),
  messages: ["No solar forecast is set up, so advice that needs the sun is off."],
  learned: { ..._outlookOk.learned, forecast_shape: "none" } };
let _outlookResp = _outlookOk;
let _outlookCalls = 0;
let _bioEnabled = false;
let _pendingFacts = [{ id: 42, key: "bedtime", value: "10pm", subject: "primary" }];
let _relPending = [{ id: 7, subject: "sam", predicate: "owns", object: "car.jeep", source: "stated", status: "pending" }];
let _relConfirmed = [{ id: 3, subject: "kitchen", predicate: "adjacent_to", object: "garage", source: "stated", status: "confirmed" }];
const _relationCalls = [];
let _knownFacts = [
  { id: 1, key: "trash day", value: "Tuesday", subject: "household", source: "stated", confidence: 1 },
  { id: 2, key: "favorite tea", value: "Earl Grey", subject: "primary", source: "inferred", confidence: 0.7 },
];
let _intrCalledOff = false;
let _intrAck = false;
const _intrSnap = { image_b64: "ZmFrZQ==", camera: "camera.dining_room", ts: 1730000000, path: "/config/nova/intrusion/x.jpg" };
const _updateConfigCalls = [];
const _vidCalls = [];
const _coverageCalls = [];
let _credStatus = { groq: true, openai: false, anthropic: false, gemini: false, custom: false, ollama: false };
const _setCredentialCalls = [];
const _deleteCredentialCalls = [];
const _sayHelloCalls = [];
// Voice phrases (8.32.0): the card's own commands, with one saved entry
// that asks first because of Voice Confirmation.
const _vpCalls = [];
const _vpState = { enabled: true, entries: [{
  phrase_id: "vp_3f9c1a2b", name: "House is cold", phrases: ["the house is cold", "i am cold"],
  match: "flexible", allow_ai: true, enabled: true, reply: "Warming the house up{addr}.",
  action: { service: "script.turn_on", target: { entity_id: "script.heating_boost" }, data: {} },
}] };
const hass = {
  config: { location_name: "Springfield IL", latitude: 39.78, longitude: -89.65 },
  states: { "lock.keypad": { state: "unlocked", attributes: { friendly_name: "Keypad Lock" } }, "lock.side_door": { state: "locked", attributes: { friendly_name: "Side Door" } }, "calendar.family": { state: "off", attributes: { friendly_name: "Family" } }, "calendar.birthdays": { state: "off", attributes: { friendly_name: "Birthdays" } }, "assist_satellite.a": { state: "idle", attributes: {} }, "camera.front": { attributes: { access_token: "tok123" } }, "camera.back": { attributes: { access_token: "tok456" } },
    "binary_sensor.mailbox": { state: "off", attributes: { friendly_name: "Mailbox" } },
    "select.house_battery_mode": { state: "Self-consumption", attributes: { friendly_name: "House battery mode", options: ["Self-consumption", "Force charge", "Backup"] } } },
  callWS: async (m) => {
    if (m.type === "nova/update_config") {
      _updateConfigCalls.push({ key: m.key, value: m.value });
      if (m.key === "ui_language") PANEL.config.ui_language = m.value;
      if (m.key === "hazard_source") PANEL.config.hazard_source = m.value;
      return {};
    }
    if (m.type === "nova/get_panel_data") return PANEL;
    if (m.type === "nova/security_report") return { status: "first check still running", catalogue: [
      { check: "cloud_remote_ui_on", family: "ha", title: "Remote access through Home Assistant Link is on" },
      { check: "zigbee_permit_join_open", family: "radio", title: "Zigbee is accepting new devices" },
      { check: "upnp_enabled", family: "network", title: "UPnP is on" }] };
    if (m.type && m.type.startsWith("nova/voice_phrases_")) {
      _vpCalls.push(m);
      if (m.type === "nova/voice_phrases_list") return {
        enabled: _vpState.enabled, entries: _vpState.entries,
        allowed_domains: ["automation", "scene", "script", "shell_command"],
        asks_first: ["vp_3f9c1a2b"] };
      if (m.type === "nova/voice_phrases_test") return { match: /cold/.test(m.text)
        ? { phrase_id: "vp_3f9c1a2b", name: "House is cold", phrase: "the house is cold", tier: "flexible" }
        : null };
      if (m.type === "nova/voice_phrases_set_enabled") { _vpState.enabled = m.enabled; return { enabled: m.enabled }; }
      if (m.type === "nova/voice_phrases_delete") return { ok: true };
      if (m.type === "nova/voice_phrases_save") {
        if (!m.entry.name) throw new Error("The name must be 1 to 60 characters.");
        return { entry: { ...m.entry, phrase_id: m.entry.phrase_id || "vp_00000002" }, warnings: [] };
      }
    }
    if (m.type === "nova/get_setup_health") return { overall: "warn", checks: [
      { name: "Language model", key: "llm", status: "ok", detail: "reachable" },
      { name: "Assist pipeline", key: "assist_pipeline", status: "warn",
        detail: "no Assist pipeline uses Nova as its conversation agent", suggested_fix: "Create an Assist pipeline." },
      { name: "Room speakers", key: "room_speakers", status: "off", detail: "" },
    ] };
    if (m.type === "nova/say_hello") { _sayHelloCalls.push(m); return { ok: true, reply: "Good day. All quiet here." }; }
    if (m.type === "nova/get_activity_log") return { entries: [
      { ts: "08:59", urgency: "low", tag: "OBS", msg: "motion in kitchen" },
      { ts: "09:02", urgency: "medium", tag: "GOAL", msg: "goal #1 engaged quietly" },
      { ts: "09:05", urgency: "high", tag: "SAFETY", msg: "garage door left open" },
    ] };
    if (m.type === "nova/get_cognitive_status") return { learning: { days_of_data: 48, state_changes: 217802, commands: 93, suggestions: 0 }, ignore_rules: 0 };
    if (m.type === "nova/get_person_routines") return { routines: { username: _routinesFake.slice() } };
    if (m.type === "nova/forget_person_routine") {
      _routinesFake = _routinesFake.filter(r => r.id !== m.routine_id);
      return { removed: true, routines: { username: _routinesFake.slice() } };
    }
    if (m.type === "nova/get_knowledge") return { facts: _knownFacts, pending: _pendingFacts, stats: {} };
    if (m.type === "nova/list_relations") return { pending: _relPending, confirmed: _relConfirmed, counts: { pending: _relPending.length, confirmed: _relConfirmed.length }, cap: 500 };
    if (m.type === "nova/relation_action") {
      _relationCalls.push({ ...m });
      const hit = _relPending.find(r => r.id === m.relation_id);
      if (m.action === "confirm" && hit) { _relPending = _relPending.filter(r => r !== hit); _relConfirmed = [..._relConfirmed, { ...hit, status: "confirmed" }]; }
      else if (m.action === "reject") _relPending = _relPending.filter(r => r.id !== m.relation_id);
      else if (m.action === "remove") _relConfirmed = _relConfirmed.filter(r => r.id !== m.relation_id);
      return { ok: true, pending: _relPending, confirmed: _relConfirmed, counts: {}, cap: 500 };
    }
    if (m.type === "nova/edit_relation") {
      _relationCalls.push({ ...m });
      if (m.predicate && !/^[a-z][a-z0-9_]{1,39}$/.test(m.predicate)) return { ok: false, error: "invalid_predicate", pending: _relPending, confirmed: _relConfirmed, counts: {}, cap: 500 };
      _relPending = _relPending.map(r => r.id === m.relation_id ? { ...r, subject: m.subject, predicate: m.predicate, object: m.object } : r);
      return { ok: true, error: null, pending: _relPending, confirmed: _relConfirmed, counts: {}, cap: 500 };
    }
    if (m.type === "nova/add_knowledge") {
      const id = Math.max(0, ..._knownFacts.map(f => f.id)) + 1;
      _knownFacts = [..._knownFacts, { id, key: m.key, value: m.value, subject: m.subject, source: "stated", confidence: 1 }];
      return { ok: true, facts: _knownFacts };
    }
    if (m.type === "nova/forget_knowledge") {
      _knownFacts = _knownFacts.filter(f => f.id !== m.fact_id);
      return { ok: true, facts: _knownFacts };
    }
    if (m.type === "nova/pending_fact_action") {
      _pendingFacts = _pendingFacts.filter(f => f.id !== m.fact_id);
      return { ok: true, facts: [], pending: _pendingFacts };
    }
    if (m.type === "nova/edit_pending_fact") {
      const f = _pendingFacts.find(f => f.id === m.fact_id);
      if (f) f.value = m.value;
      return { ok: !!f, pending: _pendingFacts };
    }
    if (m.type === "nova/camera_snapshot") { _cameraSnapshotCalls.push(m.entity_id); return { image: "/9j/dGVzdGpwZWc=" }; }
    if (m.type === "nova/compute_camera_coverage") { _coverageCalls.push(m.camera); return { reason: "faces the front walk", covered: ["Front Yard"] }; }
    if (m.type === "nova/biometrics") {
      if (m.action === "enable") _bioEnabled = true;
      if (m.action === "disable") _bioEnabled = false;
      return { enabled: _bioEnabled, found: _bioEnabled ? 2 : 0, entities: _bioEnabled ? [
        { kind: "heart_rate", entity: "sensor.watch_hr", value: "62", unit: "bpm", name: "Heart Rate" },
        { kind: "sleep_stage", entity: "sensor.sleep_stage", value: "light_sleep", unit: "", name: "Sleep Stage" },
      ] : [] };
    }
    if (m.type === "nova/energy") {
      if (m.action === "set_device_mode") { _deviceModeCalls.push({ kind: m.kind, mode: m.mode }); _energyDevices.find(d => d.kind === m.kind).mode = m.mode; }
      if (m.action === "set_agency") _energyAgency = m.agency;
      return { watts: 9200, kw: 9.2, meter: "sensor.home_power", peak_watts: 8000, over_peak: true, agency: _energyAgency, configured_agency: _energyAgency,
        advice: ["Drawing 9.2 kW, above the 8.0 kW peak."], devices: _energyDevices.map(d => Object.assign({}, d)),
        battery: { mode: "off", entity_id: "select.house_battery_mode", now: "off" } };
    }
    if (m.type === "nova/energy_flow" && m.action === "today") {
      _todayCalls++;
      if (_todayResp === "error") throw new Error("energy_flow_failed");
      return _todayResp;
    }
    if (m.type === "nova/energy_outlook") {
      _outlookCalls++;
      if (_outlookResp === "error") throw new Error("energy_outlook_failed");
      return _outlookResp;
    }
    if (m.type === "nova/energy_flow") {
      _flowCalls++;
      if (_flowResp === "error") throw new Error("energy_flow_failed");
      return _flowResp;
    }
    if (m.type === "nova/solar") {
      if (m.action === "status") return {
        configured: true, solar_w: 3200, battery_w: -450, battery_pct: 82,
        grid_w: -650, grid_direction: "export", self_sufficiency_pct: 100.0,
        advice: ["Generating 3.2 kW of solar right now. Exporting 0.7 kW to the grid. Battery at 82%."],
      };
    }
    if (m.type === "nova/hazard") {
      if (m.action === "status") return { enabled: true, center: [40.77, -75.61], using_override: false,
        source: "us", home_center: [40.77, -75.61],
        quake_radius_km: 300, quake_min_mag: 2.5, disaster_radius_km: 300,
        feeds: { earthquakes: true, weather: true, disasters: true } };
      if (m.action === "scan") return { ok: true, center: [40.77, -75.61],
        earthquakes: [{ id: "q1", mag: 3.4, place: "12km N of town", dist_km: 12 }],
        weather: [{ id: "w1", event: "Tornado Warning", severity: "Extreme", area: "Lehigh, PA" }],
        disasters: [{ id: "d1", title: "Wildfire", category: "Wildfires", dist_km: 40 }],
        counts: { earthquakes: 1, weather: 1, disasters: 1 } };
    }
    if (m.type === "nova/mode") {
      if (m.action === "status") return { active: _activeMode, since: 0, reason: "", description: "Default operation.", overrides: {}, available: [
        { name: "normal", description: "Default operation." },
        { name: "party", description: "Guests over." },
        { name: "movie", description: "Near-silent." },
        { name: "away", description: "Household away." },
      ]};
      if (m.action === "set") { _activeMode = m.mode; _modeSetCalls.push({ mode: m.mode }); return { ok: true, mode: m.mode, active: m.mode, description: "switched", available: [
        { name: "normal", description: "Default operation." },
        { name: "party", description: "Guests over." },
      ]}; }
    }
    if (m.type === "nova/intrusion") {
      if (m.action === "log") return { events: [
        { id: "evt_1", ts: 1786000000, kind: "confirmed", reason: "person on camera",
          breach: "kitchen window", breach_area: "kitchen", camera: "camera.kitchen",
          snapshot_path: "/config/nova/intrusion/a.jpg", image_b64: "ZmFrZQ==", label: null },
        { id: "evt_2", ts: 1785999000, kind: "unresolved", reason: "no response",
          breach: "kitchen window", breach_area: "kitchen", snapshot_path: "", label: null },
      ], learning: { events: 5, labeled: 3, waiting: 2, patterns: {}, damped_patterns: ["kitchen|4"], min_false_to_damp: 3 } };
      if (m.action === "label") { _intrLabelCalls.push({ event_id: m.event_id, label: m.label }); return { ok: true, id: m.event_id, label: m.label,
        learning: { events: 2, labeled: 2, patterns: {}, damped_patterns: [], min_false_to_damp: 3 } }; }
      if (m.action === "learning") return { events: 2, labeled: 1, patterns: {}, damped_patterns: [], min_false_to_damp: 3 };
      if (m.action === "dismiss") { _intrCalledOff = true; return { ok: true, last_snapshot: _intrSnap, called_off: true, suppressed_for: 600, false_alarms_24h: 1 }; }
      if (m.action === "acknowledge") { _intrAck = true; return { ok: true, last_snapshot: _intrSnap, called_off: _intrCalledOff, acknowledged: true, suppressed_for: 0, false_alarms_24h: 0 }; }
      return { last_snapshot: _intrSnap, called_off: _intrCalledOff, acknowledged: _intrAck, suppressed_for: _intrCalledOff ? 600 : 0, false_alarms_24h: _intrCalledOff ? 1 : 0 };
    }
    if (m.type === "nova/voice_confirm_test") return { ok: true, satellite: "assist_satellite.basement_nova", note: "Announce fired." };
    if (m.type && m.type.startsWith("nova/voice_id_")) {
      _vidCalls.push(m);
      if (m.type === "nova/voice_id_profiles") return { ok: true, model: "m", people: [
        { person: "person.abi", name: "Abi", samples: 10, enrolled: 8, learned: 2, updated: 1760000000 },
        { person: "person.guest", name: "Guest Account", samples: 0, enrolled: 0, learned: 0, updated: null }] };
      if (m.type === "nova/voice_id_token_get") return { ok: true, token: "s3cret-token" };
      if (m.type === "nova/voice_id_token_set") return { ok: true, set: !!m.token };
      if (m.type === "nova/voice_id_record") return { ok: true, session: { state: "active", person: m.person, name: "Abi<img src=x onerror=window.__vidXss=1>", committed: 0, needed: 8 } };
      if (m.type === "nova/voice_id_record_status") return { ok: true, session: { state: "active", person: "person.abi", name: "Abi", committed: 3, needed: 8 } };
      if (m.type === "nova/voice_id_record_cancel") return { ok: true, cancelled: true, session: { state: "cancelled", person: "person.abi", name: "Abi", committed: 3, needed: 8 } };
      if (m.type === "nova/voice_id_delete" && m.source === "learned")
        return { ok: true, deleted: [m.person], all: false, source: "learned", removed: 2 };
      if (m.type === "nova/voice_id_delete") return m.all
        ? { ok: true, deleted: ["person.abi"], all: true }
        : { ok: false, code: "unauthorised", error: "The app's token doesn't match. Copy it from the app's Configuration tab." };
    }
    if (m.type === "nova/list_models") {
      _listModelCalls.push({ ...m });
      if (m.provider === "custom") return {
        models: [], error: "model_discovery_unavailable",
      };
      if (m.provider === "ollama") return {
        models: ["local-tools:latest", "local-vision:latest"],
        model_details: [
          { id: "local-tools:latest", capabilities: ["completion", "tools", "thinking"] },
          { id: "local-vision:latest", capabilities: ["completion", "vision"] },
        ],
      };
      return {
        models: m.provider === "groq"
          ? ["llama-3.3-70b-versatile", "moonshotai/kimi-k2-instruct", "meta-llama/llama-4-scout-17b"]
          : ["gpt-4o", "gpt-4o-mini"],
      };
    }
    if (m.type === "nova/test_provider_endpoint") {
      _endpointTestCalls.push({ ...m });
      return {
        ok: true, provider: m.provider, endpoint: m.endpoint,
        models: ["local-tools:latest", "local-vision:latest"],
        model_details: [
          { id: "local-tools:latest", capabilities: ["completion", "tools", "thinking"] },
          { id: "local-vision:latest", capabilities: ["completion", "vision"] },
        ],
      };
    }
    if (m.type === "nova/get_provider_activity") return { days: [], currency: "$", daily_limit: 250000, used_today: 41250 };
    if (m.type === "nova/apply_ai_config") {
      _applyAiCalls.push({ ...m });
      return { ok: true, message: "AI settings saved. Nova is reloading." };
    }
    if (m.type === "nova/get_credential_status") return {
      status: { ..._credStatus },
      available: {
        groq: !!_credStatus.groq, openai: !!_credStatus.openai,
        anthropic: !!_credStatus.anthropic, gemini: !!_credStatus.gemini,
        custom: false, ollama: true,
      },
    };
    if (m.type === "nova/set_credential") {
      _setCredentialCalls.push({ ...m });
      _credStatus = { ..._credStatus, [m.provider]: true };
      return { ok: true };
    }
    if (m.type === "nova/delete_credential") {
      _deleteCredentialCalls.push({ ...m });
      _credStatus = { ..._credStatus, [m.provider]: false };
      return { ok: true };
    }
    if (m.type === "nova/diagnostics") return {
      overall: "warn", summary: "3/4 core services healthy",
      services: [
        { name: "LLM", key: "llm", status: "ok", detail: "reachable — 5 model(s) available" },
        { name: "Embeddings", key: "embeddings", status: "off", detail: "semantic search disabled" },
        { name: "TTS", key: "tts", status: "ok", detail: "tts.piper available" },
        { name: "STT", key: "stt", status: "warn", detail: "configured not found; 1 other present" },
      ],
    };
    if (m.type === "nova/semantic_search") {
      if (m.action === "status") return { enabled: _semanticEnabled, ollama_configured: true, base: "http://gpu.local:11434", model: "nomic-embed-text", vector_count: _semanticEnabled ? 42 : 0 };
      if (m.action === "enable") { _semanticEnabled = true; return { ok: true, enabled: true, model: "nomic-embed-text", base: "http://gpu.local:11434", dim: 768 }; }
      if (m.action === "disable") { _semanticEnabled = false; return { ok: true, enabled: false }; }
      if (m.action === "test") return { ok: true, model: "nomic-embed-text", dim: 768 };
    }
    if (m.type === "nova/documents") {
      if (m.action === "status") return { fts: true, chunk_count: 42, directory: "/config/nova/documents", sources: [{ source: "furnace_manual.pdf", chunks: 30 }, { source: "dishwasher_receipt.txt", chunks: 12 }] };
      if (m.action === "ingest") return { ok: true, files_ingested: 2, files_seen: 2, total_chunks: 42 };
      if (m.action === "search") return { results: [{ text: "The furnace filter size is 16x25x1 MERV 11.", source: "furnace_manual.pdf", chunk: 4, score: 0.88 }] };
      if (m.action === "upload") return { ok: true, filename: m.filename || "uploaded.pdf", chunks: 12, embedded: 12 };
      if (m.action === "scan_watch") return { ok: true, watched: 1, new_files: 2 };
      if (m.action === "delete") { _docDeleteCalls.push(m.filename); return { ok: true, filename: m.filename }; }
    }
    if (m.type === "nova/mmwave_overview") return {
      rooms: [
        { area_id: "kitchen", name: "Kitchen", outdoor: false, sensor_count: 2, detecting_count: 1, state: "detecting", freshest: "now", sensors: [] },
        { area_id: "office", name: "Office", outdoor: false, sensor_count: 1, detecting_count: 0, state: "clear", freshest: "12m", sensors: [] },
        { area_id: "patio", name: "Patio", outdoor: true, sensor_count: 1, detecting_count: 0, state: "clear", freshest: "3h", sensors: [] },
      ],
      summary: { rooms_with_mmwave: 3, rooms_detecting: 1, total_sensors: 4 },
    };
    if (m.type === "nova/suggestion_action") {
      _sugCalls.push({ id: m.suggestion_id, action: m.action });
      return { ok: true };
    }
    if (m.type === "nova/suggestion_yaml") return { ok: true, alias: "Porch on at 18:00", yaml: "alias: Porch on at 18:00\n" };
    if (m.type === "nova/list_automation_inventory") return {
      available: true,
      refreshed_at: 1789948800,
      automations: [
        { entity_id: "automation.porch_evening", name: "Porch evening", enabled: true,
          last_triggered: "2026-09-23T18:00:00+00:00", origin: "existing", understanding: "full" },
        { entity_id: "automation.nova_hall", name: "Nova · hall light", enabled: false,
          last_triggered: null, origin: "nova", understanding: "partial" },
      ],
    };
    if (m.type === "nova/camera_location") {
      _locationCalls.push({ entity_id: m.entity_id, mode: m.mode });
      return { ok: true, cameras: [
        { entity_id: "camera.front", name: "Bedroom 2", raw_name: "Front Door", outdoor: m.mode === "outdoor", location_mode: m.mode },
        { entity_id: "camera.back", name: "Backyard", raw_name: "Backyard", outdoor: true, location_mode: "auto", own_package_sensors: true },
      ] };
    }
    if (m.type === "nova/rename_camera") {
      _renameCalls.push({ entity_id: m.entity_id, name: m.name });
      return { ok: true,
        camera_names: m.name ? { [m.entity_id]: m.name } : {},
        cameras: [
          { entity_id: "camera.front", name: m.name || "Front Door", raw_name: "Front Door", outdoor: false, location_mode: "auto" },
          { entity_id: "camera.back", name: "Backyard", raw_name: "Backyard", outdoor: true, location_mode: "auto", own_package_sensors: true },
        ] };
    }
    if (m.type === "nova/camera_diagnostics") { _cameraDiagnosticCalls.push(m.entity_id); return {
      summary: [{ entity_id: "camera.front", state: "idle", platform: "nest" }],
      platforms: { nest: 1, frigate: 1 },
      probe: {
        entity_id: "camera.front", state: "idle", platform: "nest",
        attrs: { frontend_stream_type: "web_rtc" },
        tiers: [
          ["backend:nest", "no image — no recent event media cached"],
          ["snapshot", "error: HomeAssistantError: stream unavailable"],
          ["wake-retry", "still unusable (0B)"],
        ],
        verdict: "NO FRAME from any tier. Nest cameras only yield event media after a motion/doorbell event — check Pub/Sub.",
        elapsed_ms: 4210,
      },
    }; }
    if (m.type === "nova/set_lockdown") {
      _lockdownCalls.push(m.on);
      PANEL.lockdown = { active: m.on, reason: "requested from panel" };
      PANEL.config.lockdown = PANEL.lockdown;
      return { ok: true, lockdown: PANEL.lockdown };
    }
    if (m.type === "nova/goal_action") {
      _goalCalls.push({ ...m });
      if (m.action === "create") PANEL.goals = [...PANEL.goals, { id: 3, title: m.outcome, outcome: m.outcome, status: "active", steps_done: 0, steps_total: 0 }];
      if (m.action === "cancel") PANEL.goals = PANEL.goals.map(g => g.id === m.goal_id ? { ...g, status: "cancelled" } : g);
      if (m.action === "delete") PANEL.goals = PANEL.goals.filter(g => g.id !== m.goal_id);
      return { ok: true, goals: PANEL.goals };
    }
    if (m.type === "nova/get_area_sparklines") return { sparklines: {
      garage: { temp: [64, 65, 66, 67, 68, 68, 67, 68], humidity: [50, 50, 51, 52, 51, 51, 50, 51] },
    } };
    if (m.type === "nova/get_debug_log") return { entries: [
      { ts: "09:00:01", cat: "CONV", msg: "heard: turn on the porch light" },
      { ts: "09:00:02", cat: "AGENT", msg: "executed light.turn_on for porch" },
      { ts: "09:01:15", cat: "ERROR", msg: "camera.front unavailable" },
    ] };
    return {};
  },
  connection: {
    subscribeMessage: async (handler, msg) => {
      const sub = { handler, msg, closed: false };
      _presSubs.push(sub);
      return () => { sub.closed = true; };
    },
    subscribeEvents: async (handler, eventType) => {
      _subscribedEvents.push(eventType);
      return () => {};
    },
  },
  callService: async (domain, service, data, target) => { _serviceCalls.push({ domain, service, data, target }); },
};
// Command Center is Nova's one dashboard now (Classic was deleted in
// v7.101.30 once this reached feature parity). Tests below drive the
// single "nova-panel" element directly.
//
// The setup above is shared: scripts/panel_strings.js requires this file to
// render the same panel with the same data. The checks below only run when
// this file is run directly.
module.exports = { window, hass, I18N_DIR };
if (require.main === module) setTimeout(async () => {
  const checks = [];
  // ── Nova Command Center ──
  const elNew = window.document.createElement("nova-panel");
  window.document.body.appendChild(elNew);
  elNew.hass = hass;
  await new Promise(r => setTimeout(r, 60));
  const newRoot = elNew.shadowRoot;
  const newText = newRoot.innerHTML;
  checks.push(
    ["new look renders the brand + hero", /Nova/.test(newText) && !!newRoot.getElementById("core")],
    ["new look shows status chips from real panel data",
      /Observer/.test(newText) && /RUNNING/.test(newText)],
    ["new look renders the activity feed", /motion in kitchen/.test(newText)],
    ["new look renders areas", /Garage/.test(newText) || /Kitchen/.test(newText)],
    ["new look shows a live dot only on occupied areas",
      newRoot.querySelectorAll(".area-tile.active .live-dot").length === 2
      && newRoot.querySelectorAll(".area-tile:not(.active) .live-dot").length === 0],
    ["new look's camera card is hidden with no cameras configured or shown with some (on Security)",
      (() => { elNew._goPlace("security"); const ok = !!newRoot.getElementById("cameraPanel"); elNew._goPlace("home"); return ok; })()],
  );

  // Regression: the Areas grid hard-capped at 6 tiles, so an installation
  // with 14 areas rendered only 6. Also covers the redesign that
  // shipped alongside the fix: capability icons (canonical order, capped at
  // 5 per Classic's own convention), sparkline trends, and a light toggle.
  checks.push(
    ["new look: Areas grid has no hard cap — all 8 fixture areas render",
      newRoot.querySelectorAll(".area-tile").length === 8],
    ["new look: area capability icons follow canonical order and cap at 5",
      (() => {
        const nrTile = Array.from(newRoot.querySelectorAll(".area-tile")).find(t => /Network Room/.test(t.textContent));
        const icons = nrTile ? Array.from(nrTile.querySelectorAll(".area-cap")).map(c => c.getAttribute("title")) : [];
        return icons.length === 5 && icons.join(",") === "Camera,Light,Switch,Temperature,Water leak";
      })()],
    ["new look: a room with no temp/humidity sensor renders no climate row or accent bar",
      (() => {
        const atticTile = Array.from(newRoot.querySelectorAll(".area-tile")).find(t => /Attic/.test(t.textContent));
        return !!atticTile && atticTile.classList.contains("no-temp") && !atticTile.querySelector(".area-climate");
      })()],
    ["new look: a room with a temp sensor renders its sparkline trend",
      (() => {
        const garageTile = Array.from(newRoot.querySelectorAll(".area-tile")).find(t => /Garage/.test(t.textContent));
        return !!garageTile && !!garageTile.querySelector(".area-climate svg polyline");
      })()],
  );
  const garageLightToggle = Array.from(newRoot.querySelectorAll(".area-light-toggle")).find(b => b.getAttribute("data-area-name") === "Garage");
  garageLightToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["new look: area light toggle calls light.turn_off targeted at the area",
    _serviceCalls.some(c => c.domain === "light" && c.service === "turn_off" && c.target?.area_id === "garage")]);

  // Muted card: lists entity and category mutes; the blanket shush banner
  // sits above the head (8.72.0); each Unmute button calls nova.unshush.
  // 9.0.0: the Muted card is in Setup; the banner stays above the head.
  const bannerOk = !!newRoot.getElementById("shushMount")?.querySelector(".mute-banner")
    && /after a restart/.test(newRoot.getElementById("shushMount").textContent);
  elNew._settingsSection = "muted"; elNew._goPlace("setup");
  elNew._renderData();
  const mutesPanel = newRoot.getElementById("mutesPanel");
  checks.push(
    ["muted card (Setup) shows entity and category mutes, and the blanket banner shows above the head",
      !!mutesPanel && !mutesPanel.hidden && newRoot.querySelector(".mutes-empty")?.hidden === true
      && /light\.hall/.test(mutesPanel.textContent) && /appliance/.test(mutesPanel.textContent) && bannerOk],
  );
  _serviceCalls.length = 0;
  mutesPanel.querySelector('[data-unmute="entity"]').click();
  mutesPanel.querySelector('[data-unmute="category"]').click();
  elNew._settingsSection = "general"; elNew._goPlace("home");
  const shushMount = newRoot.getElementById("shushMount");
  shushMount.querySelector('[data-unmute="all"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["muted card: Unmute buttons call nova.unshush with the entity, category and no data",
    _serviceCalls.length === 3
    && _serviceCalls.every(c => c.domain === "nova" && c.service === "unshush")
    && _serviceCalls[0].data.entity_id === "light.hall"
    && _serviceCalls[1].data.category === "appliance"
    && Object.keys(_serviceCalls[2].data).length === 0]);

  elNew._settingsSection = "health"; elNew._goPlace("setup");
  await new Promise(r => setTimeout(r, 30));
  const cogText = newRoot.getElementById("cognitiveMetrics")?.textContent || "";
  elNew._settingsSection = "general"; elNew._goPlace("knowledge");
  elNew._renderData();
  checks.push(
    ["Setup's Health section restores Cognitive Core status",
      /48/.test(cogText) && /217802/.test(cogText)],
    ["Knowledge restores Goals with active and completed outcomes",
      newRoot.querySelectorAll(".goal-row").length === 2
      && /Guest prep/.test(newRoot.getElementById("goalList")?.textContent || "")],
    ["command center restores the guarded Lockdown control",
      newRoot.getElementById("lockdownControl")?.textContent === "Lockdown off"],
  );
  newRoot.getElementById("lockdownControl").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["lockdown control confirms and calls nova/set_lockdown", _lockdownCalls.length === 1 && _lockdownCalls[0] === true
    && newRoot.getElementById("lockdownControl")?.classList.contains("active")]);

  const goalInput = newRoot.getElementById("goalOutcome");
  goalInput.value = "Keep the greenhouse above freezing";
  newRoot.getElementById("goalCreate").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["goals can be created from Knowledge",
    _goalCalls.some(c => c.action === "create" && c.outcome === "Keep the greenhouse above freezing")
    && /greenhouse/.test(newRoot.getElementById("goalList")?.textContent || "")]);

  elNew._goPlace("security");
  elNew._renderData();
  newRoot.getElementById("camToggle").click();
  await new Promise(r => setTimeout(r, 30));
  checks.push(["Camera Watch loads authenticated snapshots through Nova",
    _cameraSnapshotCalls.includes("camera.front")
    && !!newRoot.querySelector('.camera-slot[data-camera="camera.front"] img')]);
  newRoot.querySelector('.camera-diagnose[data-camera="camera.front"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["Camera Watch exposes backend diagnostics",
    _cameraDiagnosticCalls.includes("camera.front")
    && /NO FRAME/.test(newRoot.querySelector('.camera-slot[data-camera="camera.front"]')?.textContent || "")]);
  newRoot.querySelector('.camera-analyze[data-camera="camera.front"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["Camera Watch analysis calls the public Nova service without announcing",
    _serviceCalls.some(c => c.domain === "nova" && c.service === "analyze_camera"
      && c.data?.entity_id === "camera.front" && c.data?.announce === false)]);

  // ── 9.2.0: the security watch's Security checks card ──
  {
    const realWS = elNew._hass.callWS;
    const secCalls = [];
    let report = { checked_at: 1700000000, quiet: false, counts: { network_devices: 3 },
      findings: [
        { fid: "trusted_networks_bypass_login:http", check: "trusted_networks_bypass_login", severity: "high",
          title: "Trusted networks skip the login", detail: "", fix: "Turn off allow_bypass_login.", standing: true, device_key: "" },
        { fid: "unknown_device_joined:k9", check: "unknown_device_joined", severity: "medium",
          title: "An unknown device joined your network: Kitchen tablet", detail: "", fix: "Trust it if it is yours.", standing: false, device_key: "k9" }],
      not_checked: [{ check: "addon_exposed_port", missing: "addons", reason: "server wording" },
        { check: "made_up_check", missing: "made_up", reason: "needs made_up" }] };
    elNew._hass.callWS = async (m) => {
      if (m.type && m.type.startsWith("nova/security_")) { secCalls.push(m); return m.type === "nova/security_report" ? report : {}; }
      return realWS(m);
    };
    elNew._goPlace("home");
    elNew._goPlace("security");
    await new Promise(r => setTimeout(r, 30));
    const card = newRoot.getElementById("securityWatch");
    const text = () => card?.textContent || "";
    checks.push(["security checks: the card fetches nova/security_report on Security",
      !!card && secCalls.some(c => c.type === "nova/security_report")]);
    const chips = Array.from(card?.querySelectorAll(".sec-chip") || []).map(c => c.textContent.trim());
    checks.push([`security checks: findings worst first with a severity chip (${chips})`,
      chips.join() === "High,Medium" && /Trusted networks skip the login/.test(text()) && /allow_bypass_login/.test(text())]);
    const trust = card?.querySelector('[data-sec-trust="k9"]');
    checks.push(["security checks: an unknown device has a Trust button", !!trust
      && card.querySelectorAll("[data-sec-trust]").length === 1]);
    const fold = card?.querySelector('.fold-head[data-fold="sec-not-checked"]');
    checks.push(["security checks: the checks that could not run are folded, with their count",
      !!fold && fold.getAttribute("aria-expanded") === "false" && /Not checked/.test(fold.textContent) && /\(2\)/.test(fold.textContent)
      && newRoot.getElementById("fold-sec-not-checked")?.hidden === true]);
    // 9.11.1: each row names the check and says why in plain words, never
    // the check id or the fact key. An unknown one falls back to the server.
    const notText = newRoot.getElementById("fold-sec-not-checked")?.textContent || "";
    checks.push(["security checks: Not checked rows show the check's name and a plain reason",
      /App host ports/.test(notText) && /Apps need Home Assistant OS or a Supervised install/.test(notText)
      && !/addon exposed port|needs addons|server wording/.test(notText)
      && /made up check/.test(notText) && /needs made_up/.test(notText)]);
    // 9.11.1: each row stacks the name above its reason, so neither is
    // squeezed on a phone (owner approved, 11 Dec 2026).
    const notRow = newRoot.querySelector("#fold-sec-not-checked .sec-not-row");
    checks.push(["security checks: a Not checked row stacks the name above its reason",
      !!notRow && notRow.firstElementChild?.tagName === "LABEL"
      && /\.sec-not-row\{[^}]*flex-direction:column/.test(fs.readFileSync(COMPONENT, "utf8"))]);
    trust?.click();
    await new Promise(r => setTimeout(r, 30));
    checks.push(["security checks: Trust calls nova/security_trust with the key and reloads",
      secCalls.some(c => c.type === "nova/security_trust" && c.key === "k9")
      && secCalls.filter(c => c.type === "nova/security_report").length >= 2]);
    const always = card?.querySelectorAll("[data-sec-always]") || [];
    // A one-off event (standing false, here an unknown device) is never
    // snoozed for good: Snooze 1 day only (owner approved, 7 Dec 2026).
    checks.push(["security checks: a standing finding has Snooze always, a one-off event does not",
      always.length === 1 && !!card.querySelector('[data-sec-always="trusted_networks_bypass_login:http"]')
      && !card.querySelector('[data-sec-always="unknown_device_joined:k9"]')
      && !!card.querySelector('[data-sec-snooze="unknown_device_joined:k9"]')]);
    const savedConfirm = window.confirm;
    const asked = [];
    window.confirm = (m) => { asked.push(m); return false; };
    card.querySelector('[data-sec-always="trusted_networks_bypass_login:http"]')?.click();
    await new Promise(r => setTimeout(r, 30));
    checks.push(["security checks: Snooze always asks first and does nothing on Cancel",
      asked.length === 1 && !secCalls.some(c => c.mode === "always")]);
    window.confirm = () => true;
    newRoot.getElementById("securityWatch").querySelector('[data-sec-always="trusted_networks_bypass_login:http"]')?.click();
    await new Promise(r => setTimeout(r, 30));
    window.confirm = savedConfirm;
    checks.push(["security checks: Snooze always calls nova/security_snooze with mode always",
      secCalls.some(c => c.type === "nova/security_snooze" && c.fid === "trusted_networks_bypass_login:http" && c.mode === "always")]);
    report = { checked_at: 1700000000, quiet: false, counts: {}, findings: [],
      not_checked: [],
      snoozed: [{ fid: "webhook_public:webhooks", check: "webhook_public", title: "1 automation webhook accepts calls from the internet", until: 1e12, always: true }] };
    await elNew._fetchSecurityReport();
    const snoozedFold = card?.querySelector('.fold-head[data-fold="sec-snoozed"]');
    checks.push(["security checks: snoozed findings are folded under Snoozed, with their count",
      !!snoozedFold && /Snoozed/.test(snoozedFold.textContent) && /\(1\)/.test(snoozedFold.textContent)
      && /accepts calls from the internet/.test(text())]);
    // Two folds stacked in the card (Snoozed, Not checked) keep a gap.
    checks.push(["security checks: folds in the card are spaced apart, not touching",
      /#secWatchBody \.fold\{margin-top:10px\}/.test(fs.readFileSync(COMPONENT, "utf8"))]);
    card.querySelector('[data-sec-unsnooze="webhook_public:webhooks"]')?.click();
    await new Promise(r => setTimeout(r, 30));
    checks.push(["security checks: Unsnooze calls nova/security_snooze with mode off",
      secCalls.some(c => c.type === "nova/security_snooze" && c.fid === "webhook_public:webhooks" && c.mode === "off")]);
    report = { checked_at: 1700000000, quiet: false, counts: {}, findings: [],
      not_checked: [{ check: "addon_exposed_port", missing: "addons", reason: "server wording" }] };
    await elNew._fetchSecurityReport();
    checks.push(["security checks: nothing found says so, and still counts what could not run",
      /No problems found in the checks that ran/.test(text()) && /Not checked/.test(text()) && /\(1\)/.test(text())]);
    report = { status: "first check still running" };
    await elNew._fetchSecurityReport();
    checks.push(["security checks: before the first run the card says it is still running",
      /first check is still running/.test(text())]);
    elNew._hass.callWS = realWS;
  }

  elNew._goPlace("home");
  elNew._renderData();
  checks.push(["command center restores the first-run onboarding checklist",
    newRoot.querySelectorAll(".onboarding-step").length === 5
    && /1\/5 DONE/.test(newRoot.getElementById("onboardingCard")?.textContent || "")]);
  await new Promise(r => setTimeout(r, 20));
  checks.push(["welcome card shows Setup Doctor problems with their fix",
    /1 need attention/.test(newRoot.getElementById("welcomeChecks")?.textContent || "")
    && /Assist pipeline.*Fix: Create an Assist pipeline\./.test(newRoot.getElementById("welcomeChecks")?.textContent || "")
    && !/Room speakers/.test(newRoot.getElementById("welcomeChecks")?.textContent || "")]);
  newRoot.getElementById("onboardingHello").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["welcome card Say hello sends nova/say_hello and shows the reply",
    _sayHelloCalls.length === 1 && Object.keys(_sayHelloCalls[0]).join() === "type"
    && /Nova: Good day\. All quiet here\./.test(newRoot.getElementById("welcomeHello")?.textContent || "")]);
  newRoot.getElementById("onboardingDismiss").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["fresh install keeps the welcome card up while Setup Doctor has problems, dismiss wins",
    /onboardingCard/.test(elNew._onboardingHtml({ show: false, fresh: true, steps: [] }))
    && elNew._onboardingHtml({ show: false, fresh: false, steps: [] }) === ""
    && elNew._onboardingHtml({ show: true, fresh: true, dismissed: true, steps: [] }) === ""]);
  {
    // A non-admin is refused by Setup Doctor: say so, don't blame the update.
    const savedHealth = elNew._setupHealth;
    elNew._setupHealth = { error: true, unauthorized: true };
    const html = elNew._onboardingHtml({ show: true, steps: [] });
    elNew._setupHealth = { error: true };
    const htmlOther = elNew._onboardingHtml({ show: true, steps: [] });
    elNew._setupHealth = savedHealth;
    checks.push(["welcome card tells a non-admin Setup Doctor needs an admin",
      /needs a Home Assistant admin account/.test(html) && !/restart Home Assistant/.test(html)
      && /restart Home Assistant after updating/.test(htmlOther)]);
  }
  checks.push(["onboarding can be dismissed persistently",
    !newRoot.getElementById("onboardingCard")
    && _updateConfigCalls.some(c => c.key === "onboarding_dismissed" && c.value === true)]);

  // ── 8.79.0: Nova's avatar is a core and rings, drawn in canvas 2D. jsdom
  // has no canvas, so a stand-in context lets the real frame code run.
  {
    const NPc = window.customElements.get("nova-panel");
    const proto = NPc.prototype;
    checks.push(["avatar: the 3D head and the 2D head are gone",
      typeof proto._initHologram !== "function" && typeof proto._holoFrame !== "function"
      && typeof proto._makeHead !== "function" && typeof proto._holoTargets !== "function"
      && typeof proto._coreFrame === "function" && !!newRoot.getElementById("core")]);
    const M = NPc.CORE_MOODS || {};
    checks.push([`avatar: each mood has its own look (${Object.keys(M).join(", ")})`,
      Object.keys(M).join() === "idle,listening,reasoning,speaking,presenting,asleep"
      && M.reasoning.speed > M.idle.speed * 2 && M.reasoning.pulse > M.idle.pulse
      && M.asleep.glow < M.idle.glow && M.asleep.speed < M.idle.speed && M.asleep.size < 1
      && M.listening.squeeze < 1 && M.speaking.ripple > 0 && M.presenting.lean > 0]);
    elNew._targetCoreState("presenting");
    const keptPresenting = elNew._coreStateKey === "presenting";
    elNew._targetCoreState("nonsense");
    checks.push(["avatar: it knows every mood even with no canvas, and an unknown mood is idle",
      keptPresenting && elNew._coreStateKey === "idle"]);

    const calls = { arc: 0, stroke: 0, fill: 0, gradients: 0 };
    const fakeCtx = new Proxy({}, {
      get: (t, k) => (k in t ? t[k]
        : /^create/.test(String(k)) ? () => { calls.gradients++; return { addColorStop() {} }; }
        : k === "arc" ? () => { calls.arc++; } : k === "stroke" ? () => { calls.stroke++; } : k === "fill" ? () => { calls.fill++; }
        : () => {}),
      set: (t, k, v) => { t[k] = v; return true; },
    });
    const coreCanvas = newRoot.getElementById("core");
    const realGet = coreCanvas.getContext;
    Object.defineProperty(coreCanvas, "clientWidth", { value: 1000, configurable: true });
    Object.defineProperty(coreCanvas, "clientHeight", { value: 600, configurable: true });
    coreCanvas.getContext = (kind) => (kind === "2d" ? fakeCtx : null);
    const realRafA = global.requestAnimationFrame, rafs = [];
    global.requestAnimationFrame = (f) => { rafs.push(f); return rafs.length; };
    let drawError = null, perMood = {};
    try {
      elNew._initCore();
      let t = performance.now();
      for (const mood of Object.keys(M)) {
        elNew._targetCoreState(mood);
        const before = calls.arc;
        for (let i = 0; i < 12; i++) { t += 50; elNew._coreFrame(t); }
        perMood[mood] = calls.arc - before;
      }
    } catch (err) { drawError = err; }
    checks.push([`avatar: it draws every mood without errors (${drawError ? drawError.message : Object.entries(perMood).map(([k, v]) => k + " " + v).join(", ")})`,
      !drawError && !!elNew._core && Object.values(perMood).every(n => n > 0) && calls.gradients > 0 && rafs.length >= 1]);
    const ripplesOff = perMood.idle, ripplesOn = perMood.speaking;
    checks.push(["avatar: speaking draws ripples round the core", ripplesOn > ripplesOff]);
    elNew._currentTab = "setup";
    rafs.shift()?.(performance.now());
    checks.push(["avatar: it stops when the Command Center is not showing", elNew._core === null]);
    elNew._currentTab = "home";
    // With less motion it draws once, and again for each new mood, never in a loop.
    elNew._coreStop();
    rafs.length = 0;
    const rmWas = window.matchMedia;
    window.matchMedia = (q) => ({ matches: /reduce/.test(q), addEventListener() {}, removeEventListener() {} });
    elNew._initCore();
    const drawnOnce = calls.arc;
    elNew._targetCoreState("reasoning");
    checks.push(["avatar: with less motion it is drawn once per mood and does not loop",
      elNew._reduceMotion === true && rafs.length === 0 && calls.arc > drawnOnce]);
    window.matchMedia = rmWas;
    elNew._coreStop();
    elNew._reduceMotion = false;
    coreCanvas.getContext = realGet;
    global.requestAnimationFrame = realRafA;
  }
  {
    const realRaf = global.requestAnimationFrame;

    // ── 8.51.0: Presenting. A card of real figures from the presentation
    // subscription turns the head towards it and replaces the hero copy.
    const tick = (ms = 20) => new Promise(r => setTimeout(r, ms));
    const root = () => elNew.shadowRoot;
    const openDashboard = async () => {
      elNew._currentTab = "home"; elNew._render();
      await tick();
      return _presSubs[_presSubs.length - 1];
    };
    const mkCard = (id, data, secs = 30) => ({ v: 1, kind: "energy", id, created: Date.now() / 1000 - (30 - secs),
      expires: Date.now() / 1000 + secs,
      data: Object.assign({ solar_today_kwh: 14.3, battery_pct: 64, export_kwh: 5, home_kwh: 9.8, solar_w: 3120, curve: [] }, data) });
    const card = () => root().getElementById("presentCard");
    const shown = () => root().getElementById("heroStage").classList.contains("presenting");
    const sleepWas = elNew._liveData.status.sleep;
    elNew._liveData.status.sleep = { state: "AWAKE" };
    global.requestAnimationFrame = () => 0;
    let sub = await openDashboard();
    checks.push(["presenting: the dashboard subscribes to nova/subscribe_presentation",
      !!sub && sub.msg.type === "nova/subscribe_presentation" && !sub.closed]);
    checks.push(["presenting: no card is showing before one arrives",
      !shown() && elNew._coreStateKey === "idle" && card().textContent === ""]);
    sub.handler(mkCard("c1", {}));
    const txt = card().textContent;
    checks.push(["presenting: a card turns the head towards it and shows the real figures",
      elNew._coreStateKey === "presenting" && shown() && txt.includes("14.3") && txt.includes("64%")
      && txt.includes("5.0 kWh") && txt.includes("9.8 kWh") && txt.includes("3,120 W")]);
    elNew._renderData();
    checks.push(["presenting: a live data refresh does not pull the head away from the card",
      elNew._coreStateKey === "presenting" && shown()]);
    sub.handler(mkCard("c2", { battery_pct: null, export_kwh: null }));
    const rows = [...card().querySelectorAll(".pc-row")];
    checks.push(["presenting: a figure Nova cannot read is hidden, not shown as zero",
      rows.length === 1 && rows[0].textContent.includes("9.8") && !card().textContent.includes("Battery")
      && !card().textContent.includes("0%")]);
    sub.handler(mkCard("c3", { solar_today_kwh: null, battery_pct: null, export_kwh: null, home_kwh: null, solar_w: null }));
    checks.push(["presenting: a card with nothing readable leaves the last card as it was",
      card().textContent.includes("9.8")]);
    card().click();
    checks.push(["presenting: tapping the card goes back to idle and shows the hero copy",
      !shown() && elNew._coreStateKey === elNew._coreState() && elNew._coreStateKey === "idle"]);
    sub.handler(mkCard("old", {}, -5));
    checks.push(["presenting: a card that has already expired is ignored", !shown() && elNew._coreStateKey === "idle"]);
    sub.handler(mkCard("c4", {}, 0.15));
    const wasShown = shown();
    await tick(300);
    checks.push(["presenting: the card goes away on its own and the head goes back to idle",
      wasShown && !shown() && elNew._coreStateKey === "idle"]);
    elNew._liveData.status.sleep = { state: "ASLEEP" };
    elNew._renderData();
    sub.handler(mkCard("c5", {}));
    checks.push(["presenting: asleep wins, the head stays asleep but the card can still be read",
      elNew._coreStateKey === "asleep" && shown() && card().textContent.includes("14.3")]);
    card().click();
    checks.push(["presenting: after the card the sleeping head is still asleep", elNew._coreStateKey === "asleep"]);
    elNew._liveData.status.sleep = { state: "AWAKE" };
    elNew._renderData();
    sub.handler(mkCard("c6", {}));
    elNew._currentTab = "setup"; elNew._render();
    await tick();
    checks.push(["presenting: switching tab closes the subscription and drops the card",
      sub.closed === true && !elNew._presenting && !elNew._presentTimer]);
    const before2 = _presSubs.length;
    await openDashboard();
    checks.push(["presenting: coming back to the dashboard subscribes again",
      _presSubs.length === before2 + 1 && !_presSubs[_presSubs.length - 1].closed]);
    {
      // Drawn again before the subscription has even connected (the panel
      // does this when its language loads): one live subscription remains.
      const from = _presSubs.length;
      elNew._render(); elNew._render(); elNew._render();
      await tick();
      const mine = _presSubs.slice(from);
      checks.push(["presenting: drawing the page again while connecting leaves exactly one live subscription and the cycle running",
        mine.length >= 1 && mine.filter(x => !x.closed).length === 1 && !mine[mine.length - 1].closed && !!elNew._presentCycleTimer]);
    }
    const last = _presSubs[_presSubs.length - 1];
    elNew.disconnectedCallback();
    checks.push(["presenting: leaving the page closes the subscription", last.closed === true]);

    // ── 8.52.0: the same card also comes round by itself while the house
    // is awake, unless the setting is off.
    {
      const realWS = elNew._hass.callWS;
      // Only the kinds a test is about take part in the rotation.
      const allKinds = elNew._presentKinds.bind(elNew);
      const only = (...names) => () => { const k = allKinds(); return Object.fromEntries(names.map(n => [n, k[n]])); };
      // These checks use the Energy and Security cards to test the rotation
      // itself. Since 9.1.0 Home skips them because they orbit Nova; that
      // rule has its own checks.
      elNew._presentRepeats = () => false;
      elNew._presentKinds = only("energy");
      elNew._presentGreetEvery = 0;   // the greeting step has its own checks below
      let energyCalls = 0, fixture = {
        status: { configured: true, solar: { w: 2500 }, battery: { pct: 80 } },
        today: { configured: true, solar_kwh: 11.2, grid_export_kwh: 3.1, home_kwh: 7.4 },
      };
      elNew._hass.callWS = async (m) => {
        if (m.type === "nova/energy_flow") { energyCalls++; return fixture[m.action]; }
        return realWS(m);
      };
      elNew._presentCycleMs = 40; elNew._presentFirstMs = 120;
      elNew._liveData.config = Object.assign({}, elNew._liveData.config, { hero_card_cycle: true });
      elNew._liveData.status.sleep = { state: "AWAKE" };
      await openDashboard();
      // Wait for the card itself, not a fixed time: a slow machine needs
      // longer. The wait looks for exactly what the check needs.
      const full = () => { const t = card().textContent;
        return shown() && elNew._coreStateKey === "presenting" && t.includes("11.2") && t.includes("80%")
          && t.includes("3.1 kWh") && t.includes("7.4 kWh") && t.includes("2,500 W"); };
      for (let i = 0; i < 80 && !full(); i++) await tick(50);
      checks.push([`ambient: with the setting on, the card comes round by itself with the Energy tab's figures (${shown()}, ${elNew._coreStateKey})`, full()]);
      card().click();
      await tick(200);
      checks.push(["ambient: after a tap it comes round again, so the hero is not only ever one greeting", shown()]);
      // Rotation: each kind of card takes its turn, and one with nothing to
      // show is skipped.
      const realKinds = elNew._presentKinds.bind(elNew);
      const realStates = elNew._hass.states;
      const realLockdown = elNew._liveData.lockdown;
      elNew._hass.states = {};   // so the security card has nothing to show here
      elNew._liveData.lockdown = { active: false };
      const seen = [];
      let spareData = { n: 1 };
      elNew._presentKinds = () => Object.assign(realKinds(), {
        spare: { html: (d) => `<div class="pc-cap">SPARE ${d.n}</div>`, ambient: async () => spareData },
        empty: { html: () => "x", ambient: async () => null },
      });
      for (let i = 0; i < 4; i++) {
        card().click();
        await tick(150);
        seen.push(card().textContent.includes("SPARE") ? "spare" : card().textContent.includes("Solar made") ? "energy" : "none");
      }
      checks.push(["ambient: the cards rotate through every kind, skipping one with nothing to show",
        seen.join(",") === "spare,energy,spare,energy" || seen.join(",") === "energy,spare,energy,spare"]);
      spareData = null;
      card().click();
      await tick(150);
      checks.push(["ambient: a kind that has nothing to show leaves the others in the rotation",
        shown() && card().textContent.includes("Solar made")]);
      elNew._presentKinds = realKinds;
      elNew._hass.states = realStates;
      // The security card: a calm summary of locks, doors, alarm and lockdown.
      {
        const hs = elNew._hass.states, saved = hs, lock = elNew._liveData.lockdown, savedCfg = elNew._liveData.config;
        const sec = (states, cfg = {}, lockdown = false) => {
          elNew._hass.states = states;
          elNew._liveData.config = Object.assign({}, elNew._liveData.config, cfg);
          elNew._liveData.lockdown = { active: lockdown };
          return elNew._presentSecurityData();
        };
        const L = (s) => ({ state: s, attributes: {} });
        const D = (s, cls = "door") => ({ state: s, attributes: { device_class: cls } });
        let d = sec({ "lock.a": L("locked"), "lock.b": L("unlocked"), "lock.c": L("locked"), "lock.gone": L("unavailable"),
          "binary_sensor.d1": D("on"), "binary_sensor.d2": D("off", "garage_door"), "binary_sensor.w": D("on", "window"),
          "binary_sensor.motion": D("on", "motion"), "alarm_control_panel.x": L("armed_away") });
        checks.push(["security: counts only the locks, doors and the one alarm, and ignores unavailable or other sensors",
          d.locks_total === 3 && d.locks_locked === 2 && d.doors_total === 2 && d.doors_open === 1
          && d.alarm === "armed_away" && d.lockdown === false]);
        let html = elNew._presentSecurityHtml(d);
        checks.push(["security: the card shows locked 2/3, the alarm as armed and one door open",
          html.includes("2/3") && html.includes("Locked") && html.includes("ARMED") && html.includes("1 Open")
          && !html.includes("Lockdown")]);
        d = sec({ "lock.a": L("locked"), "alarm_control_panel.x": L("disarmed"), "alarm_control_panel.y": L("triggered") });
        checks.push(["security: with two alarm panels and none chosen the alarm row is left out", d.alarm === null]);
        d = sec({ "lock.a": L("locked"), "alarm_control_panel.x": L("disarmed"), "alarm_control_panel.y": L("triggered") },
          { security_alarm_entity: "alarm_control_panel.y" });
        checks.push(["security: the alarm chosen in Settings is the one shown", d.alarm === "triggered"]);
        html = elNew._presentSecurityHtml(sec({ "binary_sensor.d": D("off"), "alarm_control_panel.x": L("disarmed") },
          { security_alarm_entity: "" }, true));
        checks.push(["security: no locks leaves the big figure out; doors closed, alarm disarmed and lockdown on are shown",
          !html.includes("pc-big") && html.includes("Closed") && html.includes("Disarmed") && html.includes("Lockdown")]);
        d = sec({ "lock.front": L("locked"), "lock.thermo": L("unlocked"), "alarm_control_panel.x": L("armed_home") },
          { lockdown_exempt_locks: ["lock.thermo"], security_alarm_entity: "" });
        checks.push(["security: a lock left out of lockdown (a thermostat's child lock) is not counted",
          d.locks_total === 1 && d.locks_locked === 1]);
        d = sec({ "lock.thermo": L("unlocked"), "alarm_control_panel.x": L("armed_home") },
          { lockdown_exempt_locks: ["lock.thermo"], security_alarm_entity: "" });
        checks.push(["security: with only exempt locks there is no lock figure, just the alarm",
          d.locks_total === null && d.alarm === "armed_home"]);
        elNew._liveData.config = Object.assign({}, savedCfg, { lockdown_exempt_locks: [] });
        checks.push(["security: with nothing set up there is no card to show",
          sec({ "calendar.family": L("off") }, { security_alarm_entity: "" }, false) === null]);
        elNew._hass.states = saved; elNew._liveData.lockdown = lock; elNew._liveData.config = savedCfg;
        // It takes its turn in the real rotation after energy.
        elNew._liveData.lockdown = { active: false };
        elNew._hass.states = { "lock.a": L("locked"), "lock.b": L("locked") };
        const order = [];
        elNew._presentKinds = only("energy", "security");
        for (let i = 0; i < 3; i++) {
          card().click();
          await tick(150);
          const t = card().textContent;
          order.push(t.includes("Solar made") ? "energy" : t.includes("2/2") ? "security" : "none");
        }
        elNew._presentKinds = only("energy");
        checks.push(["security: it takes its turn in the rotation with energy",
          ["energy,security,energy", "security,energy,security"].includes(order.join(","))]);
        elNew._hass.states = saved; elNew._liveData.lockdown = lock;
      }
      // Date and time, who is home, and the gap between cards.
      {
        const saved = elNew._hass.states;
        const t = new Date(2026, 9, 15, 14, 32, 5).getTime();
        const clock = elNew._presentClockHtml(t);
        checks.push(["clock: shows the time and the date in words",
          clock.includes("32") && /Thursday/.test(clock) && /October/.test(clock) && clock.includes("15") && clock.includes("pc-big")]);
        const P = (s, name) => ({ state: s, attributes: { friendly_name: name } });
        elNew._hass.states = { "person.b": P("not_home", "Bee"), "person.a": P("home", "Ay"), "person.c": P("unavailable", "Cee"),
          "person.d": P("home", "Dee") };
        let hd = elNew._presentHomeData();
        let hh = elNew._presentHomeHtml(hd);
        checks.push(["home: counts the people at home, leaves out unavailable ones, and lists who is in and out",
          hd.total === 3 && hd.home === 2 && hh.includes("2/3") && hh.includes("Ay") && hh.includes("Bee")
          && !hh.includes("Cee") && hh.includes("HOME") && hh.includes("AWAY")
          && hh.indexOf("Ay") < hh.indexOf("Bee")]);
        elNew._hass.states = { "lock.a": { state: "locked", attributes: {} } };
        checks.push(["home: with nobody set up there is no card to show", elNew._presentHomeData() === null]);
        // Next event, from the calendars' own current-or-next event.
        const pad = (n) => String(n).padStart(2, "0");
        const fmt = (ms) => { const d = new Date(ms); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:00`; };
        const HR = 3600000, nowMs = Date.now();
        const C = (state, title, startMs, endMs, allDay = false) => ({ state, attributes: { message: title, start_time: fmt(startMs), end_time: fmt(endMs), all_day: allDay } });
        elNew._hass.states = {
          "calendar.far": C("off", "Far away", nowMs + 9 * 24 * HR, nowMs + 9 * 24 * HR + HR),
          "calendar.soon": C("off", "Dentist", nowMs + 3 * HR, nowMs + 4 * HR),
          "calendar.later": C("off", "Later one", nowMs + 30 * HR, nowMs + 31 * HR),
          "calendar.gone": C("unavailable", "Unavailable", nowMs + HR, nowMs + 2 * HR),
          "calendar.ended": C("off", "Over", nowMs - 5 * HR, nowMs - 4 * HR),
        };
        let cd = elNew._presentCalendarData();
        let ch = elNew._presentCalendarHtml(cd);
        checks.push(["calendar: picks the soonest event across calendars, skipping ended, unavailable and far off ones",
          cd && cd.title === "Dentist" && ch.includes("Calendar") && ch.includes("Dentist") && ch.includes("pc-big")]);
        elNew._hass.states = { "calendar.now": C("on", "In progress", nowMs - HR, nowMs + HR), "calendar.soon": C("off", "Dentist", nowMs + 3 * HR, nowMs + 4 * HR) };
        ch = elNew._presentCalendarHtml(elNew._presentCalendarData());
        checks.push(["calendar: an event that has started shows Now and its title", ch.includes("Now") && ch.includes("In progress")]);
        const tomorrow = new Date(); tomorrow.setDate(tomorrow.getDate() + 1); tomorrow.setHours(0, 0, 0, 0);
        elNew._hass.states = { "calendar.b": C("off", "Birthday", tomorrow.getTime(), tomorrow.getTime() + 24 * HR, true) };
        ch = elNew._presentCalendarHtml(elNew._presentCalendarData());
        checks.push(["calendar: an all day event shows the day in words, not a time", /Tomorrow/i.test(ch) && ch.includes("Birthday") && !/\d\d:\d\d/.test(ch)]);
        elNew._hass.states = { "calendar.x": { state: "off", attributes: {} }, "lock.a": { state: "locked", attributes: {} } };
        checks.push(["calendar: with no upcoming event there is no card", elNew._presentCalendarData() === null]);
        // Reminders still to come, from Nova's own store.
        const realWS2 = elNew._hass.callWS;
        let remRes = { items: [
          { label: "Take medicine", at: new Date(nowMs - 60000).toISOString().slice(0, 19), due: true },
          { label: "Call back", at: new Date(nowMs + 2 * HR).toISOString().slice(0, 19), due: false },
          { label: "Three", at: new Date(nowMs + 3 * HR).toISOString().slice(0, 19), due: false },
          { label: "Four", at: new Date(nowMs + 4 * HR).toISOString().slice(0, 19), due: false },
          { label: "Five", at: new Date(nowMs + 5 * HR).toISOString().slice(0, 19), due: false }] };
        elNew._hass.callWS = async (m) => (m.type === "nova/get_reminders" ? remRes : realWS2(m));
        const rd = await elNew._presentRemindersData();
        const rh = elNew._presentRemindersHtml(rd);
        checks.push(["reminders: shows the next one big, up to four rows, and Now for one that is due",
          rd.items.length === 5 && rh.includes("Reminder") && rh.includes("Take medicine") && rh.includes("Four")
          && !rh.includes("Five") && rh.includes("Now") && (rh.match(/class="pc-row"/g) || []).length === 4]);
        remRes = { items: [] };
        checks.push(["reminders: with none to come there is no card", (await elNew._presentRemindersData()) === null]);
        remRes = null;
        checks.push(["reminders: a failed or empty answer is no card, not an error", (await elNew._presentRemindersData()) === null]);
        elNew._hass.callWS = realWS2;
        elNew._hass.states = saved;
        // Indoor temperature and humidity, from the room cards' own readings.
        const savedAreas = elNew._liveData.areas;
        elNew._liveData.areas = [
          { name: "Lounge", temp: "21°C", humidity: "45%" }, { name: "Kitchen", temp: "23°C", humidity: "—" },
          { name: "Hall", temp: "—", humidity: "—" }, { name: "Study", temp: "—", humidity: "50%" },
          { name: "Bedroom", temp: "19°C", humidity: "55%" }, { name: "Spare", temp: "20°C", humidity: "40%" }];
        const cl = elNew._presentClimateData();
        const clh = elNew._presentClimateHtml(cl);
        checks.push(["climate: averages the rooms' readings, skips rooms with none, lists up to four",
          cl.temp === 20.75 && cl.unit === "°C" && cl.humidity === 47.5 && cl.rooms.length === 4
          && !cl.rooms.some(r => r.name === "Hall") && clh.includes("INDOOR") && clh.includes("Lounge")
          && clh.includes("21°C · 45%") && clh.includes("23°C") && !clh.includes("Spare")]);
        checks.push(["climate: the average shows no needless decimal (21 not 21.0) and keeps a real one (20.8)",
          elNew._presentClimateHtml({ temp: 21, unit: "°C", humidity: null, rooms: [] }).includes(">21°C<")
          && elNew._presentClimateHtml({ temp: 20.75, unit: "°C", humidity: null, rooms: [] }).includes(">20.8°C<")]);
        elNew._liveData.areas = [{ name: "Hall", temp: "—", humidity: "—" }];
        checks.push(["climate: with no room reporting anything there is no card", elNew._presentClimateData() === null]);
        elNew._liveData.areas = savedAreas;
        // Outside: the weather entity, in Home Assistant's own words when it gives them.
        const W = (state, attrs) => ({ state, attributes: attrs });
        elNew._hass.states = { "weather.home": W("rainy", { temperature: 14.4, humidity: 62, wind_speed: 18, wind_speed_unit: "km/h", temperature_unit: "°C" }) };
        let wd = elNew._presentWeatherData();
        let wh = elNew._presentWeatherHtml(wd);
        checks.push(["weather: shows the temperature, the condition, humidity and wind",
          wd.id === "weather.home" && wh.includes("Weather") && wh.includes("14") && wh.includes("°C") && wh.includes("Rainy")
          && wh.includes("62%") && wh.includes("18 km/h") && wh.includes("Humidity") && wh.includes("Wind speed")]);
        elNew._hass.formatEntityState = (st) => `HA:${st.state}`;
        elNew._hass.formatEntityAttributeName = (st, k) => `N:${k}`;
        elNew._hass.formatEntityAttributeValue = (st, k) => `V:${k}`;
        wh = elNew._presentWeatherHtml(wd);
        checks.push(["weather: uses Home Assistant's own names and values for the condition and rows when it has them",
          wh.includes("HA:rainy") && wh.includes("N:humidity") && wh.includes("V:wind_speed")]);
        delete elNew._hass.formatEntityState; delete elNew._hass.formatEntityAttributeName; delete elNew._hass.formatEntityAttributeValue;
        elNew._hass.states = { "weather.gone": W("unavailable", { temperature: 10 }),
          "sensor.garden_outdoor_temp": W("8.6", { device_class: "temperature", unit_of_measurement: "°C" }),
          "sensor.lounge_temp": W("21", { device_class: "temperature", unit_of_measurement: "°C" }) };
        wd = elNew._presentWeatherData();
        wh = elNew._presentWeatherHtml(wd);
        checks.push(["weather: with no weather entity it falls back to an outdoor temperature sensor, never an indoor one",
          wd.id === "sensor.garden_outdoor_temp" && wh.includes("9°C") && !wh.includes("pc-rows")]);
        elNew._hass.states = { "sensor.lounge_temp": W("21", { device_class: "temperature" }) };
        checks.push(["weather: with no outdoor source there is no card", elNew._presentWeatherData() === null]);
        elNew._hass.states = saved;
        // A card that has a refresh redraws while it is on show, and stops when it goes.
        let ticks = 0;
        elNew._presentKinds = () => ({ clk: { html: () => `<div class="pc-cap">T0</div>`, ambient: async () => ({}),
          refresh: () => `<div class="pc-cap">T${++ticks}</div>`, every: 30 } });
        card().click();
        await tick(250);
        const seenTicks = ticks, tt = card().textContent;
        clearInterval(elNew._presentCycleTimer);   // so nothing new comes up while this is checked
        card().click();
        const after = ticks, goneAtOnce = !shown();
        await tick(150);
        checks.push(["clock: a card that ticks redraws while on show and stops when it goes",
          goneAtOnce && seenTicks >= 3 && /^T\d+$/.test(tt) && tt !== "T0" && ticks === after]);
        elNew._presentCycleMs = 40;
        // The next card comes one cycle after the last one STARTED (so a card that
        // is tapped away early does not push the next one later), and each stays 8 s.
        elNew._presentKinds = () => ({ clk: { html: () => `<div class="pc-cap">NEXT</div>`, ambient: async () => ({}) } });
        if (shown()) card().click();
        clearInterval(elNew._presentCycleTimer);   // a quick first tick to get a card up, then the real cycle
        elNew._presentCycleTimer = setInterval(() => elNew._presentAmbient(), 40);
        elNew._presentCycleMs = 400;
        const seenCards = [], realOn = elNew._onPresentCard.bind(elNew);
        elNew._onPresentCard = (c) => { seenCards.push(c); return realOn(c); };
        await tick(120);
        const gapCard = seenCards.length ? Math.round(seenCards[0].expires - seenCards[0].created) : -1;
        card().click();                              // tapped away early
        await tick(100);
        const tooSoon = shown();
        await tick(400);
        const comesBack = shown();
        elNew._onPresentCard = realOn;
        checks.push(["ambient: an on screen card stays 8 seconds", gapCard === 8]);
        checks.push(["ambient: the next card comes one cycle after the last one started, even if that one was tapped away early",
          tooSoon === false && comesBack === true]);
        const built = fs.readFileSync(path.join(__dirname, "..", "custom_components/nova/frontend/nova-panel.js"), "utf8");
        checks.push(["ambient: the cycle is 9 seconds, so the next step follows an 8 second card after one second",
          /this\._presentCycleMs \|\| 9000/.test(built) && !/\|\| 16000/.test(built) && !/\|\| 20000/.test(built) && !/\|\| 90000/.test(built)]);
        elNew._presentKinds = only("energy");
        elNew._presentCycleMs = 40;
        clearInterval(elNew._presentCycleTimer);
        elNew._presentCycleTimer = setInterval(() => elNew._presentAmbient(), 40);
      }
      // The hero's greeting is a step in the rotation: every third step is a
      // fresh greeting (never the same twice running), and a time of day
      // greeting only comes up at its own hours.
      {
        clearInterval(elNew._presentCycleTimer);
        if (shown()) card().click();
        await tick(30);
        const names = (n) => { elNew._presentGreetEvery = n;
          const was = elNew._presentKinds;
          elNew._presentKinds = () => ({ a: {}, b: {}, c: {}, d: {} });
          const out = elNew._presentSteps().map(x => x[0]).join(",");
          elNew._presentKinds = was; return out; };
        const every3 = names(3), none = names(0);
        elNew._presentGreetEvery = 3;
        elNew._presentTurn = 0;
        elNew._heroGreeting = "Hello.";
        await elNew._presentAmbient();
        const greetStep = !elNew._presenting && !shown() && elNew._heroGreeting !== "Hello." && elNew._presentTurn === 1;
        await elNew._presentAmbient();
        const cardStep = shown() && card().textContent.includes("Solar made");
        elNew._presentGreetEvery = 0;
        clearInterval(elNew._presentCycleTimer);
        card().click();
        elNew._presentCycleTimer = setInterval(() => elNew._presentAmbient(), 40);
        const poolAt = (h) => { const seen = new Set(); elNew._heroGreeting = ""; for (let i = 0; i < 300; i++) seen.add(elNew._pickGreeting(h)); return seen; };
        const morning = poolAt(8), afternoon = poolAt(14), evening = poolAt(19), night = poolAt(3);
        let repeats = 0;
        elNew._heroGreeting = "";
        for (let i = 0; i < 300; i++) { const g = elNew._pickGreeting(8); if (g === elNew._heroGreeting) repeats++; elNew._heroGreeting = g; }
        checks.push(["greeting: it is a step in the rotation, in front of every third card",
          every3 === "greeting,a,b,c,greeting,d" && none === "a,b,c,d"]);
        checks.push(["greeting: its step changes the hero word and shows no card, and the next step is a card", greetStep && cardStep]);
        checks.push(["greeting: the time of day greeting only comes up at its own hours",
          morning.has("Good morning.") && !morning.has("Good evening.") && !morning.has("Good afternoon.")
          && afternoon.has("Good afternoon.") && !afternoon.has("Good morning.")
          && evening.has("Good evening.") && !evening.has("Good afternoon.")
          && !night.has("Good morning.") && !night.has("Good afternoon.") && !night.has("Good evening.")]);
        checks.push(["greeting: Hi, I'm Nova is in the pool and it is never the same twice in a row",
          morning.has("Hi, I'm Nova.") && morning.has("Hello.") && repeats === 0]);
      }
      card().click();
      elNew._liveData.config.hero_card_cycle = false;
      let before = energyCalls;
      await tick(200);
      checks.push(["ambient: with the setting off nothing is read and no card shows", !shown() && energyCalls === before]);
      elNew._liveData.config.hero_card_cycle = true;
      elNew._liveData.status.sleep = { state: "ASLEEP" };
      elNew._renderData();
      before = energyCalls;
      await tick(200);
      checks.push(["ambient: asleep, it stays quiet", !shown() && energyCalls === before && elNew._coreStateKey === "asleep"]);
      elNew._liveData.status.sleep = { state: "AWAKE" };
      elNew._renderData();
      const keepStates = elNew._hass.states, keepLock = elNew._liveData.lockdown;
      elNew._hass.states = {}; elNew._liveData.lockdown = { active: false };   // nothing to summarise for security either
      fixture = { status: { configured: false, solar: { w: null }, battery: { pct: null } },
        today: { configured: false, solar_kwh: null, grid_export_kwh: null, home_kwh: null } };
      await tick(200);
      checks.push(["ambient: with no energy set up there is no card", !shown()]);
      elNew._hass.states = keepStates; elNew._liveData.lockdown = keepLock;
      fixture = {
        status: { configured: true, solar: { w: 100 }, battery: { pct: 50 } },
        today: { configured: true, solar_kwh: 1, grid_export_kwh: 0, home_kwh: 2 },
      };
      elNew._currentTab = "setup"; elNew._render();
      before = energyCalls;
      await tick(200);
      checks.push(["ambient: off the Command Center the cycle stops and reads nothing", energyCalls === before && !elNew._presentCycleTimer]);
      elNew._presentCycleMs = 0; elNew._presentFirstMs = 0;
      delete elNew._presentKinds;
      delete elNew._presentGreetEvery;
      delete elNew._presentRepeats;
      elNew._hass.callWS = realWS;
    }
    elNew._liveData.status.sleep = sleepWas;
    global.requestAnimationFrame = realRaf;
    elNew._currentTab = "home"; elNew._render();
  }

  // 8.0.1: Decisions rows have four parts (time, kind, decision, outcome), so
  // they get their own grid. jsdom cannot lay anything out, so this pins the
  // rule itself; the layout was checked in a real browser.
  checks.push(["logs: Decisions rows use their own four column grid so the kind never overlaps the text",
    /\.new-decision-row\{grid-template-columns:150px minmax\(150px,230px\) minmax\(0,1fr\) auto/.test(elNew._css())
    && /\.new-decision-row \.new-log-cat\{white-space:normal/.test(elNew._css())]);

  // ── 9.0.0: the dock is gone. Under the hello: the welcome card, then
  // Ask Nova, Operational Mode beside Quick Actions (9.1.0) and Areas, in a grid.
  const modePanel = newRoot.getElementById("operationalModePanel");
  const heroEl = newRoot.querySelector(".hero");
  checks.push(
    ["command center: the welcome card, then the cards, come straight after the hello; Operational Mode has its own card",
      !!modePanel && !!heroEl && heroEl.nextElementSibling?.id === "onboardingMount"
      && heroEl.nextElementSibling.nextElementSibling?.classList.contains("grid")
      && !modePanel.querySelector("#qaRunAnalysis")
      && /Operational Mode/.test(modePanel.textContent || "")],
    ["command center: the old Activity list is gone; Nova's feed is in Activity",
      !newRoot.getElementById("feed") && !newRoot.getElementById("novaFeed")],
    ["command center: Operational Mode shows the modes, the active one and Auto",
      (() => {
        const body = newRoot.getElementById("operationalModeBody");
        return !!body && !body.querySelector(".stub-tag")
          && body.querySelectorAll(".mode-chip[data-mode]").length >= 2
          && body.querySelectorAll(".mode-chip-on").length === 1
          && !!body.querySelector('.toggle-btn[data-cfg-key="operational_mode_auto"]');
      })()],
    ["command center: Mode bindings (Lab and Movie) are tucked away until opened",
      (() => {
        const det = newRoot.querySelector("#operationalModeBody details.mode-bindings");
        return !!det && !det.open && !!det.querySelector('select[data-cfg-key="movie_area"]')
          && !!det.querySelector('input[data-cfg-key="movie_dim_pct"]');
      })()],
  );
  newRoot.querySelector('#operationalModeBody .mode-chip[data-mode="party"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["command center: clicking a mode calls nova/mode set",
    _modeSetCalls.some(c => c.mode === "party")]);
  newRoot.querySelector('#operationalModeBody .toggle-btn[data-cfg-key="operational_mode_auto"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["command center: the Auto toggle saves through nova/update_config",
    _updateConfigCalls.some(c => c.key === "operational_mode_auto" && c.value === false)]);
  const bindDet = newRoot.querySelector("#operationalModeBody details.mode-bindings");
  bindDet.open = true;
  bindDet.dispatchEvent(new newRoot.ownerDocument.defaultView.Event("toggle"));
  await elNew._fetchLiveData();
  checks.push(["command center: an open Mode bindings section stays open after a refresh",
    !!newRoot.querySelector("#operationalModeBody details.mode-bindings")?.open]);

  // ── New look: Settings tab (v7.94.0) ──
  // Patching `global`, not `window`: the component code runs via
  // window.eval() but this harness only copies specific globals once at
  // startup (see the forEach a few lines up) rather than giving eval'd
  // code true window scope, so a bare `cancelAnimationFrame(...)` call
  // inside the component resolves through Node's `global`, not `window`
  // (the same reason nova-panel.js's own reload code had to say
  // window.location.reload() explicitly instead of the bare form).
  let _cafCalls = 0;
  const _realCaf = global.cancelAnimationFrame.bind(global);
  global.cancelAnimationFrame = (h) => { _cafCalls++; return _realCaf(h); };

  const settingsTabBtn = Array.from(newRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup");
  settingsTabBtn.click();
  await new Promise(r => setTimeout(r, 20));
  let sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab renders the search box and group nav",
      !!sRoot.getElementById("settingsSearch") && sRoot.querySelectorAll(".settings-nav-btn").length === 8
      && !!sRoot.querySelector('.settings-nav-btn[data-settings-section="health"]')
      && !!sRoot.querySelector('.settings-nav-btn[data-settings-section="muted"]')],
    ["settings tab has every setting card, General real",
      sRoot.querySelectorAll(".settings-card").length === 28
      && /Sleep state/.test(sRoot.innerHTML) && /Announcements/.test(sRoot.innerHTML)],
    ["settings tab: Security Watch has its switches and numbers",
      ["security_watch_enabled", "security_watch_ha", "security_watch_radio", "security_watch_network"].every(k =>
        !!sRoot.querySelector(`.toggle-btn[data-cfg-key="${k}"]`))
      && ["security_token_age_days", "security_offline_minutes", "security_unknown_grace_minutes"].every(k =>
        !!sRoot.querySelector(`input.cfg-num[data-cfg-key="${k}"]`))],
    ["settings tab: the Update approvals switch is there and off by default (9.15.0)",
      !!sRoot.querySelector('.toggle-btn.off[data-cfg-key="update_approvals_enabled"]')],
    ["settings tab: General restores cognition, rich reasoning, and dashboard light controls",
      !!sRoot.querySelector('.toggle-btn[data-cfg-key="cognition_enabled"]')
      && !!sRoot.querySelector('.toggle-btn[data-cfg-key="rich_reasoning"]')
      && !!sRoot.querySelector('.toggle-btn[data-cfg-key="light_control_enabled"]')],
    ["settings tab: Room Speakers card is real, not a stub",
      (() => {
        const rs = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Room Speakers/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!rs && !rs.querySelector(".stub-tag") && rs.querySelectorAll(".new-room-speaker-select").length === 2;
      })()],
    ["settings tab: Person Honorifics card lists every person, preset vs custom rendered correctly",
      (() => {
        const ph = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Person Honorifics/.test(c.querySelector(".panel-title")?.textContent || ""));
        if (!ph || ph.querySelector(".stub-tag")) return false;
        const rows = ph.querySelectorAll(".person-honorific-row");
        if (rows.length !== 2) return false;
        // person.morgan -> "boss", a preset option, selected directly, custom input hidden
        const morganSel = ph.querySelector('select[data-person-id="person.morgan"]');
        const morganCustom = ph.querySelector('input[data-person-id="person.morgan"]');
        if (!morganSel || morganSel.value !== "boss" || !morganCustom.hidden) return false;
        // person.alex -> "captain", not a preset -> select shows "__custom__", input visible & prefilled
        const alexSel = ph.querySelector('select[data-person-id="person.alex"]');
        const alexCustom = ph.querySelector('input[data-person-id="person.alex"]');
        return alexSel && alexSel.value === "__custom__" && !alexCustom.hidden && alexCustom.value === "captain";
      })()],
    ["settings tab: Home layout card is real, not a stub",
      (() => {
        const rh = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Home layout/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!rh && !rh.querySelector(".stub-tag")
          && rh.querySelector('select[data-cfg-key="home_stories"]')
          && rh.querySelector('select[data-cfg-key="basement_mode"]')
          && !rh.querySelector('[data-cfg-key="residence_style"]') && !rh.querySelector('[data-cfg-key="home_bedrooms"]');
      })()],
    ["settings tab: a numeric field autosaves as a Number, matching Classic",
      (() => {
        const numInput = sRoot.querySelector('input[data-cfg-key="calendar_tight_gap_min"]');
        numInput.value = "25";
        numInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
        const call = _updateConfigCalls.find(c => c.key === "calendar_tight_gap_min");
        return !!call && call.value === 25;
      })()],
    ["settings tab: Operational Mode and Diagnostics moved out of Settings (8.0.0)",
      !Array.from(sRoot.querySelectorAll(".settings-card")).some(c =>
        /^(Operational Mode|Diagnostics)$/.test(c.querySelector(".panel-title")?.textContent?.trim() || ""))],
    ["settings tab: no card is silently missing (every card is real)",
      Array.from(sRoot.querySelectorAll(".settings-card")).every(c => !c.querySelector(".stub-tag"))],
    ["settings tab: Voice ID card shows the status, app address and fallback, without Nova's own entity (8.35.0)",
      (() => {
        const card = sRoot.getElementById("settings-card-voice_id");
        const uri = card && card.querySelector('input[data-cfg-key="voice_id_uri"]');
        const sel = card && card.querySelector('select[data-cfg-key="voice_id_fallback_stt"]');
        const opts = sel ? Array.from(sel.options).map(o => o.value) : [];
        return !!card && card.getAttribute("data-settings-group") === "voice"
          && !!uri && uri.value === "tcp://abc123-nova-voice-id:10350"
          && !!sel && sel.value === "stt.faster_whisper" && !opts.includes("stt.nova_voice_id")
          && /Connected/.test(card.textContent) && /v0\.1\.0 · tiny-int8/.test(card.textContent)
          && /Shown in the Nova Voice ID app's log/.test(card.textContent)
          && /Settings → Voice assistants/.test(card.textContent);
      })()],
    ["settings tab: Security Alarm card exposes the source and opt in lockdown controls",
      (() => {
        const card = sRoot.getElementById("settings-card-security_alarm");
        return !!card
          && !!card.querySelector('select[data-cfg-key="security_alarm_entity"]')
          && !!card.querySelector('button[data-cfg-key="lockdown_auto_on_arm"]');
      })()],
    ["settings tab: Security Alarm card has the opt in face stand down toggle, OFF, saying it never closes an open investigation",
      (() => {
        const card = sRoot.getElementById("settings-card-security_alarm");
        const t = card && card.querySelector('button[data-cfg-key="face_stand_down"]');
        return !!t && t.classList.contains("off") && t.textContent.trim() === "OFF"
          && /NEW intrusion investigation/.test(card.textContent)
          && /never closes an investigation that is already open/.test(card.textContent)
          && /photo or a lookalike/.test(card.textContent);
      })()],
    ["settings tab: Floor Plan Editor is real, with rooms and the drag canvas",
      (() => {
        const fpeCard = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Floor Plan Editor/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!fpeCard && !fpeCard.querySelector(".stub-tag") && !!fpeCard.querySelector("#fpnSvg")
          && !!fpeCard.querySelector(".fpn-drag-room");
      })()],
    ["settings tab: Floor Plan Editor has no Classic bridge left — openings/cameras/property/zones are all real here now",
      (() => {
        const fpeCard = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Floor Plan Editor/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!fpeCard && !fpeCard.querySelector("#fpnGoClassic")
          && !!fpeCard.querySelector("#opAddWindow") && !!fpeCard.querySelector("#fpnCamAdd")
          && !!fpeCard.querySelector("#fpnAddZone") && !!fpeCard.querySelector("#fpnAddProperty");
      })()],
    ["settings tab shows only the active group by default",
      Array.from(sRoot.querySelectorAll('.settings-card[data-settings-group="general"]')).every(c => !c.hidden)
      && Array.from(sRoot.querySelectorAll('.settings-card:not([data-settings-group="general"])')).every(c => c.hidden)],
  );

  // 9.2.0: Security Watch lists every check with its own switch.
  {
    await new Promise(r => setTimeout(r, 30));
    const list = sRoot.getElementById("secChecksList");
    const btns = Array.from(list?.querySelectorAll("button[data-sec-check]") || []);
    checks.push([`settings tab: Security Watch has a switch for each check (${btns.length})`,
      btns.length === 3 && btns.every(b => b.classList.contains("on"))
      && /UPnP is on/.test(list.textContent)]);
    const before = _updateConfigCalls.length;
    btns[0]?.click();
    await new Promise(r => setTimeout(r, 30));
    const saved = _updateConfigCalls.slice(before).find(c => c.key === "security_checks_off");
    checks.push(["settings tab: switching a check off saves it in security_checks_off",
      !!saved && saved.value === '["cloud_remote_ui_on"]']);
  }

  // Floor Plan Editor: floor-tab switch, Add Room, Save, and Units toggle.
  // Drag/resize itself isn't exercised here — jsdom implements neither
  // createSVGPoint nor getScreenCTM, so that math needs a real browser to
  // verify (same reason Classic's identical drag code isn't jsdom-tested).
  // Open the editor's Settings group first, as a person would: a hidden
  // section can't take focus (jsdom 30+ follows browsers on this).
  {
    const fpGroup = sRoot.getElementById("settings-card-floor_plan_editor").getAttribute("data-settings-group");
    sRoot.querySelector(`.settings-nav-btn[data-settings-section="${fpGroup}"]`).click();
    sRoot = elNew.shadowRoot;
  }
  sRoot.querySelector('.fpn-floor-tab[data-fpn-floor="2f"]').click();
  let fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: floor tab switch re-renders just that card with the other floor's rooms",
    fpeCardNow.querySelector('.fpn-floor-tab[data-fpn-floor="2f"]')?.classList.contains("active")
    && /MASTER BEDROOM/.test(fpeCardNow.textContent)
    && !/DOWNSTAIRS HALLWAY/.test(fpeCardNow.textContent)]);

  sRoot.getElementById("fpnAddRoom").click();
  nameNewRoom(sRoot, "Sun Room");
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Add Room appends a room to the working copy and redraws it",
    /SUN ROOM/.test(fpeCardNow.textContent)
    && fpeCardNow.querySelectorAll(".fpn-drag-room").length === 6]);   // 2f default has 5 rooms + this one

  sRoot.getElementById("fpnSave").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: Save writes floor_plan_rooms with the added room, not a full-page re-render",
    _updateConfigCalls.some(c => c.key === "floor_plan_rooms" && /Sun Room/.test(c.value))]);

  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#fpnUnits").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: Units toggle saves floor_plan_units",
    _updateConfigCalls.some(c => c.key === "floor_plan_units" && c.value === "metric")]);
  sRoot = elNew.shadowRoot;

  // Export/Import (ported from Classic — a manual layout backup/restore).
  // jsdom has no URL.createObjectURL, so Export can only be confirmed not
  // to throw (the real download itself needs a live browser); Import's
  // FileReader path jsdom does support fully, so that gets a real test.
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  let _exportThrew = false;
  try { fpeCardNow.querySelector("#fpnExport").click(); } catch (_e) { _exportThrew = true; }
  checks.push(["floor plan editor: Export button exists and doesn't throw",
    !_exportThrew]);

  const importFile = fpeCardNow.querySelector("#fpnImportFile");
  const fakeLayout = { "1f": { label: "1st Floor", viewBox: "0 0 320 150", rooms: [{ name: "Imported Room", x: 5, y: 5, w: 40, h: 30, type: "room" }] },
    // A hostile floor key and name: neither may add an element to the card.
    '2f"><img id="fpn-xss" src=x>': { label: 'Up"><img id="fpn-xss2" src=x>', rooms: [{ name: 'Hall"><img id="fpn-xss3" src=x>', x: 1, y: 1, w: 9, h: 9, type: "room" }] },
    "__proto__": { label: "x" } };
  const fakeFile = new window.File([JSON.stringify(fakeLayout)], "nova-floor-plan.json", { type: "application/json" });
  Object.defineProperty(importFile, "files", { value: [fakeFile], configurable: true });
  importFile.dispatchEvent(new window.Event("change"));
  // The FileReader and the redraw after it are async; on a busy machine they
  // can outlast a fixed pause, so wait (up to 10 s) for the imported room.
  for (let i = 0; i < 2000; i++) {
    fpeCardNow = elNew.shadowRoot.getElementById("settings-card-floor_plan_editor");
    if (fpeCardNow && /IMPORTED ROOM/.test(fpeCardNow.textContent)) break;
    await new Promise(r => setTimeout(r, 5));
  }
  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Import loads a layout file into the working copy",
    /IMPORTED ROOM/.test(fpeCardNow.textContent)]);
  checks.push(["floor plan editor: Import drops characters that could inject markup",
    !fpeCardNow.querySelector("#fpn-xss, #fpn-xss2, #fpn-xss3")
    && !fpeCardNow.innerHTML.includes("<img")]);

  // Devices on plan (Floor Plan Editor Phase 2): add a device, see its pin,
  // save it, remove it, and confirm the opacity slider persists.
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#fpnEntInput").value = "camera.front";
  fpeCardNow.querySelector("#fpnEntAdd").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Add device places a live-state pin on the plan",
    fpeCardNow.querySelectorAll(".fpn-ent").length === 1
    && /front/i.test(fpeCardNow.textContent)]);

  fpeCardNow.querySelector("#fpnSave").click();
  // Save re-renders the card; on a busy machine that can take longer than a
  // fixed pause, so wait (up to 10 s) for the write and the redrawn device chip.
  const savedEntities = () => _updateConfigCalls.some(
    c => c.key === "floor_plan_entities" && /camera\.front/.test(c.value));
  for (let i = 0; i < 2000; i++) {
    const card = elNew.shadowRoot.getElementById("settings-card-floor_plan_editor");
    if (savedEntities() && card?.querySelector(".fpn-ent-del")) break;
    await new Promise(r => setTimeout(r, 5));
  }
  checks.push(["floor plan editor: Save writes floor_plan_entities alongside the rooms",
    savedEntities()]);

  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector(".fpn-ent-del").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: removing a device chip clears its pin from the canvas",
    fpeCardNow.querySelectorAll(".fpn-ent").length === 0]);

  const fpnBgOp = fpeCardNow.querySelector("#fpnBgOp");
  fpnBgOp.value = "0.5";
  fpnBgOp.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: background opacity slider saves floor_plan_bg_opacity",
    _updateConfigCalls.some(c => c.key === "floor_plan_bg_opacity" && c.value === "0.5")]);
  sRoot = elNew.shadowRoot;

  // Outdoor zone + property line (Phase 3a): added as a polygon room / a
  // separate property config, rendered as draggable-vertex canvas elements.
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#fpnAddZone").click();
  nameNewRoom(sRoot, "Side Yard");
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Add Outdoor Zone places a draggable-vertex polygon",
    fpeCardNow.querySelectorAll(".fpn-zone").length === 1
    && fpeCardNow.querySelectorAll(".fpn-zone-vtx").length === 4
    && /SIDE YARD/.test(fpeCardNow.textContent)]);

  fpeCardNow.querySelector("#fpnAddProperty").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Add Property Line draws a 4-corner boundary and shows lot size",
    fpeCardNow.querySelectorAll(".fpn-prop-vtx").length === 4
    && /Lot:/.test(fpeCardNow.textContent)]);

  fpeCardNow.querySelector("#fpnSave").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: Save writes floor_plan_property alongside rooms/entities",
    _updateConfigCalls.some(c => c.key === "floor_plan_property" && /points/.test(c.value))]);

  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#fpnAddProperty").click();   // toggles to "Clear Property" once >=3 points exist
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: clicking Property again clears the boundary (window.confirm stubbed true)",
    fpeCardNow.querySelectorAll(".fpn-prop-vtx").length === 0]);
  sRoot = elNew.shadowRoot;

  // Cameras + AI coverage (Phase 3b): add a camera, aim it, compute coverage,
  // save, then remove it.
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#fpnCamAdd").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Add Camera places a pin with aim/FOV/range controls",
    fpeCardNow.querySelectorAll(".fpn-cam").length === 1
    && !!fpeCardNow.querySelector('.cam-field-new[data-cam="angle"]')
    && !!fpeCardNow.querySelector(".cam-io-new")
    && /INDOOR/.test(fpeCardNow.textContent)]);

  fpeCardNow.querySelector("#fpnCamCompute").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: Compute coverage calls nova/compute_camera_coverage",
    _coverageCalls.length === 1]);

  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#fpnSave").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: Save writes floor_plan_cameras",
    _updateConfigCalls.some(c => c.key === "floor_plan_cameras" && /"indoor":true/.test(c.value))]);

  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector(".cam-del-new").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: removing a camera clears its pin from the canvas",
    fpeCardNow.querySelectorAll(".fpn-cam").length === 0]);
  sRoot = elNew.shadowRoot;

  // Windows/doors/dormers (Phase 3c): add a window, see its wall marker,
  // save it, remove it.
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector("#opAddWindow").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: Add Window places a wall marker with wall/position/size controls",
    fpeCardNow.querySelectorAll(".fpn-op-marker").length === 1
    && !!fpeCardNow.querySelector('.op-field-new[data-op="wall"]')
    && !!fpeCardNow.querySelector('.op-field-new[data-op="pos"]')
    && /WINDOW/.test(fpeCardNow.textContent)]);

  fpeCardNow.querySelector("#fpnSave").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["floor plan editor: Save writes floor_plan_elements",
    _updateConfigCalls.some(c => c.key === "floor_plan_elements" && /"type":"window"/.test(c.value))]);

  sRoot = elNew.shadowRoot;
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  fpeCardNow.querySelector(".op-del-new").click();
  fpeCardNow = sRoot.getElementById("settings-card-floor_plan_editor");
  checks.push(["floor plan editor: removing an opening clears its wall marker",
    fpeCardNow.querySelectorAll(".fpn-op-marker").length === 0]);
  sRoot = elNew.shadowRoot;

  // ── Settings → Voice ID People (8.36.0): its own commands ──
  elNew._render();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  const vidCard = () => sRoot.getElementById("settings-card-voice_id");
  const vidText = () => vidCard()?.textContent || "";
  checks.push(["voice id: the identity switch is off by default and says voice is a hint, never a key (8.37.0)",
    (() => {
      const t = vidCard().querySelector('button[data-cfg-key="voice_id_identity"]');
      return !!t && t.classList.contains("off") && t.getAttribute("data-cfg-val") === "true"
        && /Speaker recognition/.test(vidText()) && /never a key/.test(vidText());
    })()]);
  vidCard().querySelector('button[data-cfg-key="voice_id_identity"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice id: the identity switch saves voice_id_identity through nova/update_config",
    _updateConfigCalls.some(c => c.key === "voice_id_identity" && c.value === true)]);
  sRoot = elNew.shadowRoot;
  const tokenField = sRoot.getElementById("vidToken");
  checks.push(["voice id: the token field is masked, filled from the app, with an eye that shows it",
    !!tokenField && tokenField.type === "password" && tokenField.value === "s3cret-token"
      && !vidText().includes("s3cret-token")
      && (() => { sRoot.getElementById("vidTokenEye").click(); return sRoot.getElementById("vidToken").type === "text"; })()]);
  checks.push(["voice id: People lists each person with the sample count, and hides hidden accounts",
    /Abi/.test(vidText()) && /8 recorded, 2 learned/.test(vidText()) && !/Guest Account/.test(vidText())
      && /Show hidden people \(1\)/.test(vidText())
      && !!vidCard().querySelector('.vid-rec[data-person="person.abi"]')
      && !!vidCard().querySelector('.vid-del[data-person="person.abi"]')
      && /rooms sound different/.test(vidText()) && /never in Nova/.test(vidText())]);
  checks.push(["voice id: the learning switch is off and disabled, with a hint, while identity is off (8.38.0)",
    (() => {
      const t = vidCard().querySelector('button[data-cfg-key="voice_id_learning"]');
      return !!t && t.disabled && t.classList.contains("off")
        && /Turn on "Speaker recognition" first\./.test(vidText());
    })()]);
  checks.push(["voice id: Remove learned shows only for people with learned samples",
    !!vidCard().querySelector('.vid-del-learned[data-person="person.abi"]')
      && !vidCard().querySelector('.vid-del-learned[data-person="person.guest"]')]);
  vidCard().querySelector('.vid-del-learned[data-person="person.abi"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice id: Remove learned sends source learned and refreshes the list",
    _vidCalls.some(c => c.type === "nova/voice_id_delete" && c.person === "person.abi" && c.source === "learned")
      && /Removed 2 learned samples for Abi\./.test(sRoot.getElementById("vidMsg").textContent)
      && _vidCalls.filter(c => c.type === "nova/voice_id_profiles").length >= 2]);
  vidCard().querySelector('.vid-rec[data-person="person.abi"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice id: Record voice starts on the chosen satellite and shows progress with Cancel",
    _vidCalls.some(c => c.type === "nova/voice_id_record" && c.person === "person.abi"
      && c.satellite === "assist_satellite.basement_nova")
      && /Recording Abi<img src=x onerror=window\.__vidXss=1>: 0 of 8/.test(vidText())
      && !vidCard().querySelector("#vidRecord img") && !window.__vidXss
      && !!sRoot.getElementById("vidCancel")
      && vidCard().querySelector('.vid-del[data-person="person.abi"]').disabled]);
  await new Promise(r => setTimeout(r, 2100));
  checks.push(["voice id: progress updates live while recording",
    /Recording Abi: 3 of 8/.test(vidText()) && _vidCalls.some(c => c.type === "nova/voice_id_record_status")]);
  sRoot.getElementById("vidCancel").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice id: Cancel ends it and keeps what was saved",
    /Recording cancelled\. 3 of 8 samples were saved\./.test(vidText())]);
  vidCard().querySelector('.vid-del[data-person="person.abi"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice id: Delete voice shows the app's answer (a wrong token)",
    _vidCalls.some(c => c.type === "nova/voice_id_delete" && c.person === "person.abi" && !c.all)
      && /token doesn't match/.test(sRoot.getElementById("vidMsg").textContent)]);
  sRoot.getElementById("vidDeleteAll").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice id: Delete all voice data sends all: true",
    _vidCalls.some(c => c.type === "nova/voice_id_delete" && c.all === true)
      && /Deleted all voice data \(1 people\)\./.test(sRoot.getElementById("vidMsg").textContent)]);

  // ── Settings → Voice Phrases (8.32.0): its own commands, never the
  // generic data-cfg-key autosave ──
  hass.states["script.heating_boost"] = { state: "off", attributes: { friendly_name: "Heating boost" } };
  hass.services = { shell_command: { heat_boost: {} } };
  elNew._render();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  let vpCard = sRoot.getElementById("settings-card-voice_phrases");
  const vpText = () => sRoot.getElementById("settings-card-voice_phrases")?.textContent || "";
  checks.push(["voice phrases: a real card in Voice & Speakers that lists the saved phrase",
    !!vpCard && vpCard.getAttribute("data-settings-group") === "voice" && !vpCard.querySelector(".stub-tag")
      && /House is cold/.test(vpText()) && /script\.heating_boost/.test(vpText())
      && !vpCard.querySelector("[data-cfg-key]")]);
  checks.push(["voice phrases: an entry that asks first says so, with a link to Voice Confirmation",
    /Asks first, because of Voice Confirmation/.test(vpText())
      && !!vpCard.querySelector('.vp-link[data-goto="voice_confirmation"]')]);
  checks.push(["voice phrases: the card help covers phone taps, shell commands and Home Assistant precedence",
    /need a tap on your phone/.test(vpText()) && /shell command runs without asking/.test(vpText())
      && /sentence triggers with the same words win/.test(vpText())]);
  sRoot.getElementById("vpTry").value = "the house is a bit cold";
  sRoot.getElementById("vpTryBtn").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice phrases: Try a sentence shows the match and runs nothing",
    /Matches "House is cold" \(flexible\)\. Nothing was run\./.test(sRoot.getElementById("vpTryResult").textContent)
      && _vpCalls.some(c => c.type === "nova/voice_phrases_test")
      && !_vpCalls.some(c => c.type === "nova/voice_phrases_save")]);
  sRoot.querySelector('.vp-edit[data-pid="vp_3f9c1a2b"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice phrases: Edit opens the editor filled from the entry, as a Script",
    sRoot.getElementById("vpName")?.value === "House is cold"
      && sRoot.querySelectorAll(".vp-phrase").length === 2
      && sRoot.getElementById("vpKind")?.value === "script"
      && sRoot.getElementById("vpEntity")?.value === "script.heating_boost"
      && !!sRoot.getElementById("vpAllowAi")]);
  sRoot.getElementById("vpKind").value = "shell";
  sRoot.getElementById("vpKind").dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice phrases: a shell command hides the AI switch and offers Home Assistant's shell commands",
    !sRoot.getElementById("vpAllowAi") && sRoot.getElementById("vpName")?.value === "House is cold"
      && !!sRoot.querySelector('#vpShell option[value="heat_boost"]')]);
  sRoot.getElementById("vpShell").value = "heat_boost";
  sRoot.getElementById("vpSave").click();
  await new Promise(r => setTimeout(r, 20));
  const vpSaved = _vpCalls.filter(c => c.type === "nova/voice_phrases_save").slice(-1)[0];
  checks.push(["voice phrases: Save sends the whole entry with the shell command and no AI",
    !!vpSaved && vpSaved.entry.phrase_id === "vp_3f9c1a2b"
      && vpSaved.entry.action.service === "shell_command.heat_boost" && !vpSaved.entry.action.target
      && vpSaved.entry.allow_ai === false && vpSaved.entry.phrases.length === 2
      && !sRoot.getElementById("vpName")]);
  sRoot.getElementById("vpAdd").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot.getElementById("vpEntity").value = "script.heating_boost";
  sRoot.getElementById("vpSave").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice phrases: a backend refusal stays in the editor and shows why",
    !!sRoot.getElementById("vpName") && /The name must be 1 to 60 characters/.test(sRoot.getElementById("vpErrors")?.textContent || "")]);
  sRoot.getElementById("vpCancel").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot.getElementById("vpEnabled").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["voice phrases: the switch uses its own command and redraws OFF",
    _vpCalls.some(c => c.type === "nova/voice_phrases_set_enabled" && c.enabled === false)
      && sRoot.getElementById("vpEnabled").classList.contains("off")
      && !_updateConfigCalls.some(c => c.key === "voice_phrases")]);

  // ── Settings → Home layout (8.30.0): door mapping and exit doors, moved
  // from the Residence tab when the 3D house was removed ──
  hass.states["cover.test_front_door"] = { state: "closed", attributes: { friendly_name: "Front Door Cover" } };
  elNew._render();
  sRoot = elNew.shadowRoot;
  let hlCard = sRoot.getElementById("settings-card-home_layout");
  checks.push(["residence tab: gone, with no 3D engine left in the panel",
    !sRoot.querySelector('.nav-tab[data-tab="residence"]') && typeof window.NOVA3D === "undefined"
      && !sRoot.getElementById("settings-card-residence_home")]);
  checks.push(["home layout: a Settings card in Home & Extras with stories, garage, basement and the door rows",
    !!hlCard && hlCard.getAttribute("data-settings-group") === "home"
      && !!hlCard.querySelector('select[data-cfg-key="home_stories"]')
      && !!hlCard.querySelector('select[data-cfg-key="garage_mode"]')
      && !!hlCard.querySelector('select[data-cfg-key="basement_mode"]')
      && hlCard.querySelectorAll(".door-map-sel-new").length === elNew._visibleDoorSlots().length]);
  const doorMapSel = hlCard.querySelector('.door-map-sel-new[data-slot="front"]');
  doorMapSel.value = "cover.test_front_door";
  doorMapSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["home layout: mapping a door slot to an entity saves door_mapping",
    _updateConfigCalls.some(c => c.key === "door_mapping" && c.value === JSON.stringify({ front: "cover.test_front_door" }))]);

  // ── Garage only where one exists (8.26.0) ──
  sRoot = elNew.shadowRoot;
  hlCard = sRoot.getElementById("settings-card-home_layout");
  const hlText = hlCard?.textContent || "";
  checks.push(["home layout: a garage home shows the garage door rows and the back door label",
    !!hlCard.querySelector('.door-map-sel-new[data-slot="kitchen_garage"]')
      && !!hlCard.querySelector('.door-map-sel-new[data-slot^="garage"]:not([data-slot="garage_rear"])')
      && /Back \/ Rear Door/.test(hlText) && !/Garage Side/.test(hlText)]);
  checks.push(["home layout: exit doors list each picked door with the checks that cover it",
    /Garden door/.test(hlText) && /Already checked by:/.test(hlText) && /Lockdown/.test(hlText)
      && /Not in Nova's safety checks/.test(hlText) && /Entity not found/.test(hlText)]);
  const exitSaves = () => _updateConfigCalls.filter(c => c.key === "exit_doors");
  const priorExitSaves = exitSaves().length;
  sRoot.getElementById("resExitAdd").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["home layout: Add with nothing picked adds nothing", exitSaves().length === priorExitSaves]);
  sRoot = elNew.shadowRoot;
  const exitPick = sRoot.getElementById("resExitPick");
  checks.push(["home layout: the exit door picker suggests candidates first",
    exitPick.querySelector("optgroup option")?.value === "binary_sensor.back_door"]);
  exitPick.value = "binary_sensor.back_door";
  sRoot.getElementById("resExitName").value = "Back";
  sRoot.getElementById("resExitAdd").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["home layout: picking a door and Add saves it with the user's name",
    exitSaves().length === priorExitSaves + 1
      && JSON.parse(exitSaves().slice(-1)[0].value).some(x => x.entity_id === "binary_sensor.back_door" && x.name === "Back")]);
  sRoot = elNew.shadowRoot;
  {
    const realData = elNew._data.bind(elNew);
    const doorRows = () => elNew._renderDoorMappingNew(elNew._data()) + elNew._renderExitDoors(elNew._data());
    const parse = html => new sRoot.ownerDocument.defaultView.DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
    const noGarage = { ...realData(), config: { ...realData().config, has_garage: false, garage_bays: 2,
      door_mapping: { garage: "cover.test_front_door", kitchen_garage: "lock.garden_door" } } };
    elNew._data = () => noGarage;
    const rowsHtml = doorRows();
    const sentHtml = elNew._sentinelRulesCardBody();
    const homeHtml = elNew._homeLayoutCardBody();
    const plan = elNew._defaultFloorPlan();
    elNew._data = realData;
    const doc = parse(rowsHtml);
    checks.push(["no garage: the door rows and exit doors never show the word garage", !/garage/i.test(doc.body.textContent)]);
    checks.push(["no garage: hidden garage rows keep their saved slots out of view only",
      !doc.querySelector('[data-slot="garage"]') && !doc.querySelector('[data-slot="kitchen_garage"]')
        && !!doc.querySelector('[data-slot="garage_rear"]') && !!doc.querySelector('[data-slot="front"]')
        && noGarage.config.door_mapping.garage === "cover.test_front_door"]);
    checks.push(["no garage: the Sentinel list hides the garage rule toggle", !/garage/i.test(sentHtml)]);
    checks.push(["no garage: Garage bays is hidden, the Garage setting stays",
      !/garage_bays/.test(homeHtml) && /data-cfg-key="garage_mode"/.test(homeHtml)]);
    const rooms1f = plan["1f"].rooms.map(r => r.name);
    checks.push(["no garage: the default floor plan has a front door and a back door and no garage",
      !rooms1f.some(n => /garage/i.test(n)) && rooms1f.includes("Front Door") && rooms1f.includes("Back Door")]);
    {
      // ── Rooms only where they exist (8.27.0) ──
      const plain = { ...realData(), config: { ...realData().config, has_garage: false, home_stories: "1",
        home_features: { basement: false, utility: false },
        door_mapping: { basement: "", front: "cover.test_front_door" } } };
      elNew._data = () => plain;
      const html = doorRows();
      const plainPlan = elNew._defaultFloorPlan();
      const withUtility = { ...plain, config: { ...plain.config, home_features: { basement: false, utility: true } } };
      elNew._data = () => withUtility;
      const utilityPlan = elNew._defaultFloorPlan();
      const withBasement = { ...plain, config: { ...plain.config, home_stories: "1.5", home_features: { basement: true, utility: false } } };
      elNew._data = () => withBasement;
      const bHtml = doorRows();
      const bPlan = elNew._defaultFloorPlan();
      elNew._data = realData;
      const pdoc = parse(html), bdoc = parse(bHtml);
      const names = p => Object.values(p).flatMap(f => (f.rooms || []).map(r => r.name));
      checks.push(["no basement: no Cellar / Bulkhead or Basement door rows",
        !pdoc.querySelector('[data-slot="cellar"]') && !pdoc.querySelector('[data-slot="basement"]')
          && !/basement|cellar|bulkhead/i.test(pdoc.body.textContent)
          && !!pdoc.querySelector('[data-slot="garage_rear"]')]);
      checks.push(["no basement: the default plan has no basement floor, stairs, utility room or device labels",
        !plainPlan.bsmt && !plainPlan["2f"] && !names(plainPlan).some(n => /^(Stairs|Utility Room|Basement)$/.test(n))
          && names(plainPlan).includes("Front Door") && names(plainPlan).includes("Back Door")]);
      checks.push(["utility area: the space the garage used is a utility room", names(utilityPlan).includes("Utility Room")]);
      checks.push(["basement home: the Cellar / Bulkhead and Basement rows show, the plan has a basement but no device labels",
        !!bdoc.querySelector('[data-slot="cellar"]') && !!bdoc.querySelector('[data-slot="basement"]')
          && !!bPlan.bsmt && !bPlan.bsmt.labels && names(bPlan).includes("Stairs")]);
    }
  }
  delete hass.states["cover.test_front_door"];
  sRoot = elNew.shadowRoot;

  // Person Honorifics: picking "Custom…" reveals the text input without saving
  // yet (nothing to save), then typing+blurring the custom input saves it.
  const morganSel = sRoot.querySelector('select[data-person-id="person.morgan"]');
  const priorPersonHonorificSaves = _updateConfigCalls.filter(c => c.key === "person_honorifics").length;
  morganSel.value = "__custom__";
  morganSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  // No `await` here on purpose: revealing the custom input is synchronous
  // (no save, so nothing to wait on) — waiting risks a still-in-flight
  // re-render from an earlier test's save landing here and clobbering this
  // synchronous DOM mutation before it's asserted.
  const morganCustomAfterPick = sRoot.querySelector('input[data-person-id="person.morgan"]');
  checks.push(["settings tab: Person Honorifics — picking Custom… reveals the input without an unwanted save",
    !morganCustomAfterPick.hidden
    && _updateConfigCalls.filter(c => c.key === "person_honorifics").length === priorPersonHonorificSaves]);
  morganCustomAfterPick.value = "boss lady";
  morganCustomAfterPick.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Person Honorifics — custom text input autosaves into the per-person JSON dict",
    _updateConfigCalls.some(c => c.key === "person_honorifics"
      && JSON.parse(c.value)["person.morgan"] === "boss lady"
      && JSON.parse(c.value)["person.alex"] === "captain")]);  // Existing override untouched
  sRoot = elNew.shadowRoot;
  const alexSelForDefault = sRoot.querySelector('select[data-person-id="person.alex"]');
  alexSelForDefault.value = "";
  alexSelForDefault.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Person Honorifics — picking “— use default —” removes that person's override entirely",
    _updateConfigCalls.some(c => c.key === "person_honorifics" && !("person.alex" in JSON.parse(c.value)))]);
  sRoot = elNew.shadowRoot;

  // Diagnostics tab (8.0.0): fetched once on first entry (async), so give it
  // a beat to land and re-render before asserting on its content.
  elNew._settingsSection = "health";
  const diagTabBtn = Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup");
  checks.push(["Diagnostics is reached through Setup", !!diagTabBtn]);
  diagTabBtn.click();
  if (elNew._currentTab === "setup") elNew._render();
  await new Promise(r => setTimeout(r, 20));
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["diagnostics tab: the Diagnostics panel is real and merges Classic's two diagnostics cards",
      (() => {
        const diagCard = sRoot.querySelector(".diag-panel");
        return !!diagCard && !diagCard.querySelector(".stub-tag")
          && /LLM/.test(diagCard.textContent) && /TTS — Nova voice test/.test(diagCard.textContent)
          && !!diagCard.querySelector('[data-svc="nova.test_tts"]');
      })()],
    ["settings tab: Diagnostics service-test button calls the HA service",
      (() => {
        const ttsBtn = sRoot.querySelector('[data-svc="nova.test_tts"]');
        ttsBtn.click();
        return true; // assert the resulting call below, after the microtask settles
      })()],
  );
  await new Promise(r => setTimeout(r, 10));
  checks.push(["settings tab: Diagnostics service call reached hass.callService",
    _serviceCalls.some(c => c.domain === "nova" && c.service === "test_tts")]);

  // Post-v7.103.1 layout polish: Setup Doctor, Provider Activity and Service
  // tests all use Nova's normal prominent .panel-head > .panel-title pattern
  // (same element as the Diagnostics card's own title), replacing the small
  // .mode-bind-head diagnostic-label style everywhere it was used as a real
  // heading. The divider that used to be baked into .mode-bind-head's own
  // border-top (lost when Setup Doctor moved off that class) is restored as
  // a standalone empty .mode-bind-head spacer between the main Diagnostics
  // section and Setup Doctor — same class, same CSS, no new line style.
  // Individual check rows (Core services and Setup Doctor) now render their
  // name and OK/OFF/IDLE/WARN/DOWN status as separate sibling elements
  // inside the existing two-column .cfg-row pattern (the same one the
  // Core-services aggregate summary already used), instead of appending the
  // status into the label's own text.
  const diagCardOf = (root) => root.querySelector(".diag-panel");
  const rowFor = (diagCard, labelText) => Array.from(diagCard.querySelectorAll(".cfg-row"))
    .find(r => r.querySelector("label")?.textContent.trim() === labelText);
  checks.push(
    ["settings tab: Provider Activity section renders its heading with an empty result",
      (() => {
        const diagCard = diagCardOf(sRoot);
        return !!diagCard && /Provider Activity/.test(diagCard.textContent)
          && /No provider activity yet/.test(diagCard.textContent);
      })()],
    ["settings tab: Setup Doctor, Provider Activity and Service tests all use the same .panel-head > .panel-title heading pattern",
      (() => {
        const diagCard = diagCardOf(sRoot);
        if (!diagCard) return false;
        const referenceTitle = diagCard.querySelector(".panel-title"); // the card's own "Diagnostics" title — the reference prominent heading
        const titleFor = (text) => Array.from(diagCard.querySelectorAll(".panel-title")).find(h => h.textContent.trim() === text);
        const matchesReference = (el) => !!el && !!referenceTitle
          && el.tagName === referenceTitle.tagName
          && el.className === referenceTitle.className
          && el.parentElement?.className === "panel-head";
        const noneStillSmall = ["Setup Doctor", "Provider Activity", "Service tests"].every(text =>
          !Array.from(diagCard.querySelectorAll(".mode-bind-head")).some(h => h.textContent.trim() === text));
        return matchesReference(titleFor("Setup Doctor"))
          && matchesReference(titleFor("Provider Activity"))
          && matchesReference(titleFor("Service tests"))
          && noneStillSmall;
      })()],
    ["settings tab: a divider (the existing empty .mode-bind-head spacer) sits between the main Diagnostics section and Setup Doctor",
      (() => {
        const diagCard = diagCardOf(sRoot);
        if (!diagCard) return false;
        const setupTitle = Array.from(diagCard.querySelectorAll(".panel-title")).find(h => h.textContent.trim() === "Setup Doctor");
        const dividers = Array.from(diagCard.querySelectorAll(".mode-bind-head")).filter(h => h.textContent.trim() === "");
        return !!setupTitle && dividers.some(d =>
          d.compareDocumentPosition(setupTitle) & Node.DOCUMENT_POSITION_FOLLOWING);
      })()],
    ["settings tab: Core services aggregate summary row is unchanged — label left, rolled-up status right",
      (() => {
        const diagCard = diagCardOf(sRoot);
        const row = rowFor(diagCard, "Core services");
        const status = row?.querySelector("span");
        return !!row && !!status && /3\/4 CORE SERVICES HEALTHY/.test(status.textContent)
          && row.children.length === 2 && row.children[0].tagName === "LABEL" && row.children[1] === status;
      })()],
    ["settings tab: Core-services check labels and statuses are separate elements, status right-aligned via .cfg-row",
      (() => {
        const diagCard = diagCardOf(sRoot);
        const row = rowFor(diagCard, "LLM");
        const status = row?.querySelector("span.diag-ok");
        return !!row && !!status && row.classList.contains("cfg-row")
          && row.querySelector("label").textContent.trim() === "LLM"
          && status.textContent.trim() === "OK"
          && !row.querySelector("label").textContent.includes("OK");
      })()],
    ["settings tab: HOMER diagnostic sub-agent shows as available, no toggle (Phase 7, v7.111.0)",
      (() => {
        const diagCard = diagCardOf(sRoot);
        const row = rowFor(diagCard, "HOMER — diagnostic sub-agent");
        const status = row?.querySelector("span.diag-ok");
        return !!row && !!status && status.textContent.trim() === "AVAILABLE"
          && !row.querySelector("button")
          && /read-only/i.test(diagCard.textContent)
          && /never control anything/i.test(diagCard.textContent);
      })()],
  );
  // Host Health is a Settings card: back to Settings for its checks.
  Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;

  // Host Health (Phase 10, v7.112.0) — its own settings card.
  const hostHealthCardOf = (root) => Array.from(root.querySelectorAll(".settings-card"))
    .find(c => /^Host Health$/.test(c.querySelector(".panel-title")?.textContent?.trim() || ""));
  checks.push(
    ["settings tab: Host Health section is present, real (not a stub)",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        return !!hc && !hc.querySelector(".stub-tag");
      })()],
    ["settings tab: Host Health master toggle reflects enabled state",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const btn = hc?.querySelector('button[data-cfg-key="host_health_enabled"]');
        return !!btn && btn.classList.contains("on") && btn.textContent.trim() === "ON";
      })()],
    ["settings tab: Host Health has a separate alert toggle from the master toggle",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const alertBtn = hc?.querySelector('button[data-cfg-key="host_health_alerts_enabled"]');
        const masterBtn = hc?.querySelector('button[data-cfg-key="host_health_enabled"]');
        // Fixture: enabled=true, alerts=false — two independent toggles, not one.
        return !!alertBtn && !!masterBtn && alertBtn !== masterBtn
          && masterBtn.classList.contains("on") && alertBtn.classList.contains("off");
      })()],
    ["settings tab: Host Health has an infrastructure audit room select with none + every area, preselected",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const sel = hc?.querySelector('select.cfg-field[data-cfg-key="infrastructure_audit_area"]');
        const opts = sel ? Array.from(sel.querySelectorAll("option")).map(o => o.value) : [];
        return !!sel && opts[0] === "" && opts.includes("garage") && opts.includes("kitchen")
          && sel.value === "kitchen";
      })()],
    ["settings tab: Host Health persistence/cooldown are bounded numeric inputs",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const pers = hc?.querySelector('input[data-cfg-key="host_health_persistence_minutes"]');
        const cool = hc?.querySelector('input[data-cfg-key="host_health_cooldown_minutes"]');
        return !!pers && !!cool && pers.min === "2" && pers.max === "120"
          && cool.min === "5" && cool.max === "720";
      })()],
    ["settings tab: Host Health shows an auto-detected mapping as OK",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        return /Processor use/.test(hc.textContent) && /\bOK\b/.test(hc.textContent);
      })()],
    ["settings tab: Host Health offers a manual-mapping select for an ambiguous metric",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const sel = hc?.querySelector('select.host-health-map-select[data-metric-key="memory_pressure_some"]');
        return !!sel && sel.querySelectorAll("option").length === 3  // placeholder + 2 candidates
          && /PICK ONE/.test(hc.textContent);
      })()],
    ["settings tab: Host Health manual mapping select preselects the current mapping",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const sel = hc?.querySelector('select.host-health-map-select[data-metric-key="disk_percent"]');
        return !!sel && sel.value === "sensor.disk_root";
      })()],
    ["settings tab: Host Health shows missing-entity setup guidance naming System Monitor",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        return /DISABLED/.test(hc.textContent) && /MISSING/.test(hc.textContent)
          && /System Monitor/.test(hc.textContent)
          && /Processor temperature/.test(hc.textContent) && /Swap usage/.test(hc.textContent);
      })()],
    ["settings tab: Host Health shows a live available reading's value",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        return /42%/.test(hc.textContent);
      })()],
    ["settings tab: Host Health manual-mapping select saves via JSON-stringified update_config",
      (() => {
        const hc = hostHealthCardOf(sRoot);
        const sel = hc?.querySelector('select.host-health-map-select[data-metric-key="memory_pressure_some"]');
        sel.value = "sensor.mem_p_b";
        sel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
        return true; // assert the resulting call below, after the microtask settles
      })()],
  );
  await new Promise(r => setTimeout(r, 10));
  checks.push(["settings tab: Host Health mapping-select change reached nova/update_config with a JSON string value",
    _updateConfigCalls.some(c => c.key === "host_health_mappings"
      && typeof c.value === "string"
      && JSON.parse(c.value).memory_pressure_some === "sensor.mem_p_b")]);

  // ── Locks left out of lockdown (8.29.0) ──
  {
    const card = sRoot.getElementById("settings-card-security_alarm");
    checks.push(["settings tab: Security Alarm card lists the locks left out of lockdown, with add and remove",
      !!card && /Locks left out of lockdown/.test(card.textContent) && /Keypad Lock/.test(card.querySelector("#newExemptLockChips")?.textContent || "")
        && !!card.querySelector(".new-exempt-lock-del") && !!card.querySelector("#newExemptLockAdd")
        && /"unlocked" lists/.test(card.textContent)]);
    checks.push(["settings tab: the exempt lock picker offers only the home's own locks",
      Array.from(card.querySelectorAll("#newExemptLockList option")).every(o => o.value.startsWith("lock."))
        && Array.from(card.querySelectorAll("#newExemptLockList option")).some(o => o.value === "lock.side_door")]);
    const saves = () => _updateConfigCalls.filter(c => c.key === "lockdown_exempt_locks");
    const before = saves().length;
    card.querySelector("#newExemptLockInput").value = "light.not_a_lock";
    card.querySelector("#newExemptLockAdd").click();
    await new Promise(r => setTimeout(r, 20));
    checks.push(["settings tab: a non lock cannot be added to the exempt list", saves().length === before]);
    const card2 = sRoot.getElementById("settings-card-security_alarm");
    card2.querySelector("#newExemptLockInput").value = "lock.side_door";
    card2.querySelector("#newExemptLockAdd").click();
    await new Promise(r => setTimeout(r, 20));
    checks.push(["settings tab: adding a lock saves the list as JSON through nova/update_config",
      saves().length === before + 1
        && JSON.stringify(JSON.parse(saves().slice(-1)[0].value)) === JSON.stringify(["lock.keypad", "lock.side_door"])]);
    sRoot = elNew.shadowRoot;
  }

  // Disabled state: rendered directly from the card-body method against an
  // isolated, overridden _data() — avoids disturbing the shared live-
  // rendered element/config used by every other check in this file.
  checks.push(
    ["settings tab: Host Health disabled state grays out alerts/persistence/cooldown controls",
      (() => {
        const realData = elNew._data.bind(elNew);
        elNew._data = () => ({
          ...realData(),
          config: { ...realData().config, host_health_enabled: false, host_health_alerts_enabled: false },
        });
        const html = elNew._hostHealthCardBody();
        elNew._data = realData;
        const doc = new sRoot.ownerDocument.defaultView.DOMParser().parseFromString(
          `<div>${html}</div>`, "text/html");
        const alertsBtn = doc.querySelector('button[data-cfg-key="host_health_alerts_enabled"]');
        const persInput = doc.querySelector('input[data-cfg-key="host_health_persistence_minutes"]');
        const masterBtn = doc.querySelector('button[data-cfg-key="host_health_enabled"]');
        return !!alertsBtn && alertsBtn.hasAttribute("disabled")
          && !!persInput && persInput.hasAttribute("disabled")
          && !!masterBtn && !masterBtn.hasAttribute("disabled")  // master toggle always usable
          && masterBtn.classList.contains("off");
      })()],
  );
  // Setup Doctor lives on the Diagnostics tab.
  elNew._settingsSection = "health";
  Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
  elNew._render();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  // Setup Doctor's own check rows only render once nova/get_setup_health
  // returns a non-core-service check; the default mock leaves it in its
  // "Loading…" state (exercised by the heading-pattern check above), so
  // fetch a realistic payload here to prove the row layout itself.
  const setupHealthCallWS = hass.callWS;
  hass.callWS = async (m) => {
    if (m.type === "nova/get_setup_health") return { checks: [
      { key: "room_speakers", name: "Room speakers", status: "warn", detail: "2 rooms missing a speaker", suggested_fix: "assign one in Settings" },
    ] };
    return setupHealthCallWS(m);
  };
  await elNew._fetchDiagnosticsData();
  sRoot = elNew.shadowRoot;
  checks.push(["settings tab: Setup Doctor labels and statuses are separate elements, status right-aligned via .cfg-row",
    (() => {
      const diagCard = diagCardOf(sRoot);
      const row = rowFor(diagCard, "Room speakers");
      const status = row?.querySelector("span.diag-warn");
      return !!row && !!status && row.classList.contains("cfg-row")
        && row.querySelector("label").textContent.trim() === "Room speakers"
        && status.textContent.trim() === "WARN"
        && !row.querySelector("label").textContent.includes("WARN");
    })()]);
  hass.callWS = setupHealthCallWS;
  await elNew._fetchDiagnosticsData();
  sRoot = elNew.shadowRoot;
  // Presence sensors moved here from the Residence tab (8.30.0).
  await elNew._fetchMmwaveNew();
  sRoot = elNew.shadowRoot;
  checks.push(["diagnostics: Presence sensors lists live per room presence after fetch",
    /Kitchen/.test(sRoot.getElementById("resMmwaveList")?.textContent || "")
    && /OCCUPIED/.test(sRoot.getElementById("resMmwaveSummary")?.textContent || "")]);
  const providerActivityCallWS = hass.callWS;
  hass.callWS = async (m) => {
    if (m.type === "nova/get_provider_activity") throw new Error("boom");
    return providerActivityCallWS(m);
  };
  await elNew._fetchDiagnosticsData();
  sRoot = elNew.shadowRoot;
  checks.push(["settings tab: Provider Activity shows a distinct error state when the request fails",
    (() => {
      const diagCard = diagCardOf(sRoot);
      return !!diagCard && /Provider Activity/.test(diagCard.textContent) && /Couldn't load provider activity\./.test(diagCard.textContent);
    })()]);
  hass.callWS = providerActivityCallWS;
  // Totals and cost on the Provider Activity card: a priced model shows both,
  // an unpriced one shows its totals only, and an unpriced one with no usage
  // shows neither. Drawn straight from the card's body, no second element.
  const activityEntry = (extra) => ({ provider: "openai", model: "gpt-x", role: "llm",
    location: "cloud", call_count: 2, success_count: 2, failure_count: 0,
    avg_latency_ms: 100, avg_input_tokens: 1, avg_output_tokens: 1, ...extra });
  const savedActivity = elNew._providerActivity, savedCurrency = elNew._providerCurrency;
  elNew._providerCurrency = "£";
  elNew._providerActivity = [{ day: "2026-01-01", entries: [
    activityEntry({ input_tokens: 2000000, output_tokens: 500000, cost: 13.5 }),
    activityEntry({ model: "free-model", input_tokens: 10, output_tokens: 5, cost: null }),
    activityEntry({ model: "silent", input_tokens: null, output_tokens: null, cost: null })] }];
  const activityHtml = elNew._providerActivityCardBody();
  checks.push(["settings tab: Provider Activity shows total tokens and an estimated cost",
    /total tokens in\/out 2,000,000\/500,000/.test(activityHtml) && /cost £13\.50/.test(activityHtml)],
  ["settings tab: Provider Activity shows no cost for an unpriced model, and no totals without usage",
    (activityHtml.match(/cost /g) || []).length === 1
      && (activityHtml.match(/total tokens in\/out/g) || []).length === 2]);
  elNew._providerActivity = savedActivity;
  elNew._providerCurrency = savedCurrency;
  await elNew._fetchDiagnosticsData();
  sRoot = elNew.shadowRoot;
  // Back to Settings for the checks that follow.
  Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;

  // Toggling a real General setting saves through the same nova/update_config
  // contract Classic uses.
  const announceToggle = sRoot.querySelector('.toggle-btn[data-cfg-key="announcements_enabled"]');
  announceToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab toggle saves via nova/update_config",
    _updateConfigCalls.some(c => c.key === "announcements_enabled")]);
  sRoot = elNew.shadowRoot;
  const outLang = sRoot.querySelector('select[data-cfg-key="output_language"]');
  const outLangNames = outLang ? Array.from(outLang.options).slice(1).map(o => o.textContent) : [];
  checks.push(["settings tab: Nova speaks is Auto by default, then languages sorted by name, and says the panel language is separate",
    !!outLang && outLang.value === "auto" && /^Auto/.test(outLang.options[0].textContent)
    && outLangNames.length > 20 && outLangNames.join("|") === [...outLangNames].sort((x, y) => x.localeCompare(y)).join("|")
    && Array.from(outLang.options).some(o => o.value === "de" && o.textContent === "German")
    && /not affected/.test(outLang.parentElement.nextElementSibling?.textContent || "")]);
  outLang.value = "de";
  outLang.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Nova speaks saves output_language through nova/update_config",
    _updateConfigCalls.some(c => c.key === "output_language" && c.value === "de")]);
  // Traditional Chinese is its own choice: picking it saves "zh-Hant", and a
  // saved "zh-Hant" (or "zh-TW") shows as that choice, so the next save keeps
  // it. An old saved "zh" still shows as Simplified Chinese.
  const speaksAfter = async (saved) => {
    PANEL.config.output_language = saved;
    elNew._render();
    await new Promise(r => setTimeout(r, 20));
    return elNew.shadowRoot.querySelector('select[data-cfg-key="output_language"]');
  };
  let zhSel = await speaksAfter("de");
  zhSel.value = "zh-Hant";
  zhSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  const savedHant = _updateConfigCalls.filter(c => c.key === "output_language").pop();
  zhSel = await speaksAfter(savedHant && savedHant.value);
  const hantShown = zhSel.value;
  zhSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  const resaved = _updateConfigCalls.filter(c => c.key === "output_language").pop();
  const twShown = (await speaksAfter("zh-TW")).value;
  const oldZh = await speaksAfter("zh");
  checks.push(["settings tab: Nova speaks saves zh-Hant and a later save keeps it; an old zh is Simplified",
    savedHant && savedHant.value === "zh-Hant" && hantShown === "zh-Hant" && resaved.value === "zh-Hant"
    && twShown === "zh-Hant" && oldZh.value === "zh"
    && oldZh.selectedOptions[0].textContent === "Simplified Chinese"]);
  // Brazilian Portuguese works the same way. A saved fr-CA, es-419 or de-CH
  // has no option of its own, so it is shown as its code and kept; an old
  // saved "pt" is still Portuguese.
  let ptSel = await speaksAfter("de");
  ptSel.value = "pt-BR";
  ptSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  const savedBr = _updateConfigCalls.filter(c => c.key === "output_language").pop();
  ptSel = await speaksAfter(savedBr && savedBr.value);
  const brShown = ptSel.value;
  ptSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  const brResaved = _updateConfigCalls.filter(c => c.key === "output_language").pop();
  const kept = [];
  for (const code of ["fr-CA", "fr_ca", "es-419", "de-CH"]) kept.push((await speaksAfter(code)).value);
  const oldPt = await speaksAfter("pt");
  const plainFr = await speaksAfter("fr");
  checks.push(["settings tab: Nova speaks saves pt-BR and keeps it; other regional codes are shown and kept; old pt is Portuguese",
    savedBr && savedBr.value === "pt-BR" && brShown === "pt-BR" && brResaved.value === "pt-BR"
    && kept.join() === "fr-CA,fr-CA,es-419,de-CH"
    && oldPt.value === "pt" && oldPt.selectedOptions[0].textContent === "Portuguese"
    && plainFr.value === "fr" && ![...plainFr.options].some(o => o.value === "fr-CA")]);
  delete PANEL.config.output_language;
  elNew._render();
  sRoot = elNew.shadowRoot;
  sRoot = elNew.shadowRoot;
  const notifyOnlyToggle = sRoot.querySelector('.toggle-btn[data-cfg-key="announce_notify_only"]');
  checks.push(["settings tab: Notifications only toggle is there, off by default, and says critical still speaks",
    !!notifyOnlyToggle && notifyOnlyToggle.classList.contains("off")
    && /Critical safety alerts still speak/.test(notifyOnlyToggle.parentElement.textContent)]);
  notifyOnlyToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Notifications only saves announce_notify_only as true",
    _updateConfigCalls.some(c => c.key === "announce_notify_only" && c.value === true)]);
  sRoot = elNew.shadowRoot;

  // Search crosses group boundaries
  const searchBox = sRoot.getElementById("settingsSearch");
  searchBox.value = "camera";
  searchBox.dispatchEvent(new Event("input"));
  await new Promise(r => setTimeout(r, 5));
  sRoot = elNew.shadowRoot;
  checks.push(["settings search surfaces matches from other groups",
    Array.from(sRoot.querySelectorAll(".settings-card")).some(c =>
      !c.hidden && /Cameras/.test(c.querySelector(".panel-title")?.textContent || ""))]);

  // AI Models: five real runtime roles, separate self-hosted endpoints, and
  // staged changes that only persist through the atomic Apply command.
  const voiceNavBtn = Array.from(sRoot.querySelectorAll(".settings-nav-btn")).find(b => b.textContent === "Voice & Speakers");
  voiceNavBtn.click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: AI Models card has six real roles (incl. Suggestion Review) and self-hosted setup controls",
      (() => {
        const aiCard = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /AI Models/.test(c.querySelector(".panel-title")?.textContent || ""));
        if (!aiCard || aiCard.querySelector(".stub-tag")) return false;
        const rows = aiCard.querySelectorAll(".new-model-row");
        const llmRow = aiCard.querySelector('.new-model-row[data-role="llm"] .new-model-select');
        return rows.length === 6
          && !!aiCard.querySelector('.new-model-row[data-role="sugrev"]')
          && !!llmRow && /llama-3\.3-70b-versatile/.test(llmRow.innerHTML)
          && !aiCard.querySelector('.new-model-row[data-role="review"]')
          && !!aiCard.querySelector('.ai-endpoint[data-endpoint-provider="ollama"]')
          && !!aiCard.querySelector("#aiApply")
          && /Vision needs/.test(aiCard.querySelector('.new-model-row[data-role="vision"]')?.textContent || "");
      })()],
  );
  checks.push(["settings tab: model discovery sends no browser-controlled URL",
    // Phase 3, v7.108.0 adds `refresh` (a boolean, cache-bypass only) — the
    // security property under test is that no url/base_url/endpoint field
    // is ever present, not the exact key set.
    _listModelCalls.length > 0
    && _listModelCalls.every(c => {
      const keys = new Set(Object.keys(c));
      const allowed = new Set(["type", "provider", "refresh"]);
      return keys.has("type") && keys.has("provider")
        && [...keys].every(k => allowed.has(k));
    })]);
  const llmProvSel = sRoot.querySelector('.new-model-row[data-role="llm"] .new-prov-select');
  const updatesBeforeProviderChange = _updateConfigCalls.length;
  llmProvSel.value = "openai";
  llmProvSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: provider changes are staged, preserve endpoints, and load models",
    _updateConfigCalls.length === updatesBeforeProviderChange
    && /gpt-4o/.test(sRoot.querySelector('.new-model-row[data-role="llm"] .new-model-select')?.innerHTML || "")]);

  const llmModelSel = sRoot.querySelector('.new-model-row[data-role="llm"] .new-model-select');
  const llmCustomInput = sRoot.querySelector('.new-model-row[data-role="llm"] .new-model-custom');
  llmProvSel.value = "custom";
  llmProvSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  const unavailableShown = /no models found/.test(llmModelSel.textContent || "");
  // The dropdown lands on Custom by itself here, and picking an option that is
  // already selected fires no change event, so the box must already be shown.
  checks.push(["settings tab: the model box is shown when the dropdown lands on Custom by itself",
    llmModelSel.value === "__custom__" && llmCustomInput.style.display !== "none"]);
  llmModelSel.value = "__custom__";
  llmModelSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  llmCustomInput.value = "manually-entered-model";
  llmCustomInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: manual model entry remains available when discovery is unavailable",
    unavailableShown
    && llmCustomInput.value === "manually-entered-model"
    && _updateConfigCalls.length === updatesBeforeProviderChange]);

  const ollamaEndpoint = sRoot.querySelector('.ai-endpoint[data-endpoint-provider="ollama"]');
  ollamaEndpoint.value = "http://ollama.lan:11434";
  sRoot.querySelector('.ai-endpoint-test[data-endpoint-provider="ollama"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: endpoint Test uses the staged URL and shows discovered capabilities",
    _endpointTestCalls.some(c => c.provider === "ollama" && c.endpoint === "http://ollama.lan:11434")
    && /2 models found/.test(sRoot.querySelector('[data-endpoint-status="ollama"]')?.textContent || "")]);

  sRoot.querySelector('[data-ai-profile="hybrid"]').click();
  checks.push(["settings tab: Hybrid stages background text roles on a capability-matched local model",
    sRoot.querySelector('.new-model-row[data-role="classifier"] .new-prov-select')?.value === "ollama"
    && sRoot.querySelector('.new-model-row[data-role="classifier"] .new-model-select')?.value === "local-tools:latest"
    && sRoot.querySelector('.new-model-row[data-role="llm"] .new-prov-select')?.value === "custom"]);

  // 9.12.0: the daily AI limit sits in the AI card with today's use, and
  // is saved with the rest of the AI settings on Apply.
  const limitInput = sRoot.querySelector("#aiDailyTokenLimit");
  const limitUse = sRoot.querySelector("#aiDailyLimitUse")?.textContent || "";
  checks.push(["settings tab: the AI card has a Daily AI limit field with today's cloud use",
    !!limitInput && /Daily AI limit/.test(limitInput.closest(".cfg-row")?.textContent || "")
    && /41,250/.test(limitUse) && /250,000/.test(limitUse)]);
  if (limitInput) {
    limitInput.value = "300000";
    limitInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("input", { bubbles: true }));
  }
  sRoot.querySelector("#aiApply").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Apply sends the daily AI limit as a number",
    _applyAiCalls[0]?.updates.ai_daily_token_limit === 300000]);
  checks.push(["settings tab: Apply sends one complete AI transaction and no generic config writes",
    _applyAiCalls.length === 1
    && _applyAiCalls[0].updates.ollama_base_url === "http://ollama.lan:11434"
    && _applyAiCalls[0].updates.classifier_provider === "ollama"
    && _applyAiCalls[0].updates.home_context_max_entities === 15
    && _updateConfigCalls.length === updatesBeforeProviderChange]);

  // 8.7.24: an endpoint field left showing its saved address (which may be
  // shown with its password masked) is not sent back on Apply; an edited
  // one is sent as before.
  const savedOllamaEndpoint = elNew._liveData.config.ollama_base_url;
  const maskedEndpoint = "http://**REDACTED**@ollama.lan:11434";
  elNew._liveData.config.ollama_base_url = maskedEndpoint;
  elNew._render();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  const maskedInput = sRoot.querySelector('.ai-endpoint[data-endpoint-provider="ollama"]');
  sRoot.querySelector("#aiApply").click();
  await new Promise(r => setTimeout(r, 20));
  const unchangedApply = _applyAiCalls[_applyAiCalls.length - 1];
  checks.push(["settings tab: an endpoint left as its saved (masked) address is not sent on Apply",
    maskedInput.value === maskedEndpoint
    && maskedInput.getAttribute("data-current") === maskedEndpoint
    && !("ollama_base_url" in unchangedApply.updates)
    && "custom_base_url" in unchangedApply.updates]);
  elNew._render();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  sRoot.querySelector('.ai-endpoint[data-endpoint-provider="ollama"]').value = "http://ollama.new:11434";
  sRoot.querySelector("#aiApply").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: an edited endpoint is still sent on Apply",
    _applyAiCalls[_applyAiCalls.length - 1].updates.ollama_base_url === "http://ollama.new:11434"]);
  elNew._liveData.config.ollama_base_url = savedOllamaEndpoint;
  elNew._render();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;

  // Phase 3, v7.108.0: a saved model absent from the live list must be kept
  // selected, NEVER silently auto-picked-and-saved (the exact bug this
  // phase fixes — _pickHealModel used to call _rawSaveConfig here).
  const classifierModelSel = sRoot.querySelector('.new-model-row[data-role="classifier"] .new-model-select');
  classifierModelSel.setAttribute("data-current", "a-private-preview-model-not-in-discovery");
  const updateCallsBeforeHeal = _updateConfigCalls.length;
  await elNew._loadModelsFor("groq", classifierModelSel);
  checks.push(["settings tab: a saved model missing from the live list is kept selected, not silently replaced",
    classifierModelSel.value === "a-private-preview-model-not-in-discovery"
    && /not in the live list/.test(classifierModelSel.innerHTML)
    && _updateConfigCalls.length === updateCallsBeforeHeal]);   // proves nothing was auto-saved

  // Phase 3, v7.108.0: provider availability is labelled on each role's
  // provider dropdown — groq is "configured" (has a credential in this
  // fixture), openai is not, and the label carries no credential value.
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: provider dropdown marks unconfigured providers, not configured ones",
    (() => {
      const opts = Array.from(classifierModelSel.closest(".new-model-row").querySelector(".new-prov-select").options);
      const groqOpt = opts.find(o => o.value === "groq");
      const openaiOpt = opts.find(o => o.value === "openai");
      return groqOpt && groqOpt.textContent === "groq"
        && openaiOpt && /not configured/.test(openaiOpt.textContent);
    })()]);

  // Phase 3, v7.108.0: strong-evidence mismatch warning — a clearly
  // Anthropic-named model assigned to a different provider — shown without
  // moving the model or changing the provider.
  const reasoningRow = sRoot.querySelector('.new-model-row[data-role="reasoning"]');
  const reasoningProvSel = reasoningRow.querySelector(".new-prov-select");
  const reasoningModelSel = reasoningRow.querySelector(".new-model-select");
  reasoningProvSel.value = "groq";
  reasoningModelSel.innerHTML = '<option value="claude-sonnet-5" selected>claude-sonnet-5</option>';
  elNew._updateRoleWarning(reasoningRow);
  checks.push(["settings tab: a clearly-mismatched provider/model pairing shows a warning, without moving anything",
    (() => {
      const warnEl = reasoningRow.querySelector("[data-role-warning]");
      return !warnEl.hidden && /anthropic/.test(warnEl.textContent)
        && reasoningProvSel.value === "groq"                    // provider untouched
        && reasoningModelSel.value === "claude-sonnet-5";       // model untouched
    })()]);

  // Phase 3, v7.108.0: the per-row refresh button bypasses the cache
  // (refresh: true) — still no caller-supplied URL, just a boolean.
  const classifierRow = classifierModelSel.closest(".new-model-row");
  const classifierRefreshBtn = classifierRow.querySelector(".new-model-refresh");
  const listCallsBeforeRefresh = _listModelCalls.length;
  classifierRefreshBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: the row refresh button requests a fresh (non-cached) model list",
    _listModelCalls.length > listCallsBeforeRefresh
    && _listModelCalls[_listModelCalls.length - 1].refresh === true]);

  // Provider Credentials (Phase 2, v7.107.0): status-only display, a saved
  // value is never echoed back, an explicit save/clear per provider.
  await new Promise(r => setTimeout(r, 20));  // let the async status fetch settle
  const aiCardForCreds = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /AI Models/.test(c.querySelector(".panel-title")?.textContent || ""));
  checks.push(["settings tab: Provider Credentials shows all six providers with status, none pre-filled",
    (() => {
      const rows = aiCardForCreds.querySelectorAll(".cred-row");
      if (rows.length !== 6) return false;
      const groqStatus = aiCardForCreds.querySelector('[data-cred-status="groq"]')?.textContent || "";
      const openaiStatus = aiCardForCreds.querySelector('[data-cred-status="openai"]')?.textContent || "";
      const anyInputPrefilled = Array.from(aiCardForCreds.querySelectorAll(".cred-input")).some(i => i.value !== "");
      return groqStatus === "configured" && openaiStatus === "not set" && !anyInputPrefilled;
    })()]);

  const openaiCredInput = aiCardForCreds.querySelector('.cred-input[data-cred-provider="openai"]');
  const openaiCredSave = aiCardForCreds.querySelector('.cred-save[data-cred-provider="openai"]');
  openaiCredInput.value = "sk-test-openai-secret";
  openaiCredSave.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: saving a credential calls nova/set_credential and never leaves the value in the input",
    _setCredentialCalls.some(c => c.provider === "openai" && c.value === "sk-test-openai-secret")
    && openaiCredInput.value === ""]);
  checks.push(["settings tab: status flips to configured after saving, without exposing the value anywhere in the DOM",
    aiCardForCreds.querySelector('[data-cred-status="openai"]')?.textContent === "configured"
    && !aiCardForCreds.innerHTML.includes("sk-test-openai-secret")]);

  const groqCredClear = aiCardForCreds.querySelector('.cred-clear[data-cred-provider="groq"]');
  groqCredClear.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: clearing a credential calls nova/delete_credential (window.confirm stubbed true) and flips status to not set",
    _deleteCredentialCalls.some(c => c.provider === "groq")
    && aiCardForCreds.querySelector('[data-cred-status="groq"]')?.textContent === "not set"]);

  // Briefings: real card, schedule fields + include-feed chips autosave
  // through the same generic .cfg-field/.mode-chip[data-cfg-key] contract
  // everything else in this tab uses.
  checks.push(
    ["settings tab: Briefings card is real with schedule fields and include chips",
      (() => {
        const bc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Briefings/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!bc && !bc.querySelector(".stub-tag")
          && !!bc.querySelector('input[data-cfg-key="briefing_morning_time"]')
          && !!bc.querySelector('.mode-chip[data-cfg-key="briefing_include_weather"]')
          && !!bc.querySelector("#newBriefNow");
      })()],
  );
  const weatherChip = sRoot.querySelector('.mode-chip[data-cfg-key="briefing_include_weather"]');
  weatherChip.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Briefings include-chip autosaves via nova/update_config",
    _updateConfigCalls.some(c => c.key === "briefing_include_weather" && c.value === false)]);
  sRoot = elNew.shadowRoot;

  // Arrival front-door picker (v7.101.9) -- gates the welcome briefing on the
  // door actually opening, not just GPS/zone presence. Same convention as
  // Classic's own "openings entity list includes window sensors" check:
  // inject a fixture entity, verify the pure options-builder picks it up.
  checks.push(["settings tab: Briefings card has the arrival front-door picker",
    !!sRoot.querySelector('select[data-cfg-key="arrival_front_door_entity"]')]);
  checks.push(["settings tab: arrival front-door picker lists door-like binary_sensors",
    (() => {
      const st = elNew._hass.states;
      st["binary_sensor.test_entry_front_door"] = { state: "off", attributes: { device_class: "door", friendly_name: "Front Door" } };
      const html = elNew._frontDoorOptions("");
      delete st["binary_sensor.test_entry_front_door"];
      return html.some(([eid]) => eid === "binary_sensor.test_entry_front_door");
    })()]);

  // Voice Confirmation: real card, mode select + test button call the same
  // nova/voice_confirm_test contract Classic's own test button uses.
  checks.push(
    ["settings tab: Voice Confirmation card is real with mode select and test button",
      (() => {
        const vc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Voice Confirmation/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!vc && !vc.querySelector(".stub-tag")
          && !!vc.querySelector('select[data-cfg-key="voice_confirm_mode"]')
          && !!vc.querySelector("#newVcTest");
      })()],
  );
  const vcTestBtn = sRoot.getElementById("newVcTest");
  vcTestBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Voice Confirmation test button reports the result",
    /assist_satellite\.basement_nova/.test(sRoot.getElementById("newVcTestResult")?.innerHTML || "")]);

  // Satellite → Speaker: real card, one row per satellite, same
  // satellite_pairings JSON-string contract as Classic and Room Speakers.
  checks.push(
    ["settings tab: Satellite → Speaker card is real with one row per satellite",
      (() => {
        const sc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Satellite/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!sc && !sc.querySelector(".stub-tag") && sc.querySelectorAll(".new-sat-pair-select").length === 1;
      })()],
  );
  const satSel = sRoot.querySelector(".new-sat-pair-select");
  satSel.value = "media_player.kitchen_speaker";
  satSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Satellite → Speaker pairing autosaves as a JSON string",
    _updateConfigCalls.some(c => c.key === "satellite_pairings"
      && c.value === JSON.stringify({ "assist_satellite.basement_nova": "media_player.kitchen_speaker" }))]);
  sRoot = elNew.shadowRoot;

  // Announcement Speakers: real card, one toggle per Cast device.
  checks.push(
    ["settings tab: Announcement Speakers card is real with one toggle per Cast device",
      (() => {
        const ac = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Announcement Speakers/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!ac && !ac.querySelector(".stub-tag") && ac.querySelectorAll(".new-ann-speaker-toggle").length === 2;
      })()],
  );
  const annToggle = sRoot.querySelector('.new-ann-speaker-toggle[data-speaker-id="media_player.living_room_speaker"]');
  annToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Announcement Speakers toggle autosaves as a JSON array",
    _updateConfigCalls.some(c => c.key === "announcement_speakers" && c.value === JSON.stringify(["media_player.living_room_speaker"]))]);
  sRoot = elNew.shadowRoot;

  // Notifications: legacy single selection is preserved, then a second
  // device can be selected and both are saved as a JSON list.
  const safetyNavBtn = Array.from(sRoot.querySelectorAll(".settings-nav-btn")).find(b => b.textContent === "Awareness & Safety");
  safetyNavBtn.click();
  await new Promise(r => setTimeout(r, 10));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: Notifications card preserves the legacy selected device",
      (() => {
        const nc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /^Notifications$/.test(c.querySelector(".panel-title")?.textContent?.trim() || ""));
        const alex = nc?.querySelector('.new-notify-service-toggle[data-notify-service="notify.mobile_app_alex_phone"]');
        return !!nc && !nc.querySelector(".stub-tag") && !!alex
          && alex.classList.contains("on") && alex.textContent.trim() === "ON"
          && nc.querySelectorAll(".new-notify-service-toggle").length === 2;
      })()],
  );
  const notifyToggle = sRoot.querySelector('.new-notify-service-toggle[data-notify-service="notify.mobile_app_morgan_phone"]');
  notifyToggle.click();
  const alexNotifyToggle = sRoot.querySelector('.new-notify-service-toggle[data-notify-service="notify.mobile_app_alex_phone"]');
  alexNotifyToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: rapid Notifications toggles preserve both changes in order",
    _updateConfigCalls.some(c => c.key === "notify_services" && c.value === JSON.stringify([
      "notify.mobile_app_alex_phone", "notify.mobile_app_morgan_phone",
    ])) && _updateConfigCalls.some(c => c.key === "notify_services" && c.value === JSON.stringify([
      "notify.mobile_app_morgan_phone",
    ]))]);
  sRoot = elNew.shadowRoot;

  // Sentinel Rules: real card, one toggle per rule, already-disabled rule
  // reflected as OFF, toggling re-enables it via disabled_sentinel_rules.
  checks.push(
    ["settings tab: Sentinel Rules card is real with per-rule toggles",
      (() => {
        const sc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Sentinel Rules/.test(c.querySelector(".panel-title")?.textContent || ""));
        const offBtn = sc?.querySelector('.new-rule-toggle[data-rule-id="garage_left_open"]');
        return !!sc && !sc.querySelector(".stub-tag")
          && sc.querySelectorAll(".new-rule-toggle").length === 2
          && !!offBtn && offBtn.classList.contains("off") && offBtn.textContent.trim() === "OFF";
      })()],
  );
  const garageRuleBtn = sRoot.querySelector('.new-rule-toggle[data-rule-id="garage_left_open"]');
  garageRuleBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Sentinel Rules toggle re-enables a disabled rule",
    _updateConfigCalls.some(c => c.key === "disabled_sentinel_rules" && c.value === JSON.stringify([]))]);
  sRoot = elNew.shadowRoot;

  // Hazard Monitor: one weather source, home-prefilled location, and a closed
  // Advanced fold. SCAN NOW keeps the existing result rendering.
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: Hazard Monitor is real, omits the Location line, and pre-fills home coordinates",
      (() => {
        const hc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Hazard Monitor/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!hc && !hc.querySelector(".stub-tag")
          && !/Location:/.test(hc.textContent)
          && hc.querySelector('input[data-cfg-key="hazard_lat"]')?.value === "40.77"
          && hc.querySelector('input[data-cfg-key="hazard_lon"]')?.value === "-75.61"
          && !!hc.querySelector("#newHazScan");
      })()],
  );
  const newHazScanBtn = sRoot.getElementById("newHazScan");
  newHazScanBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Hazard Monitor scan renders quake + weather + disaster results",
    (() => {
      const body = sRoot.getElementById("newHazBody");
      const t = body?.textContent || "";
      return /12km N of town/.test(t) && /Tornado Warning/.test(t) && /Wildfire/.test(t);
    })()]);

  checks.push(["settings tab: Hazard Monitor has one source dropdown in the required order, without Europe",
    (() => {
      const sel = sRoot.querySelector('#hazardSources select[data-cfg-key="hazard_source"]');
      return !!sel && Array.from(sel.options).map(o => o.value).join(",") === "met_eireann,us,custom"
        && sel.value === "us" && !Array.from(sel.options).some(o => o.value === "europe");
    })()]);
  const hazardCallWS = hass.callWS;
  const irishWarning = {
    id: "o1", source: "met_eireann", source_label: "Met Éireann", type: "Wind", level: "orange",
    counties: ["Clare"], from: "Wed 9 Sep 12:00", to: "Thu 10 Sep 12:00",
    headline: "Status Orange - Wind and Rain warning for Clare, Galway, Mayo",
    headline_text: "Status Orange - Wind and Rain warning for Clare, Galway, Mayo",
    description: "<p>Prepare for impacts:</p><ul><li>Damage to power lines</li></ul>",
    description_text: "Prepare for impacts:\n\n• Damage to power lines",
  };
  hass.callWS = async (m) => {
    if (m.type === "nova/hazard" && m.action === "status") return {
      enabled: true, center: [52.85, -8.98], home_center: [52.85, -8.98],
      using_override: false, in_ireland: true, source: "met_eireann",
      feeds: { earthquakes: false, weather: false, disasters: false },
      sources: { met_eireann: true, cap: false, cap_configured: true },
      detected_county: { code: "EI03", name: "Clare" }, counties: [{ code: "EI03", name: "Clare" }],
      county_table: [{ code: "EI01", name: "Carlow" }, { code: "EI03", name: "Clare" },
                     { code: "EI16", name: "Limerick" }],
      push_level: "yellow", speak_level: "orange", night_speak_level: "red",
      warnings: [irishWarning] };
    return hazardCallWS(m);
  };
  const savedHazCfg = { ...elNew._liveData.config };
  Object.assign(elNew._liveData.config, {
    hazard_source: "met_eireann", hazard_lat: 52.85, hazard_lon: -8.98,
    hazard_met_eireann_on: true, hazard_cap_on: true, hazard_counties: [],
    hazard_quakes_on: false, hazard_weather_on: false, hazard_disasters_on: false,
    hazard_push_level: "yellow", hazard_speak_level: "orange",
    hazard_night_speak_level: "red",
    hazard_cap_url: "https://**REDACTED**@alerts.example.org/cap.xml",
    hazard_cap_area_codes: ["IE061"], hazard_cap_area_names: [] });
  await elNew._fetchHazardStatus();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  const hzCard = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Hazard Monitor/.test(c.querySelector(".panel-title")?.textContent || ""));
  checks.push(
    ["settings tab: the Irish description is exact, Met Éireann is selected, and county UI is gone",
      /Weather warnings for your area\. Alerts push and speak like any Nova alert\./.test(hzCard.textContent)
      && hzCard.querySelector('select[data-cfg-key="hazard_source"]')?.value === "met_eireann"
      && hzCard.querySelectorAll("[data-hazard-county]").length === 0
      && !/Nearest county/.test(hzCard.textContent)],
    ["settings tab: Advanced is closed and contains both legacy toggles plus all three level selects",
      (() => {
        const adv = hzCard.querySelector("#hazardAdvanced");
        return !!adv && !adv.open
          && !!adv.querySelector('[data-cfg-key="hazard_quakes_on"]')
          && !!adv.querySelector('[data-cfg-key="hazard_disasters_on"]')
          && adv.querySelector('select[data-cfg-key="hazard_push_level"]')?.value === "yellow"
          && adv.querySelector('select[data-cfg-key="hazard_speak_level"]')?.value === "orange"
          && adv.querySelector('select[data-cfg-key="hazard_night_speak_level"]')?.value === "red";
      })()],
    ["settings tab: quiet-hours speech still offers Off while defaulting to Red",
      hzCard.querySelector('select[data-cfg-key="hazard_night_speak_level"]')?.value === "red"
      && Array.from(hzCard.querySelectorAll('select[data-cfg-key="hazard_night_speak_level"] option'))
        .some(o => o.value === "off")],
    ["settings tab: Custom feed fields are hidden while Met Éireann is selected",
      !hzCard.querySelector('input[data-cfg-key="hazard_cap_url"]')],
    ["settings tab: an active warning shows its colour, window, full text and Met Éireann credit",
      (() => {
        const w = sRoot.querySelector('#hazardWarnings .hazard-warning[data-level="orange"]');
        const t = w?.textContent || "";
        return !!w && /border-left:4px solid var\(--hazard-orange\)/.test(w.getAttribute("style") || "")
          && elNew.constructor.THEME_SHARED["hazard-orange"] === "#f08c00"
          && /ORANGE/.test(t) && t.includes(irishWarning.headline_text)
          && /Wed 9 Sep 12:00 to Thu 10 Sep 12:00/.test(t)
          && w.querySelector(".hazard-description")?.textContent === irishWarning.description_text
          && /Source: Met Éireann/.test(w.querySelector(".hazard-source")?.textContent || "")
          && !w.querySelector("ul");      // published HTML is shown as text, never rendered
      })()],
  );
  const sourceSel = hzCard.querySelector('select[data-cfg-key="hazard_source"]');
  sourceSel.value = "custom";
  sourceSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 80));
  sRoot = elNew.shadowRoot;
  const customHzCard = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Hazard Monitor/.test(c.querySelector(".panel-title")?.textContent || ""));
  checks.push(["settings tab: selecting Custom saves once and reveals the masked custom feed fields",
    _updateConfigCalls.some(c => c.key === "hazard_source" && c.value === "custom")
    && /Custom CAP feed \(not tested by Nova\)/.test(customHzCard.textContent)
    && customHzCard.querySelector('input[data-cfg-key="hazard_cap_url"]')?.value === "https://**REDACTED**@alerts.example.org/cap.xml"]);
  sRoot = elNew.shadowRoot;
  const codesArea = sRoot.querySelector('textarea[data-list-key="hazard_cap_area_codes"]');
  codesArea.value = "IE061\n IE062 \n";
  codesArea.dispatchEvent(new Event("change"));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: CAP area codes save one per line as a JSON list",
    _updateConfigCalls.some(c => c.key === "hazard_cap_area_codes" && c.value === JSON.stringify(["IE061", "IE062"]))]);
  hass.callWS = hazardCallWS;
  PANEL.config = savedHazCfg;
  elNew._liveData.config = savedHazCfg;
  await elNew._fetchHazardStatus();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;

  // Energy Management and Appliances moved off Settings to their own top
  // level Energy tab, with Solar moved off the Command Center (8.10.0).
  checks.push(["settings tab: no Energy Management or Appliances card any more",
    !Array.from(sRoot.querySelectorAll(".settings-card .panel-title")).some(t => /^(Energy Management|Appliances)$/.test(t.textContent.trim()))]);
  {
    const tabs = Array.from(sRoot.querySelectorAll(".nav-tab")).map(b => b.getAttribute("data-tab"));
    checks.push(["nav: Energy sits in the Home group, after Security",
      tabs.indexOf("energy") === tabs.indexOf("security") + 1
      && sRoot.querySelector('.nav-tab[data-tab="energy"] .nav-label')?.textContent === "Energy"]);
  }
  Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "energy").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  const energyPanel = (title) => Array.from(sRoot.querySelectorAll(".panel")).find(p => p.querySelector(".panel-title")?.textContent === title);

  // Energy Management: status fetched on entry to the tab, shows current
  // draw + running loads, and set_agency round-trips through nova/energy
  // (not update_config — a separate, pre-existing contract).
  checks.push(
    ["energy tab: Energy Management panel is real and shows current draw",
      (() => {
        const ec = energyPanel("Energy Management");
        return !!ec && !ec.querySelector(".stub-tag")
          && /9\.2 kW/.test(ec.textContent) && /OVER PEAK/.test(ec.textContent)
          && !/protected|Running now|fridge, medical/.test(ec.textContent)
          && ec.querySelectorAll('#energyStatusBody #newEnergyAgency .mode-chip[data-agency]').length === 3
          && ec.querySelector('.mode-chip[data-agency="advisory"]').classList.contains("mode-chip-on");
      })()],
  );

  // Energy control: the levels in plain words, and one row per energy
  // device with its picker, its mode (Off by default) and what Nova does now.
  {
    const chips = Array.from(sRoot.querySelectorAll("#newEnergyAgency .mode-chip[data-agency]")).map(b => b.textContent.trim());
    checks.push(["energy: the level chips read Advisory, Opt-in, Autonomous",
      chips.join("|") === "Advisory|Opt-in|Autonomous"]);
    const box = sRoot.getElementById("energyDevices");
    const keys = Array.from(box?.querySelectorAll(".energy-device") || []).map(r => r.querySelector("select.cfg-field[data-cfg-key]")?.getAttribute("data-cfg-key"));
    const rows = Array.from(box?.querySelectorAll(".energy-device[data-device-kind]") || []);
    const modesOf = r => Array.from(r.querySelectorAll(".mode-chip[data-device-mode]")).map(b => b.getAttribute("data-device-mode")).join("|");
    checks.push(["energy: each device kind has a picker and its modes, Off chosen by default",
      keys.join("|") === "energy_ev_current_entity|energy_hot_water_entity|energy_heat_pump_entity"
      && rows.length === 3 && rows.slice(0, 2).every(r =>
        r.querySelector('.mode-chip[data-device-mode="off"]').classList.contains("mode-chip-on")
        && !r.querySelector('.mode-chip[data-device-mode="peak"]').classList.contains("mode-chip-on"))]);
    checks.push(["energy: each device offers its own modes (car: Solar, Solar + off-peak, Fast; loads: Solar + battery)",
      modesOf(rows[0]) === "off|peak|ev_sun|ev_cheap|ev_now" && modesOf(rows[1]) === "off|peak|sun|sun_battery" && modesOf(rows[2]) === "off|peak|sun|sun_battery"
      && rows[0].querySelector('.mode-chip[data-device-mode="ev_cheap"]')?.textContent.trim() === "Solar + off-peak"
      && rows[2].querySelector('.mode-chip[data-device-mode="sun"]')?.textContent.trim() === "Solar"
      && rows[2].querySelector('.mode-chip[data-device-mode="sun"]').classList.contains("mode-chip-on")]);
    checks.push(["energy: a device running on solar says so",
      /Running \(solar\)/.test(rows[2].textContent)]);
    const water = box?.querySelector('[data-device-kind="hot_water"]')?.textContent || "";
    checks.push(["energy: a security device picked shows why it was refused",
      /Refused: security device/.test(water)]);
    checks.push(["energy: a found device says what was found",
      /number\.garage_charger_current/.test(box?.querySelector('[data-device-kind="ev_charger"]')?.textContent || "")]);
    checks.push(["energy: the device and home battery buttons are at least 44px",
      ["#energyDevices", "#energyBattery"].every(id =>
        new RegExp(`${id} \\.mode-chip[^{]*\\{[^}]*min-height:44px|${id} \\.mode-chip,[^{]*\\{[^}]*min-height:44px`).test(elNew._css()))]);
    const cold = sRoot.querySelector('input.cfg-field[data-cfg-key="energy_hot_water_min_c"]');
    checks.push(["energy: hot water has a Min temperature field at 48",
      !!cold && cold.value === "48" && /Min temperature/.test(cold.closest("label, .cfg-row")?.textContent || "")]);
    const field = (key) => box?.querySelector(`[data-cfg-key="${key}"]`);
    checks.push(["energy: every energy setting is on the page",
      ["energy_ev_switch_entity", "energy_ev_plugged_entity"].every(k => field(k)?.tagName === "SELECT"
        && field(k).closest('[data-device-kind="ev_charger"]'))
      && field("energy_heat_pump_step_c")?.value === "2" && field("energy_heat_pump_floor_c")?.value === "16"
      && !!field("energy_heat_pump_floor_c").closest('[data-device-kind="heat_pump"]')]);
    const inRow = (key, kind) => !!field(key)?.closest(`[data-device-kind="${kind}"]`);
    checks.push(["energy: every spare sun setting is on the page with its default",
      field("energy_hot_water_sun_c")?.value === "60" && inRow("energy_hot_water_sun_c", "hot_water")
      && field("energy_heat_pump_sun_max_c")?.value === "23" && inRow("energy_heat_pump_sun_max_c", "heat_pump")
      && ["hot_water", "heat_pump"].every(k => field(`energy_${k}_run_min_h`)?.value === "0"
        && field(`energy_${k}_run_max_h`)?.value === "0" && inRow(`energy_${k}_run_min_h`, k)
        && field(`energy_${k}_overnight`)?.tagName === "SELECT" && field(`energy_${k}_overnight`).value === "off"
        && Array.from(field(`energy_${k}_overnight`).options).map(o => o.value).join("|") === "off|cheap|battery")
      && !field("energy_ev_charger_run_min_h")]);
    checks.push(["energy: every car setting is on the page with its default",
      field("energy_ev_at_least_kwh")?.value === "0" && field("energy_ev_up_to_kwh")?.value === "0"
      && field("energy_ev_charge_by")?.type === "time" && field("energy_ev_charge_by").value === "07:00"
      && field("energy_ev_min_a")?.value === "6" && field("energy_ev_max_a")?.value === "0"
      && field("energy_ev_battery_help")?.classList.contains("on")
      && ["energy_ev_at_least_kwh", "energy_ev_charge_by", "energy_ev_battery_help"].every(k => inRow(k, "ev_charger"))]);
    const order = sRoot.getElementById("energySunOrder");
    const orderNames = () => Array.from(order?.querySelectorAll("[data-sun-kind]") || []).map(r => r.getAttribute("data-sun-kind")).join("|");
    checks.push(["energy: the priority card lists the battery, hot water and heat pump in order, with the battery floor at 30",
      orderNames() === "battery|hot_water|heat_pump"
      && sRoot.querySelector('input.cfg-field[data-cfg-key="energy_battery_floor_pct"]')?.value === "30"
      && order.querySelectorAll("button[data-sun-move]").length === 6
      && Array.from(order.querySelectorAll("button[data-sun-move]")).every(b => b.getAttribute("aria-label"))]);
    const before = _updateConfigCalls.length;
    order.querySelector('[data-sun-kind="heat_pump"] button[data-sun-move="up"]').click();
    await new Promise(r => setTimeout(r, 20));
    const saved = _updateConfigCalls.slice(before).find(c => c.key === "energy_sun_order");
    checks.push(["energy: moving a device up saves the new order",
      !!saved && saved.value === JSON.stringify(["battery", "heat_pump", "hot_water"])]);
    const help = (k) => sRoot.querySelector(`#energySunOrder input.cfg-field[data-cfg-key="${k}"]`);
    checks.push(["energy: the battery buffer and the spare sun before it helps are on the page",
      help("energy_battery_buffer_pct")?.value === "50" && help("energy_battery_help_gate_w")?.value === "1200"]);
    const bat = sRoot.getElementById("energyBattery");
    const batChips = Array.from(bat?.querySelectorAll(".mode-chip[data-battery-mode]") || []);
    const opt = (k) => bat?.querySelector(`select.cfg-field[data-cfg-key="${k}"]`);
    checks.push(["energy: the battery card has Off and Forecast, Off chosen, its select and its three options",
      batChips.map(b => b.getAttribute("data-battery-mode")).join("|") === "off|outlook"
      && batChips[0].classList.contains("mode-chip-on")
      && opt("energy_battery_select_entity")?.tagName === "SELECT"
      && ["normal", "charge", "hold"].every(m => Array.from(opt(`energy_battery_option_${m}`)?.options || [])
        .map(o => o.value).includes("Force charge"))
      && /select\.house_battery_mode/.test(bat.textContent)]);
    const beforeBat = _updateConfigCalls.length;
    batChips[1].click();
    await new Promise(r => setTimeout(r, 20));
    checks.push(["energy: Forecast saves the battery mode",
      _updateConfigCalls.slice(beforeBat).some(c => c.key === "energy_battery_mode" && c.value === "outlook")]);
    box.querySelector('[data-device-kind="ev_charger"] .mode-chip[data-device-mode="peak"]').click();
    await new Promise(r => setTimeout(r, 20));
    checks.push(["energy: Peak saves the device mode and shows it chosen",
      _deviceModeCalls.some(c => c.kind === "ev_charger" && c.mode === "peak")
      && sRoot.querySelector('#energyDevices [data-device-kind="ev_charger"] .mode-chip[data-device-mode="peak"]')?.classList.contains("mode-chip-on")]);
  }

  // The Appliances list is gone (energy control): no card, no add or save.
  checks.push(["energy: there is no Appliances card",
    !energyPanel("Appliances") && !sRoot.getElementById("newApplianceList")
    && !/Add appliance/.test(sRoot.getElementById("placeMain")?.textContent || "")]);

  // Changing the agency redraws only the status box.
  const autonomousChip = sRoot.querySelector('.mode-chip[data-agency="autonomous"]');
  autonomousChip.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["energy tab: Energy Management agency change reflects live via nova/energy",
    elNew.shadowRoot.querySelector('.mode-chip[data-agency="autonomous"]')?.classList.contains("mode-chip-on")]);
  // Fetching energy status must never call _render(): on this tab that
  // would loop (render, wire, fetch, render) and wipe unsaved rows.
  {
    const realRender = elNew._render;
    let renders = 0;
    elNew._render = function () { renders++; return realRender.apply(this, arguments); };
    sRoot.getElementById("energyRefresh").click();
    await elNew._fetchEnergyStatus();
    await new Promise(r => setTimeout(r, 20));
    elNew._render = realRender;
    checks.push(["energy tab: fetching energy status does not trigger a full re-render",
      renders === 0 && /9\.2 kW/.test(sRoot.getElementById("energyStatusBody")?.textContent || "")]);
  }

  sRoot = elNew.shadowRoot;

  // Peak threshold: shown in kW from nova/energy's peak_watts, saved in
  // watts. Empty or non positive input saves nothing.
  {
    const peak = sRoot.getElementById("energyPeakKw");
    checks.push(["energy tab: peak threshold field shows the current peak in kW (8)",
      !!peak && peak.value === "8"]);
    const before = _updateConfigCalls.filter(c => c.key === "energy_peak_watts").length;
    peak.value = "0";
    peak.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
    peak.value = "";
    peak.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
    await new Promise(r => setTimeout(r, 20));
    checks.push(["energy tab: empty or non positive peak input is ignored",
      _updateConfigCalls.filter(c => c.key === "energy_peak_watts").length === before && peak.value === "8"]);
    peak.value = "9";
    peak.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
    await new Promise(r => setTimeout(r, 20));
    checks.push(["energy tab: setting the peak to 9 kW saves energy_peak_watts 9000",
      _updateConfigCalls.some(c => c.key === "energy_peak_watts" && c.value === 9000)]);
    sRoot = elNew.shadowRoot;
  }

  // Review fix: a saved home sensor that exists but isn't power-like (its
  // unit changed, say) stays selected too, never shown as "guess".
  for (const saved of ["sensor.daily_kwh"]) {
    const el = window.document.createElement("nova-panel");
    window.document.body.appendChild(el);
    el.hass = Object.assign({}, hass, {
      states: { "sensor.daily_kwh": { state: "3", attributes: { device_class: "energy", unit_of_measurement: "kWh" } } },
      callWS: async (m) => {
        if (m.type === "nova/get_panel_data") {
          const data = await hass.callWS(m);
          return Object.assign({}, data, { config: Object.assign({}, data.config, { energy_home_meter_entity: saved }) });
        }
        return hass.callWS(m);
      } });
    await new Promise(r => setTimeout(r, 150));
    el.shadowRoot.querySelector('.nav-tab[data-tab="energy"]').click();
    await new Promise(r => setTimeout(r, 150));
    const pick = el.shadowRoot.querySelector('select[data-cfg-key="energy_home_meter_entity"]');
    checks.push(["energy tab: a saved home load sensor that isn't power-like stays selected",
      pick?.value === saved]);
    el.remove();
  }

  // 8.85.0: the home load sensor is picked from a list of power sensors. A
  // saved pick that no longer exists stays selected, marked "not found",
  // and the status line says which sensor is in use and how it was chosen.
  {
    const reloads = [];
    const states = {
      "sensor.house_load": { state: "700", attributes: { device_class: "power", unit_of_measurement: "W", friendly_name: "House consumption" } },
      "sensor.home_consumption": { state: "0", attributes: { unit_of_measurement: "kW", friendly_name: "Home Consumption" } },
      "sensor.daily_kwh": { state: "3", attributes: { device_class: "energy", unit_of_measurement: "kWh" } },
    };
    const ws = async (m) => {
      if (m.type === "nova/get_panel_data") {
        const data = await hass.callWS(m);
        return Object.assign({}, data, { config: Object.assign({}, data.config, { energy_home_meter_entity: "sensor.gone" }) });
      }
      if (m.type === "nova/energy" && m.action === "status") {
        return { watts: null, kw: null, meter: "sensor.gone", meter_source: "picked", peak_watts: 8000,
          over_peak: false, agency: "advisory", configured_agency: "advisory", running: [], advice: [] };
      }
      if (m.type === "nova/reload_appliances") { reloads.push(m); return { ok: true }; }
      return hass.callWS(m);
    };
    // Opened on the dashboard, then the Energy tab, as a person does: the
    // panel data has loaded before the tab draws.
    const el = window.document.createElement("nova-panel");
    window.document.body.appendChild(el);
    el.hass = Object.assign({}, hass, { states, callWS: ws });
    await new Promise(r => setTimeout(r, 150));
    el.shadowRoot.querySelector('.nav-tab[data-tab="energy"]').click();
    await new Promise(r => setTimeout(r, 150));
    const R = el.shadowRoot;
    const pick = R.querySelector('select[data-cfg-key="energy_home_meter_entity"]');
    const values = pick ? Array.from(pick.options).map(o => o.value) : [];
    const gone = pick && Array.from(pick.options).find(o => o.value === "sensor.gone");
    checks.push(["energy tab: the home load sensor is picked from the power sensors, with a guess option",
      !!pick && values[0] === "" && values.includes("sensor.house_load") && values.includes("sensor.home_consumption")
      && !values.includes("sensor.daily_kwh")]);
    checks.push(["energy tab: a saved home load sensor that no longer exists stays selected, marked not found",
      !!gone && gone.selected && /not found/.test(gone.textContent)]);
    checks.push(["energy tab: the status says which home load sensor is in use and that it was picked",
      /sensor\.gone/.test(R.getElementById("energyStatusBody")?.textContent || "")
      && /picked/.test(R.getElementById("energyStatusBody")?.textContent || "")]);
    const before = _updateConfigCalls.length;
    if (pick) {
      pick.value = "sensor.house_load";
      pick.dispatchEvent(new window.Event("change", { bubbles: true }));
    }
    await new Promise(r => setTimeout(r, 50));
    checks.push(["energy tab: picking a home load sensor saves it and restarts the appliance monitor",
      _updateConfigCalls.slice(before).some(c => c.key === "energy_home_meter_entity" && c.value === "sensor.house_load")
      && reloads.length === 1]);
    el.remove();
  }

  // 8.85.0: the cost fields list only sensors in a currency. A saved value
  // Nova can't use as a cost (a price per kWh, or one that is gone) stays
  // selected with a warning that Nova uses its own estimate instead.
  {
    const states = {
      "sensor.cost_cloud": { state: "3.0", attributes: { unit_of_measurement: "€", friendly_name: "Net cost cloud" } },
      "sensor.grid_cost": { state: "2.0", attributes: { device_class: "monetary", unit_of_measurement: "EUR" } },
      "input_number.price": { state: "0.40", attributes: { unit_of_measurement: "€/kWh", friendly_name: "Price" } },
      "sensor.rate": { state: "0.25", attributes: { device_class: "monetary", unit_of_measurement: "GBP/kWh" } },
      "sensor.house_load": { state: "700", attributes: { device_class: "power", unit_of_measurement: "W" } },
    };
    const ws = async (m) => {
      if (m.type === "nova/get_panel_data") {
        const data = await hass.callWS(m);
        return Object.assign({}, data, { config: Object.assign({}, data.config,
          { energy_cost_today_entity: "input_number.price", energy_cost_net_entity: "" }) });
      }
      return hass.callWS(m);
    };
    const el = window.document.createElement("nova-panel");
    window.document.body.appendChild(el);
    el.hass = Object.assign({}, hass, { states, callWS: ws });
    await new Promise(r => setTimeout(r, 150));
    el.shadowRoot.querySelector('.nav-tab[data-tab="energy"]').click();
    await new Promise(r => setTimeout(r, 150));
    const R = el.shadowRoot;
    const today = R.querySelector('select[data-cfg-key="energy_cost_today_entity"]');
    const net = R.querySelector('select[data-cfg-key="energy_cost_net_entity"]');
    const vals = sel => (sel ? Array.from(sel.options).map(o => o.value) : []);
    checks.push(["energy tab: both cost fields list only sensors in a currency, with Nova's estimate first",
      !!today && !!net && vals(net).join(",") === ",sensor.cost_cloud,sensor.grid_cost"
      && vals(today).includes("sensor.cost_cloud") && vals(today).includes("sensor.grid_cost")
      && !vals(today).includes("sensor.house_load") && !vals(today).includes("sensor.rate")
      && vals(today)[0] === ""]);
    const warn = sel => sel?.closest(".cfg-row")?.nextElementSibling;
    checks.push(["energy tab: a saved price per kWh stays selected, with a warning that Nova uses its estimate",
      today?.value === "input_number.price"
      && /uses its own estimate/.test(warn(today)?.textContent || "")
      && !/uses its own estimate/.test(warn(net)?.textContent || "")]);
    const before = _updateConfigCalls.length;
    if (today) {
      today.value = "sensor.cost_cloud";
      today.dispatchEvent(new window.Event("change", { bubbles: true }));
    }
    await new Promise(r => setTimeout(r, 50));
    checks.push(["energy tab: picking a cost sensor saves it",
      _updateConfigCalls.slice(before).some(c => c.key === "energy_cost_today_entity" && c.value === "sensor.cost_cloud")]);
    el.remove();
  }

  // The Solar panel is gone (2b): nova/solar's self-sufficiency is the Live
  // panel's header meta and its first advice sentence is the line under the
  // flow diagram.
  checks.push(["energy tab: no separate Solar panel; Live shows 100% self-sufficient and the solar summary",
    !sRoot.getElementById("solarPanel") && !sRoot.getElementById("solarBody") && !energyPanel("Solar")
    && energyPanel("Live")?.querySelector(".panel-head #solarSufficiency")?.textContent === "100% self-sufficient"
    && sRoot.getElementById("solarSummary")?.textContent === "Generating 3.2 kW of solar right now."
    && sRoot.getElementById("solarSummary")?.hidden === false]);

  // Live readout (8.11.0): nova/energy_flow polled every 5 s while the
  // Energy tab is open and the page is visible, tiles updated in place, one
  // timer at most, and a polite live region that speaks only real changes.
  {
    const realSetInterval = global.setInterval;
    const realClearInterval = global.clearInterval;
    const flowTimers = new Set();
    global.setInterval = (fn, ms, ...rest) => {
      const id = realSetInterval(fn, ms, ...rest);
      if (ms === 5000) flowTimers.add(id);
      return id;
    };
    global.clearInterval = (id) => { flowTimers.delete(id); return realClearInterval(id); };
    const wait = (ms = 20) => new Promise(r => setTimeout(r, ms));
    const tileText = (kind, cls) => sRoot.querySelector(`#energyLive .energy-tile[data-flow="${kind}"] .${cls}`)?.textContent;

    // A fresh first load: no previous states and nothing announced yet.
    _flowResp = _flowCharging;
    elNew._flowPrevStates = null;
    elNew._flowAnnounced = {};
    sRoot.getElementById("energyLiveAnnounce").textContent = "";
    elNew._startEnergyFlowPoll();
    await wait();
    sRoot = elNew.shadowRoot;
    const live = energyPanel("Live");
    checks.push(["energy tab: Live is the first panel, a dl of Solar, House, Battery and Grid tiles",
      !!live && sRoot.querySelector(".panel") === live
      && Array.from(live.querySelectorAll("dl#energyLive dt")).map(d => d.textContent).join(",") === "Solar,House,Battery,Grid"]);
    checks.push(["energy tab: Live tiles show W under 1000, kW with two decimals, and the state words",
      tileText("solar", "energy-tile-w") === "3.20 kW" && tileText("house", "energy-tile-w") === "2.10 kW"
      && tileText("battery", "energy-tile-w") === "450 W" && tileText("battery", "energy-tile-state") === "Charging · 82%"
      && tileText("grid", "energy-tile-w") === "650 W" && tileText("grid", "energy-tile-state") === "Exporting"]);
    checks.push(["energy tab: no aria-live on the tiles; one polite live region, silent on first load",
      !live.querySelector("#energyLive[aria-live], #energyLive [aria-live]")
      && live.querySelectorAll("[aria-live]").length === 1
      && sRoot.getElementById("energyLiveAnnounce")?.getAttribute("aria-live") === "polite"
      && sRoot.getElementById("energyLiveAnnounce")?.textContent === ""]);
    checks.push(["energy tab: one Live poll timer runs while the tab is open", flowTimers.size === 1 && !!elNew._flowTimer]);
    elNew._startEnergyFlowPoll();
    elNew._render();
    await wait();
    sRoot = elNew.shadowRoot;
    checks.push(["energy tab: restarting the poll or re-rendering never leaves two timers", flowTimers.size === 1]);

    // A poll changes text on the same nodes and never calls _render().
    const nodesBefore = Array.from(sRoot.querySelectorAll("#energyLive .energy-tile dd"));
    const listBefore = sRoot.getElementById("energyLive");
    const realRender = elNew._render;
    let renders = 0;
    elNew._render = function () { renders++; return realRender.apply(this, arguments); };
    _flowResp = _flowDischarging;
    await elNew._fetchEnergyFlow();
    const nodesAfter = Array.from(sRoot.querySelectorAll("#energyLive .energy-tile dd"));
    checks.push(["energy tab: a Live poll updates the existing tile nodes in place, no full render",
      renders === 0 && sRoot.getElementById("energyLive") === listBefore
      && nodesAfter.length === 8 && nodesAfter.every((n, i) => n === nodesBefore[i])
      && tileText("battery", "energy-tile-w") === "1.20 kW" && tileText("battery", "energy-tile-state") === "Discharging · 80%"
      && tileText("grid", "energy-tile-state") === "Importing"]);
    checks.push(["energy tab: the live region announces a real battery and grid state change",
      sRoot.getElementById("energyLiveAnnounce")?.textContent === "Battery discharging. Grid importing."]);
    _flowResp = _flowCharging;
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: changing back is a different change, announced once",
      sRoot.getElementById("energyLiveAnnounce")?.textContent === "Battery charging. Grid exporting."]);
    sRoot.getElementById("energyLiveAnnounce").textContent = "";
    _flowResp = _flowDischarging;
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: the same change is not announced again within a minute",
      sRoot.getElementById("energyLiveAnnounce")?.textContent === ""]);

    // Flow diagram (2b): one SVG built once, updated in place.
    _flowResp = _flowCharging;
    await elNew._fetchEnergyFlow();
    const svg = sRoot.getElementById("energyFlowSvg");
    const flowG = (k) => svg?.querySelector(`.flow[data-flow="${k}"]`);
    const nodeText = (k, cls) => svg?.querySelector(`.flow-node[data-node="${k}"] .${cls}`)?.textContent;
    checks.push(["energy tab: the flow diagram sits in Live above the tiles, with four nodes and three lines",
      !!svg && svg.closest(".panel") === energyPanel("Live")
      && !!(sRoot.getElementById("energyDiagram").compareDocumentPosition(sRoot.getElementById("energyLive")) & 4)
      && svg.getAttribute("viewBox") === "0 0 640 360"
      && Array.from(svg.querySelectorAll(".flow-node")).map(n => n.getAttribute("data-node")).sort().join() === "battery,grid,house,solar"
      && Array.from(svg.querySelectorAll(".flow")).map(n => n.getAttribute("data-flow")).sort().join() === "battery,grid,solar"
      && svg.querySelectorAll(".flow-line").length === 3 && svg.querySelectorAll(".flow-arrow").length === 3]);
    checks.push(["energy tab: the diagram has role img, a title and a desc, and is not a live region",
      svg.getAttribute("role") === "img"
      && svg.getAttribute("aria-labelledby") === "energyFlowTitle energyFlowDesc"
      && !!svg.querySelector("title#energyFlowTitle") && !!svg.querySelector("desc#energyFlowDesc")
      && !svg.hasAttribute("aria-live") && !svg.querySelector("[aria-live]")]);
    checks.push(["energy tab: diagram values, words and directions for solar, a charging battery and an exporting grid",
      nodeText("solar", "flow-value") === "3.20 kW" && nodeText("house", "flow-value") === "2.10 kW"
      && nodeText("battery", "flow-value") === "450 W" && nodeText("battery", "flow-state") === "Charging · 82%"
      && nodeText("grid", "flow-value") === "650 W" && nodeText("grid", "flow-state") === "Exporting"
      && flowG("solar").getAttribute("data-dir") === "in" && flowG("solar").getAttribute("data-state") === "producing"
      && flowG("grid").getAttribute("data-dir") === "out" && flowG("grid").getAttribute("data-state") === "exporting"
      && flowG("battery").getAttribute("data-dir") === "out" && flowG("battery").getAttribute("data-state") === "charging"
      && svg.querySelector(".battery-arc").style.getPropertyValue("--batt-pct") === "82"]);
    const descBefore = sRoot.getElementById("energyFlowDesc").textContent;
    checks.push(["energy tab: the desc reads the diagram as one plain sentence",
      descBefore === "Solar 3.2 kW. House 2.1 kW. Battery charging at 450 W, 82 percent. Grid exporting 650 W."]);
    const svgNodes = [svg, ...svg.querySelectorAll(".flow, .flow-line, .flow-node text, .battery-arc, desc")];
    const durBefore = flowG("battery").style.getPropertyValue("--flow-dur");
    _flowResp = _flowDischarging;
    await elNew._fetchEnergyFlow();
    const svgNodesAfter = [sRoot.getElementById("energyFlowSvg"), ...sRoot.getElementById("energyFlowSvg").querySelectorAll(".flow, .flow-line, .flow-node text, .battery-arc, desc")];
    checks.push(["energy tab: a poll changes values and data-state without replacing any SVG node",
      renders === 0 && svgNodesAfter.length === svgNodes.length && svgNodesAfter.every((n, i) => n === svgNodes[i])
      && nodeText("battery", "flow-value") === "1.20 kW" && nodeText("battery", "flow-state") === "Discharging · 80%"
      && flowG("battery").getAttribute("data-state") === "discharging"
      && flowG("battery").style.getPropertyValue("--flow-dur") !== durBefore]);
    checks.push(["energy tab: a discharging battery and an importing grid point into the house; solar at 0 W is idle",
      flowG("battery").getAttribute("data-dir") === "in" && flowG("grid").getAttribute("data-dir") === "in"
      && flowG("grid").getAttribute("data-state") === "importing"
      && flowG("solar").getAttribute("data-state") === "idle"
      && flowG("solar").style.getPropertyValue("--flow-dur") === "6s" && flowG("solar").style.getPropertyValue("--flow-w") === "2"]);
    checks.push(["energy tab: the desc changes with the data",
      sRoot.getElementById("energyFlowDesc").textContent !== descBefore
      && sRoot.getElementById("energyFlowDesc").textContent === "Solar 0 W. House 1.5 kW. Battery discharging at 1.2 kW, 80 percent. Grid importing 300 W."]);
    _flowResp = { ..._flowDischarging, grid: { w: 5, state: "idle" }, battery: { w: null, state: null, pct: null }, house: { w: null } };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: an idle grid and a missing battery reading draw idle lines and a dash",
      flowG("grid").getAttribute("data-state") === "idle" && nodeText("grid", "flow-state") === "Idle"
      && flowG("battery").getAttribute("data-state") === "idle" && nodeText("battery", "flow-value") === "—"
      && nodeText("house", "flow-value") === "—"
      && svg.querySelector(".battery-arc").getAttribute("data-pct") === "none"]);
    {
      const ws = [-5, null, 0, 20, 50, 100, 500, 1000, 3000, 8000, 20000];
      const d = ws.map(w => elNew._flowDuration(w));
      const t = ws.map(w => elNew._flowWidth(w));
      const nonInc = d.every((v, i) => i === 0 || v <= d[i - 1]);
      const nonDec = t.every((v, i) => i === 0 || v >= t[i - 1]);
      checks.push(["energy tab: watts to duration and width are monotonic and clamped at 6 s / 1.2 s and 2 / 6",
        nonInc && nonDec
        && elNew._flowDuration(50) === 6 && elNew._flowDuration(0) === 6 && elNew._flowDuration(-5) === 6
        && elNew._flowDuration(8000) === 1.2 && elNew._flowDuration(1e6) === 1.2
        && elNew._flowWidth(50) === 2 && elNew._flowWidth(8000) === 6 && elNew._flowWidth(1e6) === 6
        && elNew._flowDuration(1000) < 6 && elNew._flowDuration(1000) > 1.2
        && elNew._flowDuration(500) > elNew._flowDuration(3000) && elNew._flowWidth(500) < elNew._flowWidth(3000)]);
    }
    {
      const css = fs.readFileSync(COMPONENT, "utf8");
      checks.push(["energy tab: built styles turn the flow animation and arc transition off under prefers-reduced-motion",
        /@media \(prefers-reduced-motion: reduce\)\{\.energy-flow \.flow-line\{animation:none\}\.energy-flow \.battery-arc\{transition:none\}\.battery-tank \.tank-fill\{transition:none\}\}/.test(css)
        && /\.flow\[data-dir="out"\] \.flow-line\{animation-direction:reverse\}/.test(css)
        && /\.flow\[data-state="idle"\] \.flow-line\{animation:none;/.test(css)
        && !/offset-path|<animate|requestAnimationFrame\(\(\) => this\._renderEnergy/.test(css.slice(css.indexOf("_energyFlowSvg()"), css.indexOf("_announceEnergyFlow(f) {")))
        && !/filter:|blur\(/.test(css.slice(css.indexOf(".energy-flow{"), css.indexOf("prefers-reduced-motion: reduce){.energy-flow")))]);
    }
    // Layout (8.11.1): the diagram is capped in height on wide screens and
    // sits beside its tiles from 900 px; ids the updates use are unchanged.
    {
      const css = fs.readFileSync(COMPONENT, "utf8");
      const live = energyPanel("Live");
      // A long option (an entity name in Home meter) must not widen the page:
      // the place's one column may shrink below its content (7 Dec 2026).
      checks.push(["energy tab: the page column can shrink below a long drop-down option",
        /\.grid\{max-width:1100px;margin:16px auto 0;display:grid;grid-template-columns:minmax\(0,1fr\)/.test(css)]);
      checks.push(["energy tab: a drop-down in a settings row shrinks to its row",
        /\.cfg-row select\.cfg-field\{min-width:0;max-width:100%\}/.test(css)]);
      checks.push(["setup: the settings grid fills its column instead of growing to a long option",
        /\.settings-grid\{max-width:1100px;width:100%;margin:0 auto;/.test(css)]);
      checks.push(["energy tab: built styles cap the diagram height with clamp(220px,38vh,320px)",
        /\.energy-flow\{[^}]*max-height:clamp\(220px,38vh,320px\)/.test(css)]);
      checks.push(["energy tab: from 900 px the Live panel is two columns (1.4fr 1fr) with 2 by 2 tiles",
        /@media \(min-width:900px\)\{\s*\.energy-live-grid\{display:grid;grid-template-columns:1\.4fr 1fr;/.test(css)
        && /\.energy-live-side \.energy-live\{grid-template-columns:repeat\(2,1fr\)\}/.test(css)]);
      checks.push(["energy tab: the diagram sits in the main column, summary and tiles in the side column",
        !!live.querySelector(".energy-live-grid > .energy-live-main > #energyDiagram > #energyFlowSvg")
        && !!live.querySelector(".energy-live-grid > .energy-live-side > #solarSummary")
        && !!live.querySelector(".energy-live-grid > .energy-live-side > dl#energyLive")
        && sRoot.getElementById("energyLiveMsg")?.parentElement === live
        && sRoot.getElementById("energyLiveAnnounce")?.parentElement === live]);
    }

    _flowResp = _flowCharging;
    await elNew._fetchEnergyFlow();

    // Today and Battery panels (2c): panel order, values in place, today
    // at most once a minute on the same single timer.
    {
      const titles = Array.from(sRoot.querySelectorAll(".panel > .panel-head .panel-title")).map(t => t.textContent);
      checks.push(["energy tab: panel order is Live, Today, Battery, Outlook, Energy Management, Energy devices, Solar priority, Home battery",
        titles.join(",") === "Live,Today,Battery,Outlook,Energy Management,Energy devices,Solar priority,Home battery"]);
    }
    const todayText = (k) => sRoot.querySelector(`#energyToday .energy-tile[data-today="${k}"] .energy-tile-w`)?.textContent;
    _todayResp = _todayFull;
    await elNew._fetchEnergyToday();
    checks.push(["energy tab: Today tiles show kWh (two decimals under 100, one above) and self sufficiency today",
      sRoot.getElementById("energyTodayPanel").hidden === false
      && todayText("solar_kwh") === "12.40 kWh" && todayText("home_kwh") === "8.50 kWh"
      && todayText("grid_import_kwh") === "3.00 kWh" && todayText("grid_export_kwh") === "125.4 kWh"
      && todayText("battery_charged_kwh") === "4.00 kWh" && todayText("battery_discharged_kwh") === "2.50 kWh"
      && todayText("self_sufficiency_pct") === "65%"
      && Array.from(sRoot.querySelectorAll("#energyToday dt")).some(d => d.textContent === "Self sufficiency today")
      && sRoot.getElementById("energyToday").tagName === "DL"]);
    const todayNodes = Array.from(sRoot.querySelectorAll("#energyToday dd"));
    _todayResp = { ..._todayFull, grid_export_kwh: null, home_kwh: null, self_sufficiency_pct: null };
    await elNew._fetchEnergyToday();
    checks.push(["energy tab: a missing Today value shows a dash, in place",
      todayText("grid_export_kwh") === "—" && todayText("home_kwh") === "—" && todayText("self_sufficiency_pct") === "—"
      && todayText("solar_kwh") === "12.40 kWh"
      && Array.from(sRoot.querySelectorAll("#energyToday dd")).every((n, i) => n === todayNodes[i])]);

    // Battery: discharging, charging, idle and unknown capacity.
    const bt = (id) => sRoot.getElementById(id);
    const tank = bt("batteryTank");
    const tankFill = tank?.querySelector(".tank-fill");
    _flowResp = { ..._flowDischarging, battery: { w: 2199, state: "discharging", pct: 54, capacity_kwh: 10, stored_kwh: 5.4, eta_min: 145, eta_to: "empty" } };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Battery panel, discharging: tank fill, percentage, power, stored and time left",
      bt("energyBatteryPanel").hidden === false
      && bt("batteryPct").textContent === "54%" && bt("batteryState").textContent === "Discharging · 2.20 kW"
      && bt("batteryStored").textContent === "5.4 kWh of 10.0 kWh" && bt("batteryStored").hidden === false
      && bt("batteryEta").textContent === "About 2 h 25 m left at this rate" && bt("batteryEta").hidden === false
      && tankFill.style.getPropertyValue("--tank-pct") === "54"]);
    checks.push(["energy tab: the tank is role img with an aria-label, not a live region",
      tank.getAttribute("role") === "img" && !tank.hasAttribute("aria-live")
      && tank.getAttribute("aria-label") === "Battery 54 percent, discharging at 2.20 kW."]);
    _flowResp = { ..._flowCharging, battery: { w: 2000, state: "charging", pct: 54, capacity_kwh: 10, stored_kwh: 5.4, eta_min: 75, eta_to: "full" } };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Battery charging says the time to full, updating the same nodes",
      bt("batteryTank") === tank && tank.querySelector(".tank-fill") === tankFill
      && bt("batteryState").textContent === "Charging · 2.00 kW"
      && bt("batteryEta").textContent === "About 1 h 15 m to full at this rate"
      && tank.getAttribute("aria-label") === "Battery 54 percent, charging at 2.00 kW."]);
    _flowResp = { ..._flowCharging, battery: { w: 8, state: "idle", pct: 54, capacity_kwh: 10, stored_kwh: 5.4, eta_min: null, eta_to: null } };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Battery idle shows no power and no time estimate",
      bt("batteryState").textContent === "Idle" && bt("batteryEta").hidden === true
      && bt("batteryStored").textContent === "5.4 kWh of 10.0 kWh"
      && tank.getAttribute("aria-label") === "Battery 54 percent, idle."]);
    _flowResp = { ..._flowCharging, battery: { w: 450, state: "charging", pct: 82, capacity_kwh: null, stored_kwh: null, eta_min: null, eta_to: null } };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Battery with unknown capacity hides the stored and time lines",
      bt("batteryPct").textContent === "82%" && bt("batteryStored").hidden === true && bt("batteryEta").hidden === true
      && tankFill.style.getPropertyValue("--tank-pct") === "82"]);

    // Today: fetched on entry, then not on every 5 second tick.
    Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
    await wait();
    const todayBefore = _todayCalls;
    Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "energy").click();
    await wait();
    sRoot = elNew.shadowRoot;
    const todayAfterEntry = _todayCalls;
    for (let i = 0; i < 6; i++) { elNew._energyFlowTick(); await wait(5); }
    const todayAfterTicks = _todayCalls;
    elNew._todayAt -= 61000;          // a minute later
    elNew._energyFlowTick();
    await wait();
    checks.push(["energy tab: today is fetched on entry, not on each 5 s tick, and again after a minute",
      todayAfterEntry === todayBefore + 1 && todayAfterTicks === todayAfterEntry && _todayCalls === todayAfterEntry + 1]);
    checks.push(["energy tab: still exactly one timer with Today and Battery added", flowTimers.size === 1]);

    // Outlook (8.12.0): after Today and Battery since 9.1.0; fetched on entry and then
    // at most every 5 minutes from the same Live timer; drawn in place.
    {
      const panels = Array.from(sRoot.querySelectorAll(".panel")).map(p => p.id);
      checks.push(["energy tab: Outlook sits after Today and Battery (9.1.0)",
        panels.indexOf("energyTodayPanel") === panels.indexOf("energyLivePanel") + 1
        && panels.indexOf("energyOutlookPanel") === panels.indexOf("energyBatteryPanel") + 1]);
      const ob = (id) => sRoot.getElementById(id);
      const osvg = ob("outlookSvg");
      checks.push(["energy tab: Outlook renders the ok outlook: strip, two advice items, best window, learned line",
        ob("energyOutlookPanel").hidden === false && ob("outlookStripWrap").hidden === false
        && ob("outlookMsg").hidden === true
        && sRoot.querySelectorAll("#outlookAdvice .outlook-item").length === 2
        && sRoot.querySelector("#outlookAdvice .outlook-item-title")?.textContent === "Cheap window top up"
        && /^Saves about €\d+\.\d\d$/.test(sRoot.querySelector("#outlookAdvice .outlook-saving")?.textContent || "")
        && ob("outlookWindow").textContent === "Best time for a big appliance: 02:00 to 04:00 (cheapest rate)"
        && ob("outlookLearned").textContent.startsWith("Tariff from 7 days, usage from 21 days, forecast adjusted by 0.85")]);
      checks.push(["energy tab: Outlook SVG has role img with a title and a desc in words",
        osvg?.getAttribute("role") === "img"
        && osvg.getAttribute("aria-labelledby") === "outlookTitle outlookDesc"
        && osvg.querySelector("title")?.textContent === "Energy outlook for the next 36 hours"
        && /^Cheapest rate 02:00 to 06:00 at €0\.09\. Dearest rate 17:00 to 19:00 at €0\.45\. About \d+\.\d kWh of sun expected over the next 36 hours\. Battery expected to reach its lowest, 10 percent, at \d\d:00\.$/
          .test(osvg.querySelector("desc")?.textContent || "")]);
      const rateRows = Array.from(sRoot.querySelectorAll("#outlookRates .outlook-rate")).map(r => r.textContent.replace(/\s+/g, " ").trim());
      checks.push(["energy tab: Outlook rates key prints every price with its times, cheapest first",
        rateRows.length === 4 && rateRows[0] === "€0.09 low02:00 to 06:00"
        && rateRows[3] === "€0.45 high17:00 to 19:00"
        && sRoot.querySelectorAll("#outlookSvg .outlook-band").length >= 7
        && osvg.querySelector(".outlook-soc").getAttribute("points").split(" ").length === 36
        && osvg.querySelector(".outlook-solar").getAttribute("d").startsWith("M0 70")]);

      // Fetched on entry, not on every 5 s tick, again after 5 minutes,
      // with no timer of its own.
      // jsdom 31 runs its own frame clock (every 1000/60 ms) for animation
      // frames and focus moves; that is jsdom's, not a panel poll timer.
      const JSDOM_FRAME_MS = 1000 / 60;
      const allMs = [];
      const wrapped = global.setInterval;
      global.setInterval = (fn, ms, ...rest) => { allMs.push(ms); return wrapped(fn, ms, ...rest); };
      Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
      await wait();
      const before = _outlookCalls;
      Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "energy").click();
      await wait();
      sRoot = elNew.shadowRoot;
      const afterEntry = _outlookCalls;
      for (let i = 0; i < 6; i++) { elNew._energyFlowTick(); await wait(5); }
      const afterTicks = _outlookCalls;
      elNew._outlookAt -= 301000;
      elNew._energyFlowTick();
      await wait();
      global.setInterval = wrapped;
      checks.push(["energy tab: outlook fetched on entry, not on each 5 s tick, again after 5 minutes",
        afterEntry === before + 1 && afterTicks === afterEntry && _outlookCalls === afterEntry + 1]);
      checks.push([`energy tab: no second poll timer: only the 5 s Live timer exists (live ${flowTimers.size}, new ${allMs.join(",") || "none"}, outlook ${!!elNew._outlookTimer})`,
        flowTimers.size === 1 && allMs.filter(ms => ms !== JSDOM_FRAME_MS).every(ms => ms === 5000) && !elNew._outlookTimer]);

      // The in place path: new advice text, same nodes, no _render().
      const realRender = elNew._render;
      let renders = 0;
      elNew._render = function () { renders++; return realRender.apply(this, arguments); };
      const svgBefore = sRoot.getElementById("outlookSvg");
      const listBefore = sRoot.getElementById("outlookAdvice");
      _outlookResp = { ..._outlookOk, advice: [{ ..._outlookOk.advice[0], message: "Changed advice text." }] };
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: an outlook update changes the advice text in place, no full render",
        renders === 0 && sRoot.getElementById("outlookSvg") === svgBefore && sRoot.getElementById("outlookAdvice") === listBefore
        && sRoot.querySelectorAll("#outlookAdvice .outlook-item").length === 1
        && sRoot.querySelector("#outlookAdvice .stub-body")?.textContent === "Changed advice text."]);
      _outlookResp = { ..._outlookOk, advice: [] };
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: no advice reads 'Nothing to change right now.'",
        sRoot.querySelector("#outlookAdvice .outlook-calm")?.textContent === "Nothing to change right now."]);

      // With no points the strip starts at the current hour, so pin the
      // clock to the mock's own time (19:00 on the bands' first day).
      _outlookResp = _outlookLearning;
      const realNow = Date.now;
      Date.now = () => Date.parse(_outlookOk.points[0].t) + 600000;
      await elNew._fetchEnergyOutlook();
      Date.now = realNow;
      checks.push(["energy tab: learning shows the plain message and still draws the known bands",
        ob("energyOutlookPanel").hidden === false && ob("outlookMsg").textContent === "Learning your usual usage: 3 of 7 days."
        && ob("outlookStripWrap").hidden === false && sRoot.querySelectorAll("#outlookSvg .outlook-band").length >= 7
        && ob("outlookAdvice").hidden === true && ob("outlookWindow").hidden === true
        && ob("outlookLearned").textContent.startsWith("Tariff from 7 days, usage from 3 days")]);
      _outlookResp = _outlookFlat;
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: a flat tariff says so, one rate row, no best window",
        ob("outlookMsg").textContent === "Your tariff has one price all day, so there is no cheaper time to move use to."
        && sRoot.querySelectorAll("#outlookRates .outlook-rate").length === 1 && ob("outlookWindow").hidden === true
        && /One rate all day at €0\.30\./.test(sRoot.querySelector("#outlookSvg desc").textContent)]);
      _outlookResp = _outlookNoForecast;
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: no forecast says so instead of an empty box",
        ob("outlookMsg").textContent === "No solar forecast is set up, so advice that needs the sun is off."
        && ob("outlookStripWrap").hidden === false && ob("outlookLearned").textContent === "Tariff from 7 days, usage from 21 days."]);
      _outlookResp = "error";
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: an outlook read failure says so and draws nothing",
        ob("energyOutlookPanel").hidden === false && ob("outlookMsg").textContent === "Couldn't read energy data."
        && ob("outlookStripWrap").hidden === true && ob("outlookAdvice").hidden === true
        && ob("outlookWindow").hidden === true && ob("outlookLearned").hidden === true]);
      _outlookResp = { configured: false, error: false, status: "unavailable", points: [], bands: [], advice: [] };
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: not configured hides the Outlook panel", ob("energyOutlookPanel").hidden === true]);
      elNew._render = realRender;
      _outlookResp = _outlookOk;
      await elNew._fetchEnergyOutlook();
      checks.push(["energy tab: Outlook styles exist and add no animation",
        /\.outlook-strip\{/.test(elNew._css()) && !/outlook[^{}]*\{[^}]*(animation|transition)/.test(elNew._css())]);
    }

    // Today error, then Live unconfigured hides both panels.
    _todayResp = "error";
    elNew._todayAt = 0;
    await elNew._fetchEnergyToday();
    checks.push(["energy tab: a Today read failure says so inside the Today panel",
      bt("energyTodayPanel").hidden === false && bt("energyToday").hidden === true
      && bt("energyTodayMsg").textContent === "Couldn't read energy data."]);
    _todayResp = _todayFull;
    await elNew._fetchEnergyToday();
    _flowResp = _flowUnconfigured;
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: not configured hides Today and Battery; Live shows the message",
      bt("energyTodayPanel").hidden === true && bt("energyBatteryPanel").hidden === true
      && bt("energyLiveMsg").textContent === "Set up solar, battery or grid in Home Assistant's Energy dashboard."]);
    _flowResp = { ..._flowUnconfigured, error: true };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: a read error hides Today and Battery; Live says it could not read",
      bt("energyTodayPanel").hidden === true && bt("energyBatteryPanel").hidden === true
      && bt("energyLiveMsg").textContent === "Couldn't read energy data."]);
    _flowResp = { ..._flowCharging, battery: { w: null, state: null, pct: null } };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: with no battery reading at all the Battery panel is hidden; Today comes back",
      bt("energyBatteryPanel").hidden === true && bt("energyTodayPanel").hidden === false]);
    _flowResp = _flowCharging;
    await elNew._fetchEnergyFlow();

    // No overlapping fetches: a tick while one is in flight is skipped.
    const callsBefore = _flowCalls;
    elNew._flowInFlight = true;
    await elNew._fetchEnergyFlow();
    elNew._flowInFlight = false;
    checks.push(["energy tab: a Live tick is skipped while a fetch is in flight", _flowCalls === callsBefore]);

    // Not configured, then an error, then back to normal.
    _flowResp = _flowUnconfigured;
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Live shows the not configured message and hides the tiles and diagram",
      sRoot.getElementById("energyLive").hidden === true && sRoot.getElementById("energyDiagram").hidden === true
      && sRoot.getElementById("energyLiveMsg").hidden === false
      && sRoot.getElementById("energyLiveMsg").textContent === "Set up solar, battery or grid in Home Assistant's Energy dashboard."]);
    _flowResp = "error";
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Live shows a short error message and hides the diagram when nova/energy_flow fails",
      sRoot.getElementById("energyLive").hidden === true && sRoot.getElementById("energyDiagram").hidden === true
      && sRoot.getElementById("energyLiveMsg").textContent === "Couldn't read energy data."]);
    _flowResp = { ..._flowUnconfigured, error: true };
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: a backend read failure (error: true) says it could not read, not set up",
      sRoot.getElementById("energyLive").hidden === true && sRoot.getElementById("energyDiagram").hidden === true
      && sRoot.getElementById("energyLiveMsg").textContent === "Couldn't read energy data."]);
    _flowResp = _flowCharging;
    await elNew._fetchEnergyFlow();
    checks.push(["energy tab: Live tiles and diagram come back once data returns",
      sRoot.getElementById("energyLive").hidden === false && sRoot.getElementById("energyLiveMsg").hidden === true
      && sRoot.getElementById("energyDiagram").hidden === false
      && tileText("solar", "energy-tile-w") === "3.20 kW"]);
    elNew._render = realRender;

    // Leaving the tab stops the timer; coming back starts exactly one.
    Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
    await wait();
    checks.push(["energy tab: leaving the tab stops the Live timer", flowTimers.size === 0 && !elNew._flowTimer]);
    const callsAway = _flowCalls;
    await wait(30);
    checks.push(["energy tab: no Live fetches while on another tab", _flowCalls === callsAway]);
    Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "energy").click();
    await wait();
    sRoot = elNew.shadowRoot;
    checks.push(["energy tab: returning restarts one Live timer and fetches at once",
      flowTimers.size === 1 && _flowCalls > callsAway]);

    // Hidden page stops it; visible again restarts one.
    const setVisibility = (v) => {
      Object.defineProperty(document, "visibilityState", { value: v, configurable: true });
      document.dispatchEvent(new window.Event("visibilitychange"));
    };
    setVisibility("hidden");
    checks.push(["energy tab: a hidden page stops the Live timer", flowTimers.size === 0 && !elNew._flowTimer]);
    elNew._startEnergyFlowPoll();
    checks.push(["energy tab: the Live timer will not start while the page is hidden", flowTimers.size === 0]);
    setVisibility("visible");
    await wait();
    checks.push(["energy tab: a visible page restarts one Live timer", flowTimers.size === 1]);

    // Disconnecting stops it too.
    elNew.disconnectedCallback();
    checks.push(["energy tab: disconnecting stops the Live timer", flowTimers.size === 0 && !elNew._flowTimer]);
    elNew.connectedCallback();
    await wait();
    checks.push(["energy tab: reconnecting on the Energy tab restarts one Live timer", flowTimers.size === 1]);
    delete document.visibilityState;

    global.setInterval = realSetInterval;
    global.clearInterval = realClearInterval;
  }

  // Back to Settings for the cards that follow.
  Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "setup").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;

  // Anticipation & Memory: switch to Learning & Memory group, confirm it's
  // real and fully generic (toggles + number fields autosave the same way
  // as every other generically-wired card).
  const learningNavBtn = Array.from(sRoot.querySelectorAll(".settings-nav-btn")).find(b => b.textContent === "Learning & Memory");
  learningNavBtn.click();
  await new Promise(r => setTimeout(r, 10));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: Anticipation & Memory card is real with its toggles and number fields",
      (() => {
        const amCard = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Anticipation & Memory/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!amCard && !amCard.querySelector(".stub-tag")
          && !!amCard.querySelector('button[data-cfg-key="continued_conversation_enabled"]')
          && !!amCard.querySelector('button[data-cfg-key="adaptive_interruption_budget"]')
          && !!amCard.querySelector('button[data-cfg-key="adaptive_suggestion_threshold"]')
          && !!amCard.querySelector('input[data-cfg-key="memory_threading_hours"]');
      })()],
  );
  checks.push(["settings tab: Anticipation & Memory has the leave alert travel mode toggles, on by default",
    ["departure_mode_walk", "departure_mode_transit", "departure_mode_drive", "departure_use_google"].every(k => {
      const b = sRoot.querySelector('button[data-cfg-key="' + k + '"]');
      return !!b && b.classList.contains("on");
    })]);
  sRoot.querySelector('button[data-cfg-key="departure_mode_walk"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: switching leave alerts for walking off saves departure_mode_walk as false",
    _updateConfigCalls.some(c => c.key === "departure_mode_walk" && c.value === false)]);
  sRoot = elNew.shadowRoot;
  const memHoursInput = sRoot.querySelector('input[data-cfg-key="memory_threading_hours"]');
  memHoursInput.value = "72";
  memHoursInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Anticipation & Memory number field autosaves as a Number",
    _updateConfigCalls.some(c => c.key === "memory_threading_hours" && c.value === 72)]);
  sRoot = elNew.shadowRoot;

  // Departure alerts: calendars that never trigger a leave alert use the same
  // chip picker pattern as Excluded Entities, saved as a JSON list.
  checks.push(["settings tab: Anticipation & Memory shows the calendar already excluded from leave alerts",
    /calendar\.birthdays/.test(sRoot.getElementById("newDepCalChips")?.textContent || "")
    && /calendar\.family/.test(sRoot.getElementById("newDepCalList")?.innerHTML || "")
    && !/light\./.test(sRoot.getElementById("newDepCalList")?.innerHTML || "")]);
  sRoot.getElementById("newDepCalInput").value = "light.spare_bedroom";
  sRoot.getElementById("newDepCalAdd").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: a non calendar entity is not added to the leave alert exclusions",
    !_updateConfigCalls.some(c => c.key === "departure_excluded_calendars" && /light\./.test(String(c.value)))]);
  sRoot = elNew.shadowRoot;
  sRoot.getElementById("newDepCalInput").value = "calendar.family";
  sRoot.getElementById("newDepCalAdd").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: + Add calendar saves departure_excluded_calendars",
    _updateConfigCalls.some(c => c.key === "departure_excluded_calendars"
      && c.value === JSON.stringify(["calendar.birthdays", "calendar.family"]))]);
  sRoot = elNew.shadowRoot;
  sRoot.querySelector(".new-dep-cal-del").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: removing a calendar chip saves the shorter departure_excluded_calendars list",
    _updateConfigCalls.some(c => c.key === "departure_excluded_calendars"
      && c.value === JSON.stringify(["calendar.family"]))]);
  sRoot = elNew.shadowRoot;

  // Memory: the small stats card Classic's own Settings tab actually has —
  // full review/edit is a separate Classic-only tab, out of scope here.
  checks.push(
    ["settings tab: Memory card is real and shows backend + stored count",
      (() => {
        const mc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => (c.querySelector(".panel-title")?.childNodes[0]?.textContent || "").trim() === "Memory");
        return !!mc && !mc.querySelector(".stub-tag") && /sqlite-vec/.test(mc.textContent) && /214/.test(mc.textContent);
      })()],
  );

  // Observer Tuning: real stats readout + the one editable field (hourly
  // cap), which saves to a DIFFERENT key (classifier_rate_limit) than it
  // reads (rate_limit) — a deliberate Classic asymmetry preserved here.
  checks.push(
    ["settings tab: Observer Tuning card is real with stats and the rate-limit input",
      (() => {
        const oc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Observer Tuning/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!oc && !oc.querySelector(".stub-tag")
          && /RUNNING/.test(oc.textContent) && /ONLINE/.test(oc.textContent)
          && !!oc.querySelector("#newObserverRateLimit");
      })()],
  );
  const rateLimitInput = sRoot.getElementById("newObserverRateLimit");
  rateLimitInput.value = "60";
  rateLimitInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Observer Tuning hourly cap saves to classifier_rate_limit as a Number",
    _updateConfigCalls.some(c => c.key === "classifier_rate_limit" && c.value === 60)]);
  sRoot = elNew.shadowRoot;

  // Routine Learning: real card with the doors/presence/buttons toggles and
  // the add-entity control. Force a clean, empty starting chip list rather
  // than asserting against the fixture's original seed value, so this
  // section's outcome doesn't depend on what ran before it.
  delete PANEL.config.pattern_include_entities;
  checks.push(
    ["settings tab: Routine Learning card is real with the add-entity control",
      (() => {
        const rc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Routine Learning/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!rc && !rc.querySelector(".stub-tag")
          && !!rc.querySelector('button[data-cfg-key="pattern_learn_doors"]')
          && !!rc.querySelector("#newPlAddEntity") && !!rc.querySelector("#newPlEntityInput");
      })()],
  );
  checks.push(
    ["settings tab: camera-event learning toggle is present and on by default (Phase 4, v7.109.0)",
      (() => {
        const rc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Routine Learning/.test(c.querySelector(".panel-title")?.textContent || ""));
        const btn = rc?.querySelector('button[data-cfg-key="camera_event_learning"]');
        return !!btn && btn.classList.contains("on") && btn.textContent === "ON";
      })()],
  );
  checks.push(
    ["settings tab: historical camera awareness has a separate toggle and bounded evidence threshold",
      (() => {
        const rc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Routine Learning/.test(c.querySelector(".panel-title")?.textContent || ""));
        const toggle = rc?.querySelector('button[data-cfg-key="camera_historical_awareness"]');
        const minimum = rc?.querySelector('input[data-cfg-key="camera_awareness_min_observations"]');
        return !!toggle && toggle.classList.contains("on")
          && !toggle.disabled && !minimum?.disabled
          && minimum?.min === "3" && minimum?.max === "12" && minimum?.value === "3";
      })()],
  );
  const plInput = sRoot.getElementById("newPlEntityInput");
  plInput.value = "binary_sensor.mailbox";
  sRoot.getElementById("newPlAddEntity").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Routine Learning + Add appends the entity to pattern_include_entities",
    _updateConfigCalls.some(c => c.key === "pattern_include_entities" && c.value === JSON.stringify(["binary_sensor.mailbox"]))]);
  sRoot = elNew.shadowRoot;
  const plDelBtn = sRoot.querySelector(".new-pl-del");
  checks.push(["settings tab: Routine Learning shows the newly-added chip with a remove button",
    !!plDelBtn]);
  if (plDelBtn) {
    plDelBtn.click();
    await new Promise(r => setTimeout(r, 20));
    checks.push(["settings tab: Routine Learning chip removal updates pattern_include_entities",
      _updateConfigCalls.some(c => c.key === "pattern_include_entities" && c.value === JSON.stringify([]))]);
  }
  sRoot = elNew.shadowRoot;

  // Excluded Entities: three chip pickers (entities/domains/labels), each
  // using the same _exclSave pattern as Routine Learning's fix above
  // (write the array onto _liveData.config before the round-trip).
  checks.push(
    ["settings tab: Excluded Entities card is real with three pickers and the existing entity chip",
      (() => {
        const ec = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Excluded Entities/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!ec && !ec.querySelector(".stub-tag")
          && !!ec.querySelector("#newExclEntAdd") && !!ec.querySelector("#newExclDomAdd") && !!ec.querySelector("#newExclLabAdd")
          && /light\.spare_bedroom/.test(ec.textContent);
      })()],
  );
  sRoot.getElementById("newExclDomInput").value = "switch";
  sRoot.getElementById("newExclDomAdd").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Excluded Entities + Add domain saves excluded_domains",
    _updateConfigCalls.some(c => c.key === "excluded_domains" && c.value === JSON.stringify(["switch"]))]);
  sRoot = elNew.shadowRoot;
  const exclEntDelBtn = sRoot.querySelector(".new-excl-ent-del");
  checks.push(["settings tab: Excluded Entities re-renders the domain chip after adding",
    /switch/.test(sRoot.getElementById("newExclDomChips")?.textContent || "") && !!exclEntDelBtn]);
  exclEntDelBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Excluded Entities chip removal saves excluded_entities",
    _updateConfigCalls.some(c => c.key === "excluded_entities" && c.value === JSON.stringify([]))]);
  sRoot = elNew.shadowRoot;

  // Cameras: switch to the Cameras group, confirm the per-camera enable/
  // rename/location controls are real, and that they deliberately do NOT
  // route through the generic _saveSetting/_render round-trip (only the
  // #newCamsetBody sub-tree patches, matching Classic's #camset-body).
  const camerasNavBtn = Array.from(sRoot.querySelectorAll(".settings-nav-btn")).find(b => b.textContent === "Cameras");
  camerasNavBtn.click();
  await new Promise(r => setTimeout(r, 10));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: Cameras card is real with two camera rows",
      (() => {
        const cc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /^Cameras$/.test(c.querySelector(".panel-title")?.textContent?.trim() || ""));
        return !!cc && !cc.querySelector(".stub-tag") && cc.querySelectorAll(".new-camset-row").length === 2
          && !!cc.querySelector("#newCamEnableAll");
      })()],
  );
  checks.push(["settings tab: camera list is collapsed by default",
    sRoot.querySelector("#newCamList")?.hidden === true
    && sRoot.querySelector("#newCamListToggle")?.getAttribute("aria-expanded") === "false"]);
  sRoot.querySelector("#newCamListToggle").click();
  sRoot = elNew.shadowRoot;
  checks.push(["settings tab: camera list toggle expands the list and keeps it open",
    sRoot.querySelector("#newCamList")?.hidden === false
    && sRoot.querySelector("#newCamListToggle")?.getAttribute("aria-expanded") === "true"]);
  // Camera Watch / Visitor Learning (v7.101.5) — previously Classic-only,
  // parity gap: the new look had no way to flip camera_auto_analyze from
  // its settings screen.
  checks.push(["settings tab: Camera Watch and Visitor Learning toggles are real, not stubs",
    !!sRoot.querySelector('.toggle-btn[data-cfg-key="camera_auto_analyze"]')
    && !!sRoot.querySelector('.toggle-btn[data-cfg-key="camera_auto_analyze_motion"]')
    && !!sRoot.querySelector('.toggle-btn[data-cfg-key="package_detection"]')
    && !!sRoot.querySelector('.toggle-btn[data-cfg-key="visitor_learning"]')]);
  // 8.91.0: a ring is silent; "Visitor still waiting" is opt-in with its
  // own speakers (none chosen: the announcement speakers).
  checks.push(["settings tab: Visitor still waiting switch is off by default",
    sRoot.querySelector('.toggle-btn[data-cfg-key="doorbell_waiting_alert"]')?.classList.contains("off") === true]);
  const bellSpk = sRoot.querySelector('.new-doorbell-speaker-toggle[data-speaker-id="media_player.kitchen_speaker"]');
  bellSpk?.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: a Visitor still waiting speaker saves doorbell_waiting_speakers",
    !!bellSpk
    && _updateConfigCalls.some(c => c.key === "doorbell_waiting_speakers"
      && c.value === JSON.stringify(["media_player.kitchen_speaker"]))]);
  sRoot = elNew.shadowRoot;
  const camWatchBtn = sRoot.querySelector('.toggle-btn[data-cfg-key="camera_auto_analyze"]');
  camWatchBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Camera Watch toggle autosaves via nova/update_config",
    _updateConfigCalls.some(c => c.key === "camera_auto_analyze" && c.value === false)]);
  const camToggle = sRoot.querySelector('.new-cam-enable-toggle[data-cam="camera.front"]');
  camToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Cameras disable toggle saves disabled_cameras and re-renders just the camera list",
    _updateConfigCalls.some(c => c.key === "disabled_cameras" && c.value === JSON.stringify(["camera.front"]))
    && sRoot.querySelector('.new-cam-enable-toggle[data-cam="camera.front"]')?.classList.contains("off")]);
  // 8.89.0: the package photo check uses only the cameras picked here.
  const pkgToggle = sRoot.querySelector('.new-cam-pkg-toggle[data-cam="camera.front"]');
  pkgToggle?.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: a camera's parcel check toggle saves package_photo_cameras",
    !!pkgToggle
    && _updateConfigCalls.some(c => c.key === "package_photo_cameras" && c.value === JSON.stringify(["camera.front"]))
    && elNew.shadowRoot.querySelector('.new-cam-pkg-toggle[data-cam="camera.front"]')?.classList.contains("on")]);
  // A camera with its own package sensors is never photo-checked, so it gets
  // no switch, only a note.
  const backRow = elNew.shadowRoot.querySelector('.new-camset-row[data-cam="camera.back"]');
  checks.push(["settings tab: a camera with its own package sensors shows a note, not a parcel switch",
    !!backRow && !backRow.querySelector(".new-cam-pkg-toggle")
    && /Uses its own package sensors/.test(backRow.textContent)]);
  sRoot = elNew.shadowRoot;
  const outdoorChip = sRoot.querySelector('.new-cam-loc-chip[data-cam="camera.front"][data-loc="outdoor"]');
  outdoorChip.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Cameras location chip calls nova/camera_location and reflects the result",
    _locationCalls.some(c => c.entity_id === "camera.front" && c.mode === "outdoor")
    && sRoot.querySelector('.new-cam-loc-chip[data-cam="camera.front"][data-loc="outdoor"]')?.classList.contains("mode-chip-on")]);
  const newCamNameInput = sRoot.querySelector('.new-camset-name[data-cam="camera.back"]');
  newCamNameInput.value = "Driveway";
  newCamNameInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("blur", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Cameras rename input calls nova/rename_camera on blur",
    _renameCalls.some(c => c.entity_id === "camera.back" && c.name === "Driveway")]);
  sRoot = elNew.shadowRoot;

  // Doorbell Training: real card, analysed-event stats + rows, and the
  // backlog-scan button calls the nova.train_doorbell_backlog service.
  checks.push(
    ["settings tab: Doorbell Training card is real with stats and event rows",
      (() => {
        const dc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Doorbell Training/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!dc && !dc.querySelector(".stub-tag")
          && /18 analysed/.test(dc.textContent) && /3 notable/.test(dc.textContent)
          && /Amazon box left at the door/.test(dc.textContent)
          && !!dc.querySelector("#newDbtScan");
      })()],
  );
  sRoot.getElementById("newDbtScan").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Doorbell Training scan button calls nova.train_doorbell_backlog",
    _serviceCalls.some(c => c.domain === "nova" && c.service === "train_doorbell_backlog" && c.data?.limit === 40)]);

  // Wellbeing Context: switch to Home & Extras group. The status fetch
  // itself is guarded by a once-per-lifetime flag fired the first time
  // settings wired at all (already consumed earlier in this run), so
  // force a fresh fetch directly with the ON/2-sensors starting state
  // explicit rather than depending on what ran before; the toggle click
  // below turns it back OFF.
  _bioEnabled = true;
  const homeNavBtn = Array.from(sRoot.querySelectorAll(".settings-nav-btn")).find(b => b.textContent === "Home & Extras");
  homeNavBtn.click();
  await elNew._fetchBio();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: Wellbeing Context card is real and lists wearable entities",
      (() => {
        const wc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Wellbeing Context/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!wc && !wc.querySelector(".stub-tag") && !!wc.querySelector("#newBioToggle")
          && /ON · 2 sensors/.test(wc.textContent) && /heart rate/.test(wc.textContent);
      })()],
  );
  sRoot.getElementById("newBioToggle").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["settings tab: Wellbeing Context toggle disables via nova/biometrics",
    (() => {
      const wc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Wellbeing Context/.test(c.querySelector(".panel-title")?.textContent || ""));
      return !!wc && /OFF/.test(wc.textContent);
    })()]);

  // Nova Character & Research: fully generic .cfg-field card, same as
  // Anticipation & Memory — banter level, search backend, SearXNG URL,
  // and the restored calendar tight-gap control.
  checks.push(
    ["settings tab: Nova Character & Research card restores all four fields",
      (() => {
        const crc = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Nova Character & Research/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!crc && !crc.querySelector(".stub-tag")
          && !!crc.querySelector('select[data-cfg-key="banter_level"]')
          && !!crc.querySelector('select[data-cfg-key="search_backend"]')
          && !!crc.querySelector('input[data-cfg-key="searxng_url"]')
          && !!crc.querySelector('input[data-cfg-key="calendar_tight_gap_min"]')
          && crc.querySelector('input[data-cfg-key="searxng_url"]').value === "http://sx.local:8080";
      })()],
  );
  const banterSel = sRoot.querySelector('select[data-cfg-key="banter_level"]');
  banterSel.value = "2";
  banterSel.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Nova Character & Research select autosaves via nova/update_config",
    _updateConfigCalls.some(c => c.key === "banter_level" && c.value === "2")]);
  sRoot = elNew.shadowRoot;

  // Document Library: fetched once (status + vector backend), ingest and
  // search both hit the same nova/documents contract Classic uses, delete
  // is gated on window.confirm (stubbed to auto-confirm above).
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["settings tab: Document Library card is real with sources + semantic-search hint",
      (() => {
        const dl = Array.from(sRoot.querySelectorAll(".settings-card")).find(c => /Document Library/.test(c.querySelector(".panel-title")?.textContent || ""));
        return !!dl && !dl.querySelector(".stub-tag")
          && /furnace_manual\.pdf/.test(dl.textContent) && /Keyword/.test(dl.textContent)
          && !!dl.querySelector("#newDoclibIngest") && !!dl.querySelector("#newVecbkToggle");
      })()],
  );
  const doclibSearch = sRoot.getElementById("newDoclibSearch");
  doclibSearch.value = "furnace filter size";
  doclibSearch.dispatchEvent(new sRoot.ownerDocument.defaultView.KeyboardEvent("keydown", { key: "Enter" }));
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Document Library search renders hit excerpts",
    /16x25x1 MERV 11/.test(sRoot.getElementById("newDoclibBody")?.textContent || "")]);
  sRoot.getElementById("newDoclibIngest").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["settings tab: Document Library ingest re-fetches status and restores the source list",
    /furnace_manual\.pdf/.test(sRoot.getElementById("newDoclibBody")?.textContent || "")]);
  sRoot.querySelector(".new-doclib-del").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["settings tab: Document Library delete calls nova/documents delete (window.confirm stubbed to auto-confirm)",
    _docDeleteCalls.includes("furnace_manual.pdf")]);

  // ── New look: Logs tab (ported from Classic's own System Log) ──
  const logsTabBtn = Array.from(newRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "activity");
  elNew._logView = "system";   // 9.1.0: Activity opens on Nova's feed; these checks are about the System log
  logsTabBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["logs tab renders all mock entries with a count",
      sRoot.querySelectorAll(".new-log-entry").length === 3
      && /3 entries/.test(sRoot.getElementById("newLogCount")?.textContent || "")],
    ["logs tab renders every real backend log category as a filter chip",
      sRoot.querySelectorAll(".new-log-filter").length === 21
      && !!sRoot.querySelector('.new-log-filter[data-filter="LEARN"]')
      && !!sRoot.querySelector('.new-log-filter[data-filter="VOICE"]')
      && !sRoot.querySelector('.new-log-filter[data-filter="ROUTE"]')], // dead category, dropped
  );

  // Regression found in a screenshot: a genuine "LEARN" category
  // (anticipation entries) appeared in the log with a bare "•" bullet and
  // no way to filter for it — neither the filter-chip list nor the color
  // map had ever been updated to match nova_log()'s real category set.
  const originalCallWSForLearn = hass.callWS;
  hass.callWS = async (m) => (m.type === "nova/get_debug_log"
    ? { entries: [{ ts: "15:44:58", cat: "LEARN", msg: "anticipation: Morgan is heading home — about 0.8 km out." }] }
    : originalCallWSForLearn(m));
  await elNew._fetchDebugLog();
  sRoot = elNew.shadowRoot;
  checks.push(["logs tab: a LEARN entry gets its own icon/color, not a bare bullet",
    (() => {
      const catEl = sRoot.querySelector(".new-log-entry .new-log-cat");
      return !!catEl && !!catEl.querySelector("svg.log-ico path") && !catEl.querySelector("svg.log-ico circle:only-child") && /LEARN/.test(catEl.textContent);
    })()]);
  const learnFilterBtn = sRoot.querySelector('.new-log-filter[data-filter="LEARN"]');
  learnFilterBtn.click();
  await new Promise(r => setTimeout(r, 10));
  sRoot = elNew.shadowRoot;
  checks.push(["logs tab: LEARN filter chip actually isolates LEARN entries",
    sRoot.querySelectorAll(".new-log-entry").length === 1
    && sRoot.querySelector('.new-log-filter[data-filter="LEARN"]')?.classList.contains("mode-chip-on")]);
  hass.callWS = originalCallWSForLearn;
  elNew._logFilter = "all";
  await elNew._fetchDebugLog();
  const errFilterBtn = sRoot.querySelector('.new-log-filter[data-filter="ERROR"]');
  errFilterBtn.click();
  await new Promise(r => setTimeout(r, 10));
  sRoot = elNew.shadowRoot;
  checks.push(["logs tab: category filter narrows to matching entries and marks itself active",
    sRoot.querySelectorAll(".new-log-entry").length === 1
    && /camera\.front unavailable/.test(sRoot.getElementById("newLogEntries")?.textContent || "")
    && sRoot.querySelector('.new-log-filter[data-filter="ERROR"]')?.classList.contains("mode-chip-on")
    && !sRoot.querySelector('.new-log-filter[data-filter="all"]')?.classList.contains("mode-chip-on")]);
  sRoot.querySelector('.new-log-filter[data-filter="all"]').click();
  await new Promise(r => setTimeout(r, 10));

  const logSearchInput = sRoot.getElementById("newLogSearch");
  logSearchInput.value = "porch";
  logSearchInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 250)); // debounced 200ms, same as Classic
  sRoot = elNew.shadowRoot;
  checks.push(["logs tab: search narrows entries and updates the count",
    sRoot.querySelectorAll(".new-log-entry").length === 2
    && !/camera\.front unavailable/.test(sRoot.getElementById("newLogEntries")?.textContent || "")
    && /2 of 3/.test(sRoot.getElementById("newLogCount")?.textContent || "")]);
  logSearchInput.value = "xyz-nonsense-term";
  logSearchInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 250));
  checks.push(["logs tab: no-match search shows an honest empty state",
    /No entries match/.test(sRoot.getElementById("newLogEntries")?.textContent || "")]);
  logSearchInput.value = "";
  logSearchInput.dispatchEvent(new sRoot.ownerDocument.defaultView.Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 250));

  // Stored-XSS regressions ported verbatim from Classic (fixed 11+13 Sept
  // 2026 there) — log content (ts/cat/msg) is attacker/LLM-influenced, so
  // it MUST go through this._esc() before innerHTML. Two paths: a
  // malicious entry in a normal response, and a malicious error message
  // on a failed fetch.
  window.__xssFiredNew = false;
  const originalCallWS = hass.callWS;
  hass.callWS = async (m) => {
    if (m.type === "nova/get_debug_log") {
      return { entries: [{ ts: "09:00:00", cat: "CONV", msg: '<img src=x onerror="window.__xssFiredNew=true">' }] };
    }
    return originalCallWS(m);
  };
  await elNew._fetchDebugLog();
  sRoot = elNew.shadowRoot;
  checks.push(["logs tab: stored-XSS in a log entry is escaped, not executed",
    !sRoot.getElementById("newLogEntries")?.querySelector("img")
    && /onerror/.test(sRoot.getElementById("newLogEntries")?.textContent || "")
    && window.__xssFiredNew === false]);

  window.__xssFiredNew2 = false;
  hass.callWS = async (m) => {
    if (m.type === "nova/get_debug_log") throw new Error('<img src=x onerror="window.__xssFiredNew2=true">');
    return originalCallWS(m);
  };
  await elNew._fetchDebugLog();
  sRoot = elNew.shadowRoot;
  checks.push(["logs tab: stored-XSS in a fetch-error message is escaped, not executed",
    !sRoot.getElementById("newLogEntries")?.querySelector("img")
    && window.__xssFiredNew2 === false]);
  hass.callWS = originalCallWS;

  // ── System Log re-entry loading bug (fixed post-v7.106.0) ──
  // Root cause: the dedup "skip redundant re-render" signature lived on
  // the component INSTANCE, which survives a full shadow-DOM teardown and
  // rebuild (every tab/Logs-sub-view switch tears down and recreates
  // #newLogEntries from its hardcoded "Loading…" shell). Returning to
  // System Log after the identical data had already been rendered once
  // made the guard wrongly conclude the brand-new, still-blank container
  // already showed it, and skipped the very render that would have
  // replaced "Loading…" with the real rows — permanently, since nothing
  // else ever revisits an already-"handled" fetch. Fixed by caching the
  // fetched entries (_debugLogEntries) so a re-entry renders them
  // synchronously before the background refresh even starts, and by
  // moving the dedup signature onto the container element's own dataset
  // (naturally unstamped on a fresh element) instead of the component
  // instance.
  {
    const findNavTab = (root, tab) =>
      Array.from(root.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === (TAB_PLACE[tab] || tab));
    const findLogView = (root, view) =>
      Array.from(root.querySelectorAll(".new-logview")).find(b => b.getAttribute("data-view") === view);
    const FIRST_ENTRIES = [
      { ts: "10:00:00", cat: "CONV", msg: "first-visit entry one" },
      { ts: "10:00:01", cat: "AGENT", msg: "first-visit entry two" },
    ];

    // 1) First-ever visit: no cache yet — must show Loading, then entries.
    delete elNew._debugLogEntries;
    hass.callWS = async (m) => (m.type === "nova/get_debug_log" ? { entries: FIRST_ENTRIES } : originalCallWS(m));
    elNew._logView = "system";
    elNew._currentTab = "home";
    elNew._render();
    let r = elNew.shadowRoot;
    findNavTab(r, "logs").click();
    r = elNew.shadowRoot;
    checks.push(["system log: first visit (no cache) shows Loading before the fetch resolves",
      /Loading/.test(r.getElementById("newLogEntries")?.textContent || "")]);
    await new Promise(res => setTimeout(res, 20));
    r = elNew.shadowRoot;
    checks.push(["system log: first visit shows the real entries once the fetch resolves",
      r.querySelectorAll("#newLogEntries .new-log-entry").length === 2
      && /first-visit entry one/.test(r.getElementById("newLogEntries")?.textContent || "")]);

    // 2) Leave for another top-level tab, then return: cached entries must
    // render immediately (synchronously, before any network round trip),
    // never a blocking "Loading…" — this is the exact reported bug.
    findNavTab(r, "dashboard").click();
    await new Promise(res => setTimeout(res, 5));
    r = elNew.shadowRoot;
    findNavTab(r, "logs").click();
    r = elNew.shadowRoot; // freshly rebuilt shell, checked BEFORE the awaited refresh below
    checks.push(["system log: returning to the tab renders cached entries immediately, not Loading",
      r.querySelectorAll("#newLogEntries .new-log-entry").length === 2
      && !/Loading/.test(r.getElementById("newLogEntries")?.textContent || "")]);

    // 3) The background refresh that fires on that same re-entry must
    // complete without ever blanking the cached rows back to Loading.
    await new Promise(res => setTimeout(res, 20));
    r = elNew.shadowRoot;
    checks.push(["system log: the background refresh on return completes without hiding the cached rows",
      r.querySelectorAll("#newLogEntries .new-log-entry").length === 2
      && !/Loading/.test(r.getElementById("newLogEntries")?.textContent || "")]);

    // 4) Rapid repeated tab switching must never have more than one
    // System Log request in flight at once (the in-flight guard).
    let concurrent = 0, maxConcurrent = 0, totalCalls = 0;
    hass.callWS = async (m) => {
      if (m.type !== "nova/get_debug_log") return originalCallWS(m);
      totalCalls++; concurrent++; maxConcurrent = Math.max(maxConcurrent, concurrent);
      await new Promise(res => setTimeout(res, 15)); // simulate real network latency
      concurrent--;
      return { entries: FIRST_ENTRIES };
    };
    for (let i = 0; i < 4; i++) {
      findNavTab(elNew.shadowRoot, "dashboard").click();
      findNavTab(elNew.shadowRoot, "logs").click();
    }
    await new Promise(res => setTimeout(res, 80));
    checks.push(["system log: rapid repeated tab switching never has more than one request in flight at once",
      maxConcurrent <= 1 && totalCalls >= 1]);

    // 5) A failed background refresh must keep the cached rows visible
    // (fail-open) and surface the failure only as a non-blocking signal
    // (console.warn), never an error banner replacing valid rows.
    hass.callWS = async (m) => (m.type === "nova/get_debug_log" ? { entries: FIRST_ENTRIES } : originalCallWS(m));
    await elNew._fetchDebugLog();
    r = elNew.shadowRoot;
    const rowsBeforeFailure = r.querySelectorAll("#newLogEntries .new-log-entry").length;
    const warnCalls = [];
    const origWarn = console.warn;
    console.warn = (...a) => { warnCalls.push(a); };
    hass.callWS = async (m) => { if (m.type === "nova/get_debug_log") throw new Error("network down"); return originalCallWS(m); };
    await elNew._fetchDebugLog();
    console.warn = origWarn;
    r = elNew.shadowRoot;
    checks.push(["system log: a failed refresh keeps the cached rows visible instead of an error banner",
      rowsBeforeFailure === 2
      && r.querySelectorAll("#newLogEntries .new-log-entry").length === 2
      && !r.getElementById("newLogEntries")?.querySelector(".new-log-entry-error")]);
    checks.push(["system log: a failed refresh exposes a non-blocking warning, not a silent failure",
      warnCalls.some(a => /System Log refresh failed/.test(String(a[0])))]);

    // 6) A slow System Log response that resolves AFTER the user has
    // switched to a different Logs sub-view must not touch that other
    // view's DOM (its container id no longer exists to be found/written).
    // An earlier fetch still in flight would make the guard skip the slow
    // one below, so wait for it to finish first (a slow machine hit this).
    for (let i = 0; i < 200 && elNew._debugLogFetchInFlight; i++) {
      await new Promise(res => setTimeout(res, 5));
    }
    let resolveSlow;
    hass.callWS = async (m) => {
      if (m.type === "nova/get_debug_log") {
        return new Promise(res => { resolveSlow = () => res({ entries: [{ ts: "11:00:00", cat: "CONV", msg: "stale, arrived late" }] }); });
      }
      return originalCallWS(m);
    };
    elNew._logView = "system";
    elNew._render(); // kicks off a _fetchDebugLog() that is now pending on resolveSlow
    checks.push(["system log: the slow response under test was actually requested",
      typeof resolveSlow === "function"]);
    r = elNew.shadowRoot;
    findLogView(r, "decisions").click();
    await new Promise(res => setTimeout(res, 5));
    r = elNew.shadowRoot;
    const decisionsHtmlBeforeStale = r.getElementById("decisionEntries")?.innerHTML || "";
    if (resolveSlow) resolveSlow();
    await new Promise(res => setTimeout(res, 10));
    r = elNew.shadowRoot;
    checks.push(["system log: a stale response after switching sub-views cannot overwrite the new view",
      !r.getElementById("newLogEntries") // System Log's own shell no longer exists
      && !/stale, arrived late/.test(r.getElementById("decisionEntries")?.innerHTML || "")
      && r.getElementById("decisionEntries")?.innerHTML === decisionsHtmlBeforeStale]);

    // 7) Switching among all four Logs sub-views never mixes their data or
    // loading flags — at any moment only the active sub-view's container
    // exists in the DOM at all.
    hass.callWS = async (m) => (m.type === "nova/get_debug_log" ? { entries: FIRST_ENTRIES } : originalCallWS(m));
    const sequence = ["system", "decisions", "spoken_history", "actions", "system"];
    const containerIdFor = { system: "newLogEntries", decisions: "decisionEntries", spoken_history: "spokenHistoryEntries", actions: "actionEntries" };
    let sequenceOk = true;
    for (const view of sequence) {
      const btn = findLogView(elNew.shadowRoot, view) || findNavTab(elNew.shadowRoot, "logs");
      btn.click();
      await new Promise(res => setTimeout(res, 15));
      const vr = elNew.shadowRoot;
      for (const [otherView, otherId] of Object.entries(containerIdFor)) {
        const shouldExist = otherView === view;
        if (!!vr.getElementById(otherId) !== shouldExist) sequenceOk = false;
      }
    }
    checks.push(["system log: switching among all four Logs sub-views never leaves more than one view's container in the DOM",
      sequenceOk]);

    // Restore the default mock and leave the shared element on System Log,
    // matching what the rest of the suite expects below.
    hass.callWS = originalCallWS;
    delete elNew._debugLogEntries;
    elNew._logView = "system";
    elNew._render();
    await new Promise(res => setTimeout(res, 20));
    sRoot = elNew.shadowRoot;
  }

  // ── Spoken History (v7.104.0) — beside System Log and Decisions ──
  const spokenViewBtn = Array.from(sRoot.querySelectorAll(".new-logview")).find(b => b.getAttribute("data-view") === "spoken_history");
  spokenViewBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["spoken history: heading always renders",
      Array.from(sRoot.querySelectorAll(".panel-title")).some(t => /Spoken History/.test(t.textContent))],
    ["spoken history: empty result shows a clear empty state",
      /No spoken messages recorded yet\./.test(sRoot.getElementById("spokenHistoryEntries")?.textContent || "")],
  );

  const spokenCallWS = hass.callWS;
  let repeatCalls = [];
  hass.callWS = async (m) => {
    if (m.type === "nova/get_spoken_history") return { entries: [
      { id: 5, timestamp: 1700000000, text: "Welcome home, sir.", source: "welcome",
        speakers: ["binary_sensor.mailbox"], delivery_state: "sent", repeat_of_id: null },
      { id: 4, timestamp: 1699990000, text: "Reminder: take out the bins.", source: "reminder",
        speakers: ["media_player.gone"], delivery_state: "sent", repeat_of_id: null },
    ] };
    if (m.type === "nova/repeat_spoken") { repeatCalls.push(m.spoken_id); return { ok: true, spoken: "Welcome home, sir." }; }
    return spokenCallWS(m);
  };
  await elNew._fetchSpokenHistory();
  sRoot = elNew.shadowRoot;
  const spokenRows = sRoot.querySelectorAll("#spokenHistoryEntries .cfg-row");
  checks.push(
    ["spoken history: renders newest-first with source, text, delivery label and resolved/fallback speaker names",
      (() => {
        const body = sRoot.getElementById("spokenHistoryEntries");
        const text = body?.textContent || "";
        return /Welcome/.test(text) && text.indexOf("Welcome") < text.indexOf("Reminder")
          && /Welcome home, sir\./.test(text) && /Reminder: take out the bins\./.test(text)
          && /SENT/.test(text) && /Mailbox/.test(text)          // resolved friendly_name
          && /media_player\.gone/.test(text);                    // entity-id fallback when unresolved
      })()],
    ["spoken history: each entry has a Repeat button", sRoot.querySelectorAll(".new-spoken-repeat").length === 2],
  );
  sRoot.querySelector('.new-spoken-repeat[data-spoken-id="5"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["spoken history: Repeat button calls nova/repeat_spoken with spoken_id (never id)",
    repeatCalls.length === 1 && repeatCalls[0] === 5]);

  // 8.7.24: a refused Repeat shows the server's message in the panel, on
  // the inline message line (as the Faces tab does), not only the console.
  const noSpeakerMsg = "The speaker this was said on is not available, so it was not repeated";
  hass.callWS = async (m) => {
    if (m.type === "nova/repeat_spoken") { const e = new Error(noSpeakerMsg); e.code = "no_speaker"; throw e; }
    if (m.type === "nova/get_spoken_history") return { entries: [
      { id: 4, timestamp: 1699990000, text: "Reminder: take out the bins.", source: "reminder",
        speakers: ["media_player.gone"], delivery_state: "sent", repeat_of_id: null },
    ] };
    return spokenCallWS(m);
  };
  await elNew._fetchSpokenHistory();
  sRoot = elNew.shadowRoot;
  sRoot.querySelector('.new-spoken-repeat[data-spoken-id="4"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["spoken history: a refused Repeat shows the server's message",
    (sRoot.getElementById("spokenHistoryMsg")?.textContent || "") === noSpeakerMsg]);
  hass.callWS = async (m) => (m.type === "nova/repeat_spoken" ? { ok: true, spoken: "x" } : spokenCallWS(m));
  sRoot.querySelector('.new-spoken-repeat[data-spoken-id="4"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["spoken history: a later successful Repeat clears that message",
    (sRoot.getElementById("spokenHistoryMsg")?.textContent || "") === ""]);

  hass.callWS = async (m) => {
    if (m.type === "nova/get_spoken_history") throw new Error("boom");
    return spokenCallWS(m);
  };
  await elNew._fetchSpokenHistory();
  sRoot = elNew.shadowRoot;
  checks.push(["spoken history: distinct error state when the request fails",
    /Couldn't load spoken history\./.test(sRoot.getElementById("spokenHistoryEntries")?.textContent || "")]);
  hass.callWS = spokenCallWS;

  // ── Actions (Action Audit Log) — beside Spoken History, read-only ──
  const actionsViewBtn = Array.from(sRoot.querySelectorAll(".new-logview")).find(b => b.getAttribute("data-view") === "actions");
  actionsViewBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["actions tab: heading always renders",
      Array.from(sRoot.querySelectorAll(".panel-title")).some(t => /^Actions/.test(t.textContent.trim()))],
    ["actions tab: empty result shows a clear empty state",
      /No actions recorded yet\./.test(sRoot.getElementById("actionEntries")?.textContent || "")],
  );

  const actionsCallWS = hass.callWS;
  hass.callWS = async (m) => {
    if (m.type === "nova/list_actions") return { requests: [
      {
        request_id: "req-bulk-1", ts_created: 1700000000, action: "bulk_control",
        source: "voice", requested_by_user_id: null, requested_by_name: null,
        request_device_id: "dev-sat-1", status: "partial", spoken_history_id: 5,
        targets: [
          { entity_id: "light.kitchen", domain: "light", service: "turn_off",
            approval_result: "not_required", execution_result: "verified", reason_text: null },
          { entity_id: "light.hall", domain: "light", service: "turn_off",
            approval_result: "not_requested", execution_result: "blocked",
            reason_text: "requires per-device confirmation; skipped in bulk control" },
        ],
      },
      {
        request_id: "req-single-1", ts_created: 1699990000, action: "control_device",
        source: "chat", requested_by_user_id: null, requested_by_name: null,
        request_device_id: null, status: "success", spoken_history_id: null,
        targets: [
          { entity_id: "lock.front_door", domain: "lock", service: "lock",
            approval_result: "not_required", execution_result: "verified", reason_text: null },
        ],
      },
    ], next_cursor: { ts: 1699990000, request_id: "req-single-1" } };
    return actionsCallWS(m);
  };
  await elNew._fetchActions();
  sRoot = elNew.shadowRoot;
  const actionGroups = sRoot.querySelectorAll("#actionEntries details");
  checks.push(
    ["actions tab: renders one row per REQUEST, not one per target (2 requests, 3 targets total)",
      actionGroups.length === 2],
    ["actions tab: mixed target outcomes render as PARTIAL, not success or failed",
      /PARTIAL/.test(actionGroups[0]?.textContent || "")],
    ["actions tab: a fully-verified single-target request renders as SUCCESS",
      /SUCCESS/.test(actionGroups[1]?.textContent || "")],
    ["actions tab: per-target approval and execution results are both shown, separately",
      /approval: not_required/.test(actionGroups[0].textContent) && /execution: verified/.test(actionGroups[0].textContent)
      && /approval: not_requested/.test(actionGroups[0].textContent) && /execution: blocked/.test(actionGroups[0].textContent)],
    ["actions tab: the policy-skip reason is shown for the blocked target",
      /requires per-device confirmation; skipped in bulk control/.test(actionGroups[0].textContent)],
    ["actions tab: a linked Spoken History entry is indicated",
      /spoken/i.test(actionGroups[0].textContent)],
    ["actions tab: LOAD MORE appears when a next_cursor is present",
      sRoot.getElementById("actionLoadMoreRow")?.hidden === false],
    ["actions tab: no retry/replay/approve/reject/run button anywhere in the view",
      !sRoot.getElementById("actionEntries").querySelector(
        "button, [data-retry], [data-approve], [data-reject], [data-run], [data-replay]")],
  );

  hass.callWS = async (m) => {
    if (m.type === "nova/list_actions") throw new Error("boom");
    return actionsCallWS(m);
  };
  await elNew._fetchActions();
  sRoot = elNew.shadowRoot;
  checks.push(["actions tab: distinct error state when the request fails",
    /Couldn't load actions\./.test(sRoot.getElementById("actionEntries")?.textContent || "")]);
  hass.callWS = actionsCallWS;

  // ── New look: Memory tab (ported from Classic's own Memory tab) ──
  // Force an empty pending-facts queue explicitly, rather than asserting
  // against the fixture's original seed fact, so this section's outcome
  // doesn't depend on what ran before it.
  _pendingFacts = [];
  const memoryTabBtn = Array.from(newRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "knowledge");
  memoryTabBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["memory tab renders known facts grouped by subject, with the fact count",
      /trash day/.test(sRoot.getElementById("newMemList")?.textContent || "")
      && /favorite tea/.test(sRoot.getElementById("newMemList")?.textContent || "")
      && /Household/.test(sRoot.getElementById("newMemList")?.textContent || "")
      && /About me/.test(sRoot.getElementById("newMemList")?.textContent || "")
      && /2 facts/.test(sRoot.getElementById("newMemCount")?.textContent || "")],
    ["memory tab renders person routines with a confidence percentage",
      /Username/.test(sRoot.getElementById("newProutineList")?.textContent || "")
      && /office light turns on/.test(sRoot.getElementById("newProutineList")?.textContent || "")
      && /82%/.test(sRoot.getElementById("newProutineList")?.textContent || "")],
    // 9.0.0: facts waiting for a yes are in Needs you, not among the lists.
    ["knowledge: the pending-confirmation panel is not among the lists",
      !sRoot.getElementById("newPendingPanel")],
  );

  // Teach a new fact — exercises nova/add_knowledge and confirms the
  // inputs clear on success (so the form is obviously ready for the next one).
  sRoot.getElementById("newMemKey").value = "wifi password hint";
  sRoot.getElementById("newMemVal").value = "ask the router";
  sRoot.getElementById("newMemAdd").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: TEACH adds a fact via nova/add_knowledge and clears the form",
    /wifi password hint/.test(sRoot.getElementById("newMemList")?.textContent || "")
    && sRoot.getElementById("newMemKey")?.value === ""
    && sRoot.getElementById("newMemVal")?.value === ""]);

  const forgetBtn = sRoot.querySelector('.new-mem-forget[data-id="1"]');
  forgetBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: forgetting a fact removes it via nova/forget_knowledge",
    !/trash day/.test(sRoot.getElementById("newMemList")?.textContent || "")]);

  const forgetRoutine = sRoot.querySelector('.new-routine-forget[data-id="1"]');
  forgetRoutine?.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: a learned routine has a forget button that removes it via nova/forget_person_routine",
    !!forgetRoutine && forgetRoutine.classList.contains("danger")
    && !/office light turns on/.test(sRoot.getElementById("newProutineList")?.textContent || "")]);

  // Relations: pending ones can be confirmed, edited or rejected, confirmed
  // ones can be removed. Nothing pending is presented as known.
  // 9.0.0: confirmed links are listed in Knowledge; the ones waiting for a
  // yes are in Needs you.
  sRoot = elNew.shadowRoot;
  const relPanel = sRoot.getElementById("newRelationsPanel");
  checks.push(["memory tab: a Relations section lists confirmed relations, with nothing pending among them",
    !!relPanel && /Relations/.test(relPanel.textContent)
    && !sRoot.getElementById("newRelationsPending")
    && /kitchen/.test(sRoot.getElementById("newRelationsList")?.textContent || "")
    && /adjacent_to/.test(sRoot.getElementById("newRelationsList")?.textContent || "")
    && !!sRoot.querySelector('#newRelationsList .new-rel-remove[data-id="3"]')
    && !/car\.jeep/.test(sRoot.getElementById("newRelationsList")?.textContent || "")
    && /1 confirmed · 1 waiting/.test(sRoot.getElementById("newRelationsCount")?.textContent || "")
    && /not used until you confirm/.test(relPanel.textContent)]);
  elNew._goPlace("needs");
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["needs: relations waiting for a yes have their controls",
    sRoot.getElementById("newRelationsPendingPanel")?.hidden === false
    && /Relations waiting for a yes/.test(sRoot.getElementById("newRelationsPendingPanel")?.textContent || "")
    && sRoot.querySelector('#newRelationsPending .rel-row[data-id="7"] .rel-predicate')?.value === "owns"
    && !!sRoot.querySelector("#newRelationsPending .rel-confirm") && !!sRoot.querySelector("#newRelationsPending .rel-save")
    && !!sRoot.querySelector("#newRelationsPending .rel-reject")]);
  sRoot.querySelector('#newRelationsPending .rel-row[data-id="7"] .rel-predicate').value = "Owns It";
  sRoot.querySelector('#newRelationsPending .rel-save[data-id="7"]').click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: an invalid edit shows what to fix and keeps what was typed",
    /lowercase with underscores/.test(sRoot.getElementById("newRelationsMsg")?.textContent || "")
    && sRoot.querySelector('#newRelationsPending .rel-row[data-id="7"] .rel-predicate')?.value === "Owns It"]);
  sRoot.querySelector('#newRelationsPending .rel-row[data-id="7"] .rel-predicate').value = "belongs_to";
  sRoot.querySelector('#newRelationsPending .rel-save[data-id="7"]').click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: Save edit calls nova/edit_relation and shows the change",
    _relationCalls.some(c => c.type === "nova/edit_relation" && c.relation_id === 7 && c.predicate === "belongs_to")
    && sRoot.querySelector('#newRelationsPending .rel-row[data-id="7"] .rel-predicate')?.value === "belongs_to"]);
  sRoot.querySelector('#newRelationsPending .rel-confirm[data-id="7"]').click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: Confirm moves a relation into the confirmed list",
    _relationCalls.some(c => c.type === "nova/relation_action" && c.action === "confirm" && c.relation_id === 7)
    && (elNew._relations?.confirmed || []).some(r => r.predicate === "belongs_to")
    && (sRoot.getElementById("newRelationsPending")?.textContent || "").trim() === ""
    && sRoot.getElementById("newRelationsPendingPanel")?.hidden === true]);
  elNew._goPlace("knowledge");
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["knowledge: a confirmed relation shows in the list",
    /belongs_to/.test(sRoot.getElementById("newRelationsList")?.textContent || "")]);
  sRoot.querySelector('#newRelationsList .new-rel-remove[data-id="3"]').click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: Remove takes a confirmed relation out",
    _relationCalls.some(c => c.type === "nova/relation_action" && c.action === "remove" && c.relation_id === 3)
    && !/adjacent_to/.test(sRoot.getElementById("newRelationsList")?.textContent || "")]);

  // Pending Confirmation: inject a fresh pending fact directly (independent
  // of the _pendingFacts fixture, which was forced empty above) to
  // exercise confirm/reject/edit for real.
  elNew._goPlace("needs");
  const memoryCallWS = hass.callWS;
  hass.callWS = async (m) => (m.type === "nova/get_knowledge"
    ? { facts: _knownFacts, pending: [{ id: 99, key: "quiet hours", value: "10pm-7am", subject: "household" }], stats: {} }
    : memoryCallWS(m));
  await elNew._fetchKnowledge();
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: a pending fact shows the panel with confirm/reject/edit controls",
    sRoot.getElementById("newPendingPanel")?.hidden === false
    && /quiet hours/.test(sRoot.getElementById("newPendingList")?.textContent || "")
    && !!sRoot.querySelector(".new-pending-confirm") && !!sRoot.querySelector(".new-pending-reject")
    && !!sRoot.querySelector(".new-pending-save-edit")]);

  hass.callWS = async (m) => (m.type === "nova/pending_fact_action"
    ? { ok: true, facts: _knownFacts, pending: [] }
    : memoryCallWS(m));
  sRoot.querySelector(".new-pending-confirm").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["memory tab: confirming a pending fact hides the panel again",
    sRoot.getElementById("newPendingPanel")?.hidden === true]);
  hass.callWS = memoryCallWS;

  // ── New look: Intrusion tab (ported from Classic's own Intrusion tab) ──
  // Safety-relevant (call-off/acknowledge affect real escalation), so this
  // is a straight port of Classic's original exact websocket calls, not
  // new behavior. A fresh callWS override is used here for a clean,
  // deterministic ARMED starting state rather than depending on any
  // earlier section's mock state.
  const intrusionTabBtn = Array.from(newRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "security");
  intrusionTabBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  const intrusionCallWS = hass.callWS;
  let _fakeCalledOff = false;
  hass.callWS = async (m) => {
    if (m.type === "nova/intrusion") {
      if (m.action === "dismiss") { _fakeCalledOff = true; return { ok: true, last_snapshot: _intrSnap, called_off: true, suppressed_for: 600, false_alarms_24h: 1 }; }
      if (m.action === "acknowledge") return { ok: true, last_snapshot: _intrSnap, called_off: _fakeCalledOff, acknowledged: true, suppressed_for: 0, false_alarms_24h: 0 };
      return { last_snapshot: _intrSnap, called_off: _fakeCalledOff, acknowledged: false, suppressed_for: 0, false_alarms_24h: 0 };
    }
    return intrusionCallWS(m);
  };
  await elNew._fetchIntrusion();
  sRoot = elNew.shadowRoot;
  checks.push(
    ["intrusion tab: real card shows ARMED with the last snapshot and controls",
      /ARMED/.test(sRoot.getElementById("newIntrStatus")?.textContent || "")
      && !!sRoot.querySelector(".intr-img")
      && !!sRoot.querySelector('select[data-cfg-key="intrusion_response_timeout"]')
      && !!sRoot.querySelector('button[data-cfg-key="intrusion_vision_confirm"]')
      && !!sRoot.querySelector(".new-intr-ack") && !!sRoot.querySelector(".new-intr-dismiss")],
  );
  // Reused generic autosave, but on a non-Settings tab for the first time —
  // confirms the _saveSetting render-guard broadening actually works here.
  const visionToggle = sRoot.querySelector('button[data-cfg-key="intrusion_vision_confirm"]');
  visionToggle.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["intrusion tab: vision-confirm toggle autosaves via the shared generic handler",
    _updateConfigCalls.some(c => c.key === "intrusion_vision_confirm" && c.value === false)]);
  sRoot.querySelector(".new-intr-dismiss").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["intrusion tab: CALL OFF calls nova/intrusion dismiss and updates the status",
    /CALLED OFF/.test(sRoot.getElementById("newIntrStatus")?.textContent || "")]);

  // Faces tab: recent faces and the resident roster. Admin only commands;
  // Nova has no face engine of its own and no image is shown.
  const facesCallWS = hass.callWS;
  const _faceCalls = [];
  let _faceResidents = ["Sam"];
  let _faceMode = "empty";                       // empty -> data -> denied
  hass.callWS = async (m) => {
    if (m.type === "nova/list_faces") {
      _faceCalls.push({ ...m });
      if (_faceMode === "denied") { const e = new Error("Unauthorized"); e.code = "unauthorized"; throw e; }
      if (_faceMode === "empty") return { faces: [], residents: [], confidence_threshold: 60,
        sources: { configured: false, mqtt: false, frigate_sensors: 0, recognition_source: "both" } };
      return { faces: [
        { name: "Sam", camera: "front_door", camera_entity: "camera.front_door", confidence: 93.4, age_seconds: 45, known: true, resident: _faceResidents.includes("Sam"), source: "frigate" },
        { name: "Visitor", camera: "garden", camera_entity: "camera.garden", confidence: 71, age_seconds: 4000, known: true, resident: _faceResidents.includes("Visitor"), source: "doubletake" },
        { name: "unknown", camera: "garden", camera_entity: "camera.garden", confidence: 0, age_seconds: 90000, known: false, resident: false, source: "frigate" },
      ], residents: [..._faceResidents], confidence_threshold: 60,
      sources: { configured: true, mqtt: true, frigate_sensors: 2, recognition_source: "both" } };
    }
    if (m.type === "nova/add_resident") {
      _faceCalls.push({ ...m });
      if (!_faceResidents.includes(m.name)) _faceResidents.push(m.name);
      return { added: true, residents: [..._faceResidents], saved: true };
    }
    if (m.type === "nova/remove_resident") {
      _faceCalls.push({ ...m });
      _faceResidents = _faceResidents.filter(n => n !== m.name);
      return { removed: true, residents: [..._faceResidents], saved: true };
    }
    return facesCallWS(m);
  };
  const facesTabBtn = Array.from(newRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "security");
  checks.push(["faces tab: a Faces nav tab exists", !!facesTabBtn]);
  elNew._goPlace("home");
  facesTabBtn.click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  const emptyText = sRoot.getElementById("facesBody")?.textContent || "";
  checks.push(["faces tab: says Nova has no face engine of its own and shows no images",
    /does not run its own face engine/.test(sRoot.innerHTML) && /Frigate or Double Take/.test(sRoot.innerHTML)
    && !sRoot.querySelector("#facesBody img") && !/<img/.test(sRoot.getElementById("facesBody")?.innerHTML || "")]);
  checks.push(["faces tab: helpful empty state when no recognition source is configured",
    /No face recognition source found/.test(emptyText) && /Frigate/.test(emptyText)]);
  _faceMode = "data";
  await elNew._fetchFaces();
  sRoot = elNew.shadowRoot;
  const faceRows = Array.from(sRoot.querySelectorAll("#facesBody .face-row"));
  const badges = row => Array.from(row.querySelectorAll(".feed-text > span[class^='diag-']")).map(b => b.textContent.trim());
  checks.push(["faces tab: rows show Known or Unknown and a Resident badge, with camera, confidence and age",
    faceRows.length === 3
    && badges(faceRows[0]).join() === "KNOWN,RESIDENT"
    && /Sam/.test(faceRows[0].textContent) && /front_door/.test(faceRows[0].textContent)
    && /93%/.test(faceRows[0].textContent) && /just now/.test(faceRows[0].textContent)
    && badges(faceRows[1]).join() === "KNOWN" && /Add resident/.test(faceRows[1].textContent)
    && badges(faceRows[2]).join() === "UNKNOWN" && !faceRows[2].querySelector("button")]);
  checks.push(["faces tab: residents list and the stand down status (off by default)",
    /Sam/.test(sRoot.getElementById("facesResidents")?.textContent || "")
    && /Intrusion stand down is\s*OFF/.test(sRoot.innerHTML.replace(/<[^>]+>/g, ""))]);
  sRoot.querySelector('button[data-face-add="Visitor"]').click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["faces tab: Add resident calls nova/add_resident and the list refreshes",
    _faceCalls.some(c => c.type === "nova/add_resident" && c.name === "Visitor")
    && /Visitor/.test(sRoot.getElementById("facesResidents")?.textContent || "")
    && Array.from(sRoot.querySelectorAll("#facesBody .face-row"))[1]?.querySelector('[data-face-remove="Visitor"]')?.textContent.trim() === "Remove resident"]);
  sRoot.getElementById("facesAddName").value = "Anna";
  sRoot.getElementById("facesAdd").click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["faces tab: typing a name and Add resident adds it",
    _faceCalls.some(c => c.type === "nova/add_resident" && c.name === "Anna")
    && /Anna/.test(sRoot.getElementById("facesResidents")?.textContent || "")]);
  sRoot.querySelector('#facesResidents button[data-face-remove="Sam"]').click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["faces tab: Remove calls nova/remove_resident and the resident goes",
    _faceCalls.some(c => c.type === "nova/remove_resident" && c.name === "Sam")
    && !/Sam/.test(sRoot.getElementById("facesResidents")?.textContent || "")]);
  _faceMode = "denied";
  await elNew._fetchFaces();
  sRoot = elNew.shadowRoot;
  checks.push(["faces tab: a non admin sees that Faces needs an administrator, not a broken page",
    /needs a Home Assistant administrator/.test(sRoot.getElementById("facesBody")?.textContent || "")]);
  hass.callWS = facesCallWS;

  // Chat tab: a typed message goes to nova/chat; the reply and the
  // conversation id come back, and a non admin sees a plain message.
  const chatCallWS = hass.callWS;
  const _chatCalls = [];
  let _chatMode = "ok";                          // ok -> fail -> limited
  hass.callWS = async (m) => {
    if (m.type === "nova/chat") {
      _chatCalls.push({ ...m });
      if (_chatMode === "limited") return { ok: false, code: "rate_limited", error: "You're sending too fast, wait a moment" };
      if (_chatMode === "fail") return { ok: false, error: "Nova returned an error." };
      return { ok: true, reply: "The lamp is on." };
    }
    if (m.type === "nova/chat_new") { _chatCalls.push({ ...m }); return { ok: true, removed: 2 }; }
    return chatCallWS(m);
  };
  const chatTabBtn = Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "chat");
  checks.push(["chat tab: a Chat nav tab exists", !!chatTabBtn]);
  chatTabBtn.click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["chat tab: starts empty with a hint", /Ask about your home/.test(sRoot.getElementById("chatLog")?.textContent || "")]);
  sRoot.getElementById("chatInput").value = "turn on the lamp";
  sRoot.getElementById("chatSend").click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["chat tab: Send calls nova/chat with the text and shows the reply",
    _chatCalls.length === 1 && _chatCalls[0].text === "turn on the lamp" && !("conversation_id" in _chatCalls[0])
    && /turn on the lamp/.test(sRoot.getElementById("chatLog")?.textContent || "")
    && /The lamp is on\./.test(sRoot.getElementById("chatLog")?.textContent || "")
    && sRoot.getElementById("chatInput").value === ""]);
  sRoot.getElementById("chatInput").value = "and the fan";
  sRoot.getElementById("chatSend").click();
  await new Promise(r => setTimeout(r, 30));
  checks.push(["chat tab: the panel never sends a conversation id",
    _chatCalls.length === 2 && _chatCalls.every(c => !("conversation_id" in c))]);
  _chatMode = "fail";
  sRoot = elNew.shadowRoot;
  sRoot.getElementById("chatInput").value = "again";
  sRoot.getElementById("chatSend").click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["chat tab: an error from Nova is shown in the log",
    !!sRoot.querySelector("#chatLog .chat-error") && /Nova returned an error\./.test(sRoot.getElementById("chatLog")?.textContent || "")]);
  _chatMode = "limited";
  sRoot.getElementById("chatInput").value = "hello";
  sRoot.getElementById("chatSend").click();
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  checks.push(["chat tab: the rate limit shows as the error state",
    !!sRoot.querySelector("#chatLog .chat-error")
    && /sending too fast/.test(sRoot.getElementById("chatLog")?.textContent || "")]);
  sRoot.getElementById("chatNew").click();
  await new Promise(r => setTimeout(r, 10));
  sRoot = elNew.shadowRoot;
  checks.push(["chat tab: NEW CHAT clears the log and calls nova/chat_new",
    /Ask about your home/.test(sRoot.getElementById("chatLog")?.textContent || "")
    && _chatCalls.some(c => c.type === "nova/chat_new")]);
  hass.callWS = chatCallWS;
  Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "security").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  hass.callWS = intrusionCallWS;

  // 9.0.0: the intrusion log is in Activity, under its own view.
  elNew._logView = "intrusion";
  elNew._goPlace("activity");
  await elNew._fetchIntrusionLog();
  sRoot = elNew.shadowRoot;
  checks.push(
    ["intrusion log: real card lists events with kind, snapshot, and label controls",
      sRoot.querySelectorAll(".new-ilog-item").length === 2
      && /CONFIRMED/.test(sRoot.getElementById("newIlogBody")?.textContent || "")
      && !!sRoot.querySelector(".intr-img")
      && /2 waiting/.test(sRoot.getElementById("newIlogLearn")?.textContent || "")],
    ["intrusion log: a waiting event offers Real and False alarm, and no Clear",
      (() => {
        const item2 = sRoot.querySelector('.new-ilog-item[data-ev="evt_2"]');
        return !!item2 && !!item2.querySelector('.new-ilog-btn[data-label="false"]')
          && !item2.querySelector('.new-ilog-btn[data-label=""]');
      })()],
    ["intrusion log: with nothing waiting it says all clear",
      /ALL CLEAR/.test(elNew._renderIntrusionLogHtml({ events: [], learning: { waiting: 0 } }))],
  );
  sRoot.querySelector('.new-ilog-item[data-ev="evt_1"] .new-ilog-btn[data-label="real"]').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["intrusion log: labelling an event calls nova/intrusion label with the right event/label",
    _intrLabelCalls.some(c => c.event_id === "evt_1" && c.label === "real")]);
  checks.push(["intrusion log: a labelled event offers Undo before it leaves",
    !!sRoot.querySelector('.new-ilog-item[data-ev="evt_1"] .new-ilog-undo')
    && !sRoot.querySelector('.new-ilog-item[data-ev="evt_1"] .new-ilog-btn')]);
  sRoot.querySelector('.new-ilog-item[data-ev="evt_1"] .new-ilog-undo').click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["intrusion log: Undo clears the label",
    _intrLabelCalls.some(c => c.event_id === "evt_1" && c.label === "")
    && !elNew._ilogUndoTimer]);

  // ── New look: Suggestions tab (ported from Classic's own Suggestions tab) ──
  // Data rides on the same nova/get_panel_data payload already polled for
  // the dashboard (d.suggestions) — no separate fetch to wire up.
  const suggestionsTabBtn = Array.from(newRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "needs");
  suggestionsTabBtn.click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(
    ["suggestions tab: real card shows the pattern type, confidence, and evidence",
      (() => {
        const card = sRoot.querySelector(".new-sug");
        return !!card && /Daily routine/.test(card.textContent) && /82% confident/.test(card.textContent)
          && /Turn porch light on/.test(card.textContent) && /light\.porch/.test(card.textContent)
          && /seen 6× in 30 days/.test(card.textContent);
      })()],
    ["suggestions tab: YAML is hidden until toggled", sRoot.querySelector(".new-sug-yaml")?.hidden === true],
  );
  sRoot.querySelector(".new-sug-yaml-btn").click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["suggestions tab: 'See the automation' reveals the YAML Nova would hand over",
    sRoot.querySelector(".new-sug-yaml")?.hidden === false
    && sRoot.querySelector(".new-sug-yaml").value === "alias: Porch on at 18:00\n"]);
  sRoot.querySelector(".new-sug-dismiss").click();
  await new Promise(r => setTimeout(r, 20));
  sRoot = elNew.shadowRoot;
  checks.push(["suggestions tab: dismiss calls nova/suggestion_action and dims the card in place",
    _sugCalls.some(c => c.id === 11 && c.action === "dismiss")
    && sRoot.querySelector(".new-sug")?.style.opacity === "0.35"
    && Array.from(sRoot.querySelectorAll(".new-sug button")).every(b => b.disabled)]);

  // 9.0.0: the automation lists are in Knowledge, folded. Open both.
  elNew._goPlace("knowledge");
  await new Promise(r => setTimeout(r, 30));
  sRoot = elNew.shadowRoot;
  sRoot.querySelectorAll(".fold-head").forEach(h => h.click());
  checks.push(["suggestions tab: existing HA automations are visible with bounded status metadata",
    /Existing Home Assistant Automations/.test(sRoot.textContent)
    && /Porch evening/.test(sRoot.getElementById("fold-automations-existing")?.textContent || "")
    && /enabled · existing · fully understood/.test(sRoot.textContent)]);

  // v7.126.0: suggestions the AI review rejected are listed with the reason,
  // escaped, and can be brought back.
  checks.push(["suggestions tab: AI-filtered suggestions are listed with the review's reason, escaped",
    /Filtered by AI review/.test(sRoot.textContent)
    && /different room/.test(sRoot.textContent)
    && !sRoot.querySelector(".new-sug-filtered img")
    && window.__xssFiltered !== true]);
  sRoot.querySelector(".new-sug-restore")?.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["suggestions tab: 'Suggest anyway' calls nova/suggestion_action restore",
    _sugCalls.some(c => c.id === 21 && c.action === "restore")]);

  // Post-v7.103.0 fix: the Nova-created section used to vanish entirely —
  // _htmlAutomationTrials() returned "" for an empty result, and the
  // no-suggestions early-return in _htmlSuggestions() never called it at
  // all. It must always render its heading, with a distinct empty vs.
  // error state. The default mock returns {} for nova/list_automation_trials,
  // exercising the real empty-result path already reached above.
  checks.push(["suggestions tab: Created by Nova section renders with an empty result",
    /Created by Nova/.test(sRoot.textContent)
    && /No tracked automations/.test(sRoot.textContent)]);
  const automationTrialsCallWS = hass.callWS;
  hass.callWS = async (m) => {
    if (m.type === "nova/list_automation_trials") throw new Error("boom");
    return automationTrialsCallWS(m);
  };
  await elNew._fetchAutomationTrials();
  sRoot = elNew.shadowRoot;
  checks.push(["suggestions tab: Created by Nova shows a distinct error state when the request fails",
    /Created by Nova/.test(sRoot.textContent) && /Couldn't load installed automations\./.test(sRoot.textContent)]);
  hass.callWS = automationTrialsCallWS;
  await elNew._fetchAutomationTrials();
  sRoot = elNew.shadowRoot;

  // Switching tabs back and forth must not leak the core's animation loop
  // (a real bug caught before shipping — _render() tearing down the canvas
  // without cancelling its requestAnimationFrame loop first). jsdom has no
  // real canvas 2D context (getContext("2d") returns null), so _initCore()
  // never actually reaches requestAnimationFrame here — inject a fake
  // handle to exercise _render()'s cleanup guard directly instead of
  // relying on canvas support this environment doesn't have.
  elNew._core = { raf: 999999, stopped: false };
  const dashTabBtn = Array.from(sRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === "home");
  dashTabBtn.click();
  await new Promise(r => setTimeout(r, 20));
  checks.push(["switching tabs cancels the previous core animation loop instead of leaking it",
    _cafCalls >= 1 && (elNew._core === null || elNew._core.raf !== 999999)]);
  checks.push(["command center: no Solar panel any more (it moved to the Energy tab)",
    !!elNew.shadowRoot.getElementById("areasGrid") && !elNew.shadowRoot.getElementById("solarPanel")]);
  global.cancelAnimationFrame = _realCaf;

  // The hero types its state word (a greeting / Thinking / Goodnight) next to the
  // head. The scrolling marquee behind it is gone.
  {
    // At rest the word is a greeting from the rotation's pool.
    const words = { idle: elNew._heroGreeting, reasoning: "Thinking…", asleep: "Goodnight." };
    const want = words[elNew._coreState()];
    // The word is typed a letter at a time; a busy machine can take longer
    // than a fixed pause, so wait (up to 10 s) for it to finish.
    for (let i = 0; i < 1000; i++) {
      if (elNew.shadowRoot.getElementById("heroWordText")?.textContent === want) break;
      await new Promise(r => setTimeout(r, 10));
    }
    const wordText = elNew.shadowRoot.getElementById("heroWordText")?.textContent;
    checks.push(["hero types the state word next to the head", wordText === want]);
    checks.push(["the scrolling marquee behind the hologram is gone",
      !elNew.shadowRoot.getElementById("heroMarquee") && !elNew.shadowRoot.querySelector(".hero-marquee")]);
  }

  // Command Center localization was accidentally dropped when Classic was
  // removed even though all 18 dictionaries and ui_language persisted.
  elNew._currentTab = "setup";
  elNew._render();
  let langSelect = elNew.shadowRoot.getElementById("uiLanguage");
  // Auto, English, then one option per shipped dictionary.
  const shippedLocales = fs.readdirSync(path.join(__dirname, "..", "custom_components/nova/frontend/i18n"))
    .filter(f => f.endsWith(".json")).map(f => f.slice(0, -5));
  const offered = langSelect ? [...langSelect.options].map(o => o.value) : [];
  checks.push(["settings restores the panel Language selector for every shipped locale",
    !!langSelect && offered.length === shippedLocales.length + 2
      && ["auto", "en", ...shippedLocales].every(l => offered.includes(l)) && langSelect.value === "auto"]);
  langSelect.value = "fr";
  langSelect.dispatchEvent(new window.Event("change", { bubbles: true }));
  await new Promise(r => setTimeout(r, 60));
  checks.push(["panel language can switch at runtime and translates exact static labels",
    _updateConfigCalls.some(c => c.key === "ui_language" && c.value === "fr")
    && Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).some(b => b.textContent === "Énergie")]);

  PANEL.config.ui_language = "fr-ca";
  elNew._uiLangLoaded = null;
  _translationFetches.length = 0;
  await elNew._loadUiStrings(true);
  checks.push(["regional language tags fall back to the shipped base dictionary",
    _translationFetches.some(u => /fr-ca\.json$/.test(u))
    && _translationFetches.some(u => /fr\.json$/.test(u))
    && Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).some(b => b.textContent === "Énergie")]);

  PANEL.config.ui_language = "en";
  elNew._uiLangLoaded = null;
  await elNew._loadUiStrings(true);
  checks.push(["English fallback restores the source UI without a translation request",
    Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).some(b => b.textContent === "Energy")]);

  if (elNew._fetchInterval) clearInterval(elNew._fetchInterval);
  if (elNew._sparklineInterval) clearInterval(elNew._sparklineInterval);
  if (elNew._animHandle) cancelAnimationFrame(elNew._animHandle);

  // v7.93.2 regression guard: a real live bug — the new look's custom
  // properties were declared under `:root{}`, which matches NOTHING inside
  // a shadow tree (unlike `:host{}`, the correct selector for a shadow
  // root's own scoped tokens). Every var(--x) silently failed, stripping
  // every background/border/font with no visible error — jsdom doesn't do
  // real CSS layout, so no structural check here would ever have caught
  // it; only reading the source text can.
  const panelSrc = fs.readFileSync(COMPONENT, "utf8");
  checks.push(["new look declares its CSS tokens on :host, not :root (shadow DOM)",
    /:host\s*\{/.test(panelSrc) && !/(^|[^-\w]):root\s*\{/.test(panelSrc)]);

  // Real bug caught live (13 Sept 2026): giving .settings-card its own
  // `display` (needed for the CSS multi-column masonry fix) made author
  // CSS of equal specificity beat the browser's UA-stylesheet
  // `[hidden]{display:none}` rule — origin beats specificity in the
  // cascade, so EVERY card became visible regardless of group/search
  // filtering, dumping every setting into whichever group was active.
  // jsdom's cascade doesn't enforce origin precedence the way real
  // browsers do, so the existing `.hidden` IDL-property assertions passed
  // while the real rendering was broken — this checks the actual CSS
  // text for the explicit override instead.
  checks.push(["new look's .settings-card[hidden] explicitly forces display:none (overrides its own display rule)",
    /\.settings-card\[hidden\]\s*\{\s*display\s*:\s*none\s*\}/.test(panelSrc)]);

  // Regression guard: appliance_announce_unknown/appliance_power_guessing no
  // longer have any effect on whether Nova announces a cycle (the provenance
  // gate is unconditional) -- neither the removed setting keys, the removed
  // toggle's element id, nor the old "falls back to generic power guesses"
  // empty-state wording (which implied unidentified loads could announce)
  // may reappear anywhere in the panel source.
  checks.push(["panel source: dead appliance settings/wording were fully removed, not left dangling",
    !/appliance_announce_unknown/.test(panelSrc)
      && !/appliance_power_guessing/.test(panelSrc)
      && !/newApplianceUnknown/.test(panelSrc)
      && !/generic power guesses/.test(panelSrc)]);

  // Exclusion label suggestions: the backend sends labels in
  // config.available_labels, and the exclusions datalist must offer them,
  // escaped; an absent list must give an empty datalist, not an error.
  const cfgLive = elNew._liveData.config;
  const savedLabels = cfgLive.available_labels;
  const labelOpts = elNew._labelDatalist();
  checks.push(["exclusion label datalist offers the labels sent in config.available_labels",
    /value="guest_visible"/.test(labelOpts) && /value="noisy"/.test(labelOpts)]);
  cfgLive.available_labels = [{ id: "x", name: '"><img src=x onerror=alert(1)>' }];
  const hostileOpts = elNew._labelDatalist();
  checks.push(["exclusion label names are HTML-escaped in the datalist",
    !/<img/.test(hostileOpts) && /&lt;img/.test(hostileOpts)]);
  delete cfgLive.available_labels;
  let emptyOpts = null;
  try { emptyOpts = elNew._labelDatalist(); } catch (_) { emptyOpts = null; }
  checks.push(["an absent label list gives an empty datalist without throwing", emptyOpts === ""]);
  cfgLive.available_labels = savedLabels;

  // ── Pinned results: floor plan maths and the memory, intrusion and floor
  // plan markup, for fixed inputs. Any change to coordinates, rounding, hit
  // testing or the markup these parts draw changes a fingerprint below.
  {
    const crypto = require("crypto");
    const PINS = {
      geometry: "a836aa626ac3def0",
      floorHelpers: "923ab6caa41608ad",   // 8.74.0: an open lock pin takes the theme's red (8.85.2: structural fingerprint)
      editorMarkup: "bcc04281b3147567",   // 8.75.0: plan labels in the main font, sizes and corners on the scale (8.85.2: structural)
      memoryMarkup: "aa5be5ce5be72018",   // 9.7.1: plain empty-state labels; 8.75.1: button labels in normal case (8.85.2: structural; 8.89.4: routine forget button; 9.0.0: split between Needs you and Knowledge, links confirmed in Needs you; 9.1.0: ids for Knowledge's jump chips)
      intrusionMarkup: "5753ff5fd17167d1",   // 9.7.1: ALL CLEAR; 9.0.0: log moved to Activity, link inside the Intrusion card; pin covers both
      editorDrag: "eb48d5e0572a8041",   // 8.73.0: a press under 4px is a tap; zoom limits keep the plan's shape
    };
    // The screen reader pass numbers the ids it adds (a11y-1, a11y-2…) in
    // drawing order, so the number is left out of the fingerprint.
    const flat = s => String(s).replace(/\s+/g, " ").replace(/a11y-\d+/g, "a11y-N").trim();
    // A pin fingerprints what the markup MEANS, not how a library wrote it:
    // every HTML string is read back into elements (tag, attributes sorted
    // by name, children) and text, and that structure is hashed. parse5 8.1
    // (Nov 2026) began writing < and > in attributes as &lt; and &gt;, which
    // broke text pins with no change to the panel; this can't.
    const shape = node => {
      if (node.nodeType === 3) return node.data;
      if (node.nodeType !== 1) return null;
      const attrs = Array.from(node.attributes).map(a => [a.name, a.value]).sort((x, y) => (x[0] < y[0] ? -1 : 1));
      return [node.localName, attrs, Array.from(node.childNodes).map(shape).filter(x => x !== null)];
    };
    const canon = value => {
      if (typeof value === "string" && /<[a-zA-Z!\/]/.test(value)) {
        const tpl = dom.window.document.createElement("template");
        tpl.innerHTML = value;
        return { html: Array.from(tpl.content.childNodes).map(shape).filter(x => x !== null) };
      }
      if (Array.isArray(value)) return value.map(canon);
      if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).map(k => [k, canon(value[k])]));
      return value;
    };
    const pin = (name, value) => {
      const got = crypto.createHash("sha256").update(JSON.stringify(canon(value))).digest("hex").slice(0, 16);
      checks.push([`pinned results: ${name} are unchanged` + (got === PINS[name] ? "" : ` (got ${got})`), got === PINS[name]]);
    };
    const saved = {
      strings: elNew._uiStrings, live: elNew._liveData, hass: elNew._hass,
      plan: elNew._editingPlan, ents: elNew._editingEntities, cams: elNew._editingCameras,
      els: elNew._editingElements, prop: elNew._editingProperty, floor: elNew._editorFloor, vb: elNew._editVB,
      knowledge: elNew._knowledge, kLoaded: elNew._knowledgeLoaded, routines: elNew._personRoutines,
      rLoaded: elNew._personRoutinesLoaded, relations: elNew._relations, relLoaded: elNew._relationsLoaded,
      intr: elNew._intr, intrTimeout: elNew._intrTimeout, callWS: hass.callWS,
    };
    // Dates and grouped numbers depend on the machine's time zone and locale.
    const W = window, dateText = W.Date.prototype.toLocaleString, numText = W.Number.prototype.toLocaleString;
    W.Date.prototype.toLocaleString = function () { return this.toISOString(); };
    W.Number.prototype.toLocaleString = function () { return String(this.valueOf()); };
    elNew._uiStrings = null;
    const cfg = { floor_plan_units: "imperial" };
    elNew._liveData = Object.assign({}, saved.live, { config: cfg });
    // No background refresh while these checks edit the panel's config: one
    // would swap the shared fake panel data back in, and the edits below
    // would then leak into every later check (seen with jsdom 31's timing).
    const realFetchLive = elNew._fetchLiveData;
    elNew._fetchLiveData = async () => {};
    elNew._hass = Object.assign({}, hass, { states: {
      "binary_sensor.front_door": { state: "on", attributes: { device_class: "door", friendly_name: "Front Door" } },
      "binary_sensor.back_door": { state: "off", attributes: { device_class: "door" } },
      "binary_sensor.hall_motion": { state: "on", attributes: { device_class: "motion", friendly_name: "Hall Motion" } },
      "binary_sensor.leak": { state: "off", attributes: { device_class: "moisture" } },
      "binary_sensor.patio_contact": { state: "unavailable", attributes: {} },
      "lock.front": { state: "locked", attributes: { friendly_name: "Front Lock" } },
      "lock.side": { state: "unlocked", attributes: {} },
      "cover.garage": { state: "opening", attributes: {} },
      "person.alex": { state: "home", attributes: { friendly_name: "Alex" } },
      "device_tracker.phone": { state: "not_home", attributes: {} },
      "climate.hall": { state: "heat", attributes: { current_temperature: 20.5 } },
      "climate.den": { state: "off", attributes: {} },
      "sensor.temp": { state: "21.4", attributes: { unit_of_measurement: "°C" } },
      "sensor.gone": { state: "unavailable", attributes: {} },
      "light.kitchen": { state: "on", attributes: {} },
      "media_player.tv": { state: "standby", attributes: {} },
      "camera.hall": { state: "idle", attributes: { friendly_name: "Hall Cam" } },
      "camera.yard": { state: "idle", attributes: {} },
    } });

    // The floor plan used by every geometry check: rooms, a polygon room, an
    // outdoor zone, stairs, a door room, and openings on every wall.
    const PLAN = { tf: { label: "Test Floor", viewBox: "0 0 260 200", rooms: [
      { name: "Hall", x: 10, y: 10, w: 100, h: 60, type: "room" },
      { name: "Den", x: 110, y: 10, w: 70, h: 60, type: "room" },
      { name: "Bath", x: 180, y: 10, w: 30, h: 30, type: "bath" },
      { name: "Stairs", x: 180, y: 40, w: 30, h: 30, type: "stairs" },
      { name: "Entry", x: 60, y: 70, w: 40, h: 10, type: "door" },
      { name: "Nook", x: 120, y: 75, w: 50, h: 20, type: "room", points: [[120, 75], [170, 75], [145, 95]] },
      { name: "Yard", x: 10, y: 100, w: 200, h: 80, type: "outdoor", points: [[10, 100], [210, 100], [210, 180], [10, 180]] },
    ], labels: [{ x: 30, y: 190, text: "North" }] }, empty: { label: "Empty", rooms: [] } };
    const ELEMS = { tf: [
      { id: "e1", type: "window", wall: "front", pos: 0.3, w: 20 },
      { id: "e2", type: "door", kind: "exterior", wall: "back", pos: 0.5 },
      { id: "e3", type: "door", kind: "interior", room: "Den", wall: "left", pos: 0.5, w: 16, entity: "binary_sensor.back_door" },
      { id: "e4", type: "door", kind: "cased", room: "Hall", wall: "right", pos: 0.25 },
      { id: "e5", type: "door", kind: "exterior", wall: "left" },
      { id: "e6", type: "door", kind: "cellar", wall: "right", pos: 0.9, w: 12 },
      { id: "e7", type: "dormer", slope: "rear", pos: 0.4 },
      { id: "e8", type: "dormer", slope: "front" },
      { id: "e9", type: "door", kind: "interior", room: "Missing", wall: "front", pos: 0.1 },
    ] };
    const CAMS = [
      { x: 60, y: 40, angle: 0, fov: 90, range: 80 },
      { x: 150, y: 40, angle: 180, fov: 120, range: 120, indoor: true },
      { x: 100, y: 140, angle: 270, fov: 200, range: 70, indoor: false },
      { x: 30, y: 20 },
      { x: 200, y: 60, angle: 135, fov: 40, range: 2 },
      { x: 0, y: 0, angle: 45, fov: 170, range: 400 },
    ];
    elNew._editingPlan = JSON.parse(JSON.stringify(PLAN));
    elNew._editingElements = JSON.parse(JSON.stringify(ELEMS));
    elNew._editingCameras = { tf: JSON.parse(JSON.stringify(CAMS)) };
    elNew._editingEntities = { tf: [{ e: "binary_sensor.front_door", x: 20, y: 30 }, { e: "sensor.a_very_long_entity_name_here", x: 90, y: 50 }, { e: "lock.side", x: 5, y: 5 }] };
    elNew._editingProperty = [[0, 0], [250, 0], [250, 195], [0, 195]];
    elNew._editorFloor = "tf";
    elNew._editVB = null;

    const geo = elNew._planGeometry("tf");
    const g = { geo, empty: elNew._planGeometry("empty"), none: elNew._planGeometry("nope") };
    g.seg = [
      elNew._segIntersect(0, 0, 10, 10, 0, 10, 10, 0), elNew._segIntersect(0, 0, 10, 0, 0, 1, 10, 1),
      elNew._segIntersect(0, 0, 1, 1, 5, 0, 5, 10), elNew._segIntersect(0, 0, 10, 0, 10, -5, 10, 5),
      elNew._segIntersect(1.5, 2.25, 97.3, 40.1, 50, -3, 52.5, 88.8),
    ];
    g.gap = [[60, 10], [60, 13], [60, 13.6], [110, 40], [10, 40], [300, 300]].map(p => elNew._inGap(p[0], p[1], geo.gaps));
    g.los = [[60, 40, 150, 40], [60, 40, 60, 5], [20, 20, 30, 30], [150, 40, 150, 90], [100, 140, 100, 60]].map(p => elNew._losClear(p[0], p[1], p[2], p[3], geo));
    g.covered = [[100, 40, 60, 40, 0, 45, 80], [60, 100, 60, 40, 0, 45, 80], [20, 40, 60, 40, 0, 45, 80], [61, 40, 60, 40, 350, 5, 10], [60, 40, 60, 40, 0, 45, 80]].map(p => elNew._pointCovered(p[0], p[1], p[2], p[3], p[4], p[5], p[6], geo));
    g.poly = [[145, 80], [121, 94], [10, 100], [209.9, 179.9], [0, 0]].map(p => elNew._pointInPoly(p[0], p[1], PLAN.tf.rooms[5].points));
    g.coverage = CAMS.map(c => elNew._computeCoverage("tf", c, geo));
    g.coverageOwnGeo = elNew._computeCoverage("tf", CAMS[1]);
    g.coverageEmpty = [elNew._computeCoverage("empty", CAMS[0]), elNew._computeCoverage("nope", CAMS[0])];
    g.cone = CAMS.map(c => elNew._coneD(c));
    g.clipped = CAMS.map(c => elNew._clippedCone(c, geo)).concat([elNew._clippedCone(CAMS[0], null), elNew._clippedCone(CAMS[0], { walls: [], gaps: [] })]);
    g.ray = [[60, 40, 0, 200], [60, 40, Math.PI / 2, 200], [150, 40, Math.PI, 15], [30, 20, 1.234, 99]].map(p => elNew._rayCast(p[0], p[1], p[2], p[3], geo));
    g.roomAt = [[20, 20], [190, 50], [190, 20], [65, 75], [500, 500], [140, 80]].map(p => elNew._roomAt("tf", p[0], p[1])).concat([elNew._roomAt("empty", 1, 1), elNew._roomAt("nope", 1, 1)]);
    g.openings = [elNew._openingDescriptions("tf"), elNew._openingDescriptions("empty")];
    pin("geometry", g);

    const h = {};
    const defaults = [{}, { home_stories: "1" }, { home_stories: 2, has_garage: true }, { home_features: { basement: true, utility: true } },
      { home_features: { utility: true }, home_stories: "1" }].map(c => { elNew._liveData.config = c; return elNew._defaultFloorPlan(); });
    h.defaults = defaults;
    h.getPlan = [JSON.stringify(PLAN), PLAN, "{}", "not json", "", null].map(v => { elNew._liveData.config = { floor_plan_rooms: v }; return elNew._getFloorPlan(); });
    h.units = ["imperial", "metric", undefined].map(u => {
      elNew._liveData.config = { floor_plan_units: u };
      return [elNew._fpUnits(), elNew._fpUnitLabel(), elNew._fpToReal(55), elNew._fpToReal(0), elNew._fpToReal(undefined), elNew._fpToReal(123.4),
        elNew._fpDim(100), elNew._fpDim(7), elNew._propertyArea([[0, 0], [250, 0], [250, 195], [0, 195]]),
        elNew._propertyArea([[0, 0], [5000, 0], [5000, 5000], [0, 5000]]), elNew._propertyArea([[0, 0], [10, 0]]), elNew._propertyArea(null)];
    });
    elNew._liveData.config = cfg;
    h.opacity = ["0.5", 0, 1, "1.5", "-1", "abc", undefined].map(v => { elNew._liveData.config = { floor_plan_bg_opacity: v }; return elNew._fpBgOpacity(); });
    h.stored = [
      ["floor_plan_entities", '{"tf":[{"e":"light.kitchen","x":1,"y":2}]}'], ["floor_plan_entities", "bad"], ["floor_plan_entities", ""],
      ["floor_plan_elements", { tf: [] }], ["floor_plan_elements", null], ["floor_plan_cameras", '{"tf":[{"x":1}]}'], ["floor_plan_cameras", "{"],
      ["floor_plan_property", '{"points":[[1,2],[3,4],[5,6]]}'], ["floor_plan_property", '{"points":"x"}'], ["floor_plan_property", { points: [[0, 0]] }],
    ].map(([k, v]) => {
      elNew._liveData.config = { [k]: v };
      return k === "floor_plan_entities" ? elNew._getFloorEntities() : k === "floor_plan_elements" ? elNew._getFloorElements()
        : k === "floor_plan_cameras" ? elNew._getFloorCameras() : elNew._getProperty();
    });
    elNew._liveData.config = cfg;
    h.markers = Object.keys(elNew._hass.states).concat(["switch.missing"]).map(eid => elNew._entMarkerStyle(eid));
    h.zone = [PLAN.tf.rooms[0], PLAN.tf.rooms[5], { name: "Bare" }, { x: 3, y: 4, points: [[1, 1], [2, 2]] }].map(r => elNew._zonePoints(r));
    const zr = { x: 0, y: 0, w: 10, h: 10 };
    h.ensure = [elNew._ensureZonePoints(zr), zr.points];
    const sync = { points: [[3.4, 7.6], [40.5, 2.2], [22.2, 30.7]] };
    elNew._syncRoomBBox(sync); elNew._syncRoomBBox(null); elNew._syncRoomBBox({ points: [[1, 1]] });
    h.sync = sync;
    h.path = [elNew._propPathD([[1, 2], [3, 4], [5, 6]]), elNew._propPathD([])];
    h.doorOpts = [elNew._doorEntityOptions(""), elNew._doorEntityOptions("binary_sensor.elsewhere"), elNew._doorEntityOptions("lock.front")];
    h.camOpts = [elNew._cameraEntityOptions(""), elNew._cameraEntityOptions("camera.yard"), elNew._cameraEntityOptions("camera.gone")];
    h.listsFor = [elNew._entsFor("new1"), elNew._elemsFor("new2"), elNew._camsFor("new3")];
    pin("floorHelpers", h);

    const e = {};
    e.card = flat(elNew._floorPlanEditorCardBody());
    e.svg = flat(elNew._renderFloorPlanSVG(elNew._editingPlan, "tf"));
    elNew._editVB = { x: -10, y: -5, w: 300, h: 210 };
    e.svgZoomed = flat(elNew._renderFloorPlanSVG(elNew._editingPlan, "tf"));
    elNew._editVB = null;
    e.svgEmpty = [flat(elNew._renderFloorPlanSVG(elNew._editingPlan, "empty")), elNew._renderFloorPlanSVG(elNew._editingPlan, "nope")];
    elNew._editingCameras.tf[1].coverage = { covered: ["Den", "Hall<b>"], reason: "Clear view <i>" };
    elNew._editingCameras.tf[2].coverage = { covered: [], reason: "Too far" };
    e.cams = flat(elNew._renderCamerasNew("tf"));
    e.camsEmpty = flat(elNew._renderCamerasNew("empty"));
    e.openings = [flat(elNew._renderOpeningsNew("tf")), flat(elNew._renderOpeningsNew("2f")), flat(elNew._renderOpeningsNew("empty"))];
    e.ents = [flat(elNew._renderPlanEntitiesNew("tf")), flat(elNew._renderPlanEntitiesNew("empty"))];
    elNew._liveData.config = { floor_plan_units: "metric", floor_plan_bg_opacity: "0.35", floor_plan_bg: JSON.stringify({ tf: "data:image/png;base64,AAAA" }) };
    e.metric = [flat(elNew._renderPlanEntitiesNew("tf")), flat(elNew._renderOpeningsNew("tf")), flat(elNew._renderCamerasNew("tf")), flat(elNew._renderFloorPlanSVG(elNew._editingPlan, "tf"))];
    elNew._liveData.config = cfg;
    elNew._editingProperty = [];
    e.noProperty = flat(elNew._fpnAddPropertyButton());
    e.clean = [elNew._fpCleanImport({ a: 'x<y>"z`', b: [1, "<b>", { c: null }], __proto__: { bad: 1 }, constructor: 1, prototype: 2, "k<>": true }),
      elNew._fpCleanImport(5), elNew._fpCleanImport(JSON.parse('{"__proto__":{"x":1},"ok":"y"}'))];
    let deep = "end"; for (let i = 0; i < 15; i++) deep = [deep];
    e.cleanDeep = elNew._fpCleanImport(deep);
    pin("editorMarkup", e);

    // Memory and intrusion markup, drawn into their own tabs.
    const tabBtn = id => Array.from(elNew.shadowRoot.querySelectorAll(".nav-tab")).find(b => b.getAttribute("data-tab") === (TAB_PLACE[id] || id));
    hass.callWS = async () => ({});
    tabBtn("memory").click();
    await new Promise(r => setTimeout(r, 20));
    const mr = elNew.shadowRoot, m = {};
    // 9.0.0: the pending boxes moved to Needs you. Draw them beside the
    // Knowledge lists so one root holds every box these pins read.
    const needsBoxes = document.createElement("div");
    needsBoxes.innerHTML = elNew._htmlPendingFacts() + elNew._htmlPendingRelations();
    mr.getElementById("placeMain").appendChild(needsBoxes);
    m.page = flat(elNew._htmlKnowledgeLists() + elNew._htmlPendingFacts() + elNew._htmlPendingRelations());
    elNew._knowledge = { facts: [
      { id: 1, subject: "household", key: "trash day", value: "Tuesday", source: "stated", confidence: 1 },
      { id: 2, subject: "primary", key: "coffee", value: "black <no sugar>", source: "inferred", confidence: 0.61 },
      { id: 3, subject: "household", key: "wifi", value: "guest", source: "stated", confidence: 0.5, expires_at: 99 },
      { id: 4, subject: "pet_care", key: "walks", value: "twice", source: "stated" },
    ], pending: [{ id: 7, key: "car", value: 'blue "estate"' }, { id: 8, key: "bin", value: "green" }], stats: {} };
    elNew._knowledgeLoaded = true;
    elNew._renderKnowledgeList(); elNew._renderPendingFacts();
    m.known = [flat(mr.getElementById("newMemList").innerHTML), mr.getElementById("newMemCount").textContent,
      flat(mr.getElementById("newPendingList").innerHTML), mr.getElementById("newPendingCount").textContent, mr.getElementById("newPendingPanel").hidden];
    elNew._knowledge = { facts: [{ id: 1, subject: "household", key: "a", value: "b", source: "stated", confidence: 1 }], pending: [], stats: {} };
    elNew._renderKnowledgeList(); elNew._renderPendingFacts();
    m.one = [flat(mr.getElementById("newMemList").innerHTML), mr.getElementById("newMemCount").textContent, mr.getElementById("newPendingPanel").hidden];
    elNew._knowledge = { facts: [], pending: [], stats: {}, error: "Boom <x>" };
    elNew._renderKnowledgeList();
    m.error = flat(mr.getElementById("newMemList").innerHTML);
    elNew._knowledge = { facts: [], pending: [], stats: {} };
    elNew._knowledgeLoaded = false; elNew._renderKnowledgeList();
    m.loading = flat(mr.getElementById("newMemList").innerHTML);
    elNew._knowledgeLoaded = true; elNew._renderKnowledgeList();
    m.empty = flat(mr.getElementById("newMemList").innerHTML);
    elNew._personRoutines = { groups: { person_alex: [{ description: "Coffee at 7", confidence: 0.82, occurrences: 12 }, { description: "Gym", confidence: 0.91 }], sam: [{ description: "Late <tv>" }] } };
    elNew._personRoutinesLoaded = true; elNew._renderPersonRoutines();
    m.routines = flat(mr.getElementById("newProutineList").innerHTML);
    elNew._personRoutines = { groups: {}, error: "Nope" }; elNew._renderPersonRoutines();
    m.routinesError = flat(mr.getElementById("newProutineList").innerHTML);
    elNew._personRoutines = { groups: {} }; elNew._renderPersonRoutines();
    m.routinesEmpty = flat(mr.getElementById("newProutineList").innerHTML);
    elNew._personRoutinesLoaded = false; elNew._renderPersonRoutines();
    m.routinesLoading = flat(mr.getElementById("newProutineList").innerHTML);
    elNew._relations = { pending: [{ id: 3, subject: "Alex", predicate: "owns", object: "bike <red>" }], confirmed: [{ id: 4, subject: "Den", predicate: "adjacent_to", object: "Hall" }], cap: 500 };
    elNew._relationsLoaded = true; elNew._renderRelations();
    m.relations = [flat(mr.getElementById("newRelationsPending").innerHTML), flat(mr.getElementById("newRelationsList").innerHTML), mr.getElementById("newRelationsCount").textContent];
    elNew._relations = { pending: [], confirmed: [], cap: 500 }; elNew._renderRelations();
    m.relationsEmpty = [flat(mr.getElementById("newRelationsPending").innerHTML), flat(mr.getElementById("newRelationsList").innerHTML)];
    elNew._relations = { pending: [], confirmed: [], cap: 500, error: "x & y" }; elNew._renderRelations();
    m.relationsError = flat(mr.getElementById("newRelationsList").innerHTML);
    m.relErrors = ["invalid_subject", "invalid_object", "invalid_predicate", "self_relation", "duplicate", "not_found", "other", undefined].map(c => elNew._relationErrorText(c));
    pin("memoryMarkup", m);

    tabBtn("intrusion").click();
    await new Promise(r => setTimeout(r, 20));
    const ir = elNew.shadowRoot, n = {};
    n.page = flat(elNew._htmlIntrusion() + elNew._htmlIntrusionLog());
    const intrState = [
      { error: true },
      { called_off: true, suppressed_for: 42, last_snapshot: { image_b64: "QUJD", camera: "camera.front_porch", ts: 0 }, false_alarms_24h: 1, acknowledged: true },
      { called_off: false, last_snapshot: { camera: "camera.x" }, false_alarms_24h: 3 },
      {},
    ];
    n.status = intrState.map((s, i) => {
      elNew._intr = s; elNew._intrTimeout = i === 2 ? 300 : undefined;
      elNew._liveData.config = i === 3 ? { intrusion_vision_confirm: false } : {};
      elNew._renderIntrusionStatus();
      return [flat(ir.getElementById("newIntrBody").innerHTML), flat(ir.getElementById("newIntrStatus").innerHTML)];
    });
    elNew._liveData.config = cfg;
    n.log = [
      null, { events: [] },
      { learning: { damped_patterns: [1] }, events: [{ id: "a", ts: 0, kind: "confirmed", breach: "Front <door>", reason: "person", image_b64: "QUJD", label: "real" },
        { id: "b", kind: "unresolved", camera: "camera.yard", label: "false" }, { id: "c", kind: "investigating" }, { id: "d", kind: "weird" }] },
      { learning: { damped_patterns: [1, 2] }, events: [{ id: "e" }] },
    ].map(r => flat(elNew._renderIntrusionLogHtml(r)));
    pin("intrusionMarkup", n);

    // The editor's drag, resize, pan and zoom, run under small stand-ins for
    // the SVG screen maths jsdom lacks (one screen pixel is one plan unit).
    const SVGp = W.SVGSVGElement.prototype, Ep = W.Element.prototype;
    const svgStubs = { pt: SVGp.createSVGPoint, ctm: SVGp.getScreenCTM, box: Ep.getBoundingClientRect };
    SVGp.createSVGPoint = function () { return { x: 0, y: 0, matrixTransform() { return { x: this.x, y: this.y }; } }; };
    SVGp.getScreenCTM = function () { return { inverse() { return {}; } }; };
    Ep.getBoundingClientRect = function () { return { left: 0, top: 0, width: 520, height: 400, right: 520, bottom: 400 }; };
    tabBtn("settings").click();
    await new Promise(r => setTimeout(r, 20));
    elNew._liveData.config = { floor_plan_units: "imperial" };
    elNew._editingPlan = JSON.parse(JSON.stringify(PLAN));
    elNew._editingElements = JSON.parse(JSON.stringify(ELEMS));
    elNew._editingCameras = { tf: JSON.parse(JSON.stringify(CAMS)) };
    elNew._editingEntities = { tf: [{ e: "light.kitchen", x: 40, y: 30 }, { e: "lock.front", x: 70, y: 50 }] };
    elNew._editingProperty = [[0, 0], [250, 0], [250, 195], [0, 195]];
    elNew._editorFloor = "tf"; elNew._editVB = null;
    elNew._rerenderFloorPlanCard();
    const moreInfo = [];
    const onMore = ev => moreInfo.push(ev.detail.entityId);
    elNew.addEventListener("hass-more-info", onMore);
    const svg = () => elNew.shadowRoot.getElementById("fpnSvg");
    const q = sel => elNew.shadowRoot.querySelector(sel);
    const mouse = (el, type, x, y, button = 0) => el.dispatchEvent(new W.PointerEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, button, pointerId: 1, pointerType: "mouse", isPrimary: true }));
    const drag = async (sel, from, to) => {
      const el = q(sel);
      if (!el) return "missing " + sel;
      mouse(el, "pointerdown", from[0], from[1]);
      mouse(svg(), "pointermove", to[0], to[1]);
      mouse(svg(), "pointerup", to[0], to[1]);
      await new Promise(r => setTimeout(r, 30));
      return "ok";
    };
    const d = { steps: [] };
    const snap = () => JSON.parse(JSON.stringify({ rooms: elNew._editingPlan.tf.rooms, cams: elNew._editingCameras.tf, ents: elNew._editingEntities.tf, prop: elNew._editingProperty, vb: elNew._editVB }));
    d.steps.push(await drag('.fpn-drag-room[data-idx="0"] .fpn-drag-rect', [10, 10], [25, 17]), snap());
    d.steps.push(await drag('.fpn-resize-handle[data-idx="1"]', [0, 0], [12.6, -40]), snap());
    d.steps.push(await drag('.fpn-zone-vtx[data-zone-idx="6"][data-vtx="1"]', [0, 0], [5.4, 3.6]), snap());
    d.steps.push(await drag('.fpn-zone-path[data-zone-idx="6"]', [0, 0], [10, -4]), snap());
    mouse(q('.fpn-zone-mid[data-zone-idx="6"][data-edge="0"]'), "pointerdown", 0, 0);
    q('.fpn-zone-vtx[data-zone-idx="6"][data-vtx="0"]').dispatchEvent(new W.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    d.steps.push(snap());
    d.steps.push(await drag('.fpn-prop-vtx[data-prop-vtx="2"]', [0, 0], [-20.4, 7]), snap());
    mouse(q('.fpn-prop-mid[data-prop-edge="3"]'), "pointerdown", 0, 0);
    q('.fpn-prop-vtx[data-prop-vtx="0"]').dispatchEvent(new W.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    d.steps.push(snap());
    const camEl = q('.fpn-cam[data-cam-idx="0"] .fpn-cam-dot');
    mouse(camEl, "pointerdown", 0, 0);
    mouse(svg(), "pointermove", 7.7, 8.2);
    d.steps.push(q('.fpn-cam[data-cam-idx="0"] .fpn-cam-cone').getAttribute("d"), q('.fpn-cam[data-cam-idx="0"] text').getAttribute("y"));
    mouse(svg(), "pointerup", 7.7, 8.2);
    await new Promise(r => setTimeout(r, 30));
    d.steps.push(snap());
    d.steps.push(await drag('.fpn-ent[data-ent-idx="0"]', [0, 0], [0.5, 0.5]), snap(), moreInfo.slice());
    const entEl = q('.fpn-ent[data-ent-idx="1"]');
    mouse(entEl, "pointerdown", 0, 0);
    mouse(svg(), "pointermove", 9, -3);
    d.steps.push(q('.fpn-ent[data-ent-idx="1"] .fpn-ent-nm').getAttribute("y"), q('.fpn-ent[data-ent-idx="1"] .fpn-ent-val').getAttribute("y"));
    mouse(svg(), "pointerup", 9, -3);
    await new Promise(r => setTimeout(r, 30));
    d.steps.push(snap(), moreInfo.slice());
    mouse(svg(), "pointerdown", 100, 100);
    mouse(svg(), "pointermove", 152, 60);
    d.steps.push(svg().getAttribute("viewBox"), q(".fpn-grid-rect").getAttribute("width"));
    mouse(svg(), "pointerup", 152, 60);
    mouse(svg(), "pointerdown", 0, 0, 1);
    mouse(svg(), "pointermove", -26, 13);
    mouse(svg(), "pointerup", 0, 0);
    svg().dispatchEvent(new W.WheelEvent("wheel", { bubbles: true, cancelable: true, clientX: 80, clientY: 60, deltaY: -100 }));
    svg().dispatchEvent(new W.WheelEvent("wheel", { bubbles: true, cancelable: true, clientX: 10, clientY: 20, deltaY: 100 }));
    d.steps.push(snap(), svg().getAttribute("viewBox"));
    for (let i = 0; i < 40; i++) svg().dispatchEvent(new W.WheelEvent("wheel", { bubbles: true, cancelable: true, clientX: 0, clientY: 0, deltaY: i < 20 ? -1 : 1 }));
    d.steps.push(snap());
    q('.fpn-drag-room[data-idx="2"]').dispatchEvent(new W.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    await new Promise(r => setTimeout(r, 30));
    q('.fpn-cam[data-cam-idx="1"]').dispatchEvent(new W.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    await new Promise(r => setTimeout(r, 30));
    q('.fpn-ent[data-ent-idx="0"]').dispatchEvent(new W.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    await new Promise(r => setTimeout(r, 30));
    mouse(q('.fpn-drag-room[data-idx="0"] .fpn-drag-rect'), "pointerdown", 0, 0, 2);
    mouse(svg(), "pointermove", 50, 50);
    mouse(svg(), "pointerup", 50, 50);
    await new Promise(r => setTimeout(r, 30));
    d.steps.push(snap());
    // The editor's own fields: aim, wall, position, room, camera entity, indoor.
    const field = (sel, value, type) => { const f = q(sel); f.value = value; f.dispatchEvent(new W.Event(type, { bubbles: true })); };
    field('.cam-field-new[data-cam="angle"][data-ci="0"]', "45", "input");
    d.steps.push(q('.fpn-cam[data-cam-idx="0"] .fpn-cam-cone').getAttribute("d"));
    field('.cam-field-new[data-cam="angle"][data-ci="0"]', "45", "change");
    field('.cam-field-new[data-cam="fov"][data-ci="1"]', "60", "change");
    field('.cam-field-new[data-cam="entity"][data-ci="0"]', "camera.hall", "change");
    q('.cam-io-new[data-ci="2"]').click();
    field('.op-field-new[data-op="wall"][data-i="0"]', "left", "change");
    field('.op-field-new[data-op="pos"][data-i="1"]', "0.62", "change");
    field('.op-field-new[data-op="room"][data-i="2"]', "Hall", "change");
    field('.op-field-new[data-op="slope"][data-i="6"]', "front", "change");
    field('.op-field-new[data-op="entity"][data-i="1"]', "lock.front", "change");
    q('.op-row-new[data-i="0"]').dispatchEvent(new W.MouseEvent("mouseenter"));
    d.steps.push(!!q('.fpn-op-marker[data-op-marker="0"]').classList.contains("op-glow"));
    q('.op-row-new[data-i="0"]').dispatchEvent(new W.MouseEvent("mouseleave"));
    d.steps.push(!!q('.fpn-op-marker[data-op-marker="0"]').classList.contains("op-glow"));
    q("#opAddCased").click(); q("#opAddFdormer") && q("#opAddFdormer").click();
    q("#fpnCamAdd").click();
    q("#fpnAddRoom").click();
    nameNewRoom(elNew.shadowRoot, "Porch", "door");
    q("#fpnAddZone").click();
    nameNewRoom(elNew.shadowRoot, "Drive");
    d.after = JSON.parse(JSON.stringify({ cams: elNew._editingCameras.tf, els: elNew._editingElements.tf.map(x => Object.assign({}, x, { id: x.id ? "id" : x.id })), rooms: elNew._editingPlan.tf.rooms }));
    d.after.cams.forEach(c => { if (c.id) c.id = "id"; });
    elNew.removeEventListener("hass-more-info", onMore);
    SVGp.createSVGPoint = svgStubs.pt; SVGp.getScreenCTM = svgStubs.ctm; Ep.getBoundingClientRect = svgStubs.box;
    pin("editorDrag", d);

    // Fixes from the panel tidy: each check failed before it.
    const card = () => elNew.shadowRoot.getElementById("settings-card-floor_plan_editor");
    elNew._liveData.config = { floor_plan_units: "imperial" };
    elNew._editingPlan = JSON.parse(JSON.stringify(PLAN));
    elNew._editingElements = JSON.parse(JSON.stringify(ELEMS));
    elNew._editingCameras = { tf: JSON.parse(JSON.stringify(CAMS)) };
    elNew._editorFloor = "tf";
    elNew._rerenderFloorPlanCard();
    field('.op-field-new[data-op="w"][data-i="0"]', "6", "change");
    field('.cam-field-new[data-cam="range"][data-ci="0"]', "20", "change");
    const imperialSizes = [elNew._editingElements.tf[0].w, elNew._editingCameras.tf[0].range];
    elNew._liveData.config = { floor_plan_units: "metric" };
    elNew._rerenderFloorPlanCard();
    field('.cam-field-new[data-cam="range"][data-ci="1"]', "3", "change");
    field('.op-field-new[data-op="w"][data-i="5"]', "0.1", "change");
    checks.push(["floor plan editor: an opening's width and a camera's range save in plan units, in feet and in metres",
      imperialSizes[0] === 30 && imperialSizes[1] === 100
      && elNew._editingCameras.tf[1].range === 49 && elNew._editingElements.tf[5].w === 8]);

    elNew._liveData.config = { floor_plan_units: "imperial" };
    elNew._rerenderFloorPlanCard();
    const importLayout = async (layout, ready) => {
      const input = card().querySelector("#fpnImportFile");
      Object.defineProperty(input, "files", { value: [new W.File([JSON.stringify(layout)], "plan.json", { type: "application/json" })], configurable: true });
      input.dispatchEvent(new W.Event("change"));
      for (let i = 0; i < 400 && !ready(); i++) await new Promise(r => setTimeout(r, 5));
    };
    await importLayout({ tf: null, other: { label: "Other", rooms: [] } }, () => false);
    const brokenRefused = !!elNew._editingPlan.tf && Array.isArray(elNew._editingPlan.tf.rooms) && !!card()?.querySelector("#fpnSvg");
    await importLayout({ tf: { label: "Bare floor" } }, () => /Bare floor/.test(card()?.textContent || ""));
    const camsBefore = elNew._editingCameras.tf.length;
    q('.fpn-cam[data-cam-idx="0"]')?.dispatchEvent(new W.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    checks.push(["floor plan editor: an import with a broken floor is refused, and a floor with no rooms keeps its camera controls",
      brokenRefused && /Bare floor/.test(card()?.textContent || "") && elNew._editingCameras.tf.length === camsBefore - 1]);

    elNew._editingPlan = JSON.parse(JSON.stringify(PLAN));
    elNew._editingElements = JSON.parse(JSON.stringify(ELEMS));
    elNew._editingEntities = { tf: [{ e: "light.kitchen", x: 1, y: 1 }, { e: "lock.front", x: 2, y: 2 }] };
    elNew._editingCameras = { tf: JSON.parse(JSON.stringify(CAMS)) };
    elNew._editorFloor = "tf";
    elNew._rerenderFloorPlanCard();
    q('.cam-del-new[data-ci="0"]').click();
    q('.op-del-new[data-i="0"]').click();
    checks.push(["floor plan editor: removing a camera or an opening leaves the device pins alone",
      elNew._editingEntities.tf.length === 2 && elNew._editingCameras.tf.length === CAMS.length - 1
      && elNew._editingElements.tf.length === ELEMS.tf.length - 1]);
    elNew._editingProperty = [];
    elNew._editorFloor = "empty";
    elNew._rerenderFloorPlanCard();
    q("#fpnAddProperty").click();
    checks.push(["floor plan editor: a property line drawn on a floor with no rooms lands around the origin",
      JSON.stringify(elNew._editingProperty) === "[[-130,-130],[370,-130],[370,320],[-130,320]]"]);

    elNew._liveData.config = { floor_plan_bg: JSON.stringify({ tf: 'data:image/png;base64,AA" onload="window.__fpBg=1' }) };
    const bgBox = W.document.createElement("div");
    bgBox.innerHTML = elNew._renderFloorPlanSVG({ tf: PLAN.tf }, "tf");   // i18n-ok: test markup
    const bgImg = bgBox.querySelector("image");
    checks.push(["floor plan editor: a stored background image cannot add attributes to the plan",
      !!bgImg && !bgImg.hasAttribute("onload") && bgImg.getAttribute("href") === 'data:image/png;base64,AA" onload="window.__fpBg=1']);

    tabBtn("memory").click();
    await new Promise(r => setTimeout(r, 20));
    hass.callWS = async (msg) => msg.type === "nova/add_knowledge"
      ? { facts: [{ id: 9, subject: "household", key: msg.key, value: msg.value, source: "stated", confidence: 1 }] } : {};
    elNew._knowledge = undefined;
    elNew.shadowRoot.getElementById("newMemKey").value = "bin day";
    elNew.shadowRoot.getElementById("newMemVal").value = "Friday";
    await elNew._teachKnowledge();
    checks.push(["memory tab: a fact taught before the list has loaded is shown, not dropped",
      /bin day/.test(elNew.shadowRoot.getElementById("newMemList").textContent)
      && elNew.shadowRoot.getElementById("newMemKey").value === ""]);
    elNew._personRoutines = { groups: { "tom_&_jerry": [{ description: "Naps", confidence: 0.9 }], 'the_"twins"': [{ description: "Walks", confidence: 0.8 }] } };
    elNew._personRoutinesLoaded = true; elNew._renderPersonRoutines();
    const heads = Array.from(elNew.shadowRoot.querySelectorAll("#newProutineList .mode-bind-head")).map(x => x.textContent);
    checks.push(["memory tab: a person name with & or quotes shows as written, with each word capitalised",
      heads.join("|") === 'The "Twins"|Tom & Jerry']);

    hass.callWS = saved.callWS;
    elNew._fetchLiveData = realFetchLive;
    elNew._uiStrings = saved.strings; elNew._liveData = saved.live; elNew._hass = saved.hass;
    elNew._editingPlan = saved.plan; elNew._editingEntities = saved.ents; elNew._editingCameras = saved.cams;
    elNew._editingElements = saved.els; elNew._editingProperty = saved.prop; elNew._editorFloor = saved.floor; elNew._editVB = saved.vb;
    elNew._knowledge = saved.knowledge; elNew._knowledgeLoaded = saved.kLoaded; elNew._personRoutines = saved.routines;
    elNew._personRoutinesLoaded = saved.rLoaded; elNew._relations = saved.relations; elNew._relationsLoaded = saved.relLoaded;
    elNew._intr = saved.intr; elNew._intrTimeout = saved.intrTimeout;
    W.Date.prototype.toLocaleString = dateText; W.Number.prototype.toLocaleString = numText;
  }

  // _t and _tHtml (8.15.0): with no translation the English is unchanged;
  // with one, the value moves with it, and only _tHtml escapes the
  // translation's own text.
  const savedStrings = elNew._uiStrings;
  elNew._uiStrings = null;
  checks.push(["_t keeps the English exactly when there is no translation",
    elNew._t("{count} RECENT", { count: 3 }) === "3 RECENT"
      && elNew._tHtml("Saves about {amount}", { amount: "€2.35" }) === "Saves about €2.35"]);
  elNew._uiStrings = { "{count} RECENT": "{count} récents", "Lot: {area}": "Terrain <{area}> & co" };
  checks.push(["_t uses the translation and moves the value with it",
    elNew._t("{count} RECENT", { count: 3 }) === "3 récents"]);
  checks.push(["_tHtml escapes a translation's own text but not the value",
    elNew._tHtml("Lot: {area}", { area: "<b>1 ha</b>" }) === "Terrain &lt;<b>1 ha</b>&gt; &amp; co"]);
  checks.push(["_t leaves a placeholder with no value as it is",
    elNew._t("{count} RECENT", {}) === "{count} récents"]);
  elNew._uiStrings = savedStrings;

  // Panel review fixes (8.70.2). Each check uses its own fresh panel, so no
  // state from the sections above can hide or cause a failure.
  {
    const fresh = async (tab, callWS) => {
      const el = document.createElement("nova-panel");
      el._currentTab = toPlace(el, tab);
      document.body.appendChild(el);
      el.hass = { ...hass, callWS: callWS || hass.callWS };
      return el;
    };
    const baseWS = hass.callWS;

    // The Intrusion Log loads by itself when its view opens (Activity, 9.0.0).
    const intr = await fresh("intrusion_log");
    await new Promise(r => setTimeout(r, 60));
    checks.push(["review: the Intrusion Log loads when the tab opens, without pressing Refresh",
      intr.shadowRoot.querySelectorAll(".new-ilog-item").length === 2]);
    intr.remove();

    // Opening Settings for the first time redraws the tab at most once more
    // after its first draw, not once per status fetch.
    let renders = 0;
    const settingsEl = document.createElement("nova-panel");
    settingsEl._currentTab = "setup";
    const origRender = settingsEl._render.bind(settingsEl);
    settingsEl._render = () => { renders++; origRender(); };
    document.body.appendChild(settingsEl);
    settingsEl.hass = { ...hass, callWS: baseWS };
    await new Promise(r => setTimeout(r, 120));
    checks.push([`review: opening Settings redraws it at most once after the first draw (drew ${renders} times)`,
      renders <= 2]);

    // Help text sits under its row, not squeezed beside the control.
    // Rows built to wrap (.vp-row) put their text on its own line already.
    const squeezed = Array.from(settingsEl.shadowRoot.querySelectorAll(".cfg-row:not(.vp-row)")).filter(row => {
      const kids = Array.from(row.children);
      return kids.some(k => /^(SELECT|INPUT|BUTTON|TEXTAREA)$/.test(k.tagName))
        && kids.some(k => k.classList.contains("toggle-desc") && k.textContent.trim().length > 40);
    }).map(row => row.querySelector("label")?.textContent.trim());
    checks.push([`review: long help text is never squeezed beside a control (${squeezed.join(", ") || "none"})`,
      squeezed.length === 0]);
    settingsEl.remove();

    // The panel's stylesheet has no stray declarations outside a rule.
    // A stray line closes a rule that was never opened, so count the braces.
    const css = elNew._css().replace(/\/\*[\s\S]*?\*\//g, "");
    let depth = 0, stray = 0;
    for (const ch of css) {
      if (ch === "{") depth++;
      else if (ch === "}") { if (depth === 0) stray++; else depth--; }
    }
    checks.push([`review: no stray CSS outside a rule (${stray} unopened, ${depth} unclosed)`,
      stray === 0 && depth === 0]);

    // A Setup Doctor problem shows its name on the same line as its detail.
    // jsdom ignores a shadow root's stylesheet when it computes styles, so
    // the panel's real CSS is checked in a plain document of its own.
    const cssDoc = new JSDOM(`<style>${elNew._css()}</style><div class="welcome-checks"><b>Setup checks</b>`
      + `<small class="welcome-problem">• <b>Assist pipeline</b>: none</small></div>`).window;
    const probe = cssDoc.document.querySelector(".welcome-checks");
    const display = el => cssDoc.getComputedStyle(el).display;
    checks.push(["review: a Setup Doctor problem keeps its name on the same line as its detail",
      display(probe.querySelector(".welcome-problem b")) !== "block" && display(probe.firstElementChild) === "block"]);
  }

  // Package photo checks (8.86.0): on until switched off, and the switch
  // saves through nova/update_config like the other camera toggles.
  {
    const saved = [];
    const el = document.createElement("nova-panel");
    el._currentTab = "setup";
    document.body.appendChild(el);
    el.hass = { ...hass, callWS: async (msg) => {
      if (msg.type === "nova/update_config") saved.push([msg.key, msg.value]);
      return hass.callWS(msg);
    } };
    await new Promise(r => setTimeout(r, 120));
    const btn = el.shadowRoot.querySelector('.toggle-btn[data-cfg-key="package_photo_checks"]');
    checks.push(["package photo checks: the toggle shows ON when never set",
      !!btn && btn.classList.contains("on")]);
    btn?.click();
    await new Promise(r => setTimeout(r, 40));
    checks.push(["package photo checks: switching it off saves false",
      saved.some(([k, v]) => k === "package_photo_checks" && v === false)]);
    el.remove();
  }

  // Keyboard focus survives a redraw (8.70.3). A save, a tab switch and the
  // 20 second poll all rebuild the DOM; the control that had focus keeps it.
  {
    const panel = document.createElement("nova-panel");
    panel._currentTab = "setup";
    document.body.appendChild(panel);
    panel.hass = { ...hass };
    await new Promise(r => setTimeout(r, 120));
    const R = panel.shadowRoot;
    const focusedKey = () => R.activeElement?.getAttribute("data-cfg-key") || null;

    const toggle = R.querySelector('.toggle-btn[data-cfg-key="sentinel_enabled"]');
    toggle.focus();
    toggle.click();
    await new Promise(r => setTimeout(r, 60));
    checks.push(["focus: a settings toggle keeps focus after it saves",
      focusedKey() === "sentinel_enabled" && R.activeElement !== toggle]);

    const sel = R.querySelector('select[data-cfg-key="sleep_override"]');
    sel.focus();
    sel.value = "awake";
    sel.dispatchEvent(new window.Event("change", { bubbles: true }));
    await new Promise(r => setTimeout(r, 60));
    checks.push(["focus: a settings menu keeps focus after it saves", focusedKey() === "sleep_override"]);

    // A place switch redraws everything; focus goes to the new place's
    // heading, so a screen reader says where you landed (9.0.0).
    const tabBtn = R.querySelector('.nav-tab[data-tab="activity"]');
    tabBtn.focus();
    tabBtn.click();
    await new Promise(r => setTimeout(r, 60));
    checks.push(["focus: switching place moves focus to the new place's heading",
      R.activeElement?.matches("h1.place-title") && /Activity/.test(R.activeElement.textContent)]);

    // Typing in the search box when a redraw lands: same box, same caret.
    panel._currentTab = "setup";
    panel._render();
    const search = R.getElementById("settingsSearch");
    search.focus();
    search.value = "camera";
    search.dispatchEvent(new window.Event("input", { bubbles: true }));
    search.setSelectionRange(3, 3);
    panel._render();
    checks.push(["focus: a redraw keeps the caret where it was in the settings search",
      R.activeElement?.id === "settingsSearch" && R.activeElement !== search
      && R.activeElement.value === "camera" && R.activeElement.selectionStart === 3]);

    // Nothing in the panel focused: a redraw must not pull focus into it.
    R.activeElement?.blur();
    panel._render();
    checks.push(["focus: a redraw never takes focus when nothing in the panel had it", !R.activeElement]);
    panel.remove();

    // The dashboard poll rewrites the room tiles; a focused light button
    // stays focused, on the same room.
    const dashP = document.createElement("nova-panel");
    document.body.appendChild(dashP);
    dashP.hass = { ...hass };
    await new Promise(r => setTimeout(r, 120));
    const D = dashP.shadowRoot;
    const lights = Array.from(D.querySelectorAll(".area-light-toggle[data-light-area]"));
    const target = lights[lights.length - 1];
    const area = target?.getAttribute("data-light-area");
    target?.focus();
    dashP._renderData();
    checks.push(["focus: the 20 second poll keeps focus on the same room's light button",
      !!area && D.activeElement?.getAttribute("data-light-area") === area && D.activeElement !== target]);
    dashP.remove();
  }

  // The circles start even when Home Assistant gives the panel its data
  // before attaching it to the page (8.83.1). The first draw then ran on a
  // canvas not yet on the page, both loops stopped, and nothing restarted
  // them until a tab switch.
  {
    const proto = window.HTMLCanvasElement.prototype, realGet = proto.getContext;
    const fake = new Proxy({}, { get: (t, k) => (k in t ? t[k] : /^create/.test(String(k))
      ? () => ({ addColorStop() {} }) : () => {}), set: (t, k, v) => { t[k] = v; return true; } });
    proto.getContext = function (kind) { return kind === "2d" ? fake : null; };
    const realRaf = global.requestAnimationFrame;
    global.requestAnimationFrame = () => 1;
    const early = document.createElement("nova-panel");
    early.hass = { ...hass };                       // data first, not on the page yet
    const stoppedBefore = early._core === null && !early._arcsRaf;
    document.body.appendChild(early);               // now attached
    checks.push(["circles: they start once the panel is attached, even when the data came first",
      stoppedBefore && !!early._core && !!early._arcsRaf]);
    early.remove();
    proto.getContext = realGet;
    global.requestAnimationFrame = realRaf;
  }

  // Screen reader structure (8.71.0). Names and states a screen reader needs,
  // checked on fresh panels.
  {
    const open = async (tab, callWS) => {
      const el = document.createElement("nova-panel");
      el._currentTab = toPlace(el, tab);
      document.body.appendChild(el);
      el.hass = { ...hass, callWS: callWS || hass.callWS };
      await new Promise(r => setTimeout(r, 150));
      return el;
    };
    // The accessible name, as far as jsdom can work it out.
    const nameOf = (root, el) => {
      const lb = el.getAttribute("aria-labelledby");
      if (lb) return lb.split(/\s+/).map(id => root.getElementById(id)?.textContent.trim() || "").join(" ").trim();
      if (el.getAttribute("aria-label")) return el.getAttribute("aria-label").trim();
      if (el.labels && el.labels.length) return Array.from(el.labels).map(l => l.textContent.trim()).join(" ");
      if (/^(BUTTON|SUMMARY)$/.test(el.tagName)) return el.textContent.trim();
      return "";
    };
    // Every card counts, open or not; a field hidden on purpose (e.g. Custom… honorific) does not.
    const shown = el => !el.hidden && el.type !== "hidden" && el.type !== "file" && el.style.display !== "none";

    const S = await open("settings");
    const SR = S.shadowRoot;
    const titles = Array.from(SR.querySelectorAll(".panel-title"));
    checks.push(["a11y: every panel title is a heading a screen reader can jump to",
      titles.length > 10 && titles.every(t => t.getAttribute("role") === "heading" && t.getAttribute("aria-level"))]);

    const unnamed = Array.from(SR.querySelectorAll("select, input, textarea")).filter(shown)
      .filter(el => !nameOf(SR, el)).map(el => el.getAttribute("data-cfg-key") || el.id || el.className);
    checks.push([`a11y: every settings field has a name (${unnamed.length} without: ${unnamed.slice(0, 6).join(", ")})`,
      unnamed.length === 0]);

    const toggles = Array.from(SR.querySelectorAll(".toggle-btn"));
    const badToggles = toggles.filter(b => {
      const on = b.classList.contains("on");
      const name = nameOf(SR, b);
      return b.getAttribute("aria-pressed") !== String(on) || !name || /^(ON|OFF|YES|NO)$/i.test(name);
    }).map(b => b.getAttribute("data-cfg-key") || b.className);
    checks.push([`a11y: every ON/OFF toggle says what it is and whether it is on (${badToggles.length} wrong: ${badToggles.slice(0, 5).join(", ")})`,
      toggles.length > 20 && badToggles.length === 0]);

    const chipToggles = Array.from(SR.querySelectorAll(".mode-chip[data-cfg-key]"));
    checks.push(["a11y: on/off chips say whether they are on",
      chipToggles.length > 0 && chipToggles.every(b => b.getAttribute("aria-pressed") === String(b.classList.contains("mode-chip-on")))]);

    const tabs = Array.from(SR.querySelectorAll(".nav-tab"));
    checks.push(["a11y: the current tab is marked, and only that one",
      tabs.filter(t => t.getAttribute("aria-current") === "page").map(t => t.getAttribute("data-tab")).join() === "setup"]);

    const removers = Array.from(SR.querySelectorAll(".new-pl-chip button"));
    checks.push(["a11y: a chip's × button names the item it removes",
      removers.length > 0 && removers.every(b => {
        const item = b.parentElement.textContent.replace(/×/g, "").trim();
        return nameOf(SR, b).includes(item) && /Remove/.test(nameOf(SR, b));
      })]);
    S.remove();

    // CSS: a visible focus ring and a visible disabled state.
    const cssDoc2 = new JSDOM(`<style>${elNew._css()}</style><button class="toggle-btn" disabled>OFF</button><button class="mode-chip" disabled>X</button>`).window;
    const op = el => parseFloat(cssDoc2.getComputedStyle(el).opacity || "1");
    checks.push(["a11y: disabled buttons look disabled",
      Array.from(cssDoc2.document.querySelectorAll("button")).every(b => op(b) < 0.7)]);
    checks.push(["a11y: there is a visible keyboard focus ring and no rule hides it",
      /:focus-visible\s*\{[^}]*outline:\s*2px/.test(elNew._css()) && !/outline:\s*none/.test(elNew._css())]);

    // Dashboard: room tiles, the hero canvas, goals and cameras.
    const Dp = await open("dashboard");
    const DR = Dp.shadowRoot;
    const caps = Array.from(DR.querySelectorAll(".area-cap"));
    checks.push(["a11y: room feature icons are drawn, not emoji, and each has a name",
      caps.length > 0 && caps.every(c => !/\p{Extended_Pictographic}/u.test(c.textContent)
        && c.querySelector("svg") && c.getAttribute("role") === "img" && /^[A-Z]/.test(c.getAttribute("aria-label") || ""))]);
    const light = DR.querySelector(".area-light-toggle[data-light-area]");
    const room = light?.closest(".area-tile")?.querySelector(".area-name")?.textContent.trim();
    checks.push(["a11y: a room's light button names the room and says whether it is on",
      !!light && nameOf(DR, light).includes(room) && light.getAttribute("aria-pressed") === String(light.classList.contains("on"))]);
    checks.push(["a11y: the decorative head is hidden from screen readers",
      DR.getElementById("core")?.getAttribute("aria-hidden") === "true"]);
    Dp.remove();
    // Goals live in Knowledge and cameras in Security (9.0.0).
    const Kp = await open("knowledge");
    const KR = Kp.shadowRoot;
    const goalBtn = KR.querySelector(".goal-action");
    const goalTitle = goalBtn?.closest(".goal-row")?.querySelector("b")?.textContent.trim();
    checks.push(["a11y: a goal's button names the goal",
      !!goalBtn && nameOf(KR, goalBtn).includes(goalTitle)]);
    Kp.remove();
    const Secp = await open("security");
    const SecR = Secp.shadowRoot;
    Secp._camOpen = true; Secp._renderData();
    const camBtn = SecR.querySelector(".camera-refresh");
    const camName = camBtn?.closest(".camera-slot")?.querySelector(".camera-caption b")?.textContent.trim();
    checks.push(["a11y: each camera's buttons name the camera",
      !!camBtn && nameOf(SecR, camBtn).includes(camName)]);
    Secp.remove();

    // Chat: replies are announced and the box has a name.
    const C = await open("chat");
    const log = C.shadowRoot.getElementById("chatLog");
    checks.push(["a11y: chat replies are announced and the message box has a name",
      log?.getAttribute("role") === "log" && log?.getAttribute("aria-live") === "polite"
      && !!nameOf(C.shadowRoot, C.shadowRoot.getElementById("chatInput"))]);
    C.remove();

    // Logs: a decision row works from the keyboard, and its detail takes focus.
    const decisions = [{ id: 11, ts: 1786000000, kind: "observer", decision: "stay quiet", outcome: null },
      { id: 12, ts: 1786000100, kind: "observer", decision: "announce", outcome: "good" }];
    const baseCall = hass.callWS;
    const L = await open("logs", async (m) => {
      if (m.type === "nova/list_decisions") return { decisions, next_cursor: null };
      if (m.type === "nova/get_decision") return { decision: { ...decisions.find(d => d.id === m.decision_id), reason: "quiet hours" } };
      return baseCall(m);
    });
    L._logView = "decisions"; L._render();
    await new Promise(r => setTimeout(r, 80));
    const LR = L.shadowRoot;
    const row = LR.querySelector(".new-decision-row");
    const rowOk = !!row && row.getAttribute("tabindex") === "0" && row.getAttribute("role") === "button";
    row?.focus();
    row?.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await new Promise(r => setTimeout(r, 60));
    const drawer = LR.getElementById("decisionDrawer");
    const inDrawer = !!drawer && !drawer.hidden && drawer.contains(LR.activeElement);
    LR.getElementById("newDecCloseDrawer")?.click();
    await new Promise(r => setTimeout(r, 20));
    checks.push(["a11y: a decision row opens with Enter, its detail takes focus, and closing returns to the row",
      rowOk && inDrawer && LR.activeElement?.getAttribute("data-id") === row.getAttribute("data-id")]);
    const logIcon = (() => { L._logView = "system"; L._render(); return null; })();
    await new Promise(r => setTimeout(r, 80));
    const cat = LR.querySelector(".new-log-cat");
    checks.push(["a11y: a log category is marked by a drawn icon hidden from screen readers, never an emoji",
      !!cat && !!cat.querySelector("svg[aria-hidden='true']") && !/\p{Extended_Pictographic}/u.test(cat.textContent)]);
    checks.push(["a11y: no log category icon, and no spoken note, is an emoji",
      Object.values(window.customElements.get("nova-panel").LOG_CATEGORIES).every(c => !/\p{Extended_Pictographic}/u.test(c.icon))]);
    L.remove();
  }

  // Contrast and size (8.71.1). Read from the panel's own CSS text: jsdom
  // neither resolves custom properties nor lays anything out.
  {
    const css = elNew._css();
    const lum = h => {
      const [r, g, b] = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255)
        .map(c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    const token = name => (css.match(new RegExp(`--${name}:(#[0-9a-fA-F]{6})`)) || [])[1];
    const rule = sel => {
      const esc = sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      // The whole selector of a rule: at a line start or right after a }.
      const m = css.match(new RegExp(`(?:^|\\})[ \\t]*${esc}\\{([^}]*)\\}`, "m"));
      return m ? m[1] : "";
    };
    const val = (decls, prop) => {
      const m = decls.match(new RegExp(`(?:^|;)\\s*${prop}:([^;]+)`));
      if (!m) return null;
      const v = m[1].trim();
      const t = v.match(/^var\(--([\w-]+)\)$/);
      return t ? (token(t[1]) || v) : v;   // a colour token gives its colour; a size token stays as written
    };
    const surfaces = ["bg", "surface", "surface-2"].map(token);
    const textTokens = ["ink", "ink-dim", "ink-faint"];
    const weak = [];
    for (const t of textTokens) for (const s of surfaces) {
      const r = ratio(token(t), s);
      if (r < 4.5) weak.push(`${t} on ${s} ${r.toFixed(2)}`);
    }
    checks.push([`size: every text colour reads at 4.5:1 or more on every surface (${weak.join("; ") || "all pass"})`,
      weak.length === 0]);
    const dimFaint = ratio(token("ink-dim"), token("ink-faint"));
    checks.push([`size: dim and faint text still look different (${dimFaint.toFixed(2)}:1)`, dimFaint >= 1.2]);

    const pairs = [".mode-chip-on", '.nav-tab[aria-current="page"]', ".settings-nav-btn.active"].map(sel => {
      const d = rule(sel);
      const fg = val(d, "color"), bg = val(d, "background");
      return [sel, fg && bg ? ratio(fg, bg) : 0];
    });
    checks.push([`size: selected chips and tabs read at 4.5:1 (${pairs.map(([s, r]) => `${s} ${r.toFixed(2)}`).join(", ")})`,
      pairs.every(([, r]) => r >= 4.5)]);

    // A size is a named step of the scale (8.75.0): look its pixels up.
    const px = v => { const t = /var\(--(t-[a-z]+)\)/.exec(v || ""); return t ? parseFloat((css.match(new RegExp(`--${t[1]}:([\\d.]+)px`)) || [])[1]) : parseFloat(v); };
    const sizes = [...css.matchAll(/font-size:([^;}]+)/g)].map(m => m[1].trim()).filter(v => !v.startsWith("clamp(")).map(px);
    const tiny = sizes.filter(v => !(v >= 11));
    checks.push([`size: no panel text is smaller than 11px (${tiny.length} rules below, of ${sizes.length})`, sizes.length > 50 && tiny.length === 0]);
    const prose = [".toggle-desc", ".stub-body", ".feed-text", ".camera-note", ".goal-copy span", ".battery-line"];
    const small = prose.filter(sel => { const v = px(val(rule(sel), "font-size")); return !(v >= 12); });
    checks.push([`size: running text is 12px or more (${small.join(", ") || "all pass"})`, small.length === 0]);

    // Inline sizes in templates count too: draw every tab and read them.
    const P = document.createElement("nova-panel");
    document.body.appendChild(P);
    P.hass = { ...hass };
    await new Promise(r => setTimeout(r, 100));
    const inline = [];
    for (const tab of ["dashboard", "settings", "logs", "suggestions", "energy", "memory", "intrusion", "faces", "chat", "diagnostics"]) {
      P._currentTab = toPlace(P, tab); P._render();
      await new Promise(r => setTimeout(r, 30));
      P.shadowRoot.querySelectorAll("[style*='font-size']").forEach(el => {
        const v = parseFloat((el.getAttribute("style").match(/font-size:\s*([\d.]+)px/) || [])[1]);
        if (v < 11) inline.push(`${tab}:${v}`);
      });
    }
    checks.push([`size: no inline text style below 11px (${inline.slice(0, 5).join(", ") || "none"})`, inline.length === 0]);
    P.remove();

    // Targets: 24px everywhere, 44px on touch screens.
    const minH = val(rule("button"), "min-height");
    const coarse = css.match(/@media \(pointer:coarse\)\{([\s\S]*?)\}\s*\}/);
    checks.push([`size: every button is at least 24px tall (${minH || "no rule"})`, parseFloat(minH) >= 24]);
    // A one-glyph button (✕, ×) is only as wide as the glyph unless told otherwise.
    const iconOnly = [".new-pl-chip > button", ".new-mem-forget", ".new-doclib-del", ".fpn-ent-del"];
    const narrow = iconOnly.filter(sel => !css.split("}").some(r => r.includes("{")
      && r.split("{")[0].split(",").map(x => x.trim()).includes(sel) && /min-width:(2[4-9]|[3-9]\d)px/.test(r)));
    checks.push([`size: one-glyph buttons are at least 24px wide (${narrow.join(", ") || "all"})`, narrow.length === 0]);
    checks.push(["size: on a touch screen buttons, menus and fields are at least 44px tall",
      !!coarse && /button[^{]*select[^{]*input[^{]*\{[^}]*min-height:44px/.test(coarse[1])]);
  }

  // Feedback and safety (8.72.0): a failure is shown, not only logged; a
  // quick action says it ran; destructive buttons ask first and look it.
  {
    const open = async (tab, overrides) => {
      const el = document.createElement("nova-panel");
      el._currentTab = toPlace(el, tab);
      document.body.appendChild(el);
      el.hass = { ...hass, ...(overrides || {}) };
      await new Promise(r => setTimeout(r, 150));
      return el;
    };
    const notice = el => el.shadowRoot.getElementById("novaNotice");
    const shownNotice = el => { const n = notice(el); return n && !n.hidden ? n.textContent.trim() : ""; };

    // A failed save shows the reason on screen, and the notice is announced.
    const failWS = async (m) => {
      if (m.type === "nova/update_config") throw { code: "home_assistant_error", message: "Disk is read only" };
      return hass.callWS(m);
    };
    const S = await open("settings", { callWS: failWS });
    S.shadowRoot.querySelector('.toggle-btn[data-cfg-key="sentinel_enabled"]').click();
    await new Promise(r => setTimeout(r, 80));
    checks.push(["feedback: a failed save shows its reason on screen",
      /Disk is read only/.test(shownNotice(S)) && notice(S).getAttribute("role") === "status"
      && notice(S).classList.contains("error")]);
    S._render();
    checks.push(["feedback: the notice stays up through a redraw", /Disk is read only/.test(shownNotice(S))]);

    // An entity id that does not exist says so instead of doing nothing.
    S._settingsSection = "learning"; S._render();
    const inp = S.shadowRoot.getElementById("newExclEntInput");
    inp.value = "light.not_a_thing";
    S.shadowRoot.getElementById("newExclEntAdd").click();
    await new Promise(r => setTimeout(r, 30));
    checks.push(["feedback: an unknown entity id is reported on screen",
      /light\.not_a_thing/.test(shownNotice(S))]);
    S.remove();

    // Quick Actions say when they ran, and when they failed.
    const D = await open("dashboard");
    D.shadowRoot.querySelector('.mode-chip[data-svc="nova.briefing"]').click();
    await new Promise(r => setTimeout(r, 40));
    const doneText = shownNotice(D);
    D.remove();
    const Dfail = await open("dashboard", { callService: async () => { throw { message: "Service not found" }; } });
    Dfail.shadowRoot.querySelector('.mode-chip[data-svc="nova.briefing"]').click();
    await new Promise(r => setTimeout(r, 40));
    checks.push(["feedback: a quick action says Done, or why it failed",
      /^Done/.test(doneText) && /Service not found/.test(shownNotice(Dfail))]);

    // The blanket shush warning sits above the head, not below Quick Actions.
    const R = Dfail.shadowRoot;
    const banner = R.querySelector(".mute-banner");
    const hero = R.querySelector(".hero");
    checks.push(["feedback: the blanket shush warning is above the head",
      !!banner && !!hero && !!(banner.compareDocumentPosition(hero) & window.Node.DOCUMENT_POSITION_FOLLOWING)]);
    Dfail.remove();

    // Destructive actions ask first. With the question answered No, nothing is sent.
    const sent = [];
    const spyWS = async (m) => { sent.push(m); return hass.callWS(m); };
    const savedConfirm = window.confirm;
    window.confirm = () => false;
    const I = await open("intrusion", { callWS: spyWS });
    I.shadowRoot.querySelector(".new-intr-dismiss").click();
    await new Promise(r => setTimeout(r, 30));
    const M = await open("memory", { callWS: spyWS });
    await new Promise(r => setTimeout(r, 60));
    M.shadowRoot.querySelector(".new-mem-forget")?.click();
    M.shadowRoot.querySelector(".new-rel-remove")?.click();
    await new Promise(r => setTimeout(r, 30));
    window.confirm = savedConfirm;
    checks.push(["safety: Call Off, Forget and Remove link ask first, and No sends nothing",
      !!M.shadowRoot.querySelector(".new-mem-forget") && !!M.shadowRoot.querySelector(".new-rel-remove")
      && !sent.some(m => m.action === "dismiss" || m.type === "nova/forget_knowledge"
        || (m.type === "nova/relation_action" && m.action === "remove"))]);

    // Destructive buttons look it.
    const dangerIn = (root, sels) => sels.filter(s => { const b = root.querySelector(s); return !b || !b.classList.contains("danger"); });
    const missing = [
      ...dangerIn(I.shadowRoot, [".new-intr-dismiss"]),
      ...dangerIn(M.shadowRoot, [".new-mem-forget", ".new-rel-remove"]),
    ];
    // Facts waiting for a yes are in Needs you (9.0.0).
    M._goPlace("needs");
    M._knowledge = { ...(M._knowledge || {}), pending: [{ id: 99, key: "bin day", value: "Monday" }] };
    M._renderPendingFacts();
    missing.push(...dangerIn(M.shadowRoot, [".new-pending-reject"]));
    I.remove(); M.remove();
    const S2 = await open("settings");
    missing.push(...dangerIn(S2.shadowRoot, ["#sceneMemoryClear", ".cred-clear", "#newCamDisableAll", "#fpnReset"]));
    S2.remove();
    checks.push([`safety: destructive buttons are marked as such (${missing.join(", ") || "all"})`, missing.length === 0]);

    // Every console error or warning in the panel also tells the user, or
    // says why it stays quiet (a background refresh).
    const srcDir = path.resolve(__dirname, "..", "frontend", "src", "panel");
    const silent = [];
    for (const file of fs.readdirSync(srcDir).filter(f => f.endsWith(".js"))) {
      fs.readFileSync(path.join(srcDir, file), "utf8").split("\n").forEach((line, i) => {
        if (/console\.(error|warn)\(/.test(line) && !/\/\/ quiet:/.test(line)) silent.push(`${file}:${i + 1}`);
      });
    }
    checks.push([`feedback: no failure is only written to the console (${silent.length}: ${silent.slice(0, 4).join(", ")})`,
      silent.length === 0]);
  }

  // Phone layout and visible labels (8.72.1).
  {
    const css = elNew._css();
    // The rule body for a selector inside any @media block of that kind, and
    // where it sits: a phone rule only wins when it comes after the main rule.
    const mediaRuleAt = (media, sel) => {
      const re = new RegExp(`(?:^|[}\\s])${sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\{([^}]*)\\}`);
      for (let start = css.indexOf(`@media ${media}{`); start >= 0; start = css.indexOf(`@media ${media}{`, start + 1)) {
        let depth = 0, end = start;
        for (let i = css.indexOf("{", start); i < css.length; i++) {
          if (css[i] === "{") depth++;
          else if (css[i] === "}" && --depth === 0) { end = i; break; }
        }
        const m = css.slice(start, end).match(re);
        if (m) return { body: m[1], at: start + m.index };
      }
      return { body: "", at: -1 };
    };
    const mediaRule = (media, sel) => mediaRuleAt(media, sel).body;

    const P = document.createElement("nova-panel");
    document.body.appendChild(P);
    P.hass = { ...hass };
    await new Promise(r => setTimeout(r, 120));
    const R = P.shadowRoot;
    const bar = Array.from(R.querySelector(".topbar").children).map(c => c.classList.contains("brand") ? "brand"
      : c.id === "lockdownControl" ? "lockdown" : c.className);
    checks.push([`layout: Lockdown sits in the top bar beside the name (${bar.join(", ")})`,
      bar.join(",") === "brand,lockdown"]);
    const hero = R.querySelector(".hero"), welcome = R.getElementById("onboardingMount");
    checks.push(["layout: the head comes before the welcome card, so a phone shows it first",
      !!hero && !!welcome && !!(hero.compareDocumentPosition(welcome) & window.Node.DOCUMENT_POSITION_FOLLOWING)]);
    // Activity, Routine alerts (one path since 9.6.0): each pattern has its
    // own row (title, message at full width, small stats) and one Stop or
    // Restart button. Nothing about a second path or switching is left.
    {
      const noon = Date.UTC(2026, 10, 23, 12) / 1000;
      const pat = (key, extra) => ({ pattern_key: key, kind: "anticipation_routine",
        first_ts: noon, last_ts: noon, stopped: false, ask_stop: false,
        example: "Sam, you usually turn the porch light on around now.", ...extra });
      const alerts = { patterns: [
        pat("routine:sam:switch.porch_light|on|18"),
        pat("routine:sam:switch.porch_light|on|19"),
        pat("presence_depart:person.sam:weekday:08:30", { kind: "anticipation_presence", stopped: true,
          example: "You usually leave around 08:30. It's 08:15 now." }),
      ] };
      const realWS = P._hass.callWS;
      P._hass.callWS = async m => (m.type === "nova/convenience_status" ? JSON.parse(JSON.stringify(alerts)) : realWS(m));
      P._uiStrings = { "Stopped by you": "XX stopped", "Routine alerts": "XX routine alerts" };
      const realLang = P._resolveUiLang;
      P._resolveUiLang = () => "en-GB";
      P._logView = "shadow"; P._currentTab = toPlace(P, "logs"); P._render();
      await new Promise(r => setTimeout(r, 60));
      P._shadow = JSON.parse(JSON.stringify(alerts)); P._renderShadow();
      const rows = Array.from(R.querySelectorAll("#shadowPatterns .shadow-row"));
      const kindEl = rows[0]?.querySelector(".shadow-kind"), msgEl = rows[0]?.querySelector(".shadow-msg");
      checks.push([`routine alerts: the view is named Routine alerts (${R.querySelector('.new-logview[data-view="shadow"]')?.textContent.trim()})`,
        R.querySelector('.new-logview[data-view="shadow"]')?.textContent.trim() === "XX routine alerts"]);
      checks.push([`routine alerts: each pattern is its own row (${rows.length} of 3), not a log line grid`,
        rows.length === 3 && !R.querySelector("#shadowPatterns .new-log-entry")]);
      checks.push(["routine alerts: the kind and the message are separate blocks, so they cannot overlap",
        !!kindEl && !!msgEl && !kindEl.contains(msgEl) && !msgEl.contains(kindEl)
        && kindEl.parentElement !== msgEl.parentElement
        && !/grid-template-columns:[^;}]*\d+px/.test((css.match(/\.shadow-row\{([^}]*)\}/) || [])[1] || "")]);
      checks.push(["routine alerts: the buttons never wrap inside",
        /white-space:nowrap/.test((css.match(/\.new-shadow-choice\{([^}]*)\}/) || [])[1] || "")]);
      const choices = rows.map(r => Array.from(r.querySelectorAll(".new-shadow-choice")).map(b => b.getAttribute("data-choice")).join("+"));
      checks.push([`routine alerts: one Stop button per row, Restart once stopped (${choices.join(", ")})`,
        choices.join() === "stop,stop,restart"]);
      const chips = rows.map(r => r.querySelector(".shadow-state")?.textContent.trim() || "");
      checks.push([`routine alerts: only a stopped pattern has a chip, through the translator (${chips.join(", ")})`,
        chips[0] === "" && chips[1] === "" && chips[2] === "XX stopped"]);
      const view = R.getElementById("shadowPatterns")?.closest(".panel")?.textContent || "";
      checks.push(["routine alerts: no second path, comparison or switching is shown",
        !/switch to new|back to current|verdicts agree|shadow|new path/i.test(view) && !R.getElementById("shadowRecent")]);
      const meta = rows.map(r => r.querySelector(".shadow-meta")?.textContent || "");
      checks.push([`routine alerts: the date follows the panel language (${meta[0]})`, (meta[0] || "").includes("23/11/2026")]);
      checks.push([`routine alerts: two routines with the same sentence show their hour (${meta[0]} | ${meta[1]})`,
        rows.length === 3 && meta[0] !== meta[1] && /18/.test(meta[0]) && /19/.test(meta[1])]);
      const phone = mediaRuleAt("(max-width:819px)", ".shadow-row");
      const base = css.search(/\n\s*\.shadow-row\{/);
      const narrow = css.search(/\.wrap\.narrow \.shadow-row\{/);
      checks.push(["phone: routine alert rows stack their buttons under the text, after the main rule",
        base >= 0 && phone.at > base && narrow > base && /flex-direction:column/.test(phone.body)]);
      // Stopping a pattern turns its Stop into Restart; keyboard focus stays on it.
      const sw = rows[0]?.querySelector(".new-shadow-choice");
      sw?.focus();
      P._shadow.patterns[0].stopped = true; P._renderShadow();
      const now = R.activeElement;
      checks.push([`routine alerts: focus stays on a pattern's button after it stops (${now?.getAttribute?.("data-choice")})`,
        !!now && now.getAttribute("data-key") === "routine:sam:switch.porch_light|on|18"
        && now.getAttribute("data-choice") === "restart"]);
      P._resolveUiLang = realLang; P._uiStrings = null; P._hass.callWS = realWS; P._logView = "feed";
    }

    // Every field outside search and chat has a label you can see, not only a
    // hint that disappears when you type.
    const exempt = new Set(["settingsSearch", "chatInput", "newLogSearch", "newDoclibSearch"]);
    const hintOnly = [];
    for (const tab of ["dashboard", "settings", "memory", "energy", "faces", "logs"]) {
      P._currentTab = toPlace(P, tab); P._render();
      await new Promise(r => setTimeout(r, 40));
      R.querySelectorAll("input:not([type=hidden]):not([type=file]), textarea").forEach(el => {
        if (exempt.has(el.id) || el.hidden || el.style.display === "none") return;
        const ph = el.getAttribute("placeholder");
        if (ph && el.getAttribute("aria-label") === ph) hintOnly.push(`${tab}:${el.id || el.className}`);
      });
    }
    checks.push([`labels: no field is named only by its in-box hint (${hintOnly.length}: ${hintOnly.join(", ")})`,
      hintOnly.length === 0]);
    P.remove();
  }

  // The floor plan editor by finger and pen (8.73.0). Stand-ins for the SVG
  // screen maths jsdom lacks: the plan fills a 520 by 400 pixel box and
  // follows the current view, so a zoom or pan changes what is under a finger.
  {
    const SVGp = window.SVGSVGElement.prototype, Ep = window.Element.prototype;
    const real = { pt: SVGp.createSVGPoint, ctm: SVGp.getScreenCTM, box: Ep.getBoundingClientRect, cap: Ep.setPointerCapture };
    const held = [];
    SVGp.createSVGPoint = function () {
      const el = this;
      return { x: 0, y: 0, matrixTransform() {
        const [vx, vy, vw, vh] = el.getAttribute("viewBox").split(" ").map(Number);
        return { x: vx + this.x * vw / 520, y: vy + this.y * vh / 400 };
      } };
    };
    SVGp.getScreenCTM = function () { return { a: 520 / this.getAttribute("viewBox").split(" ").map(Number)[2], inverse() { return {}; } }; };
    Ep.getBoundingClientRect = function () { return { left: 0, top: 0, width: 520, height: 400, right: 520, bottom: 400 }; };
    Ep.setPointerCapture = function (id) { held.push(id); };
    const sent = [];
    const P = document.createElement("nova-panel");
    P._currentTab = "setup";
    // The editor's own Settings group is open, as after a person picks it:
    // a hidden section can't take focus (jsdom 30+ follows browsers).
    P._settingsSection = window.customElements.get("nova-panel").SETTINGS_CARDS
      .find(c => c.id === "floor_plan_editor").group;
    document.body.appendChild(P);
    P.hass = { ...hass, callWS: async (m) => { sent.push(m); return hass.callWS(m); } };
    await new Promise(r => setTimeout(r, 150));
    // This panel edits its own copy of the panel data, never the shared
    // fake data later checks are given.
    P._liveData = structuredClone(P._liveData);
    const fresh = () => {
      P._liveData.config = { floor_plan_units: "imperial" };
      P._editingPlan = { tf: { label: "Test Floor", viewBox: "0 0 260 200", rooms: [{ name: "Den", x: 20, y: 20, w: 60, h: 40, type: "room" },
        { name: "Yard", x: 100, y: 140, w: 60, h: 40, type: "outdoor", points: [[100, 140], [160, 140], [160, 180], [100, 180]] }] } };
      P._editingCameras = { tf: [{ x: 150, y: 40, angle: 0, fov: 90, range: 80 }] };
      P._editingEntities = { tf: [{ e: "light.kitchen", x: 40, y: 120 }] };
      P._editingElements = { tf: [{ id: "e1", type: "door", kind: "interior", room: "Den", wall: "left", pos: 0.5, w: 16, entity: "" }] };
      P._editingProperty = [];
      P._fpDirty = false; P._fpSel = null;
      P._editorFloor = "tf"; P._editVB = null;
      P._rerenderFloorPlanCard();
    };
    fresh();
    const R = P.shadowRoot;
    const q = sel => R.querySelector(sel);
    const svg = () => R.getElementById("fpnSvg");
    const ptr = (el, type, x, y, id = 1, kind = "touch", button = 0) => {
      const ev = new window.PointerEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, button, pointerId: id, pointerType: kind, isPrimary: id === 1 });
      el.dispatchEvent(ev);
      return ev;
    };
    const touchmove = touches => {
      const ev = new window.Event("touchmove", { bubbles: true, cancelable: true });
      Object.defineProperty(ev, "touches", { value: Array.from({ length: touches }) });
      svg().dispatchEvent(ev);
      return ev.defaultPrevented;
    };
    const wait = (ms = 30) => new Promise(r => setTimeout(r, ms));
    const cam = () => P._editingCameras.tf[0];

    ptr(svg(), "pointerdown", 100, 100);
    ptr(svg(), "pointermove", 150, 60);
    const freeScroll = !touchmove(1);
    ptr(svg(), "pointerup", 150, 60);
    checks.push(["floor plan: a finger on empty space leaves the plan alone, so the page still scrolls",
      P._editVB === null && freeScroll]);

    held.length = 0;
    ptr(q(".fpn-cam-dot"), "pointerdown", 0, 0);
    ptr(svg(), "pointermove", 20, 10);
    const noScroll = touchmove(1);
    ptr(svg(), "pointerup", 20, 10);
    await wait();
    checks.push(["floor plan: a finger drags a camera, holds on past the edge, and the page does not scroll meanwhile",
      cam().x === 160 && cam().y === 45 && held.includes(1) && noScroll]);

    fresh();
    ptr(q(".fpn-cam-dot"), "pointerdown", 0, 0, 1);
    ptr(svg(), "pointermove", 10, 0, 1);
    ptr(svg(), "pointerdown", 200, 0, 2);
    ptr(svg(), "pointermove", 60, 0, 1);
    ptr(svg(), "pointerup", 60, 0, 1); ptr(svg(), "pointerup", 200, 0, 2);
    await wait();
    checks.push(["floor plan: a second finger stops a drag instead of flinging the item", cam().x === 155]);

    fresh();
    ptr(svg(), "pointerdown", 100, 100, 1);
    ptr(svg(), "pointerdown", 200, 100, 2);
    ptr(svg(), "pointermove", 300, 100, 2);
    const zoomed = P._editVB && { ...P._editVB };
    const pinchBlocks = touchmove(2);
    ptr(svg(), "pointermove", 140, 100, 1);
    ptr(svg(), "pointermove", 340, 100, 2);
    const panned = P._editVB && { ...P._editVB };
    ptr(svg(), "pointerup", 140, 100, 1); ptr(svg(), "pointerup", 340, 100, 2);
    // The plan point first under the fingers' middle, (75, 50), stays under it.
    const r3 = v => v && [v.x, v.y, v.w, v.h].map(n => Math.round(n * 1000) / 1000).join(" ");
    checks.push([`floor plan: two fingers pinch to zoom and move to pan (${r3(zoomed)} → ${r3(panned)})`,
      r3(zoomed) === "25 25 130 100" && pinchBlocks && r3(panned) === "15 25 130 100"
      && svg().getAttribute("viewBox") === `${panned.x} ${panned.y} ${panned.w} ${panned.h}`]);

    fresh();
    const moreInfo = [];
    const onMore = ev => moreInfo.push(ev.detail.entityId);
    P.addEventListener("hass-more-info", onMore);
    const svgBefore = svg();
    ptr(q(".fpn-drag-room .fpn-drag-rect"), "pointerdown", 0, 0, 1, "mouse");
    ptr(svg(), "pointermove", 2, 1, 1, "mouse");
    ptr(svg(), "pointerup", 2, 1, 1, "mouse");
    ptr(q(".fpn-ent"), "pointerdown", 0, 0);
    ptr(svg(), "pointermove", 5, -4);
    ptr(svg(), "pointerup", 5, -4);
    await wait();
    const den = P._editingPlan.tf.rooms[0], pinNow = P._editingEntities.tf[0];
    P.removeEventListener("hass-more-info", onMore);
    checks.push(["floor plan: a press that barely moves is a tap: nothing shifts, and a pin opens its controls",
      den.x === 20 && den.y === 20 && !!svgBefore && pinNow.x === 40 && pinNow.y === 120
      && moreInfo.join() === "light.kitchen" && !P._fpDirty]);

    fresh();
    const zin = q("#fpnZoomIn"), zout = q("#fpnZoomOut");
    const hitAtFit = svg().style.getPropertyValue("--fpn-hit");
    zin?.click();
    const inView = P._editVB && { ...P._editVB };
    const hitZoomed = svg().style.getPropertyValue("--fpn-hit");
    q("#fpnZoomOut")?.click();
    const outView = P._editVB && { ...P._editVB };
    checks.push([`floor plan: + and − buttons zoom about the middle (${JSON.stringify(inView)}, ${JSON.stringify(outView)})`,
      !!zin && !!zout && zin.getAttribute("aria-label") === "Zoom in" && zout.getAttribute("aria-label") === "Zoom out"
      && !!inView && inView.w === 195 && inView.x + inView.w / 2 === 130 && inView.y + inView.h / 2 === 100
      && !!outView && Math.round(outView.w) === 260 && Math.round(outView.x) === 0]);
    // 44 screen pixels in plan units: 22 at 2 px per unit, 16.5 once zoomed in.
    for (let i = 0; i < 12; i++) q("#fpnZoomIn").click();
    const deep = { ...P._editVB };
    for (let i = 0; i < 40; i++) q("#fpnZoomOut").click();
    const far = { ...P._editVB };
    const shape = v => Math.round(v.w / v.h * 1000) / 1000;
    checks.push([`floor plan: zoom stops at its limits without squashing the plan (${shape(deep)}, ${shape(far)})`,
      shape(deep) === 1.3 && shape(far) === 1.3 && Math.round(deep.w) === 60 && Math.round(far.w) === 8000]);
    checks.push([`floor plan: the grab area stays 44 screen pixels at any zoom (${hitAtFit} → ${hitZoomed})`,
      hitAtFit === "22px" && hitZoomed === "16.5px"]);

    fresh();
    const savedConfirm = window.confirm;
    const asked = [];
    window.confirm = (m) => { asked.push(m); return false; };
    sent.length = 0;
    q("#fpnReset").click();
    await wait();
    const resetRefused = !sent.some(m => m.key === "floor_plan_rooms");
    window.confirm = () => true;
    q("#fpnReset").click();
    await wait();
    window.confirm = savedConfirm;
    checks.push(["floor plan: Reset Default asks first, and No keeps the saved plan",
      asked.length === 1 && /default/i.test(asked[0]) && resetRefused && sent.some(m => m.key === "floor_plan_rooms" && m.value === "")]);

    fresh();
    const unsaved = () => { const n = q("#fpnUnsaved"); return !!n && !n.hidden; };
    const cleanAtStart = !!q("#fpnUnsaved") && !unsaved();
    ptr(q(".fpn-cam-dot"), "pointerdown", 0, 0, 1, "mouse");
    ptr(svg(), "pointermove", 30, 0, 1, "mouse");
    ptr(svg(), "pointerup", 30, 0, 1, "mouse");
    await wait();
    const afterDrag = unsaved();
    q("#fpnSave").click();
    await wait();
    const note = R.getElementById("novaNotice");
    const afterSave = !unsaved() && !!note && !note.hidden && note.textContent.trim() === "Saved.";
    q("#fpnCamAdd").click();
    checks.push(["floor plan: an edit shows Unsaved changes until Save, and Save says Saved.",
      cleanAtStart && afterDrag && afterSave && unsaved()]);

    const hint = q(".fpn-hint-mouse")?.textContent || "", touchHint = q(".fpn-hint-touch")?.textContent || "";
    checks.push(["floor plan: the hints match what the editor does, for a mouse and for a finger",
      !/double-click/.test(hint) && /edge to add a corner/.test(hint) && /\+ and −/.test(hint)
      && /pinch/i.test(touchHint) && /two fingers/i.test(touchHint)]);

    const css = P._css();
    const coarse = [];
    for (let at = css.indexOf("@media (pointer:coarse){"); at >= 0; at = css.indexOf("@media (pointer:coarse){", at + 1)) {
      let depth = 0;
      for (let i = css.indexOf("{", at); i < css.length; i++) {
        if (css[i] === "{") depth++;
        else if (css[i] === "}" && --depth === 0) { coarse.push(css.slice(at, i)); break; }
      }
    }
    const coarseCss = coarse.join("\n");
    const rule = (text, sel) => (text.match(new RegExp(`(?:^|[}\\s,])${sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}[^{]*\\{([^}]*)\\}`)) || [])[1] || "";
    const handles = [".fpn-zone-vtx", ".fpn-prop-vtx", ".fpn-zone-mid", ".fpn-prop-mid", ".fpn-cam-dot", ".fpn-ent-dot", ".fpn-resize-handle"];
    // Not vector-effect:non-scaling-stroke: Chrome then only catches the outer ring.
    const small = handles.filter(h => !/stroke-width:var\(--fpn-hit/.test(rule(coarseCss, h)) || /vector-effect/.test(rule(coarseCss, h)));
    checks.push([`floor plan: on a touch screen every handle has a wide see-through grab area (${small.join(", ") || "all"})`,
      small.length === 0 && /touch-action:pan-x pan-y/.test(rule(css, ".fpn-svg"))
      && /display:none/.test(rule(coarseCss, ".fpn-hint-mouse")) && /display:none/.test(rule(css, ".fpn-hint-touch"))]);

    // Without dragging, and by keyboard (8.73.1).
    const tap = (el, kind = "mouse") => { ptr(el, "pointerdown", 0, 0, 1, kind); ptr(svg(), "pointerup", 0, 0, 1, kind); };
    const bar = () => R.getElementById("fpnSelBar");
    const barBtn = sel => bar()?.querySelector(sel);
    const rooms = () => P._editingPlan.tf.rooms;
    const key = (el, k, mods = {}) => el?.dispatchEvent(new window.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...mods }));

    fresh();
    const idleText = bar()?.textContent || "";
    tap(q(".fpn-drag-room .fpn-drag-rect"));
    await wait();
    const moves = ["left", "right", "up", "down"].map(d => barBtn(`[data-fpn-move="${d}"]`)?.getAttribute("aria-label"));
    checks.push([`floor plan: a tap selects an item, and a bar names it with ways to move, resize and delete it (${moves.join(", ")})`,
      /without dragging/.test(idleText) && P._fpSel?.kind === "room" && P._fpSel.i === 0
      && /Den/.test(bar().textContent) && moves.join() === "Move left,Move right,Move up,Move down"
      && ["wider", "narrower", "taller", "shorter"].every(d => !!barBtn(`[data-fpn-size="${d}"]`))
      && !!barBtn("#fpnSelDelete")?.classList.contains("danger") && !!q(".fpn-sel-ring")
      && q('.fpn-drag-room[data-idx="0"]').getAttribute("aria-pressed") === "true"]);

    barBtn('[data-fpn-move="right"]')?.click(); barBtn('[data-fpn-move="down"]')?.click();
    barBtn('[data-fpn-size="wider"]')?.click(); barBtn('[data-fpn-size="taller"]')?.click();
    barBtn('[data-fpn-size="taller"]')?.click(); barBtn('[data-fpn-size="shorter"]')?.click();
    const d0 = rooms()[0];
    checks.push([`floor plan: the bar moves and resizes a room in one-foot steps (${d0.x},${d0.y} ${d0.w}×${d0.h})`,
      d0.x === 25 && d0.y === 25 && d0.w === 65 && d0.h === 45 && !R.getElementById("fpnUnsaved").hidden]);

    fresh();
    tap(q(".fpn-cam-dot")); await wait(); barBtn('[data-fpn-move="left"]')?.click();
    tap(q(".fpn-ent"), "touch"); await wait(); barBtn('[data-fpn-move="up"]')?.click();
    tap(q(".fpn-zone-path")); await wait(); barBtn('[data-fpn-move="right"]')?.click();
    tap(q('.fpn-zone-vtx[data-vtx="0"]')); await wait(); barBtn('[data-fpn-move="down"]')?.click();
    const yard = rooms()[1];
    checks.push([`floor plan: the bar moves a camera, a pin, a zone and one corner (${JSON.stringify(yard.points)})`,
      cam().x === 145 && P._editingEntities.tf[0].y === 115
      && JSON.stringify(yard.points) === "[[105,145],[165,140],[165,180],[105,180]]" && yard.x === 105]);

    fresh();
    const savedConfirm2 = window.confirm;
    window.confirm = () => false;
    tap(q(".fpn-cam-dot")); await wait(); barBtn("#fpnSelDelete")?.click();
    const keptOnNo = P._editingCameras.tf.length === 1;
    window.confirm = () => true;
    barBtn("#fpnSelDelete")?.click(); await wait();
    const camGone = P._editingCameras.tf.length === 0 && P._fpSel === null && /without dragging/.test(bar().textContent);
    tap(q('.fpn-zone-vtx[data-vtx="1"]')); await wait(); barBtn("#fpnSelDelete")?.click(); await wait();
    tap(q('.fpn-zone-vtx[data-vtx="0"]')); await wait();
    const lastThree = rooms()[1].points.length === 3 && !!barBtn("#fpnSelDelete")?.disabled;
    window.confirm = savedConfirm2;
    checks.push(["floor plan: Delete in the bar asks first, and a shape keeps at least three corners",
      keptOnNo && camGone && lastThree]);

    fresh();
    const denG = () => q('.fpn-drag-room[data-idx="0"]');
    const tabStops = [denG(), q('.fpn-zone[data-zone-idx="1"]'), q(".fpn-cam"), q(".fpn-ent")];
    const named = tabStops.map(g => g && g.getAttribute("tabindex") === "0" && g.getAttribute("role") === "button" && g.getAttribute("aria-label"));
    denG().focus();
    await wait();
    const focusSelects = P._fpSel?.kind === "room" && P._fpSel.i === 0;
    key(denG(), "ArrowRight"); key(R.activeElement, "ArrowDown", { shiftKey: true }); key(R.activeElement, "ArrowRight", { altKey: true });
    await wait();
    const kept = R.activeElement === denG();
    const kd = rooms()[0];
    const moreInfo2 = [];
    const onMore2 = ev => moreInfo2.push(ev.detail.entityId);
    P.addEventListener("hass-more-info", onMore2);
    q(".fpn-ent").focus?.(); key(q(".fpn-ent"), "Enter");
    P.removeEventListener("hass-more-info", onMore2);
    window.confirm = () => true;
    q(".fpn-cam")?.focus?.(); key(q(".fpn-cam"), "Delete"); await wait();
    window.confirm = savedConfirm2;
    key(denG(), "Escape"); await wait();
    // The plan itself is not a tab stop (Chrome would make it one, as it can
    // scroll), so Tab goes straight to the first room.
    checks.push([`floor plan: by keyboard, items are named tab stops; arrows move, Shift moves further, Alt resizes, Enter opens a pin, Delete removes (${named.join(", ")}; ${kd.x},${kd.y} ${kd.w})`,
      named.join() === "Den,Yard,CAM 1,kitchen" && svg().getAttribute("tabindex") === "-1" && focusSelects && kd.x === 25 && kd.y === 45 && kd.w === 65 && kept
      && moreInfo2.join() === "light.kitchen" && P._editingCameras.tf.length === 0 && P._fpSel === null]);

    fresh();
    const nameOf = i => q(`.fpn-room-name[data-ri="${i}"]`);
    const label = nameOf(0)?.closest("label.field")?.querySelector("span")?.textContent;
    const types = Array.from(q('.fpn-room-type[data-ri="0"]')?.options || []).map(o => o.value).join();
    const setField = (el, v) => { el.value = v; el.dispatchEvent(new window.Event("change", { bubbles: true })); };
    if (nameOf(0)) setField(nameOf(0), "Study");
    if (q('.fpn-room-type[data-ri="0"]')) setField(q('.fpn-room-type[data-ri="0"]'), "bath");
    if (nameOf(0)) setField(nameOf(0), "  ");
    const zoneRow = q('.fpn-room-row[data-ri="1"]');
    window.confirm = () => true;
    q('.fpn-room-del[data-ri="1"]')?.click();
    window.confirm = savedConfirm2;
    checks.push([`floor plan: a Rooms list renames, retypes and removes rooms, and a door on a renamed room follows it (${types})`,
      label === "Name" && types === "room,bath,stairs,door" && rooms()[0].name === "Study" && rooms()[0].type === "bath"
      && P._editingElements.tf[0].room === "Study" && !!zoneRow && !zoneRow.querySelector(".fpn-room-type")
      && /Outdoor zone/.test(zoneRow.textContent) && rooms().length === 1
      && q('.fpn-room-del[data-ri="0"]')?.getAttribute("aria-label") === "Delete Study"]);

    fresh();
    const savedPrompt = window.prompt;
    let prompted = 0;
    window.prompt = () => { prompted++; return "Asked"; };
    q("#fpnAddRoom").click();
    const added = rooms()[2], focusedName = R.activeElement;
    q("#fpnAddZone").click();
    window.prompt = savedPrompt;
    checks.push([`floor plan: Add Room and Outdoor Zone ask no pop-up questions, and the new name is ready to type over (${added?.name}, ${rooms()[3]?.name})`,
      prompted === 0 && added?.name === "Room 2" && added.type === "room" && rooms()[3]?.name === "Zone 2" && rooms()[3].type === "outdoor"
      && !!focusedName && focusedName.classList.contains("fpn-room-name")]);

    SVGp.createSVGPoint = real.pt; SVGp.getScreenCTM = real.ctm; Ep.getBoundingClientRect = real.box; Ep.setPointerCapture = real.cap;
    P.remove();
  }

  // Themes (8.74.0): every colour comes from the theme table in themes.js.
  // 8.78.0: Oriel's dark themes, each built from two seeds (a base and an
  // accent) by the same rules as Oriel: glass over a lit page, neutral text,
  // the accent only where it means something, fixed data colours.
  {
    const NP = window.customElements.get("nova-panel");
    const THEMES = NP.THEMES || {}, SHARED = NP.THEME_SHARED || {};
    const keys = Object.keys(THEMES);
    // 8.80.0: and Oriel's light themes, with Oriel's Classic.
    const ORIEL = { deep_teal: ["dark", "#03313A", "#8FFFE0"], midnight_signal: ["dark", "#0B132B", "#39FF88"], plum_dusk: ["dark", "#1A0B2E", "#FFB7A5"],
      cocoa_bark: ["dark", "#382A28", "#C1A094"], forest_mint: ["dark", "#18251D", "#B7FF72"], slate_harbour: ["dark", "#11212D", "#9BA8AB"],
      classic: ["light", "#A99A8C", "#B9DC8A"], violet_mist: ["light", "#F0F2F5", "#7A35FF"], berry_sky: ["light", "#E0F2FE", "#C2185B"],
      quantum_ice: ["light", "#DFF7FF", "#2457FF"], pine_mist: ["light", "#DAF1DE", "#235347"], ember: ["light", "#FFFCF4", "#FF6115"] };
    checks.push([`themes: Oriel's dark and light themes, with Deep Teal first and the default (${keys.join(", ")})`,
      keys.join() === Object.keys(ORIEL).join() && NP.THEME_DEFAULT === "deep_teal"
      && keys.every(k => THEMES[k].style === ORIEL[k][0] && THEMES[k].base === ORIEL[k][1] && THEMES[k].accent === ORIEL[k][2])]);

    const hexRgb = h => h.replace("#", "").match(/../g).map(x => parseInt(x, 16));
    const spread = h => { const c = hexRgb(h); return Math.max(...c) - Math.min(...c); };
    const tok = k => (THEMES[k] || {}).tokens || {};
    checks.push([`themes: text is neutral, not the accent (${keys.map(k => `${k} ${tok(k).ink}`).join(", ")})`,
      keys.length === 12 && keys.every(k => spread(tok(k).ink || "#00ff00") <= 24 && tok(k).ink !== tok(k).gold
        && tok(k).ember?.toLowerCase() === THEMES[k].accent.toLowerCase())]);
    checks.push(["themes: solar and home keep their colours in every theme; the battery takes the accent",
      keys.length === 12 && new Set(keys.map(k => tok(k)["c-solar"])).size === 1 && new Set(keys.map(k => tok(k)["c-house"])).size === 1
      && keys.every(k => tok(k)["c-battery"]?.toLowerCase() === THEMES[k].accent.toLowerCase())]);

    // Every theme's text and status colours reach 4.5:1 where they are drawn.
    const lum = h => { const c = h.replace("#", "").match(/../g).map(x => parseInt(x, 16) / 255).map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
      return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
    const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => m - n); return (y + 0.05) / (x + 0.05); };
    const low = [];
    for (const [name, th] of Object.entries(THEMES)) {
      const t = th.tokens || {};
      const pairs = [["ink", "surface-2"], ["ink-dim", "surface-2"], ["ink-faint", "surface-2"], ["gold", "surface"], ["warn", "surface"],
        ["good", "surface"], ["good-ink", "surface"], ["bad", "surface"], ["bad-ink", "surface"], ["info", "surface"],
        ["on-accent", "ember"], ["alarm-ink", "alarm-bg"], ["on-dark", "black"], ["on-dark", "dark-a"]];
      for (const [fg, bg] of pairs) if (!t[fg] || !t[bg] || ratio(t[fg], t[bg]) < 4.5) low.push(`${name} ${fg}`);
      // The log colours are text too; light themes darken them (8.80.0).
      const logs = Object.keys(t).filter(k => k.startsWith("log-"));
      if (logs.length < 15 || Object.keys(SHARED).some(k => k.startsWith("log-"))) low.push(`${name} log colours`);
      for (const k of logs) if (ratio(t[k], t.surface) < 4.5 || ratio(t[k], t["surface-2"]) < 4.5) low.push(`${name} ${k}`);
    }
    checks.push([`themes: text and status colours reach 4.5:1 in every theme (${low.slice(0, 6).join(", ") || "all"})`, keys.length === 12 && low.length === 0]);
    // A light theme has white glass and dark text; a dark one the other way round.
    checks.push(["themes: light themes have white glass and dark text, dark themes light text",
      keys.length === 12 && keys.every(k => THEMES[k].style === "light"
        ? lum(tok(k).ink) < 0.05 && tok(k).glass === "#ffffff" && lum(tok(k).surface) > 0.3
        : lum(tok(k).ink) > 0.7)]);

    // The Needs you badge number is read on its red in every theme (9.0.0 review).
    {
      const cssB = document.createElement("nova-panel")._css();
      const rule = (cssB.match(/\.nav-badge\{[^}]*\}/) || [""])[0];
      const fg = (rule.match(/[;{]color:var\(--([a-z0-9-]+)\)/) || [])[1];
      const bg = (rule.match(/background:var\(--([a-z0-9-]+)\)/) || [])[1];
      const poor = keys.filter(k => !fg || !bg || !tok(k)[fg] || !tok(k)[bg] || ratio(tok(k)[fg], tok(k)[bg]) < 4.5)
        .map(k => `${k} ${fg && bg && tok(k)[fg] && tok(k)[bg] ? ratio(tok(k)[fg], tok(k)[bg]).toFixed(2) : "?"}`);
      checks.push([`badge: the count reaches 4.5:1 on its red in every theme (${fg} on ${bg}; ${poor.join(", ") || "all"})`,
        keys.length === 12 && poor.length === 0]);
    }
    // Glass over a lit page, with shadows; the greeting is not painted in the accent.
    {
      const P0 = document.createElement("nova-panel");
      const css0 = P0._css ? P0._css() : "";
      checks.push(["themes: cards are glass over a lit page, with shadows, and the greeting is not in the accent",
        /\.wrap\{[^}]*background:var\(--page\)/.test(css0)
        && /\.panel\{[^}]*background:linear-gradient\(180deg,color-mix\(in srgb,var\(--glass\)/.test(css0)
        && /\.panel\{[^}]*box-shadow:[^}]*var\(--shadow\)/.test(css0)
        && /\.hero\{[^}]*var\(--glass\)/.test(css0)
        && !/\.hero-word[^{]*\{[^}]*var\(--gold\)/.test(css0)
        && /\.orbit-tile\[data-orbit="energy"\]\{[^}]*var\(--black\)/.test(css0)]);
    }

    // No colour is written anywhere else in the panel.
    const srcDir = path.resolve(__dirname, "..", "frontend", "src", "panel");
    const literal = /#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8}|[0-9a-fA-F]{3})(?![\w-])|rgba?\(\s*\d|hsla?\(\s*\d/;
    const stray = [];
    for (const file of fs.readdirSync(srcDir).filter(f => f.endsWith(".js") && f !== "themes.js")) {
      fs.readFileSync(path.join(srcDir, file), "utf8").split("\n").forEach((line, i) => {
        if (literal.test(line) && !/\/\/ colour-ok:/.test(line)) stray.push(`${file}:${i + 1}`);
      });
    }
    checks.push([`themes: no colour is written outside themes.js (${stray.length}: ${stray.slice(0, 5).join(", ")})`, stray.length === 0]);

    // Picking a theme in Settings saves it and recolours the panel and the head.
    const sent = [];
    const T = document.createElement("nova-panel");
    T._currentTab = "setup";
    document.body.appendChild(T);
    T.hass = { ...hass, callWS: async (m) => { sent.push(m); if (m.type === "nova/update_config" && m.key === "ui_theme") T._liveData.config.ui_theme = m.value; return hass.callWS(m); } };
    await new Promise(r => setTimeout(r, 150));
    const styleText = () => T.shadowRoot.querySelector("style")?.textContent || "";
    const startsTeal = styleText().includes(`--bg:${THEMES.deep_teal?.tokens?.bg}`);
    const pick = T.shadowRoot.getElementById("uiTheme");
    const options = Array.from(pick?.options || []).map(o => o.value).join();
    if (pick) { pick.value = "plum_dusk"; pick.dispatchEvent(new window.Event("change", { bubbles: true })); }
    await new Promise(r => setTimeout(r, 80));
    const plumMain = hexRgb("#FFB7A5").map(v => +(v / 255).toFixed(3)).join();
    checks.push([`themes: Settings has a theme picker that saves and recolours at once (${options})`,
      startsTeal && options === Object.keys(ORIEL).join()
      && sent.some(m => m.key === "ui_theme" && m.value === "plum_dusk")
      && styleText().includes(`--bg:${THEMES.plum_dusk?.tokens?.bg}`) && T._theme().head.main.join() === plumMain
      && pick.closest(".cfg-row")?.querySelector("label")?.textContent.trim() === "Theme"]);
    // A theme saved before 8.78.0 that no longer exists falls back to Deep Teal.
    T._liveData.config.ui_theme = "twilight_denim";
    checks.push(["themes: a removed theme falls back to Deep Teal", T._themeKey() === "deep_teal"]);
    T.remove();
  }

  // One font, one size scale, three corner sizes (8.75.0).
  {
    const srcDir = path.resolve(__dirname, "..", "frontend", "src", "panel");
    const files = fs.readdirSync(srcDir).filter(f => f.endsWith(".js"));
    const offScale = [], offCorner = [], monoUse = [];
    for (const file of files) {
      fs.readFileSync(path.join(srcDir, file), "utf8").split("\n").forEach((line, i) => {
        for (const m of line.matchAll(/font-size:\s*([^;}"'`]+)/g)) {
          if (!/^(var\(--t-[a-z]+\)|clamp\()/.test(m[1].trim())) offScale.push(`${file}:${i + 1} ${m[1].trim()}`);
        }
        for (const m of line.matchAll(/border-radius:\s*([^;}"'`]+)/g)) {
          if (!/^(var\(--r-(ctl|tile|card)\)|50%|999px|0)$/.test(m[1].trim())) offCorner.push(`${file}:${i + 1} ${m[1].trim()}`);
        }
        if (/var\(--font-mono\)/.test(line) && !/new-sug-yaml|--font-mono:/.test(line)) monoUse.push(`${file}:${i + 1}`);
      });
    }
    checks.push([`type: every font size is on the scale 12/14/16/20/24/32/48 (${offScale.length}: ${offScale.slice(0, 4).join(", ")})`, offScale.length === 0]);
    checks.push([`type: every corner is one of three sizes (${offCorner.length}: ${offCorner.slice(0, 4).join(", ")})`, offCorner.length === 0]);
    checks.push([`type: monospace only for code blocks (${monoUse.length}: ${monoUse.slice(0, 4).join(", ")})`, monoUse.length === 0]);

    const css = elNew._css();
    const host = (css.match(/:host\{([^}]*)\}/) || [])[1] || "";
    const scale = ["cap:12px", "sm:14px", "body:16px", "title:20px", "h:24px", "fig:32px", "hero:48px"].every(s => host.includes(`--t-${s.replace(":", ":")}`));
    const corners = ["ctl:8px", "tile:12px", "card:16px"].every(s => host.includes(`--r-${s}`));
    // The fonts come from Nova itself (9.9.0): the panel asks no other site
    // for anything, so opening it tells no one when or from where.
    const fontLink = document.getElementById("nova-new-fonts");
    const offSite = [...document.head.querySelectorAll("link[href]")]
      .map(l => l.getAttribute("href")).filter(h => /^(https?:)?\/\//i.test(h));
    checks.push([`fonts: loaded from Nova's own files, never another site (${offSite.join(", ")})`,
      !!fontLink && fontLink.getAttribute("href") === "/nova_panel_static/fonts/fonts.css" && offSite.length === 0]);
    const fontCss = fs.readFileSync(path.join(__dirname, "..", "custom_components", "nova", "frontend", "fonts", "fonts.css"), "utf8");
    checks.push([`type: one font, Plus Jakarta Sans, with the scale and corners defined once`,
      scale && corners && /--font-body:'Plus Jakarta Sans'/.test(host) && /--font-display:'Plus Jakarta Sans'/.test(host)
      && /font-family: 'Plus Jakarta Sans'/.test(fontCss) && !/Fraunces|Manrope/.test(fontCss)]);
    const chip = (css.match(/(?:^|\n)\s*\.mode-chip\{([^}]*)\}/) || [])[1] || "";
    checks.push(["type: buttons are in normal case, not capitals", !!chip && !/uppercase/.test(chip)]);
    // Mode names are lower-case values: they start with a capital. The
    // energy level chips are names ("Advisory"), left as written.
    const named = (css.match(/\.mode-chip\[data-mode\]\{([^}]*)\}/) || [])[1] || "";
    checks.push(["type: mode chips start with a capital, energy level chips are left as written",
      /text-transform:capitalize/.test(named) && !/\.mode-chip\[data-agency\][^{]*\{[^}]*capitalize/.test(css)]);
  }

  // Button labels are written in normal case (8.75.1). Short status badges,
  // ON and OFF, and the log codes in the filter row stay in capitals.
  {
    const NP = window.customElements.get("nova-panel");
    const codes = new Set(["ON", "OFF", ...NP.LOG_FILTERS.map(f => f.toUpperCase())]);
    const B = document.createElement("nova-panel");
    document.body.appendChild(B);
    B.hass = { ...hass };
    await new Promise(r => setTimeout(r, 150));
    const shouting = new Set();
    for (const tab of ["dashboard", "intrusion", "chat", "faces", "suggestions", "settings", "logs", "diagnostics", "memory", "energy"]) {
      B._currentTab = toPlace(B, tab); B._render();
      await new Promise(r => setTimeout(r, 60));
      if (tab === "logs") for (const v of ["decisions", "actions", "spoken_history", "shadow"]) {
        B.shadowRoot.querySelector(`.new-logview[data-view="${v}"]`)?.click();
        await new Promise(r => setTimeout(r, 40));
        B.shadowRoot.querySelectorAll("button, .mode-chip").forEach(collect);
      }
      B.shadowRoot.querySelectorAll("button, .mode-chip").forEach(collect);
    }
    function collect(b) {
      const words = b.textContent.replace(/[^\p{L}\s'’()]/gu, " ").replace(/\s+/g, " ").trim();
      if (words.replace(/[^A-Z]/g, "").length >= 2 && words === words.toUpperCase() && !codes.has(words)) shouting.add(words);
    }
    B.remove();
    checks.push([`labels: buttons are written in normal case (${shouting.size}: ${[...shouting].slice(0, 8).join(", ")})`, shouting.size === 0]);
    // The same rule in the source, for buttons only some states draw.
    const srcDir = path.resolve(__dirname, "..", "frontend", "src", "panel");
    const loud = [];
    for (const file of fs.readdirSync(srcDir).filter(f => f.endsWith(".js"))) {
      fs.readFileSync(path.join(srcDir, file), "utf8").split("\n").forEach((line, i) => {
        for (const m of line.matchAll(/<button[^>]*>\s*([^<$]*?)\s*<\/button>/g)) {
          const words = m[1].replace(/[^\p{L}\s'’()]/gu, " ").replace(/\s+/g, " ").trim();
          if (words.replace(/[^A-Z]/g, "").length >= 2 && words === words.toUpperCase() && !codes.has(words)) loud.push(`${file}:${i + 1} ${words}`);
        }
      });
    }
    checks.push([`labels: no button in the source is written in capitals (${loud.length}: ${loud.slice(0, 4).join(", ")})`, loud.length === 0]);
  }

  // The Command Center orbit (8.76.0): the head in the middle with arcs
  // behind it, five live cards round it, pop-up cards beside it that settle
  // into their card, and Nova's latest line under the greeting.
  {
    // A home of its own: no other locks, people or weather than these.
    const states = {
      ...Object.fromEntries(Object.entries(hass.states).filter(([k]) => !/^(lock|person|weather)\./.test(k))),
      "person.sam": { state: "home", attributes: { friendly_name: "Sam" } },
      "person.ada": { state: "not_home", attributes: { friendly_name: "Ada" } },
      "lock.front": { state: "locked", attributes: {} },
      "lock.back": { state: "unlocked", attributes: {} },
      "weather.home": { state: "rainy", attributes: { temperature: 9, temperature_unit: "°C" } },
    };
    const O = document.createElement("nova-panel");
    O._currentTab = "home";
    O._presentFirstMs = 60000;   // no rotation card while this block runs
    document.body.appendChild(O);
    O.hass = { ...hass, states, callWS: async (m) => {
      if (m.type === "nova/energy_flow") return m.action === "status" ? { solar: { w: 640 }, battery: { pct: 82 } } : { solar_kwh: 3.2 };
      return hass.callWS(m);
    } };
    await new Promise(r => setTimeout(r, 200));
    const R = O.shadowRoot;
    O._liveData.areas = [{ name: "Kitchen", temp: "21.4°C", humidity: "45" }];
    O._activityData = [{ ts: "23:02", tag: "OBS", msg: "motion in kitchen" }];
    O._renderData();
    await O._orbitRefresh?.(true);
    const tile = k => R.querySelector(`.orbit-tile[data-orbit="${k}"]`);
    const val = k => tile(k)?.querySelector(".orbit-v")?.textContent.trim();
    const arcs = R.getElementById("heroArcs");
    checks.push([`orbit: five live cards round the head, with the arcs layer behind it (${["security", "home", "energy", "climate", "weather"].map(val).join(" | ")})`,
      !!arcs && arcs.tagName === "CANVAS" && arcs.getAttribute("aria-hidden") === "true"
      && R.querySelectorAll(".orbit-tile").length === 5 && tile("security")?.tagName === "BUTTON"
      && val("security") === "1/2" && val("home") === "1/2" && val("energy") === "640 W"
      && /^21[.,]4°C$/.test(val("climate") || "") && val("weather") === "9°C"]);

    tile("security")?.click();
    await new Promise(r => setTimeout(r, 30));
    const stage = R.getElementById("heroStage");
    const css = O._css();
    checks.push(["orbit: tapping a card pops it up beside the head, and the greeting stays",
      O._presenting && O._presentKind === "security" && stage.classList.contains("presenting")
      && !/\.hero-stage\.presenting \.hero-copy\{display:none\}/.test(css)
      && /Locked/.test(R.getElementById("presentCard").textContent)]);

    O._presentEnd();
    const ghost = R.querySelector(".present-ghost");
    checks.push(["orbit: when a card ends it settles into its orbit card, which glows",
      !O._presenting && !stage.classList.contains("presenting") && !!ghost
      && !!tile("security")?.classList.contains("orbit-flash")]);

    checks.push([`orbit: Nova's latest line sits under the greeting (${R.getElementById("heroLatest")?.textContent.trim()})`,
      /23:02/.test(R.getElementById("heroLatest")?.textContent || "") && /motion in kitchen/.test(R.getElementById("heroLatest")?.textContent || "")]);

    const lay = O._coreLayout({ W: 1000, H: 600, narrow: false });
    const order = Array.from(stage.children).map(c => c.id || c.className).join(",");
    checks.push([`orbit: the head is in the middle, and a phone reads head, greeting, card, then the cards (${order})`,
      lay.hx === 500 && /^heroArcs,core,hero-copy,presentCard,orbit/.test(order.replace("hero-copy", "hero-copy"))]);

    // 8.79.0: the arcs turn with Nova's mood: fast while thinking, slow asleep.
    {
      const fakeC = { clientWidth: 1000, clientHeight: 600, width: 0, height: 0, getBoundingClientRect: () => ({ left: 0, top: 0, width: 1000, height: 600 }) };
      const ctx = new Proxy({}, { get: (t, k) => (k in t ? t[k] : /^create/.test(String(k)) ? () => ({ addColorStop() {} }) : () => {}), set: (t, k, v) => { t[k] = v; return true; } });
      const spin = mood => { O._targetCoreState(mood); O._arcsClock = 0; O._arcsLast = 0; let t = 1000; for (let i = 0; i < 21; i++) { O._arcsFrame(fakeC, ctx, t); t += 50; } return O._arcsClock; };
      const idle = spin("idle"), busy = spin("reasoning"), sleep = spin("asleep");
      checks.push([`orbit: the arcs turn with Nova's mood (idle ${idle.toFixed(2)}, thinking ${busy.toFixed(2)}, asleep ${sleep.toFixed(2)})`,
        idle > 0 && busy > idle * 2 && sleep < idle]);
      O._targetCoreState("idle");
    }
    O._reduceMotion = true;
    O._arcsStop?.(); O._arcsStart?.();
    checks.push(["orbit: with less motion the arcs are drawn once and do not keep moving", typeof O._arcsStart === "function" && !O._arcsRaf]);
    O.remove();
  }


  // 9.0.0: the dock is gone; its cards live in the places. Nova's feed is
  // at the top of Activity, still in plain sentences.
  {
    const chatSent = [];
    const D = document.createElement("nova-panel");
    D._presentFirstMs = 60000;
    document.body.appendChild(D);
    D.hass = { ...hass, callWS: async (m) => {
      if (m.type === "nova/chat") { chatSent.push(m.text); return { ok: true, reply: "Yes, the garage is shut." }; }
      return hass.callWS(m);
    } };
    await new Promise(r => setTimeout(r, 200));
    const R = D.shadowRoot;
    try {
    const at = (place, ids) => { D._goPlace(place); return ids.filter(id => !R.getElementById(id)); };
    checks.push(["dock: gone from Home", !R.querySelector(".dock, .dock-sheet, .more-item, .dock-wrap")]);
    const missing = [
      ...at("home", ["askNovaInput", "areasGrid", "operationalModeBody", "qaRunAnalysis"]),
      ...at("security", ["cameraPanel"]),
      ...at("activity", ["novaFeed"]),
      ...at("knowledge", ["goalList", "goalCreate"]),
    ];
    D._settingsSection = "health"; D._goPlace("setup", { force: true });
    if (!R.getElementById("cognitiveMetrics")) missing.push("cognitiveMetrics");
    D._settingsSection = "muted"; D._render();
    if (!R.getElementById("mutesBody")) missing.push("mutesBody");
    D._settingsSection = "general";
    checks.push([`cards moved: each dock card is in its place (${missing.join(",") || "all"})`, missing.length === 0]);

    D._goPlace("home");
    await new Promise(r => setTimeout(r, 30));
    checks.push(["cards still fill: Areas has its room tiles on Home",
      R.getElementById("areasGrid")?.children.length > 0]);
    D._goPlace("knowledge");
    D._renderData();
    checks.push(["cards still fill: Goals lists the goals on Knowledge",
      (R.getElementById("goalList")?.textContent || "").trim().length > 0]);

    D._goPlace("activity");
    D._activityData = [
      { ts: "22:10", kind: "spoken", msg: "The back door is open." },
      { ts: "22:05", kind: "pushed", msg: "The garage has been open for 20 minutes." },
      { ts: "22:00", kind: "verify", msg: "Kitchen light needed a second attempt to turn on — succeeded on retry." },
      { ts: "21:50", kind: "goal", msg: "Goal #3 'Lower the heating bill' engaged (run 2): heating set back 1°" },
      { ts: "21:45", kind: "followup", msg: "Follow-up #4 ran: check the bins → they are out" },
      { ts: "21:40", kind: "checked", msg: "Hall motion: off → on — flagged for reasoning" },
      { ts: "21:35", kind: "held", msg: "The dryer has finished." },
      { ts: "21:30", kind: "passed", msg: "Hall light: off → on — not worth considering" },
      { ts: "21:29", kind: "passed", msg: "Desk lamp: on → off — not worth considering" },
      { ts: "21:28", kind: "passed", msg: "Back door: closed → open — household present, not announced" },
      { ts: "21:20", kind: "note", msg: "Something else happened." },
    ];
    D._renderData();
    const rows = Array.from(R.querySelectorAll("#novaFeed .nova-row")).map(r => r.querySelector(".nova-text")?.textContent.trim());
    checks.push([`nova feed: plain sentences from each row's kind (${rows.join(" | ")})`,
      rows.length === 9
      && rows[0] === "Spoken: The back door is open."
      && rows[1] === "Phone: The garage has been open for 20 minutes."
      && rows[2] === "Kitchen light needed a second attempt to turn on — succeeded on retry."
      && rows[3] === "Goal “Lower the heating bill”: heating set back 1°"
      && rows[4] === "Follow-up “check the bins”: they are out"
      && rows[5] === "Checked: Hall motion: off → on"
      && rows[6] === "Held: The dryer has finished."
      && rows[7] === "3 minor changes ignored"
      && rows[8] === "Something else happened."
      && !!R.querySelectorAll("#novaFeed .nova-row")[7].classList.contains("nova-quiet")]);
    D._goPlace("home");
    D._renderData();
    checks.push([`nova feed: the line under the greeting is the newest sentence (${R.getElementById("heroLatest")?.textContent.trim()})`,
      /22:10/.test(R.getElementById("heroLatest")?.textContent || "")
      && /Spoken: The back door is open\./.test(R.getElementById("heroLatest")?.textContent || "")]);

    const ask = R.getElementById("askNovaInput");
    ask.value = "Is the garage shut?";
    R.getElementById("askNovaSend").click();
    await new Promise(r => setTimeout(r, 30));
    checks.push([`ask nova: sends through the chat and shows the reply on Home (${R.getElementById("askNovaReply")?.textContent.trim()})`,
      chatSent.join() === "Is the garage shut?" && /the garage is shut/.test(R.getElementById("askNovaReply")?.textContent || "")
      && D._chatState().turns.map(t => t.role).join() === "user,nova"
      && !!ask.getAttribute("aria-label") && ask.value === ""]);

    window.history.replaceState(null, "", "/nova/activity?view=intrusion");
    D.route = { prefix: "/nova", path: "/activity" };
    checks.push(["intrusion log: Activity shows it under its own view", D._currentTab === "activity" && !!R.getElementById("newIlogBody")]);
    window.history.replaceState(null, "", "/");
    D._goPlace("security");
    const link = R.querySelector("a.intrusion-log-link");
    checks.push([`intrusion log: Security links to it (${link?.getAttribute("href")})`,
      !!link && /\/activity\?view=intrusion$/.test(link.getAttribute("href") || "") && !R.getElementById("newIlogBody")]);
    checks.push(["intrusion log: the link sits inside the Intrusion card, not stretched across the page",
      !!link?.closest(".panel") && link.closest(".panel").contains(R.getElementById("newIntrBody"))]);
    const css = Array.from(R.querySelectorAll("style")).map(x => x.textContent).join("");
    checks.push(["intrusion log: the link looks like the chips beside it (no underline)",
      /a\.mode-chip\{[^}]*text-decoration:none/.test(css)]);
    } catch (err) { checks.push([`dock: the checks ran to the end (${err.message})`, false]); }
    D.remove();
  }

  // Nova 9 (9.0.0): eight places in a grouped side rail replace the ten
  // tabs. Each place shows today's page parts with their ids unchanged.
  {
    const P = document.createElement("nova-panel");
    P._presentFirstMs = 60000;
    document.body.appendChild(P);
    P.hass = hass;
    await new Promise(r => setTimeout(r, 200));
    const R = P.shadowRoot;
    try {
      const items = () => Array.from(R.querySelectorAll(".place-nav .nav-tab:not(.nav-tab-menu)"));
      checks.push([`places: the rail lists eight places in order (${items().map(a => a.dataset.tab).join(",")})`,
        items().map(a => a.dataset.tab).join() === "home,security,energy,needs,chat,activity,knowledge,setup"
        && R.querySelector(".place-nav")?.tagName === "NAV" && !!R.querySelector(".place-nav").getAttribute("aria-label")]);
      checks.push([`places: two group labels, Setup apart (${Array.from(R.querySelectorAll(".place-group")).map(g => g.textContent.trim()).join(",")})`,
        Array.from(R.querySelectorAll(".place-group")).map(g => g.textContent.trim()).join() === "Home,Nova"
        && R.querySelector('.nav-tab[data-tab="setup"]')?.classList.contains("nav-tab-apart")]);
      checks.push(["places: each item has an icon and a label",
        items().every(a => a.querySelector('svg[aria-hidden="true"]') && (a.querySelector(".nav-label")?.textContent || "").trim())]);
      P._goPlace("energy");
      const cur = Array.from(R.querySelectorAll('.nav-tab[aria-current="page"]'));
      checks.push(["places: the current place is marked", cur.length === 1 && cur[0].dataset.tab === "energy"]);
      const want = {
        home: ["heroStage"], security: ["newIntrBody", "facesBody"], energy: ["energyLivePanel"],
        needs: ["sugRunAnalysis|.new-sug"], chat: ["chatInput"], activity: ["activityHead", "novaFeed"],
        knowledge: ["newMemList"], setup: ["settingsGrid"],
      };
      for (const [id, need] of Object.entries(want)) {
        P._goPlace(id);
        const has = need.every(n => n.split("|").some(x => x.startsWith(".") ? R.querySelector(x) : R.getElementById(x)));
        checks.push([`places: ${id} draws its parts`, has && !!R.getElementById("lockdownControl") && !!R.getElementById("novaNotice")]);
      }
      P._goPlace("setup");
      R.querySelector('.settings-nav-btn[data-settings-section="health"]')?.click();
      await new Promise(r => setTimeout(r, 50));
      const diag = R.querySelector(".diag-panel");
      checks.push(["places: Setup's Health & Diagnostics section shows Diagnostics",
        !!diag && !diag.closest("[hidden]")]);
    } catch (err) { checks.push([`places: the checks ran to the end (${err.message})`, false]); }
    P.remove();
  }

  // Nova 9 (9.0.0): Needs you holds the three queues waiting for a yes;
  // Knowledge holds the lists. The automation lists start folded.
  {
    const N = document.createElement("nova-panel");
    N._presentFirstMs = 60000;
    N._currentTab = "needs";
    document.body.appendChild(N);
    N.hass = { ...hass, callWS: async (m) => {
      if (m.type === "nova/list_relations") return { pending: [
        { id: 1, subject: "Alex", predicate: "owns", object: "bike" },
        { id: 2, subject: "Den", predicate: "adjacent_to", object: "Hall" }], confirmed: [], cap: 500 };
      return hass.callWS(m);
    } };
    await new Promise(r => setTimeout(r, 200));
    const R = N.shadowRoot;
    try {
      checks.push([`needs: holds the three queues (${[".new-sug", "#newPendingPanel", "#newRelationsPending", "#newMemList", "#newRelationsList", "#facesBody"].map(q => R.querySelectorAll(q).length).join(",")})`,
        R.querySelectorAll(".new-sug").length === 1 && !!R.getElementById("newPendingPanel") && !!R.getElementById("newRelationsPending")
        && !R.getElementById("newMemList") && !R.getElementById("newRelationsList") && !R.getElementById("facesBody")]);
      checks.push(["relations: pending draws without the list",
        R.getElementById("newRelationsPending")?.querySelectorAll(".rel-row").length === 2]);
      N._goPlace("knowledge");
      await new Promise(r => setTimeout(r, 100));
      checks.push(["knowledge: Relations says links wait in Needs you, not here",
        /waits in Needs you/.test(R.getElementById("newRelationsPanel")?.textContent || "")
        && !/waits here|confirm it here/.test(R.getElementById("newRelationsPanel")?.textContent || "")]);
      checks.push(["knowledge: holds the lists",
        ["newMemList", "newRelationsList", "newProutineList", "goalList"].every(id => R.getElementById(id))
        && Array.from(R.querySelectorAll(".panel-title")).some(t => t.textContent.trim() === "Created by Nova")
        && !R.querySelector(".new-sug")]);
      const heads = ["automations-existing", "automations-filtered"].map(id => R.querySelector(`.fold-head[data-fold="${id}"]`));
      checks.push([`fold: closed by default (${heads.map(h => h ? h.textContent.trim().replace(/\s+/g, " ") : "none").join(" | ")})`,
        heads.every(h => h && h.getAttribute("aria-expanded") === "false"
          && R.getElementById(h.getAttribute("aria-controls"))?.hidden === true)
        && /\(2\)/.test(heads[0].textContent) && /\(1\)/.test(heads[1].textContent)]);
      heads[0]?.click();
      N._render();
      await new Promise(r => setTimeout(r, 30));
      const again = R.querySelector('.fold-head[data-fold="automations-existing"]');
      checks.push(["fold: opens and survives a redraw",
        again?.getAttribute("aria-expanded") === "true" && R.getElementById("fold-automations-existing")?.hidden === false]);
    } catch (err) { checks.push([`needs: the checks ran to the end (${err.message})`, false]); }
    N.remove();
  }

  // Nova 9 (9.0.0): badges. Needs you shows how many things wait for a
  // yes; Security and Setup show a dot when they need a look.
  {
    const B = document.createElement("nova-panel");
    B._presentFirstMs = 60000;
    document.body.appendChild(B);
    const asked = [];
    B.hass = { ...hass, callWS: async (m) => { asked.push(m.type); return hass.callWS(m); } };
    await new Promise(r => setTimeout(r, 200));
    const R = B.shadowRoot;
    try {
      const base = B._liveData;
      const feed = (extra) => { B._liveData = { ...base, ...extra }; B._renderData(); };
      const link = id => R.querySelector(`.place-nav .nav-tab[data-tab="${id}"]`);
      const badge = () => link("needs")?.querySelector(".nav-badge");
      const dot = id => link(id)?.querySelector(".nav-dot");
      const sug = n => Array.from({ length: n }, (_, i) => ({ id: 500 + i, description: "x" }));
      feed({ suggestions: sug(2), knowledge: { pending: 1, relations: { pending: 1 } } });
      checks.push([`badge: needs count (${badge()?.textContent} / ${link("needs")?.getAttribute("aria-label")})`,
        badge()?.hidden === false && badge().textContent.trim() === "4"
        && link("needs").getAttribute("aria-label") === "Needs you, 4 waiting"]);
      feed({ suggestions: [], knowledge: { pending: 0, relations: { pending: 0 } } });
      checks.push(["badge: hidden at zero", !!badge() && badge().hidden === true]);
      const noData = { ...base }; delete noData.knowledge; delete noData.suggestions;
      B._liveData = noData; B._renderData();
      checks.push(["badge: missing data",
        !!badge() && badge().hidden === true && !/NaN|undefined/.test(R.querySelector(".place-nav")?.textContent || "")]);
      feed({ suggestions: sug(12), knowledge: { pending: 0 } });
      checks.push(["badge: 9+", badge()?.textContent.trim() === "9+"]);
      feed({ intrusion: { active: true } });
      const secOn = dot("security")?.hidden === false && link("security").getAttribute("aria-label") === "Security, needs a look";
      feed({ intrusion: { active: false } });
      checks.push(["dot: security", secOn && dot("security")?.hidden === true]);
      B._setupHealth = undefined; feed({});
      const unsetOk = dot("setup")?.hidden === true && !B._placeDots(B._liveData).menu;
      B._setupHealth = { checks: [{ key: "llm", status: "ok" }, { key: "tts", status: "warn" }] }; feed({});
      const warnOk = dot("setup")?.hidden === false && B._placeDots(B._liveData).menu === true;
      B._setupHealth = { checks: [{ key: "llm", status: "ok" }] }; feed({});
      const okOk = dot("setup")?.hidden === true && B._placeDots(B._liveData).menu === false;
      checks.push([`dot: setup and menu (unset ${unsetOk}, warn ${warnOk}, ok ${okOk})`,
        unsetOk && warnOk && okOk && !asked.includes("nova/get_setup_health")]);
      feed({ suggestions: sug(2), knowledge: { pending: 0 } });
      const said = [];
      const realNotice = B._notice.bind(B);
      B._notice = (t, k) => { said.push(t); return realNotice(t, k); };
      feed({ suggestions: sug(3), knowledge: { pending: 0 } });
      feed({ suggestions: sug(3), knowledge: { pending: 0 } });
      checks.push([`badge: announced once (${said.join(" | ")})`, said.length === 1 && /3/.test(said[0])]);
    } catch (err) { checks.push([`badge: the checks ran to the end (${err.message})`, false]); }
    B.remove();
  }

  // Nova 9 (9.0.0): on a phone a bottom bar holds Home, Needs you, Chat,
  // Security and Menu; Menu is a page listing the other four places.
  {
    const Ph = document.createElement("nova-panel");
    Ph._presentFirstMs = 60000;
    Ph.route = { prefix: "/nova", path: "/menu" };
    document.body.appendChild(Ph);
    Ph.hass = hass;
    await new Promise(r => setTimeout(r, 200));
    const R = Ph.shadowRoot;
    try {
      const barIds = Array.from(R.querySelectorAll('.nav-tab[data-bar="1"]')).map(a => a.dataset.tab);
      checks.push([`phone: bar items (${barIds.join(",")})`,
        barIds.join() === "home,needs,chat,security,menu"
        && R.querySelector(".place-bar")?.tagName === "NAV" && !!R.querySelector(".place-bar").getAttribute("aria-label")
        && !!R.querySelector('.place-bar .nav-tab[data-tab="menu"].nav-tab-menu')]);
      // The bar comes in below 820px of screen, or when Home Assistant says
      // narrow; its rules come after the rail's, so they win.
      const css = Ph._css().replace(/\/\*[\s\S]*?\*\//g, "");
      const rail = css.indexOf(".place-nav{position:sticky");
      const narrowAt = css.indexOf("@media (max-width:819px){", rail);
      const narrowBlock = narrowAt >= 0 ? css.slice(narrowAt, css.indexOf("\n      }", narrowAt)) : "";
      checks.push(["phone: narrow css",
        rail >= 0 && narrowAt > rail
        && /\.place-nav\{display:none/.test(narrowBlock) && /\.place-bar\{[^}]*display:grid/.test(narrowBlock)
        && /env\(safe-area-inset-bottom\)/.test(narrowBlock)
        && css.indexOf(".wrap.narrow .place-nav{display:none") > rail
        && /\.place-bar\{display:none/.test(css.slice(rail, narrowAt))]);
      Ph.narrow = true;
      const set1 = R.querySelector(".wrap")?.classList.contains("narrow");
      Ph._render();
      checks.push(["phone: narrow property", set1 && R.querySelector(".wrap")?.classList.contains("narrow")]);
      Ph.narrow = false;
      checks.push(["phone: narrow property clears", !R.querySelector(".wrap")?.classList.contains("narrow")]);
      const menuIds = Array.from(R.querySelectorAll(".menu-list .nav-tab")).map(a => a.dataset.tab);
      const groups = Array.from(R.querySelectorAll(".menu-list .place-group")).map(g => g.textContent.trim());
      checks.push([`menu: lists the rest (${menuIds.join(",")} / ${groups.join(",")})`,
        menuIds.join() === "energy,activity,knowledge,setup" && groups.join() === "Home,Nova"
        && R.querySelector('.menu-list .nav-tab[data-tab="setup"]')?.classList.contains("nav-tab-apart")]);
      checks.push(["menu: address", Ph._currentTab === "menu" && !!R.querySelector(".menu-list")
        && !!R.querySelector(".place-nav") && !!R.getElementById("placeMain")]);
      R.querySelector('.menu-list .nav-tab[data-tab="energy"]')?.click();
      checks.push(["menu: an item opens its place", Ph._currentTab === "energy"]);
    } catch (err) { checks.push([`phone: the checks ran to the end (${err.message})`, false]); }
    Ph.remove();
  }

  // Nova 9 (9.0.0): every place's cards sit in one .grid, so the spacing is
  // the same everywhere; a place with nothing in it says what to do next.
  {
    const E = document.createElement("nova-panel");
    E._presentFirstMs = 60000;
    document.body.appendChild(E);
    E.hass = hass;
    await new Promise(r => setTimeout(r, 200));
    const R = E.shadowRoot;
    try {
      const notGrid = [];
      for (const p of ["security", "energy", "needs", "chat", "activity", "knowledge", "setup", "menu"]) {
        E._goPlace(p);
        const first = Array.from(R.getElementById("placeMain").children).find(c => !c.classList.contains("place-title"));
        if (!first || !first.classList.contains("grid")) notGrid.push(p);
      }
      checks.push([`layout: every place in a grid (${notGrid.join(",") || "all"})`, notGrid.length === 0]);

      const base = E._liveData;
      E._liveData = { ...base, config: { ...(base.config || {}), alarm_panels: [], cameras: [] } };
      E._goPlace("security");
      const sec = R.getElementById("securityEmpty");
      const jumps = Array.from(sec?.querySelectorAll("[data-settings-title]") || []).map(b => b.textContent.trim());
      checks.push([`empty: security (${jumps.join(",")})`,
        !!sec && sec.hidden === false && /No alarm or cameras set up yet\./.test(sec.textContent)
        && jumps.join() === "Set up an alarm,Add cameras"]);
      sec?.querySelector('[data-settings-title="Cameras"]')?.click();
      await new Promise(r => setTimeout(r, 30));
      const camCard = Array.from(R.querySelectorAll(".settings-card")).find(c => /cameras/.test(c.getAttribute("data-search") || ""));
      checks.push(["empty: security, Add cameras opens Setup at Cameras",
        E._currentTab === "setup" && !!camCard && !camCard.hidden && E._settingsSection === "cameras"]);
      E._liveData = base;
      E._goPlace("security");
      checks.push(["empty: security hidden with an alarm or a camera", R.getElementById("securityEmpty")?.hidden === true]);

      E._liveData = { ...base, suggestions: [], knowledge: { pending: 0, relations: { pending: 0 } } };
      E._goPlace("needs");
      await new Promise(r => setTimeout(r, 30));
      E._setupHealth = { checks: [] };   // 9.1.0: a Setup Doctor problem also needs you
      E._knowledge = { facts: [], pending: [], stats: {} }; E._knowledgeLoaded = true;
      E._relations = { pending: [], confirmed: [], cap: 500 }; E._relationsLoaded = true;
      E._renderPendingFacts(); E._renderRelations(); E._renderData();
      const shown = Array.from(R.querySelectorAll("#placeMain .panel")).filter(p => !p.hidden && !p.closest("[hidden]"));
      checks.push([`empty: needs (${shown.length} cards)`,
        shown.length === 1 && shown[0].textContent.trim() === "All clear"]);

      E._liveData = { ...base, goals: [] };
      E._knowledge = { facts: [], pending: [], stats: {} }; E._knowledgeLoaded = true;
      E._goPlace("knowledge");
      E._renderKnowledgeList(); E._renderData();
      const kh = R.getElementById("knowledgeEmpty");
      checks.push(["empty: knowledge",
        !!kh && !kh.hidden && kh.textContent.trim() === "Nova learns from what you tell it and from how your home runs. Teach it a fact below, or add a goal."
        && !!R.getElementById("newMemAdd") && !!R.getElementById("goalCreate")]);
      E._knowledge = { facts: [{ id: 1, subject: "household", key: "a", value: "b" }], pending: [], stats: {} };
      E._renderKnowledgeList();
      checks.push(["empty: knowledge hint leaves once there is a fact", R.getElementById("knowledgeEmpty")?.hidden === true]);
      E._liveData = base;
    } catch (err) { checks.push([`empty: the checks ran to the end (${err.message})`, false]); }
    E.remove();
  }

  // Nova 9 (9.0.0) review fixes: Needs you keeps up while it is open, typed
  // edits survive a new suggestion, and Back never meets a duplicate entry.
  {
    const N = document.createElement("nova-panel");
    N._presentFirstMs = 60000;
    const pd = JSON.parse(JSON.stringify(PANEL));
    pd.suggestions = []; pd.knowledge = { ...(pd.knowledge || {}), pending: 0, relations: { pending: 1 } };
    let kPending = [];
    const asked = [];
    const rel = { id: 7, subject: "garage", predicate: "next_to", object: "kitchen" };
    N.hass = { ...hass, callWS: async (m) => {
      asked.push(m.type);
      if (m.type === "nova/get_panel_data") return JSON.parse(JSON.stringify(pd));
      if (m.type === "nova/get_knowledge") return { facts: [], pending: kPending, stats: {} };
      if (m.type === "nova/list_relations") return { pending: [rel], confirmed: [], cap: 500 };
      if (m.type === "nova/suggestion_action") return { ok: true };
      return hass.callWS(m);
    } };
    document.body.appendChild(N);
    await new Promise(r => setTimeout(r, 200));
    const R = N.shadowRoot;
    try {
      N._goPlace("needs");
      await new Promise(r => setTimeout(r, 50));
      // A fact arrives (said by voice) while the page is open.
      kPending = [{ id: 41, key: "bin_day", value: "tuesday" }];
      pd.knowledge.pending = 1;
      await N._fetchLiveData();
      await new Promise(r => setTimeout(r, 50));
      checks.push([`needs: a fact that arrives while the page is open shows up (empty ${R.getElementById("needsEmpty")?.hidden})`,
        R.getElementById("needsEmpty")?.hidden === true && !!R.querySelector('#newPendingList [data-id="41"]')]);
      const fetchesBefore = asked.filter(t => t === "nova/get_knowledge").length;
      await N._fetchLiveData();
      await new Promise(r => setTimeout(r, 50));
      checks.push(["needs: an unchanged poll fetches nothing again",
        asked.filter(t => t === "nova/get_knowledge").length === fetchesBefore]);

      // Half-typed edit to a waiting relation, then a new suggestion.
      const subj = R.querySelector(".rel-row .rel-subject");
      if (subj) subj.value = "garage door";
      pd.suggestions = [{ id: 900, description: "Lights off at 23:00", confidence: 0.9 }];
      await N._fetchLiveData();
      await new Promise(r => setTimeout(r, 50));
      const card = R.querySelector('.new-sug[data-sug-id="900"]');
      checks.push([`needs: a new suggestion keeps a half-typed edit (${R.querySelector(".rel-row .rel-subject")?.value})`,
        !!card && R.querySelector(".rel-row .rel-subject")?.value === "garage door"]);
      card?.querySelector(".new-sug-dismiss")?.click();
      await new Promise(r => setTimeout(r, 30));
      checks.push(["needs: the new suggestion's buttons work", asked.filter(t => t === "nova/suggestion_action").length === 1]);

      // Back: tapping the place you are on, or a settings jump while on
      // Setup, adds no history entry.
      const pushes = [];
      const realPush = window.history.pushState.bind(window.history);
      window.history.replaceState(null, "", N._placeHref("needs"));
      window.history.pushState = (a, b, u) => { pushes.push(u); return realPush(a, b, u); };
      R.querySelector('.place-nav .nav-tab[data-tab="needs"]')?.click();
      const sameTap = pushes.length;
      N._goPlace("setup", { push: true });
      const toSetup = pushes.length;
      N._openSettingsCard("Cameras");
      const jump = pushes.length;
      window.history.pushState = realPush;
      window.history.replaceState(null, "", "/");
      checks.push([`history: a tap or a settings jump never adds a Back step (same place ${sameTap}, to setup ${toSetup}, jump on setup ${jump})`,
        sameTap === 0 && toSetup === 0 && jump === 0]);
    } catch (err) { checks.push([`review fixes: the checks ran to the end (${err.message})`, false]); }
    N.remove();
  }

  // Nova 9 (9.0.0) deferred minors from the final review.
  {
    const M = document.createElement("nova-panel");
    M._presentFirstMs = 60000;
    const asked = [];
    M.hass = { ...hass, callWS: async (m) => { asked.push(m.type); return hass.callWS(m); } };
    document.body.appendChild(M);
    await new Promise(r => setTimeout(r, 200));
    const R = M.shadowRoot;
    const css = M._css();
    try {
      // The setting names Home, not the retired Command Center.
      M._goPlace("setup", { force: true });
      const setupText = R.getElementById("placeMain")?.textContent || "";
      checks.push(["minor: the live-cards setting says Cards on Home",
        /Cards on Home/.test(setupText) && !/Command Center/.test(setupText)]);

      // Residents point at Setup, not Settings.
      M._goPlace("security");
      const sec = R.getElementById("placeMain")?.textContent || "";
      checks.push(["minor: residents text points to Setup → Security alarm",
        /Setup → Security alarm/.test(sec) && !/Settings → Security alarm/.test(sec)]);

      // Needs you buttons are a finger's size.
      checks.push(["minor: Needs you card buttons are at least 44px",
        /#needsSuggestions \.mode-chip,#newPendingList \.mode-chip,#newRelationsPending \.mode-chip\{[^}]*min-height:44px/.test(css)]);

      // Ctrl, Cmd, Shift and middle-click leave a rail link to the browser.
      M._goPlace("home");
      const link = R.querySelector('.place-nav .nav-tab[data-tab="energy"]');
      const ev = new window.MouseEvent("click", { bubbles: true, cancelable: true, ctrlKey: true });
      link.dispatchEvent(ev);
      const ev2 = new window.MouseEvent("click", { bubbles: true, cancelable: true, metaKey: true });
      link.dispatchEvent(ev2);
      checks.push(["minor: ctrl/cmd-click on a rail link opens a new tab (left to the browser)",
        !ev.defaultPrevented && !ev2.defaultPrevented && M._currentTab === "home"]);

      // The address follows the log view; an address without one is Nova's feed (9.1.0).
      window.history.replaceState(null, "", M._placeHref("activity"));
      M._goPlace("activity");
      R.querySelector('.new-logview[data-view="decisions"]')?.click();
      const withView = window.location.search;
      R.querySelector('.new-logview[data-view="feed"]')?.click();
      const noView = window.location.search;
      M._logView = "intrusion";
      M.route = { prefix: "/nova", path: "/activity" };
      checks.push([`minor: the address follows the log view (${withView} / ${noView || "none"} / ${M._logView})`,
        withView === "?view=decisions" && noView === "" && M._logView === "feed"]);
      window.history.replaceState(null, "", "/");

      // A settings jump from Health goes straight to the card's section.
      M._goPlace("setup", { force: true });
      M._settingsSection = "health";
      M._diagFetchedOnce = false;
      asked.length = 0;
      M._openSettingsCard("Cameras");
      await new Promise(r => setTimeout(r, 30));
      checks.push([`minor: a settings jump from Health does not load Health (${asked.join(",") || "none"})`,
        !asked.includes("nova/diagnostics") && M._settingsSection !== "health"]);

      // One thing, not "1 things".
      const said = [];
      const realNotice = M._notice.bind(M);
      M._notice = (t, k) => { said.push(t); return realNotice(t, k); };
      const base = M._liveData;
      M._liveData = { ...base, suggestions: [], knowledge: { pending: 0, relations: { pending: 0 } } }; M._renderData();
      M._liveData = { ...base, suggestions: [{ id: 1, description: "x" }], knowledge: { pending: 0, relations: { pending: 0 } } }; M._renderData();
      M._liveData = base;
      checks.push([`minor: the notice says "1 thing needs you" (${said.join(" | ")})`, said.includes("1 thing needs you")]);

      // The dot shows on the lit (current) item too.
      checks.push(["minor: the dot has a ring on the current place",
        /\.nav-tab\[aria-current="page"\] \.nav-dot\{[^}]*box-shadow:0 0 0 2px var\(--on-accent\)/.test(css)]);

      // On a phone the page clears the bar (9.1.0: there is no footer line).
      checks.push(["minor: on a phone the page ends above the bar",
        /\.place-main\{[^}]*padding-bottom:calc\(/.test(M._phoneBarCss(""))]);
    } catch (err) { checks.push([`minor: the checks ran to the end (${err.message})`, false]); }
    M.remove();
  }

  // Nova 9.1 (9.1.0): the places look like the v9 mockup. A full-height
  // rail with Nova's mark at the top, the header beside it, cards that fill
  // the width, and cards side by side where the mockup pairs them.
  {
    const E = document.createElement("nova-panel");
    E._presentFirstMs = 60000;
    document.body.appendChild(E);
    E.hass = hass;
    await new Promise(r => setTimeout(r, 200));
    const R = E.shadowRoot;
    const css = E._css().replace(/\/\*[\s\S]*?\*\//g, "");
    const titles = () => Array.from(R.querySelectorAll("#placeMain .panel-title")).map(t => t.textContent.trim());
    const pairOf = el => el?.closest(".place-pair");
    const panelByTitle = t => Array.from(R.querySelectorAll("#placeMain .panel")).find(p => p.querySelector(".panel-title")?.textContent.trim() === t);
    try {
      // 1. Layout.
      const nav = R.querySelector(".place-nav");
      const brand = nav?.firstElementChild;
      checks.push(["9.1 layout: the rail starts with Nova's mark and name",
        !!brand && brand.classList.contains("rail-brand") && !!brand.querySelector(".brand-mark") && /Nova/.test(brand.textContent)]);
      const col = R.querySelector(".place-col");
      checks.push(["9.1 layout: the header and the page sit in one column beside the rail",
        !!col && col.previousElementSibling === nav && col.querySelector(".topbar") && col.querySelector("#placeMain")
        && col.querySelector(".topbar").nextElementSibling?.id === "placeMain"]);
      checks.push(["9.1 layout: the rail runs the full height, with a line on its right, and Setup sits at its foot",
        /\.place-nav\{position:sticky;top:0;[^}]*height:100vh/.test(css) && /\.place-nav\{[^}]*border-right:1px solid/.test(css)
        && /\.nav-tab-apart\{margin-top:auto/.test(css)]);
      checks.push(["9.1 layout: the cards fill the page's width",
        /\.place-main :is\([^)]*\.hero[^)]*\)\{max-width:none/.test(css) && /\.place-main :is\([^)]*\.grid[^)]*\)\{max-width:none/.test(css)]);
      checks.push(["9.1 layout: the header's own mark shows only on a phone",
        /\.topbar \.brand-mark\{display:none\}/.test(css) && /\.topbar \.brand-mark\{display:block\}/.test(E._phoneBarCss(""))]);

      // I. Home's header says Command Center; no footer line.
      E._goPlace("home", { force: true });
      const tagHome = R.querySelector(".topbar .brand-tag")?.textContent.trim();
      E._goPlace("energy");
      const tagEnergy = R.querySelector(".topbar .brand-tag")?.textContent.trim();
      checks.push([`9.1 header: Home says Command Center, other places their name (${tagHome} / ${tagEnergy})`,
        tagHome === "Command Center" && tagEnergy === "Energy"]);
      checks.push(["9.1 header: no footer line", !R.querySelector(".footnote")
        && /\.place-main\{padding-bottom:calc\(76px \+ env\(safe-area-inset-bottom\)\)/.test(E._phoneBarCss(""))]);

      // 2 and 3. Home: a plain Ask Nova row, then Operational Mode beside Quick Actions.
      E._goPlace("home");
      const ask = R.getElementById("askNovaInput");
      checks.push(["9.1 home: Ask Nova is a plain row, not a card",
        !!ask && !ask.closest(".panel") && !!ask.closest(".ask-row") && ask.getAttribute("aria-label") === "Ask Nova"
        && !titles().includes("Ask Nova")]);
      const mode = R.getElementById("operationalModePanel");
      const qa = R.getElementById("qaRunAnalysis")?.closest(".panel");
      checks.push(["9.1 home: Operational Mode is its own card, first, beside Quick Actions",
        !!mode && mode.classList.contains("panel") && mode.querySelector(".panel-title")?.textContent.trim() === "Operational Mode"
        && !!qa && qa !== mode && !qa.contains(mode) && !!pairOf(mode) && pairOf(mode) === pairOf(qa)
        && pairOf(mode).firstElementChild === mode && pairOf(mode).classList.contains("place-pair-wide")]);
      checks.push(["9.1 home: in a pair the second card may grow twice as wide",
        /\.place-pair-wide > :first-child\{flex:1 1 320px\}/.test(css) && /\.place-pair-wide > :last-child\{flex:2 1 460px\}/.test(css)
        && /\.place-pair\{display:flex;flex-wrap:wrap;gap:16px/.test(css) && /\.place-pair > \*\{flex:1 1 380px;min-width:0\}/.test(css)
        && /\.place-pair:not\(:has\(> :not\(\[hidden\]\)\)\)\{display:none\}/.test(css)]);

      // 4. Cards on Home never repeat a card that already orbits Nova.
      {
        const realKinds = E._presentKinds;
        const shown = [];
        const def = k => ({ html: () => `<b>${k}</b>`, ambient: async () => ({ k }) });
        E._presentKinds = () => ({ weather: def("weather"), energy: def("energy"), datetime: def("datetime") });
        const realShow = E._onPresentCard.bind(E);
        E._onPresentCard = c => { shown.push(c.kind); };
        E._presentGreetEvery = 0;
        E._presentTurn = 0;
        E._presenting = false;
        E._liveData.config = Object.assign({}, E._liveData.config, { hero_card_cycle: true });
        E._liveData.status = Object.assign({}, E._liveData.status, { sleep: { state: "AWAKE" } });
        E._renderData();
        for (let i = 0; i < 3; i++) { await E._presentAmbient(); }
        checks.push([`9.1 home: the rotation skips cards already orbiting Nova (${shown.join(",")})`,
          shown.length === 3 && shown.every(k => k === "datetime")]);
        E._presentKinds = () => ({ weather: def("weather") });
        shown.length = 0;
        await E._presentAmbient();
        checks.push(["9.1 home: with only orbit cards, the rotation shows nothing", shown.length === 0]);
        E._presentKinds = realKinds; E._onPresentCard = realShow; delete E._presentGreetEvery;
      }

      // A. Cards side by side; B. Energy's order.
      E._goPlace("security");
      checks.push(["9.1 security: Faces and Residents side by side",
        !!pairOf(panelByTitle("Faces")) && pairOf(panelByTitle("Faces")) === pairOf(panelByTitle("Residents"))]);
      E._goPlace("energy");
      const energyOrder = titles().filter(t => ["Live", "Today", "Battery", "Outlook", "Energy Management"].includes(t));
      checks.push([`9.1 energy: Live, Today, Battery, Outlook, then Energy Management (${energyOrder.join(",")})`,
        energyOrder.join() === "Live,Today,Battery,Outlook,Energy Management"]);
      checks.push(["9.1 energy: Today beside Battery, Outlook full width",
        !!pairOf(panelByTitle("Today")) && pairOf(panelByTitle("Today")) === pairOf(panelByTitle("Battery"))
        && !pairOf(panelByTitle("Outlook"))]);
      E._goPlace("knowledge");
      const auto = R.getElementById("knowAutomations");
      checks.push(["9.1 knowledge: Goals beside the automation lists",
        !!auto && !!pairOf(panelByTitle("Goals")) && pairOf(panelByTitle("Goals")) === pairOf(auto)
        && !!auto.querySelector(".panel")]);

      // F. Knowledge: chips that jump to each part.
      const jump = R.getElementById("knowledgeJump");
      const jumps = Array.from(jump?.querySelectorAll("button[data-jump]") || []);
      checks.push([`9.1 knowledge: a top card with a chip for each part (${jumps.map(b => b.textContent.trim()).join(",")})`,
        !!jump && jump.querySelector(".panel-title")?.textContent.trim() === "Knowledge"
        && jumps.map(b => b.textContent.trim()).join() === "What Nova Knows,Relations,Person Routines,Goals,Automations"
        && jumps.every(b => !!R.getElementById(b.getAttribute("data-jump")))]);
      {
        let scrolled = null;
        const proto = window.HTMLElement.prototype;
        const had = proto.scrollIntoView;
        proto.scrollIntoView = function () { scrolled = this.id; };
        jumps.find(b => b.textContent.trim() === "Goals")?.click();
        proto.scrollIntoView = had;
        const target = R.getElementById(jumps.find(b => b.textContent.trim() === "Goals")?.getAttribute("data-jump"));
        checks.push([`9.1 knowledge: a chip brings its part into view and moves focus to it (${scrolled})`,
          !!target && scrolled === target.id && R.activeElement === target]);
      }

      // E. Activity: one card of views, Nova's feed first and the default.
      E._logView = undefined;
      E._goPlace("activity", { force: true });
      const head = R.querySelector("#placeMain .grid > .panel");
      const views = Array.from(head?.querySelectorAll(".new-logview") || []).map(b => b.dataset.view);
      checks.push([`9.1 activity: a top card holds the views, Nova's feed first (${views.join(",")})`,
        head?.querySelector(".panel-title")?.textContent.trim() === "Activity"
        && views.join() === "feed,decisions,spoken_history,actions,intrusion,system,shadow"
        && head.querySelector('.new-logview[data-view="feed"]')?.classList.contains("mode-chip-on")]);
      checks.push(["9.1 activity: the feed is the view shown first",
        !!R.getElementById("novaFeed") && !R.getElementById("newLogEntries")]);
      window.history.replaceState(null, "", "/nova/activity");
      R.querySelector('.new-logview[data-view="system"]')?.click();
      const sysAddr = window.location.search;
      checks.push([`9.1 activity: System log is a view like the others (${sysAddr})`,
        !!R.getElementById("newLogEntries") && !R.getElementById("novaFeed") && sysAddr === "?view=system"]);
      R.querySelector('.new-logview[data-view="feed"]')?.click();
      checks.push([`9.1 activity: back to the feed, the address has no view (${window.location.search || "none"})`,
        !!R.getElementById("novaFeed") && window.location.search === ""]);
      checks.push(["9.1 activity: an address with no view opens the feed",
        E._placeFromRoute({ path: "/activity" }).view === null && (() => { E._route = { prefix: "/nova", path: "/activity" }; E._logView = "system"; E._routeChanged(); return E._logView === "feed"; })()]);

      // C. Needs you: a summary card with filters. D. Setup Doctor's problems.
      const base = E._liveData;
      E._setupHealth = { checks: [{ name: "Vision", key: "vision", status: "down", detail: "Vision calls are failing" },
        { name: "Language model", key: "llm", status: "ok", detail: "" }] };
      E._liveData = { ...base, suggestions: [{ id: 1, description: "Hall light at sunset" }], knowledge: { pending: 2, relations: { pending: 1 } } };
      E._goPlace("needs", { force: true });
      await new Promise(r => setTimeout(r, 30));
      E._knowledge = { facts: [], pending: [{ id: 7, subject: "household", key: "a", value: "b" }, { id: 8, subject: "household", key: "c", value: "d" }], stats: {} };
      E._knowledgeLoaded = true;
      E._relations = { pending: [{ id: 3, subject: "Sam", predicate: "owns", object: "bike" }], confirmed: [], cap: 500 };
      E._relationsLoaded = true;
      E._renderPendingFacts(); E._renderRelations(); E._renderData();
      const nh = R.getElementById("needsHead");
      const chips = () => Array.from(nh?.querySelectorAll("[data-needs-filter]") || []);
      checks.push([`9.1 needs: a summary card first (${nh?.querySelector(".panel-meta")?.textContent.trim()})`,
        !!nh && !nh.hidden && R.querySelector("#placeMain .grid")?.firstElementChild === nh
        && nh.querySelector(".panel-title")?.textContent.trim() === "Needs you"
        && nh.querySelector(".panel-meta")?.textContent.trim() === "4 to review"
        && /Nothing here is used until you say so\./.test(nh.textContent)]);
      {
        // The rail's badge counts what the summary counts, even when the
        // poll's numbers are behind the lists already fetched.
        E._liveData = { ...E._liveData, knowledge: { pending: 0, relations: { pending: 0 } } };
        E._renderData();
        const badge = R.querySelector('.place-nav .nav-tab[data-tab="needs"] .nav-badge')?.textContent.trim();
        checks.push([`9.1 needs: the badge and the summary agree (${badge} / ${nh?.querySelector(".panel-meta")?.textContent.trim()})`,
          badge === "4" && nh?.querySelector(".panel-meta")?.textContent.trim() === "4 to review"]);
        E._liveData = { ...E._liveData, knowledge: { pending: 2, relations: { pending: 1 } } };
        E._renderData();
      }
      checks.push([`9.1 needs: one filter per kind waiting (${chips().map(c => c.textContent.trim()).join(",")})`,
        chips().map(c => c.textContent.trim()).join() === "All 4,Suggestions 1,Facts 2,Links 1"
        && chips()[0].classList.contains("mode-chip-on")]);
      const kind = k => R.querySelector(`.needs-kind[data-needs-kind="${k}"]`);
      chips().find(c => c.dataset.needsFilter === "facts")?.click();
      checks.push(["9.1 needs: a filter shows only its kind",
        kind("facts")?.hidden === false && kind("suggestions")?.hidden === true && kind("links")?.hidden === true
        && kind("doctor")?.hidden === true && chips().find(c => c.dataset.needsFilter === "facts")?.classList.contains("mode-chip-on")]);
      chips().find(c => c.dataset.needsFilter === "all")?.click();
      checks.push(["9.1 needs: All shows every kind again",
        ["facts", "suggestions", "links", "doctor"].every(k => kind(k)?.hidden === false)]);
      const doc = R.getElementById("needsDoctor");
      checks.push([`9.1 needs: Setup Doctor's problems are a card here (${doc?.querySelector(".panel-meta")?.textContent.trim()})`,
        !!doc && !doc.hidden && doc.querySelector(".panel-title")?.textContent.trim() === "Setup Doctor"
        && doc.querySelector(".panel-meta")?.textContent.trim() === "1 problem" && /Vision calls are failing/.test(doc.textContent)
        && !/Language model/.test(doc.textContent)]);
      doc?.querySelector("#needsDoctorOpen")?.click();
      await new Promise(r => setTimeout(r, 20));
      checks.push(["9.1 needs: Open in Setup goes to Health & Diagnostics",
        E._currentTab === "setup" && E._settingsSection === "health"]);
      E._settingsSection = "general";
      E._setupHealth = { checks: [{ name: "Vision", key: "vision", status: "ok", detail: "" }] };
      E._goPlace("needs");
      E._renderData();
      checks.push(["9.1 needs: no card when Setup Doctor finds nothing", R.getElementById("needsDoctor")?.hidden === true]);
      // Opening Needs you runs Setup Doctor once if no one has yet.
      {
        const realWS = E._hass.callWS;
        let runs = 0;
        E._hass.callWS = async m => { if (m.type === "nova/get_setup_health") runs++; return realWS(m); };
        E._setupHealth = undefined;
        E._goPlace("home");
        E._goPlace("needs");
        await new Promise(r => setTimeout(r, 30));
        E._goPlace("home");
        E._goPlace("needs");
        await new Promise(r => setTimeout(r, 30));
        E._hass.callWS = realWS;
        checks.push([`9.1 needs: Setup Doctor runs once when Needs you opens (${runs})`, runs === 1]);
      }
      E._liveData = { ...base, suggestions: [], knowledge: { pending: 0, relations: { pending: 0 } } };
      E._knowledge = { facts: [], pending: [], stats: {} };
      E._relations = { pending: [], confirmed: [], cap: 500 };
      E._setupHealth = { checks: [] };
      E._renderPendingFacts(); E._renderRelations(); E._renderData();
      checks.push(["9.1 needs: no summary card when nothing waits", R.getElementById("needsHead")?.hidden === true
        && R.getElementById("needsEmpty")?.hidden === false]);
      E._liveData = base;

      // G. The phone's Menu shows a live figure beside Energy and Setup.
      E._setupHealth = { checks: [{ name: "Vision", key: "vision", status: "warn", detail: "" }, { name: "TTS", key: "tts", status: "down", detail: "" }] };
      const realEnergy = E._presentEnergyData;
      E._presentEnergyData = async () => ({ solar_w: 640 });
      E._orbitEnergy = null; E._orbitEnergyAt = 0;
      E._goPlace("menu");
      await new Promise(r => setTimeout(r, 30));
      E._renderData();
      const val = id => R.querySelector(`.menu-list .nav-tab[data-tab="${id}"] .nav-value`)?.textContent.trim();
      const wantW = (E._orbitValues({ solar_w: 640 }).energy || [])[0];
      checks.push([`9.1 menu: Energy shows its figure, Setup its problems (${val("energy")} / ${val("setup")})`,
        !!wantW && wantW !== "—" && val("energy") === wantW && val("setup") === "2 problems"
        && !R.querySelector('.place-nav .nav-value')]);
      E._presentEnergyData = realEnergy;
      E._setupHealth = { checks: [] };

      // H. On the phone bar the current place is coloured text, not a filled pill.
      const bar = E._phoneBarCss("");
      const rule = (bar.match(/\.place-bar \.nav-tab\[aria-current="page"\]\{[^}]*\}/) || [""])[0];
      const fg = (rule.match(/[;{]color:var\(--([a-z0-9-]+)\)/) || [])[1];
      const barBg = ((bar.match(/\.place-bar\{[^}]*\}/) || [""])[0].match(/background:var\(--([a-z0-9-]+)\)/) || [])[1];
      const lum = h => { const c = h.replace("#", "").match(/../g).map(x => parseInt(x, 16) / 255).map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
      const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => m - n); return (y + 0.05) / (x + 0.05); };
      const TH = window.customElements.get("nova-panel").THEMES || {};
      const poor = Object.keys(TH).filter(k => {
        const t = TH[k].tokens || {};
        return !fg || !barBg || !t[fg] || !t[barBg] || ratio(t[fg], t[barBg]) < 4.5;
      });
      checks.push([`9.1 phone: the current place on the bar is coloured text that reads at 4.5:1 (${fg} on ${barBg}; ${poor.join(",") || "all"})`,
        /background:none/.test(rule) && /box-shadow:none/.test(rule) && !!fg && poor.length === 0]);
    } catch (err) { checks.push([`9.1: the checks ran to the end (${err.message})`, false]); }
    window.history.replaceState(null, "", "/");
    E.remove();
  }

  // Nova 9: every place has an address. Home Assistant's route picks the
  // place; a click pushes the new address; Back and refresh follow it.
  {
    const pushed = [], events = [];
    const realPush = window.history.pushState.bind(window.history);
    window.history.pushState = (s, t, url) => { pushed.push(String(url)); };
    const replaced = [];
    const realReplace = window.history.replaceState.bind(window.history);
    window.history.replaceState = (s, t, url) => { replaced.push(String(url)); return realReplace(s, t, url); };
    const onLoc = () => events.push("location-changed");
    window.addEventListener("location-changed", onLoc);
    const realScrollTo = window.scrollTo;
    let scrollY = 0;
    window.scrollTo = (x, y) => { scrollY = typeof x === "object" ? x.top : y; };
    const P = document.createElement("nova-panel");
    P._presentFirstMs = 60000;
    P.route = { prefix: "/nova", path: "/foo" };
    document.body.appendChild(P);
    P.hass = hass;
    await new Promise(r => setTimeout(r, 200));
    const R = P.shadowRoot;
    try {
      checks.push(["route: an unknown address opens Home", P._currentTab === "home"]);
      P.route = { prefix: "/nova", path: "/needs-you" };
      const a = P._currentTab;
      P.route = { prefix: "/nova", path: "/setup" };
      checks.push([`route: the address picks the place (${a}, ${P._currentTab})`, a === "needs" && P._currentTab === "setup"]);
      P.route = { prefix: "/assistant", path: "/energy" };
      checks.push([`route: a panel served elsewhere still works (${R.querySelector('.nav-tab[data-tab="security"]')?.getAttribute("href")})`,
        P._currentTab === "energy" && R.querySelector('.nav-tab[data-tab="security"]')?.getAttribute("href") === "/assistant/security"
        && R.querySelector('.nav-tab[data-tab="home"]')?.getAttribute("href") === "/assistant"]);
      P.route = { prefix: "/nova", path: "/knowledge" };
      pushed.length = 0; events.length = 0;
      P._render(); P._render(); P._render();
      checks.push(["route: a background redraw keeps the place and pushes nothing", P._currentTab === "knowledge" && pushed.length === 0]);
      R.querySelector('.nav-tab[data-tab="activity"]').click();
      checks.push([`route: a tap changes the address without adding a Back step (pushed ${pushed.join(",") || "none"}, replaced ${replaced.slice(-1)})`,
        pushed.length === 0 && replaced[replaced.length - 1] === "/nova/activity" && events.length === 1 && P._currentTab === "activity"]);
      const h = R.querySelector("h1.place-title");
      checks.push(["route: focus moves to the new place's heading after a click",
        !!h && h.getAttribute("tabindex") === "-1" && R.activeElement === h && /Activity/.test(h.textContent)]);
      window.history.replaceState(null, "", "/nova/activity?view=decisions");
      P._currentTab = "home"; P._render();
      P.route = { prefix: "/nova", path: "/activity" };
      checks.push([`route: ?view= opens that log view (${P._logView})`, P._logView === "decisions"]);
      window.history.replaceState(null, "", "/");
      const first = R.querySelector("a, button, input, select, textarea, [tabindex]:not([tabindex='-1'])");
      checks.push(["route: a skip link comes first and goes to the page", first?.classList.contains("skip-link")
        && first.getAttribute("href") === "#placeMain" && !!R.getElementById("placeMain")]);
      P.route = { prefix: "/nova", path: "/knowledge" };
      scrollY = 0;
      window.scrollY = 400; window.pageYOffset = 400;
      R.querySelector('.nav-tab[data-tab="chat"]').click();
      window.scrollY = 0; window.pageYOffset = 0;
      R.querySelector('.nav-tab[data-tab="knowledge"]').click();
      await new Promise(r => setTimeout(r, 20));
      checks.push([`route: each place keeps its scroll position (${scrollY})`, scrollY === 400]);
      P.route = { prefix: "/nova", path: "" };
      pushed.length = 0; replaced.length = 0;
      P._openSettingsCard("Cameras");
      const cam = Array.from(R.querySelectorAll(".settings-card")).find(c => (c.getAttribute("data-search") || "").includes("cameras"));
      checks.push(["route: a jump to a settings card opens Setup at its address",
        P._currentTab === "setup" && pushed.length === 0 && replaced.join() === "/nova/setup" && !!cam && !cam.hidden]);

      // A phone has Home Assistant's menu button, so you can leave Nova.
      P.narrow = false;
      const wideBtn = R.getElementById("haMenuButton");
      const css = P._css();
      checks.push(["phone exit: the menu button is hidden on a wide screen",
        !!wideBtn && /\.ha-menu-btn\{[^}]*display:none/.test(css)
        && /\.wrap\.narrow \.ha-menu-btn\{[^}]*display:inline-flex/.test(css)]);
      P.narrow = true;
      const btn = R.getElementById("haMenuButton");
      let toggled = null;
      const onToggle = (e) => { toggled = e; };
      window.addEventListener("hass-toggle-menu", onToggle);
      btn?.click();
      window.removeEventListener("hass-toggle-menu", onToggle);
      checks.push([`phone exit: the menu button opens Home Assistant's sidebar (${btn?.getAttribute("aria-label")})`,
        !!toggled && toggled.composed === true && R.querySelector(".wrap")?.classList.contains("narrow")
        && btn?.tagName === "BUTTON" && btn.getAttribute("aria-label") === "Open Home Assistant menu"
        && !!btn.querySelector("svg[aria-hidden='true']")]);
      checks.push(["phone exit: the menu button is a finger's size",
        /\.ha-menu-btn\{[^}]*min-width:44px[^}]*min-height:44px/.test(css)]);
      P.narrow = false;
    } catch (err) { checks.push([`route: the checks ran to the end (${err.message})`, false]); }
    P.remove();
    window.history.pushState = realPush;
    window.history.replaceState = realReplace;
    window.removeEventListener("location-changed", onLoc);
    window.scrollTo = realScrollTo;
  }

  // 10.0.0: a suggestion goes to Home Assistant's automation editor through
  // the clipboard; Nova installs nothing.
  {
    const YAML = "alias: Porch on at 18:00\ntriggers: []\n";
    const realPath = window.location.pathname + window.location.search;
    const realClip = Object.getOwnPropertyDescriptor(navigator, "clipboard");
    const realItem = global.ClipboardItem;
    let reply = { ok: true, alias: "Porch on at 18:00", yaml: YAML };
    let asked = [], items = [], moved = 0, toasts = [];
    const onMove = () => { moved += 1; };
    const onToast = (e) => { toasts.push(e.detail && e.detail.message); };
    window.addEventListener("location-changed", onMove);
    window.addEventListener("hass-notification", onToast);
    global.ClipboardItem = class { constructor(data) { this.data = data; } };
    const clipboard = (write) => Object.defineProperty(navigator, "clipboard",
      { configurable: true, value: write && { write } });
    const pd = JSON.parse(JSON.stringify(PANEL));
    pd.suggestions = [{ id: 77, description: "Porch light on at 18:00", confidence: 0.9, yaml: "{stored: json}" }];
    const ws = async (m) => {
      if (m.type === "nova/get_panel_data") return JSON.parse(JSON.stringify(pd));
      if (m.type === "nova/suggestion_yaml") { asked.push(m.suggestion_id); await new Promise(r => setTimeout(r, 5)); return reply; }
      if (m.type === "nova/list_automation_trials") {
        return { trials: [{ id: 1, suggestion_id: 9, automation_id: "1766400000000", name: "Porch at dusk", run_count: 2 }] };
      }
      return hass.callWS(m);
    };
    // A fresh card each time, on Needs you, with the counters at zero.
    const card = async () => {
      const el = document.createElement("nova-panel");
      el._presentFirstMs = 60000;
      el.hass = { ...hass, callWS: ws };
      document.body.appendChild(el);
      await new Promise(r => setTimeout(r, 200));
      el._goPlace("needs");
      await new Promise(r => setTimeout(r, 30));
      window.history.replaceState(null, "", "/nova/needs-you");
      asked = []; items = []; moved = 0; toasts = [];
      return { el, c: el.shadowRoot.querySelector('.new-sug[data-sug-id="77"]') };
    };
    const settle = () => new Promise(r => setTimeout(r, 40));
    const stayed = () => window.location.pathname === "/nova/needs-you" && moved === 0;
    try {
      clipboard(async (list) => {
        items.push(...list);
        for (const it of list) await it.data["text/plain"];
      });
      let { el, c } = await card();
      c.querySelector(".new-sug-open").click();
      checks.push(["handover: the copy starts in the click itself", items.length === 1]);
      await settle();
      const blob = items.length ? await items[0].data["text/plain"] : null;
      const text = blob && await blob.text();
      checks.push(["handover: exactly Nova's YAML is copied", asked.join() === "77" && text === YAML]);
      checks.push([`handover: the automation editor opens (${window.location.pathname})`,
        window.location.pathname === "/config/automation/edit/new" && moved === 1]);
      checks.push(["handover: Home Assistant's own message says what to do next, as Nova's page is gone",
        toasts.length === 1 && /^Copied\. Paste it into the editor, then save\./.test(toasts[0])]);
      el.remove();

      for (const [name, write] of [["no clipboard", undefined], ["a refused copy", async () => { throw new Error("NotAllowedError"); }]]) {
        clipboard(write);
        ({ el, c } = await card());
        c.querySelector(".new-sug-open").click();
        await settle();
        const box = c.querySelector(".new-sug-yaml");
        checks.push([`handover: ${name} shows the YAML, selected, and stays on the page`,
          !box.hidden && box.value === YAML && box.selectionStart === 0 && box.selectionEnd === YAML.length
          && el.shadowRoot.activeElement === box
          && /Copy this, then add it in the automation editor/.test(c.querySelector(".new-sug-status")?.textContent || "")
          && stayed() && !c.querySelector(".new-sug-open").disabled]);
        el.remove();
      }

      reply = { ok: false, reason: "It would unlock a door." };
      let copied = 0;
      clipboard(async (list) => { for (const it of list) await it.data["text/plain"]; copied += 1; });
      ({ el, c } = await card());
      c.querySelector(".new-sug-open").click();
      await settle();
      checks.push(["handover: a refusal shows its reason, copies nothing and opens nothing",
        /It would unlock a door\./.test(c.querySelector(".new-sug-status")?.textContent || "")
        && copied === 0 && stayed() && c.querySelector(".new-sug-yaml").hidden]);

      // Keyboard and screen reader use, and a poll that redraws the cards.
      const note = c.querySelector(".new-sug-status");
      checks.push(["handover: a message on the card is announced", note.getAttribute("role") === "status"]);
      reply = { ok: true, alias: "Porch on at 18:00", yaml: YAML };
      clipboard(undefined);
      const see = c.querySelector(".new-sug-yaml-btn");
      see.focus(); see.click();
      see.disabled = false; see.blur(); see.disabled = true;   // what a browser does to a disabled button
      await settle();
      checks.push(["handover: focus returns to the button that was used", el.shadowRoot.activeElement === see]);
      see.click();
      await settle();
      checks.push(["handover: an old message goes when the automation is shown or hidden", !note.textContent]);
      c.querySelector(".new-sug-open").click();
      await settle();
      pd.suggestions = [{ id: 78, description: "Hall lamp off at 23:00", confidence: 0.95 }, ...pd.suggestions];
      await el._fetchLiveData();
      await settle();
      const kept = el.shadowRoot.querySelector('.new-sug[data-sug-id="77"]');
      const keptBox = kept.querySelector(".new-sug-yaml");
      checks.push(["handover: a new suggestion arriving keeps the text being copied, still selected",
        kept !== c && !keptBox.hidden && keptBox.value === YAML && el.shadowRoot.activeElement === keptBox
        && keptBox.selectionEnd === YAML.length
        && /Copy this/.test(kept.querySelector(".new-sug-status").textContent)
        && el.shadowRoot.querySelector('.new-sug[data-sug-id="78"] .new-sug-yaml').hidden]);

      el._goPlace("knowledge", { force: true });
      await el._fetchAutomationTrials();
      checks.push(["handover: Created by Nova names the automation, with no Always",
        /Porch at dusk/.test(el.shadowRoot.textContent) && !/1766400000000/.test(el.shadowRoot.textContent)
        && !el.shadowRoot.querySelector(".new-trial-always")]);
      el.remove();
    } catch (err) { checks.push([`handover: the checks ran to the end (${err.message})`, false]); }
    window.removeEventListener("location-changed", onMove);
    window.removeEventListener("hass-notification", onToast);
    if (realClip) Object.defineProperty(navigator, "clipboard", realClip); else delete navigator.clipboard;
    global.ClipboardItem = realItem;
    window.history.replaceState(null, "", realPath);
  }

  // ── 9.13.0: the repairs watcher's box on Needs you, administrators only ──
  {
    const realWS = hass.callWS;
    const repairCalls = [];
    const rows = [
      { domain: "spook", issue_id: "unknown_entity_x", hash: "h1", title: "Unknown entity in a script",
        explanation: "A script points at light.old, renamed to light.new on 3 Dec.", offers: ["approve", "open"],
        options: ["remove", "ignore"], fixable: true },
      { domain: "zha", issue_id: "old_firmware", hash: "h2", title: "Old radio firmware",
        explanation: "The Zigbee radio runs old firmware.", offers: ["ignore", "open"], options: [], fixable: false }];
    hass.callWS = async (m) => {
      if (m.type && m.type.startsWith("nova/repairs_")) {
        repairCalls.push(m);
        return m.type === "nova/repairs_list" ? { repairs: rows } : { outcome: "fixed" };
      }
      return realWS(m);
    };
    const mount = async (admin, stayHome) => {
      const el = document.createElement("nova-panel");
      el._presentFirstMs = 60000;
      document.body.appendChild(el);
      el.hass = { ...hass, user: { id: admin ? "u-admin" : "u-kid", is_admin: admin } };
      await new Promise(r => setTimeout(r, 200));
      if (stayHome) return el;
      el._goPlace("needs", { force: true });
      await new Promise(r => setTimeout(r, 30));
      return el;
    };
    try {
      // 9.13.4: the Needs you badge counts repairs before Needs you is opened.
      const H = await mount(true, true);
      const homeBadge = H.shadowRoot.querySelector('.nav-tab[data-tab="needs"] .nav-badge');
      checks.push(["repairs: on Home the Needs you badge already counts the repairs",
        repairCalls.some(c => c.type === "nova/repairs_list") && H._needsCounts().repairs === 2
        && !!homeBadge && homeBadge.textContent.includes(String(H._needsCounts().all))]);
      H.remove();
      repairCalls.length = 0;
      const A = await mount(true);
      const box = A.shadowRoot.getElementById("needsRepairs");
      const found = box?.querySelectorAll(".repair-row") || [];
      checks.push([`repairs: an administrator sees the Repairs box with two rows (${found.length})`,
        found.length === 2 && /renamed to light\.new/.test(box.textContent)]);
      checks.push(["repairs: the fixable row has Remove, the other has Ignore, both link to Repairs",
        !!box?.querySelector('[data-repair-approve="remove"]') && box.querySelectorAll("[data-repair-ignore]").length === 1
        && box.querySelectorAll('a[href="/config/repairs"]').length === 2]);
      checks.push(["repairs: the summary has a Repairs 2 chip",
        Array.from(A.shadowRoot.querySelectorAll("#needsFilters [data-needs-filter]")).some(c => /Repairs 2/.test(c.textContent))]);
      // 9.13.2: only Remove asks first and is red; Keep it only ignores.
      const keep = box?.querySelector('[data-repair-approve="ignore"]');
      const remove = box?.querySelector('[data-repair-approve="remove"]');
      const asked = [];
      const realConfirm = window.confirm;
      window.confirm = (m) => { asked.push(m); return true; };
      keep?.click();
      await new Promise(r => setTimeout(r, 30));
      checks.push(["repairs: Keep it is a plain button that never asks first",
        !!keep && /Keep it/.test(keep.textContent) && !keep.classList.contains("danger") && !asked.length
        && repairCalls.some(c => c.type === "nova/repairs_approve" && c.option === "ignore")]);
      checks.push(["repairs: Remove is red", !!remove && remove.classList.contains("danger")]);
      window.confirm = realConfirm;
      box?.querySelector('[data-repair-approve="remove"]')?.click();
      await new Promise(r => setTimeout(r, 30));
      checks.push(["repairs: Remove calls nova/repairs_approve with the option and hash",
        repairCalls.some(c => c.type === "nova/repairs_approve" && c.issue_id === "unknown_entity_x"
          && c.option === "remove" && c.hash === "h1")]);
      A.remove();
      repairCalls.length = 0;
      const K = await mount(false);
      checks.push(["repairs: a non-administrator has no Repairs box and never asks for the list",
        !K.shadowRoot.getElementById("needsRepairs") && !repairCalls.length]);
      K.remove();
    } catch (err) { checks.push([`repairs: the checks ran to the end (${err.message})`, false]); }
    hass.callWS = realWS;
  }

  // ── 9.15.0: update approvals' box on Needs you, administrators only ──
  {
    const realWS = hass.callWS;
    const updCalls = [];
    let restart = [];
    const rows = [
      { entity_id: "update.demo_lights", name: "Demo Lights", installed: "1.0.0", latest: "1.1.0",
        summary: "Fixes the login loop.", release_url: "https://example.invalid/r", key: "update.demo_lights|1.1.0" },
      { entity_id: "update.demo_locks", name: "Demo Locks", installed: "2.0.0", latest: "2.1.0",
        summary: "No release notes. Update to 2.1.0", release_url: null, key: "update.demo_locks|2.1.0" }];
    hass.callWS = async (m) => {
      if (m.type && m.type.startsWith("nova/updates_")) {
        updCalls.push(m);
        if (m.type === "nova/updates_list") return { updates: rows, restart };
        if (m.type === "nova/updates_install") return { outcome: "installed", restart };
        return { outcome: "restarting" };
      }
      return realWS(m);
    };
    const mount = async (admin, stayHome) => {
      const el = document.createElement("nova-panel");
      el._presentFirstMs = 60000;
      document.body.appendChild(el);
      el.hass = { ...hass, user: { id: admin ? "u-admin" : "u-kid", is_admin: admin } };
      await new Promise(r => setTimeout(r, 200));
      if (stayHome) return el;
      el._goPlace("needs", { force: true });
      await new Promise(r => setTimeout(r, 30));
      return el;
    };
    try {
      const H = await mount(true, true);
      checks.push(["updates: on Home the Needs you badge already counts the updates",
        updCalls.some(c => c.type === "nova/updates_list") && H._needsCounts().updates === 2]);
      H.remove();
      updCalls.length = 0;
      const A = await mount(true);
      const box = A.shadowRoot.getElementById("needsUpdates");
      const found = box?.querySelectorAll(".update-row") || [];
      checks.push([`updates: an administrator sees the Updates box with two rows (${found.length})`,
        found.length === 2 && /Fixes the login loop/.test(box.textContent) && /1\.0\.0 → 1\.1\.0/.test(box.textContent)]);
      checks.push(["updates: each row has Install; only the row with notes links them",
        box?.querySelectorAll("[data-update-install]").length === 2
        && box.querySelectorAll('a[href="https://example.invalid/r"][rel="noopener"]').length === 1]);
      A._updates = { updates: [{ ...rows[0], release_url: "javascript:alert(1)" }], restart: [] };
      A._renderUpdates();
      checks.push(["updates: a non-http release_url is not rendered as a link",
        box.querySelectorAll("a").length === 0]);
      A._updates = { updates: rows, restart };
      A._renderUpdates();
      checks.push(["updates: no Restart button while nothing waits for a restart",
        !box?.querySelector("[data-update-restart]")]);
      checks.push(["updates: the summary has an Updates 2 chip",
        Array.from(A.shadowRoot.querySelectorAll("#needsFilters [data-needs-filter]")).some(c => /Updates 2/.test(c.textContent))]);
      restart = ["Demo Lights"];
      box.querySelector('[data-update-install="update.demo_lights"]')?.click();
      await new Promise(r => setTimeout(r, 50));
      checks.push(["updates: Install calls nova/updates_install with the entity and version",
        updCalls.some(c => c.type === "nova/updates_install" && c.entity_id === "update.demo_lights" && c.latest === "1.1.0")]);
      const btn = A.shadowRoot.querySelector("#needsUpdates [data-update-restart]");
      checks.push(["updates: a waiting restart shows a red Restart button",
        !!btn && btn.classList.contains("danger")]);
      const asked = [];
      const realConfirm = window.confirm;
      window.confirm = (m) => { asked.push(m); return false; };
      btn?.click();
      await new Promise(r => setTimeout(r, 30));
      checks.push(["updates: Restart asks first and does nothing on No",
        asked.length === 1 && /Restart Home Assistant now\?/.test(asked[0]) && !updCalls.some(c => c.type === "nova/updates_restart")]);
      window.confirm = () => true;
      A.shadowRoot.querySelector("#needsUpdates [data-update-restart]")?.click();
      await new Promise(r => setTimeout(r, 30));
      checks.push(["updates: Restart on Yes calls nova/updates_restart",
        updCalls.some(c => c.type === "nova/updates_restart")]);
      window.confirm = realConfirm;
      checks.push(["updates: a waiting restart counts as one more in Needs you", A._needsCounts().updates === 3]);
      A.remove();
      updCalls.length = 0;
      const K = await mount(false);
      checks.push(["updates: a non-administrator has no Updates box and never asks for the list",
        !K.shadowRoot.getElementById("needsUpdates") && !updCalls.length]);
      K.remove();
    } catch (err) { checks.push([`updates: the checks ran to the end (${err.message})`, false]); }
    hass.callWS = realWS;
  }

  let ok = true;
  for (const [n, p] of checks) { console.log((p ? "  PASS  " : "  FAIL  ") + n); if (!p) ok = false; }
  console.log(ok ? "\nSMOKE TEST CLEAN" : "\nSMOKE TEST FAILED");
  process.exit(ok ? 0 : 1);
}, 350);
