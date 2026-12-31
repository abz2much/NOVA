# Settings reference

This page lists Nova's main settings in one place, for when you want to know
exactly what a setting does or where to find it. Each feature guide also
lists its own settings.

Settings live in three places:

- **The Nova panel.** Most settings are in Setup, in cards grouped
  as General, Voice & Speakers, Awareness & Safety, Learning & Memory,
  Cameras, and Home & Extras. The search box finds a card by name. A few
  live in other places, such as Energy.
- **Configure.** **Settings → Devices & Services → Nova → Configure** holds
  routing, quiet hours, observer mode, credentials, identity and email.
- **`/config/nova/config.json`.** A few advanced settings have no control
  anywhere else. This file is also where the panel saves its settings, so
  merge changes into it rather than replacing it.

The setting names below are the keys Nova uses in `config.json`. You only
need them if you edit that file by hand.

## AI models and providers

| Setting | Where | What it does |
| --- | --- | --- |
| `llm_provider` and the model for each role | Setup → AI Models | Choose Groq, Gemini, OpenAI, Anthropic, Ollama or a custom endpoint, separately for the Main Agent, Classifier, Reasoning, Vision, Camera Reasoning and Suggestion Review roles. A saved model that is missing from a provider's live list is kept, never quietly replaced. |
| `ollama_base_url` | Setup → AI Models | The Ollama server used by Ollama roles, for example `http://ollama-host.local:11434`. Nova uses Ollama's own chat interface and can list the server's models and what they can do. |
| `custom_base_url` | Setup → AI Models | A separate OpenAI compatible endpoint, used only by roles set to the custom provider. It never takes the Ollama address or another provider's key. |
| Provider credentials | Setup → AI Models, or Configure → Credentials | One key per provider, kept in Nova's own settings in Home Assistant and never shown again. Each role uses only its own provider's key, never another's. |
| `rich_reasoning` | Setup → General → Rich Reasoning | Uses the cloud reasoning model first for medium and high urgency events. It costs a bit more and reasons better. |
| `cognition_threshold` | `config.json` only | How noteworthy an event must be before Nova escalates it. |

## Speaking and alerts

| Setting | Where | What it does |
| --- | --- | --- |
| `observer_enabled` | Setup → General → Observer, or Configure → Observer | Off by default. Lets Nova watch the stream of events in your home and decide what is worth telling you. |
| `output_language` | Setup → General → Nova speaks | Auto (the default) follows Home Assistant's language. Pick a language to make Nova speak and write in it, while Home Assistant and the panel stay as they are. Brazilian Portuguese and Traditional Chinese have their own options. Canadian French (`fr-CA`), Latin American Spanish (`es-419`) and Swiss German (`de-CH`) work on Auto, or when saved another way; the picker then shows the code and keeps it. Safety notifications are translated for English, French, German, Spanish, Italian, Dutch, Portuguese, Polish, Russian and Ukrainian. In any other language they stay in English, while text Nova writes itself follows this setting. Fixed messages, such as package announcements, and the panel itself are not changed by this setting. |
| `ui_theme` | Setup → General → Theme | The panel's colours, the same themes as Oriel. Dark: Deep Teal (the default), Midnight Signal, Plum Dusk, Cocoa Bark, Forest Mint or Slate Harbour. Light: Classic (warm stone and sage), Violet Mist, Berry Sky, Quantum Ice, Pine Mist or Ember. Each is built from a base and an accent colour: cards are glass over a softly lit page, text stays neutral, and the accent marks only what matters (the open tab, "on" states, links, the head). Solar and home keep their own colours in every theme. Every text and status colour stays readable (4.5:1 or better). The change shows at once, on this panel only; Nova itself is not affected. A theme from before 8.78.0 that no longer exists shows as Deep Teal; the old orange Classic was replaced by Oriel's light Classic in 8.80.0. |
| `announcements_enabled` | Setup → General → Announcements | On by default. Master switch for proactive speech. Reminders and briefings you set yourself ignore it, and high alerts still go to your phone. |
| `announce_notify_only` | Setup → General → Notifications only | Off by default. When on, every proactive message below critical goes to your phone instead of being spoken, reminders, package and camera announcements, briefings, the infrastructure audit and hazard alerts included. Critical safety alerts still speak. With no phone that can take a message, Nova speaks it after all. Replies to you are never affected. |
| `hero_card_cycle` | Setup → General → Cards on Home | On by default. Shows a card of live figures beside Nova's core every 9 seconds while the house is awake. |
| `voice_phrases` | Setup → Voice Phrases | Things you say, linked to a script, automation, scene, shell command or another allowed service. Holds the on/off switch (`enabled`, on by default) and up to 100 phrases. Saved only through the card, which checks every phrase; the general settings save can't write it. See [Voice phrases](voice-and-speakers.md#voice-phrases). |
| `voice_confirm_entities` | `config.json` only | Entity ids that must ask first while Voice Confirmation is on, or, written with a leading `!`, never ask. Use it to make a voice phrase's shell command ask first, such as `shell_command.heat_boost`. Reload Nova after editing. |
| Mutes (`nova.shush` and `nova.unshush`) | Setup › Muted, or the services | Entity, category and blanket mutes are saved in `nova/output_mutes.json` and survive a restart. The Muted card lists them with an Unmute button. While the blanket mute is on, a banner at the top of the Command Center says so. Critical safety alerts are never muted. |

