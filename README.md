<div align="center">

# Nova AI Assistant

A home butler for Home Assistant. You talk to it, it watches over your home, and it learns how you live.

<img src="docs/media/command-center.webp" alt="Nova's Home: a side rail of places on the left (Home, Security and Energy, then Needs you, Chat, Activity and Knowledge, with Setup at the bottom), and Nova's glowing core inside turning rings with five live cards round it for security, who is home, energy, indoor and weather" width="100%">

[![HACS Integration](https://img.shields.io/badge/HACS-Integration-41BDF5?logo=home-assistant&logoColor=white)](https://github.com/abz2much/NOVA)
[![Release](https://img.shields.io/github/v/release/abz2much/NOVA?color=00d9ff)](https://github.com/abz2much/NOVA/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

## What Nova is

Nova is a custom integration for Home Assistant. You install it through Home Assistant's Marketplace (or HACS on 2026.10) and it runs inside Home Assistant. There is no extra server, and you don't need a Nova account.

You can talk to Nova by voice or text. Ask it to turn on a light, lock the door or tell you what is open. Ask about your calendar or your solar panels. Once you turn on web research, ask about something on the web too. It also keeps an eye on the house in the background. It tells you about a door left open, a leak or someone at the front door, and it suggests automations based on your routines.

You don't need cameras or voice hardware to start. All you need is Home Assistant and an AI to think with: either a cloud key (Groq, Anthropic, OpenAI or Gemini) or a local Ollama server. Cameras, speakers and more can be added whenever you like.

## How Nova behaves

Nova can control your home when you ask. What it won't do on its own is take big steps without you.

- It never adds an automation itself. It gives you a suggested one ready to paste, and you save it in Home Assistant's own editor.
- It can't unlock a door, open a garage or disarm the alarm by voice or a typed message alone, directly or through a script or scene that does it. Those need a tap on your phone.
- It tells you what it knows. "The lock is locked" means Nova checked. "I sent the command" means it hasn't confirmed yet.
- Before it locks, closes or arms anything, it reads the device again. If it can't read the device, it says so and sends nothing. Arming the alarm with a door or window open asks you first.
- At night, everyday alerts are dropped rather than queued. High alerts go to your phone, and critical ones always speak.
- If a device name is unclear, it asks which one you mean instead of guessing.
- Smoke, carbon monoxide, water leak and confirmed intrusion alerts can't be muted.

## What you need

- Home Assistant 2026.10.0 or newer.
- A way to install community integrations. From Home Assistant 2026.11 this is built in: the Marketplace, under Settings → Marketplace. Adding Nova there needs your GitHub account connected, and the Marketplace asks for it. On Home Assistant 2026.10 you need [HACS](https://hacs.xyz) instead.
- An AI for Nova to use. Pick one: a key from [Groq](https://console.groq.com), Anthropic, OpenAI or Gemini, the address of a local Ollama server, or any OpenAI-compatible server.

Everything else is optional. Cameras are covered in [Camera setup](docs/camera-setup.md). On Home Assistant OS or Supervised, Nova can set up the voice apps (Piper, Whisper and openWakeWord, which Home Assistant used to call add-ons) for you: turn on "Install voice add-ons" in Setup → Anticipation & Memory. On Container or Core installs you add them yourself. [What Nova includes](docs/product-scope.md) lists every core and optional feature.

## Install

1. Add the repository. Click the button below; it opens the Marketplace, or HACS on Home Assistant 2026.10. Or add it by hand:
   - **Marketplace (2026.11 and newer):** Settings → Marketplace → Add from link, enter `abz2much/NOVA`, then select Add.
   - **HACS (2026.10):** open HACS, choose the three dots, then Custom repositories, and add `https://github.com/abz2much/NOVA` as an Integration.

   [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=abz2much&repository=NOVA&category=Integration)

2. Install "Nova AI Assistant" and restart Home Assistant.
3. Go to Settings, Devices & Services, Add Integration, and choose Nova. Enter a key for each cloud provider you use, your Ollama address, or both. Then pick a provider and model for each job. Nova suggests sensible choices and tests each one. Keys are kept in Nova's own settings in Home Assistant ([how they are stored](docs/privacy.md#keys-and-files)).
4. Nova appears in your sidebar. A one time "Nova is ready" notification lists anything that still needs attention.

If you had an older Nova `config.json`, Nova imports it and skips the setup screens.

After every update, refresh the panel with Ctrl+Shift+R (Cmd+Shift+R on a Mac). Your browser caches the dashboard, and the old version can linger.

## Your first five minutes

Open the Nova panel in the sidebar, or talk to Nova through your Assist pipeline. Try:

- "Turn off the lights in the kitchen."
- "What's open in the house?"
- "What's on my calendar tomorrow?"
- "What's the latest news on the Mars mission?" (needs web research, which is off until you choose DuckDuckGo or SearXNG)

Nova's settings live in two places. Day to day settings (AI models, cameras, safety, language) are in the Nova panel under Settings. Routing settings such as which phone to notify, quiet hours and credentials are under Settings, Devices & Services, Nova, Configure. [Getting started](docs/getting-started.md) has a tour of the panel.

## What Nova can do

| You want to | What Nova does | Guide |
|---|---|---|
| Talk to your home | Voice and text conversation, with a calm, dry personality you can turn up or down | [Voice and speakers](docs/voice-and-speakers.md) |
| Type to Nova from the panel | Chat gives each person their own thread. Unlocking, opening and disarming typed in Chat, Assist or the companion app need a tap on your own phone, also when a script or scene would do it, and an automation can't ask for them through Nova | [Safety and security](docs/safety-and-security.md#chat) |
| Find anything in two taps | Eight places in a rail on a computer, or a bottom bar on a phone: Home, Security, Energy, Needs you, Chat, Activity, Knowledge and Setup. Needs you counts what waits for your yes. Each place has its own address, so bookmarks work. On a phone, a menu button opens Home Assistant's sidebar and one Back leaves Nova | [Getting started](docs/getting-started.md#a-tour-of-the-panel) |
| See the house at a glance | Home shows Nova's core inside turning rings that change with its mood, live cards round it (security, who is home, energy, indoor, weather), Nova's latest line, and pop-up cards that settle into place | [Getting started](docs/getting-started.md#a-tour-of-the-panel) |
| Talk to the room you are in | Say "turn off the lights" to a voice satellite and only that room's lights change. "All the lights" still means the whole house | [Voice and speakers](docs/voice-and-speakers.md#commands-for-the-room-you-are-in) |
| Run things with your own words | "Nova, the house is cold" runs the script, automation or scene you link to it. Works offline, with the usual safety checks | [Voice phrases](docs/voice-and-speakers.md#voice-phrases) |
| Keep the home safe | Watches for intrusion, smoke, carbon monoxide, leaks, freezing pipes, and doors or windows left open. Can lock up at night. While your alarm is armed away it trusts the alarm, so a sensor still on from you leaving never reads as an intruder. Reads your own labels (Appliance, Entry Point, Group) instead of guessing from names. The night lock-up only closes doors, garages and gates, never windows or blinds someone may need to get out through, and skips anything you excluded. For an English device command, it checks a tool actually ran before saying it is done, and an English briefing never calls the house secure while something is open. When the alarm goes off it tells you which sensor tripped and what the camera there sees, or, if another panel or an automation set it off, which panel went first and what your cameras saw | [Safety and security](docs/safety-and-security.md) |
| Find out why an automation didn't run | Administrators can ask in chat. Nova reads Home Assistant's own record of the automation's last runs and explains what happened, without changing anything. Needs Home Assistant 2026.12 or newer | [Routines and suggestions](docs/routines-and-suggestions.md#why-didnt-an-automation-run) |
| Check the house is secure | Ask "is the house secure?" and Nova lists what is open, unlocked, disarmed or offline, most serious first. It only looks, it never changes anything | [Safety and security](docs/safety-and-security.md#asking-for-a-security-check) |
| Spot security problems before they matter | Every five minutes Nova checks Home Assistant (new admins and tokens, failed logins, remote access, add-ons, webhooks, updates for locks and cameras), your Zigbee, Z-Wave and Matter radios (pairing left open, new devices), and your network (new devices, port forwards, UPnP). It only reads. The first check sends one summary; after that one phone message per change, with Trust and Snooze buttons for a new device on administrators' phones. Low findings and daily reminders wait for quiet hours to end. Security, Security checks lists the findings with fixes; Snooze always accepts one until it changes | [Safety and security](docs/safety-and-security.md#the-security-watch) |
| Know who comes to the door | Says nothing on a doorbell ring and makes no AI call, so your own automations own the ring. With Visitor still waiting on, it speaks only when someone is still at the door a minute later, the door is shut and someone is home. Uses the names the camera gives for recognition, with no AI. Eufy doorbells and cameras work through either eufy_security or the Anker eufy Integration, using their own sensors. Package Watch and face recognition (Frigate or Double Take) are off until you turn them on. Package photo checks look only at the cameras you pick, and can be turned off to rely only on cameras' own package sensors. It describes your own property, not the road or the neighbours, and stops its own camera analyses at a daily limit (300 by default) | [Cameras and faces](docs/cameras-and-faces.md) |
| Stop being nagged at the wrong time | Knows who is home, who is asleep and when quiet hours are, and speaks to the right person in the right room | [Presence and alerts](docs/presence-and-alerts.md) |
| Hear about Home Assistant repairs in plain words | New repairs reach administrators' phones, explained, with Open Repairs. Remove and Keep it only for 12 of Spook's tidy-up fixes Nova checked; never a restart. Off by default | [Safety and security](docs/safety-and-security.md#home-assistant-repairs) |
| Hear about store updates in plain words | New Marketplace and HACS updates (integrations, dashboard cards, themes and the rest) reach administrators' phones, each summarised from its release notes, with a button that opens it in Home Assistant. Nova never installs or restarts. Off by default | [Safety and security](docs/safety-and-security.md#marketplace-and-hacs-updates) |
| Add a suggested automation in one paste | Copy and open editor copies the finished automation, already checked by Home Assistant, and opens the automation editor. You paste it and save. Nova notices it was added and shows whether it runs. New suggestions also reach administrators' phones, with Open and Reject | [Routines and suggestions](docs/routines-and-suggestions.md#add-a-suggestion) |
| Save effort | Suggests automations from your habits (never one that unlocks, disarms or opens a way in). It leaves out what devices, Home Assistant and your automations already do, and suggests turning off lights left on when everyone is out. It gives morning and evening briefings once you pick a time. Departure alerts, which tell you when to leave for appointments, are off until you turn them on | [Routines and suggestions](docs/routines-and-suggestions.md) |
| Understand your energy | Shows solar, battery and grid in one place, today's totals and a 36 hour outlook with advice. You pick the sensor for your home's total power use, so a wrong guess never shows 0 W all night | [Energy](docs/energy.md) |
| Ease the grid peak | When the house goes over your peak, Nova can turn down the car charger, pause hot water and lower the heat pump, then put them back. Each device starts Off; you choose whether Nova tells you, asks first or just does it. It never touches household appliances or anything sharing a device with a camera, alarm, lock or siren | [Energy](docs/energy.md#easing-the-peak) |
| Solar for hot water and heat pump | Hot water and a heat pump can soak up sun you would otherwise send to the grid, in an order you set with the battery, with hours a day at least and at most, and an optional finish in your cheapest hours overnight. Off until you choose it | [Energy](docs/energy.md#running-on-spare-sun) |
| Charge the car and run the battery | The car charger can charge on spare sun, in your cheap hours to reach a minimum by a set time, or at full speed now; the home battery can help it. The home battery can follow the energy outlook: charge in the cheap window before a dull day and hold its charge for the expensive hours. Every mode is Off until you choose it, and Nova never sells battery power | [Energy](docs/energy.md#charging-the-car) |
| Choose what the AI sees | Turn on **Only what Assist can see** and chat and voice see and control only the devices you exposed to Assist. Safety checks still see everything. When an action fails, passwords, tokens and your home's addresses are hidden from the error text before the AI sees it | [Privacy](docs/privacy.md#what-the-assistant-can-see) |
| Cap what cloud AI costs | Set a **Daily AI limit** in tokens. Over it, cloud AI pauses until midnight, chat and voice answer from Nova's offline commands, and your phone hears once. Camera checks, alerts and local models are never counted or paused | [Settings reference](docs/settings-reference.md) |
| Remember things | Keeps facts you tell it, answers from your manuals and receipts, and can read your email (read only) | [Memory and knowledge](docs/memory-and-knowledge.md) |
| Use Nova's own speech to text, and know who is speaking | Nova Voice ID passes your speech to Whisper and can tell who is speaking (a hint, never a key). Voice data stays on your own machine. Needs the [Nova Voice ID app](https://github.com/abz2much/nova-voice-id). | [Voice ID](docs/voice-and-speakers.md#voice-id) |
| Hear about bad weather | Weather warnings from Met Éireann, the US National Weather Service or a CAP feed | [Weather warnings](docs/weather-warnings.md) |
| Find out why something broke | Checks your setup for problems and explains what it found, with fixes you apply yourself | [Getting started](docs/getting-started.md#when-something-is-not-working) |
| Use the panel with a keyboard or screen reader | Every button and field says what it is and whether it is on, panel titles are headings, focus stays where you were after a save, and a visible ring shows where you are | [Getting started](docs/getting-started.md#a-tour-of-the-panel) |
| Draw the house on a phone, a tablet or by keyboard | The floor plan editor works with a finger or a pen: drag with one finger, pinch to zoom, move two fingers to pan. Or pick an item and move, resize or delete it with buttons or the arrow keys, no dragging needed | [Getting started](docs/getting-started.md#a-tour-of-the-panel) |
| See what Nova did, in plain words | Activity opens with the Nova feed: what Nova told you, sent to your phone or kept quiet about, in plain sentences written without AI calls. Ask Nova on Home answers a question without leaving the page | [Getting started](docs/getting-started.md#a-tour-of-the-panel) |
| Keep only what still matters | Nothing Nova learns, logs or caches is kept past 90 days, and what you have dealt with leaves the panel: a labelled intrusion event, a finished goal. What you chose yourself (facts you told it, confirmed links, your documents, faces and mutes) stays until you remove it | [Privacy](docs/privacy.md) |
| Choose the panel's colours | Pick one of Oriel's twelve themes in Setup: six dark (Deep Teal, Midnight Signal, Plum Dusk, Cocoa Bark, Forest Mint, Slate Harbour) and six light (Classic, Violet Mist, Berry Sky, Quantum Ice, Pine Mist, Ember). Cards are frosted glass with neutral text, and the theme colour marks only what matters. Every theme keeps text easy to read | [Settings reference](docs/settings-reference.md) |

Nova also shows its reasoning. Activity lists every decision it made, why, and how confident it was. You can tell it when a decision was helpful or unnecessary.

<div align="center">
<table border="0">
<tr>
<td width="50%"><img src="docs/media/nova-panel.webp" alt="The Activity place: a card of views at the top, then the Nova feed listing what Nova did in plain sentences" width="100%"></td>
<td width="50%"><img src="docs/media/themes.webp" alt="Nova's Home in the twelve colour themes: six dark (Deep Teal, Midnight Signal, Plum Dusk, Cocoa Bark, Forest Mint, Slate Harbour) and six light (Classic, Violet Mist, Berry Sky, Quantum Ice, Pine Mist, Ember)" width="100%"></td>
</tr>
<tr>
<td align="center"><em>What Nova did, in plain words, in Activity.</em></td>
<td align="center"><em>Twelve colour themes, dark and light, picked in Setup.</em></td>
</tr>
</table>
</div>

## Nova on your dashboards

Nova adds entities to its Nova device, so any dashboard can show what it is doing.

| Entity | Shows |
|---|---|
| Status | ready, quiet, napping, lockdown or observer off |
| Quiet | on while anything is shushed, with what is muted and until when |
| Nap ends | when the current nap ends |
| Lockdown | on while lockdown is active |
| Last announcement | when Nova last spoke, and what it said |
| Next reminder | how many reminders are due in the next 24 hours, and the first five |
| Briefing | when the latest briefing ran, and its text |
| Camera summary | the latest camera summary and the last five |
| Energy note | one sentence on today's energy use against the same time yesterday |
| Suggestions | how many automation suggestions are waiting, and the first ten |

Services for dashboard buttons: `nova.shush` takes `minutes` to lift itself later, and `nova.suggestion_dismiss` dismisses a suggestion by its id (admin users only).

## Choosing an AI

You can use a cloud AI, a local one, or both. Each of Nova's jobs (conversation, reasoning, camera analysis and so on) can use a different one.

- **Cloud** (Groq, Anthropic, OpenAI, Gemini) is the easiest start. Your requests go to that provider, and you pay their normal usage rates.
- **Local** (Ollama) keeps everything on your own network and costs nothing per request, but needs a computer with a decent graphics card.
- **Offline** is covered too. If the internet drops, Nova keeps handling routine events and simple commands such as "turn on the lamp" or "lock the door" on its own.

You can change providers any time under Settings, AI Models. See [Getting started](docs/getting-started.md).

## Privacy

Everything Nova learns and stores stays in your Home Assistant, mostly in the `nova/` folder of your config directory. Nova has no cloud service and no telemetry. It never sends anything on its own.

Data leaves your network only when you turn on a feature that needs it:

- The AI provider you chose, for the messages Nova sends it.
- Web research (DuckDuckGo or your own SearXNG), email, weather and hazard feeds, and travel times, if you enable them.
- A text to speech service, if it isn't the local Piper voice.

If you run Ollama and the local Piper voice, nothing leaves your network. Wearable and sleep data are never sent to a cloud AI. Camera images are not kept, apart from confirmed intrusion snapshots, which are stored privately and shown only in your panel. The full list is in [Privacy and your data](docs/privacy.md).

## Languages

Nova follows Home Assistant's language, and you can choose another under Settings, General. The setup dialog is available in 21 languages. The panel is translated in all 20 of its languages. Danish, Finnish, Italian, Norwegian Bokmål, Portuguese, Romanian, Slovak, Turkish and Ukrainian have not yet been read by a native speaker, so corrections are welcome. Nova asks the voice to speak your language when the voice supports it. Safety alerts are translated for English, French, German, Spanish, Italian, Dutch, Portuguese, Polish, Russian and Ukrainian. See [Translating Nova](docs/translating.md) if you'd like to help.

## Common questions

**Nova doesn't speak.** Check that each room has a speaker assigned under Settings, Room Speakers. Then check Notifications only mode and quiet hours.

**A camera tile is blank.** Nest cameras need an extra step. See [Camera setup](docs/camera-setup.md).

**Nova talks too much.** Lower the banter level, turn on Notifications only, or set quiet hours. Critical safety alerts still speak.

**Nova says nothing about something I expected.** Open Logs, then Decisions. It shows what Nova saw and why it stayed quiet.

**Something isn't working.** Open Setup › Health & Diagnostics and run Setup Doctor. It lists problems with a plain fix for each.

**How do I update?** Update through the Marketplace (or HACS), restart Home Assistant, then hard refresh the panel.

**How do I remove Nova?** Remove the integration under Devices & Services, then uninstall it in the Marketplace (or HACS). Your `nova/` folder stays until you delete it.

**Can I change every setting?** Yes. The full list is in [Settings reference](docs/settings-reference.md).

## Guides

- [Getting started](docs/getting-started.md): setup, AI models, where settings live, a tour of the panel
- [What Nova includes](docs/product-scope.md): core features and the optional ones, and how to set each up
- [Safety and security](docs/safety-and-security.md): intrusion, lockdown, things left open, smoke, leaks and freezing pipes
- [Cameras and faces](docs/cameras-and-faces.md): doorbell, packages and mail, scene memory, faces
- [Camera setup](docs/camera-setup.md): Frigate, Eufy, Nest and go2rtc
- [Weather warnings](docs/weather-warnings.md): Met Éireann, the US National Weather Service or a CAP feed
- [Voice and speakers](docs/voice-and-speakers.md): speakers per room, broadcasts, language, how Nova addresses people
- [Presence and alerts](docs/presence-and-alerts.md): who is home, rooms, sleep, quiet hours, mutes
- [Routines and suggestions](docs/routines-and-suggestions.md): leave alerts, offers, suggested automations, briefings, modes
- [Memory and knowledge](docs/memory-and-knowledge.md): facts, relations, documents, email, web research
- [Voice recognition with your own service](docs/voice-recognition.md): using a speaker recognition service you already run
- [Energy](docs/energy.md): the Energy page and the outlook
- [Host health](docs/host-health.md): watching the machine Nova runs on
- [Settings reference](docs/settings-reference.md): every setting
- [Privacy and your data](docs/privacy.md): what is stored and what leaves
- [How Nova works](docs/how-nova-works.md): for developers and the curious
- [Translating Nova](docs/translating.md): help add or fix a language
- [Roadmap](docs/roadmap.md): ideas under consideration

## Project status

Nova is a solo project and changes quickly. Releases can include breaking changes, so read [CHANGELOG.md](CHANGELOG.md) before you update. It is usable today, but it isn't a set and forget integration yet.

Found a bug or have an idea? Issues and pull requests are welcome.

## Credit and licence

Nova includes work originally created by sam3gp8 and is distributed under the [MIT License](LICENSE).