## Off until you set them up

Since 8.41.0 these start off on a new install. An install from before 8.41.0
keeps the value it already had. See [What Nova includes](product-scope.md).

| Setting | Where | What it does |
| --- | --- | --- |
| `recognition_source` | Setup → Cameras → Face recognition source | Off, Both, Frigate only or Double Take only. Nothing listens for faces while it is off. |
| `search_backend` | Setup → Nova Character & Research → Web research backend | Off, DuckDuckGo or SearXNG. The AI has no web research tool while it is off. |
| `departure_alerts_enabled` | Setup → Anticipation & Memory → Departure alerts | Leave alerts for calendar events. See [Routines and suggestions](routines-and-suggestions.md). |
| `auto_bootstrap` | Setup → Anticipation & Memory → Create the voice pipeline | Creates an Assist pipeline that uses Nova at the next restart, once a speech-to-text and a text-to-speech app are installed. Home Assistant OS or Supervised only. |

## Removed services

`nova.speak` and `nova.process_intent` were removed in 8.60.0. Use `tts.speak`
to say something and `conversation.process` to run a phrase.

`nova.scene_by_intent`, `nova.routine` and `nova.replay_policy` were removed in
8.59.0. Use `scene.turn_on`, `script.turn_on` or an automation instead.

## Voice ID

All on **Setup → Voice & Speakers → Voice ID**. They need the
[Nova Voice ID app](https://github.com/abz2much/nova-voice-id). See
[Voice ID](voice-and-speakers.md#voice-id).

| Setting | Where | What it does |
| --- | --- | --- |
| `voice_id_uri` | Voice ID → App address | The app's address, such as `tcp://<name>:10350`. Filled in by the app when Nova finds it; a value you type always wins. Empty turns the app off. |
| App token | Voice ID → App token | The app's token, needed to record, list and delete voices. Kept in Nova's own settings in Home Assistant, never in `config.json`. Filled in by the app; a value you type always wins. |
| `voice_id_fallback_stt` | Voice ID → Fallback speech to text | The speech to text entity used when the app can't be reached, usually your Whisper entity. Never Nova Voice ID itself. |
| `voice_id_identity` | Voice ID → Speaker recognition | Off by default. A known voice becomes one of the signals Nova uses to tell who is talking. A hint, never a key: unlocking, opening and disarming still need your phone. |
| `voice_id_learning` | Voice ID → Improve voices from everyday use | Off by default. Needs `voice_id_identity` on and app 0.3.0. Adds a sample from an ordinary voice command when Nova is very sure who spoke. |
| `voice_id_hidden_people` | Voice ID → People → Hide | People hidden from the People list, such as accounts that aren't real people. A list of `person.*` ids. |

## Safety

| Setting | Where | What it does |
| --- | --- | --- |
| `face_stand_down` | Setup → Security Alarm | Off by default. When on, a resident on the Faces list, recognised by Frigate or Double Take at or above the confidence threshold on a camera in the last 3 minutes, stops Nova opening a new intrusion investigation, as long as no unknown face or unexplained person was also seen. It never closes an investigation that is already open, never affects critical alerts, lockdown, freeze warnings or mutes, and every stand down is recorded in the Actions log. A face can be a photo or a lookalike, so treat this as a convenience, not a security control. |
| `hazard_source`, `hazard_counties`, `hazard_push_level`, `hazard_speak_level`, `hazard_night_speak_level` | Setup → Hazard Monitor | Choose Met Éireann, the US National Weather Service or a custom CAP feed. Ireland and the US get their own source by default, and other countries default to Custom. The nearest county is found for you, while an older saved `hazard_counties` list is still honoured, without panel controls. Yellow and above goes to your phone; Orange and above is also spoken outside quiet hours. At night a separate level applies, Red by default, and Off makes every warning phone only. Location overrides are saved only when they differ from Home Assistant's home position. |

The other safety settings, such as the security alarm, automatic lockdown
and the locks left out of lockdown, are described in
[Safety and security](safety-and-security.md#settings).

## Cameras and learning

| Setting | Where | What it does |
| --- | --- | --- |
| `visitor_learning` | Setup → Cameras | Quietly logs strangers and known faces the camera reports. Never spoken, and no AI call. |
| `doorbell_waiting_alert` | Setup → Cameras | Visitor still waiting: speaks only when a person is still seen one to three minutes after a ring, the front door (`arrival_front_door_entity`) has stayed shut and someone is known to be home (unknown counts as nobody). Off by default (since 8.91.0). |
| `doorbell_waiting_speakers` | Setup → Cameras | The speakers for Visitor still waiting. Empty uses the announcement speakers. |
| `package_detection` | Setup → Cameras | Watches for packages and mail at the door. Off until you turn it on (since 8.41.0). |
| `vision_daily_limit` | `config.json` only | How many camera analyses Nova may start by itself in a day, over all cameras. 300 by default; 0 means no limit. A request and the security alarm are never held back. A doorbell press makes no analysis. |
| `ai_daily_token_limit` | Setup → AI Models | Daily AI limit: the tokens in and out Nova may send to cloud AI providers in a day. 0 (the default) is no limit. Over it, cloud calls stop until local midnight, chat and voice answer from Nova's offline commands, and the phones set up for Nova's alerts get one message that day. Local models (Ollama, or a custom endpoint on your network) and camera analysis, camera reasoning, sentinel alerts and connection tests are never counted or stopped. Counts what the providers report, so a provider that reports no usage adds nothing, and the call that crosses the limit still finishes. |
| `ai_prices` | `config.json` only | What you pay for each AI model, so Provider Activity can show an estimated cost. Per million tokens, in your own currency: `{"openai/gpt-4o": {"input": 2.5, "output": 10}}`. The key is `provider/model`, or just the model name. Nova ships no prices, because they change. A model with no price shows no cost. |
| `ai_price_currency` | `config.json` only | The symbol shown before an estimated cost, up to 8 characters. `$` by default. |
| `proactive_question_listen` | `config.json` only | Off by default. When on, a spoken alert that ends in a question mark opens the microphone of the satellite in that room for your answer. Never for high or critical alerts. |
| `data_retention_days` | `config.json` only | How many days of learned history Nova keeps in `patterns.db`, from 7 to 90. 90 by default. Once a day Nova deletes what is older and then shrinks the file to match. Chats and the activity log are kept for 30 days, or for this many days if you set less. |
| `camera_event_learning` | Setup → Learning & Memory → Routine Learning | Feeds detections from Eufy, Frigate, Nest and Nova's own vision into routine learning. On by default, and off whenever Nova's learning itself is off. |
| `camera_event_confidence_floor`, `camera_event_dedup_window` | `config.json` only | The lowest confidence a source may report for a detection to count (0 to 100; 0 turns the filter off) and how many seconds apart two sources must be to count as different detections (300 by default). |
| `camera_historical_awareness`, `camera_awareness_min_observations` | Setup → Learning & Memory → Routine Learning | Adds repeated camera patterns from the past to conversations. It has its own off switch and needs at least 3 to 12 sightings (3 by default) across more than one day. It does nothing while learning or camera event learning is off. |

## Energy

| Setting | Where | What it does |
| --- | --- | --- |
| `energy_agency`, `energy_peak_watts`, `energy_home_meter_entity`, `energy_cost_today_entity`, `energy_cost_net_entity` | Energy → Energy Management | How much say Nova has over your energy devices at the peak (Advisory by default), the whole home peak in watts, the home load sensor (picked, or guessed by name when empty), and your own sensors in a currency for today's cost and net cost. A price per kWh is not accepted as a cost. Without those sensors, the daily report estimates the cost from the Energy dashboard's price. |
| `energy_ev_current_entity`, `energy_hot_water_entity`, `energy_heat_pump_entity`, `energy_device_modes`, `energy_hot_water_min_c` | Energy → Energy devices | The car charger, hot water and heat pump Nova may ease at the peak (found for you when empty), each device's mode (Off by default, Peak, and for hot water and the heat pump Solar with or without battery help, for the car Sun, Solar + off-peak or Now), and the hot water's Min temperature temperature (48 °C). See [Easing the peak](energy.md#easing-the-peak). |
| `energy_ev_switch_entity`, `energy_ev_plugged_entity`, `energy_heat_pump_step_c`, `energy_heat_pump_floor_c` | Energy → Energy devices | The charger's switch and plugged-in sensor (found from its device when empty), and how far Nova lowers the heat pump (2 °C) and its lowest setting (16 °C). |
| `energy_hot_water_sun_c`, `energy_heat_pump_sun_max_c`, `energy_hot_water_run_min_h`, `energy_hot_water_run_max_h`, `energy_heat_pump_run_min_h`, `energy_heat_pump_run_max_h`, `energy_hot_water_overnight`, `energy_heat_pump_overnight` | Energy → Energy devices | Solar: the hot water's Solar target (60 °C), the heat pump's Solar max (23 °C), hours a day at least and at most (0 means none and no limit), and Overnight top-up (Off, Off-peak or Battery). See [Running on spare sun](energy.md#running-on-spare-sun). |
| `energy_ev_at_least_kwh`, `energy_ev_up_to_kwh`, `energy_ev_charge_by`, `energy_ev_min_a`, `energy_ev_max_a`, `energy_ev_battery_help` | Energy → Energy devices | The car: Minimum charge and Maximum charge (kWh this plug-in), Ready by (07:00), lowest current (6 A), highest current (0 means the charger's own) and Battery assist (on). See [Charging the car](energy.md#charging-the-car). |
| `energy_sun_order`, `energy_battery_floor_pct`, `energy_battery_buffer_pct`, `energy_battery_help_gate_w` | Energy → Solar priority | The order the battery, hot water and heat pump get spare sun (battery first), Battery priority below (30%), Battery reserve (50%) and Battery assist threshold (1200 W). |
| `energy_battery_mode`, `energy_battery_select_entity`, `energy_battery_option_normal`, `energy_battery_option_charge`, `energy_battery_option_hold` | Energy → Home battery | Off (the default) or Forecast, the battery's mode select (found when empty) and its options for Normal, Charge from the grid and Hold. See [The home battery](energy.md#the-home-battery). |

## Host health

| Setting | Where | What it does |
| --- | --- | --- |
| `host_health_enabled`, `host_health_alerts_enabled` | Setup → Host Health | Reads Home Assistant's own System Monitor entities for the machine Nova runs on. Awareness and alerts are two separate switches, both off by default. |
| `host_health_mappings`, `host_health_thresholds`, `host_health_persistence_minutes`, `host_health_cooldown_minutes` | Setup → Host Health | Which System Monitor entity to use for a reading (only needed when there is more than one candidate), the alert level for each reading, how long a problem must last before the first alert (2 to 120 minutes), and the shortest gap between repeat alerts (5 to 720 minutes). |
| `infrastructure_audit_sensors`, `infrastructure_audit_area` | Setup → Host Health → Infrastructure audit | The sensors the 15 minute audit checks, and the room it speaks in. Empty by default, which turns the audit off. See [Host health](host-health.md#infrastructure-audit). |

## See also

- [Getting started](getting-started.md#where-settings-live): where settings live
- [Safety and security](safety-and-security.md): safety settings
- [Presence and alerts](presence-and-alerts.md): quiet hours, mutes and sleep
- [Host health](host-health.md): the host health settings explained
