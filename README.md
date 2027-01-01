<div align="center">

# Nova AI Assistant

A home butler for Home Assistant. You talk to it, it watches over your home, and it learns how you live.

<img src="docs/media/command-center.webp" alt="Nova's Home: a side rail of places on the left (Home, Security and Energy, then Needs you, Chat, Activity and Knowledge, with Setup at the bottom), and Nova's glowing core inside turning rings with five live cards round it for security, who is home, energy, indoor and weather" width="100%">

[![In the HACS default store](https://img.shields.io/badge/HACS-Default-41BDF5?logo=home-assistant&logoColor=white)](https://github.com/abz2much/NOVA)
[![Release](https://img.shields.io/github/v/release/abz2much/NOVA?color=00d9ff)](https://github.com/abz2much/NOVA/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

## What Nova is

Nova is a custom integration for Home Assistant. It runs inside Home Assistant, so there is no extra server to look after and no Nova account.

Talk to it by voice or text. It can turn on a light, lock the door, tell you what is open, or answer a question about your calendar or solar panels. In the background it watches the house and tells you about a door left open, a leak or someone still waiting at the front door. It also suggests automations based on your routines.

You need Home Assistant and an AI: a cloud key (Groq, Anthropic, OpenAI or Gemini) or a local Ollama server. Cameras, speakers and voice hardware are optional, and you can add them later.

## How Nova behaves

Nova controls your home when you ask. It is careful about anything bigger:

- It never adds an automation itself. It gives you a finished one to paste, and you save it in Home Assistant's own editor.
- Unlocking a door, opening a garage or disarming the alarm by voice or typed message always needs a tap on your phone, even through a script or scene.
- It tells you what it knows. "The lock is locked" means Nova checked. "I sent the command" means it hasn't confirmed yet.
- Arming the alarm with a door or window open asks you first.
- If a device name is unclear, it asks which one you mean.
- At night, everyday alerts are dropped. High alerts go to your phone, and critical ones always speak.
- Smoke, carbon monoxide, water leak and confirmed intrusion alerts can't be muted.

## What you need

- Home Assistant 2026.10.0 or newer.
- From Home Assistant 2026.11, nothing else to install Nova: the Marketplace is built in. On 2026.10 you need [HACS](https://hacs.xyz).
- An AI for Nova to use: a key from [Groq](https://console.groq.com), Anthropic, OpenAI or Gemini, a local Ollama server, or any OpenAI-compatible server.

For voice, install Piper, Whisper and openWakeWord in Home Assistant, then follow [Voice and speakers](docs/voice-and-speakers.md#what-it-needs). [What Nova includes](docs/product-scope.md) lists every core and optional feature.

## Install

1. Find Nova in the store. Use the button below, or search for "Nova AI Assistant" under Settings → Marketplace (Home Assistant 2026.11 and newer) or in HACS (2026.10).

   [![Open your Home Assistant instance and open Nova in the store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=abz2much&repository=NOVA&category=Integration)

2. Install it and restart Home Assistant.
3. Go to Settings → Devices & Services → Add Integration and choose Nova. Enter your AI key or Ollama address, then pick a model for each job. Nova suggests one for each and tests it.
4. Open Nova from the sidebar. A "Nova is ready" notification lists anything that still needs attention.

[Getting started](docs/getting-started.md#installing) explains each step, and how to [update or remove Nova](docs/getting-started.md#updating-and-removing-nova).

## Your first five minutes

Open the Nova panel in the sidebar, or talk to Nova through your Assist pipeline. Try:

- "Turn off the lights in the kitchen."
- "What's open in the house?"
- "What's on my calendar tomorrow?"
- "What's the latest news on the Mars mission?" (needs web research, which is off until you choose DuckDuckGo or SearXNG)

Most settings are in the Nova panel, under Setup. Which phone to notify, quiet hours and keys are in Settings → Devices & Services → Nova → Configure. [Getting started](docs/getting-started.md#a-tour-of-the-panel) has a tour of the panel.

## What Nova can do

| You want to | What Nova does | Guide |
|---|---|---|
| Talk to your home | Voice and text conversation, with a dry personality you can turn up or down | [Voice and speakers](docs/voice-and-speakers.md) |
| Type to Nova from the panel | Chat keeps a separate thread for each person | [Chat](docs/safety-and-security.md#chat) |
| Control the room you are in | Say "turn off the lights" to a voice satellite and only that room's lights change. "All the lights" means the whole house | [Room commands](docs/voice-and-speakers.md#commands-for-the-room-you-are-in) |
| Do it later, or for a while | "Turn off the lamp in 10 minutes", "set the hall temperature to 20 at 7am" or "turn on the desk fan for an hour". It survives a restart, and never works for locks, doors or alarms | [Timed actions](docs/voice-and-speakers.md#timed-actions) |
| Use your own words | "Nova, the house is cold" runs the script, automation or scene you link to it, even offline | [Voice phrases](docs/voice-and-speakers.md#voice-phrases) |
| Know who is speaking | The separate [Nova Voice ID app](https://github.com/abz2much/nova-voice-id) can recognise voices. Voice data stays on your own machine. Nova treats a recognised voice as a hint, so it never unlocks anything | [Voice ID](docs/voice-and-speakers.md#voice-id) |
| Keep the home safe | Watches for intruders, smoke, carbon monoxide, leaks, freezing pipes, and doors or windows left open. It can lock up at night. If your alarm goes off, it says which sensor tripped and what the camera there sees | [Safety and security](docs/safety-and-security.md) |
| Check the house is secure | Ask "is the house secure?" and it lists what is open, unlocked, disarmed or offline, most serious first | [Security check](docs/safety-and-security.md#asking-for-a-security-check) |
| Spot security problems early | Every five minutes it checks Home Assistant, your Zigbee, Z-Wave and Matter radios, and your network for changes such as a new administrator, a port forward or an unknown device. It only reads | [Security watch](docs/safety-and-security.md#the-security-watch) |
| Know who is at the door | Can say when a visitor is still waiting a minute after the bell, and watch for packages. Both are off until you turn them on. It can also use the names your cameras give people | [Cameras and faces](docs/cameras-and-faces.md) |
| Get alerts at the right time | Knows who is home, who is asleep and when quiet hours are, and speaks in the right room or sends it to your phone | [Presence and alerts](docs/presence-and-alerts.md) |
| Hear about bad weather | Warnings from Met Éireann, the US National Weather Service or a CAP feed | [Weather warnings](docs/weather-warnings.md) |
| Get automation suggestions | Learns your habits and suggests automations you don't already have. Copy and paste one into Home Assistant's editor to add it | [Routines and suggestions](docs/routines-and-suggestions.md#suggested-automations) |
| Find out why an automation didn't run | Administrators can ask in chat, and Nova reads the automation's last runs. Needs Home Assistant 2026.12 or newer | [Automation runs](docs/routines-and-suggestions.md#why-didnt-an-automation-run) |
| Start and end the day informed | Morning and evening briefings, and alerts that tell you when to leave for an appointment. Both are off until you set them up | [Routines and suggestions](docs/routines-and-suggestions.md) |
| Understand your energy | Shows solar, battery and grid in one place, with today's totals and advice for the next 36 hours | [Energy](docs/energy.md) |
| Use less from the grid | Can run hot water, a heat pump and the car charger on spare sun, charge the battery in cheap hours, and turn devices down when the house goes over your peak. Every device is off until you choose a mode | [Energy](docs/energy.md#easing-the-peak) |
| Remember things | Keeps facts you tell it and how they relate, answers from your manuals and receipts, and can read your email (read only) | [Memory and knowledge](docs/memory-and-knowledge.md) |
| Understand repairs and updates | Explains new Home Assistant repairs and store updates on administrators' phones, with a button that opens each one. Nova never runs a fix, installs or restarts. Off by default | [Repairs](docs/safety-and-security.md#home-assistant-repairs) and [updates](docs/safety-and-security.md#marketplace-and-hacs-updates) |
| See what Nova did and why | Activity lists what it told you and what it kept quiet about. Decisions shows the reason and how sure it was, and you can mark one as helpful or not | [Checking what Nova did](docs/safety-and-security.md#checking-what-nova-did) |
| Find out why something broke | Setup Doctor checks your setup and gives a fix for each problem it finds | [When something is not working](docs/getting-started.md#when-something-is-not-working) |
| Choose what the AI sees | **Only what Assist can see** limits chat and voice to the devices you exposed to Assist. Safety checks still see everything | [Privacy](docs/privacy.md#what-the-assistant-can-see) |
| Keep each person to their own limits | Typed requests carry the account they came from, so Home Assistant's history names who asked and Nova controls only what that account may control | [Who may control what](docs/safety-and-security.md#what-each-person-may-control) |
| Limit what cloud AI costs | Set a daily limit. Over it, chat and voice use Nova's offline commands until midnight, while alerts and camera checks carry on | [AI limit](docs/getting-started.md#when-something-is-not-working) |
| Show Nova on your dashboards | Entities for its status, last announcement, next reminder, camera events and more | [Dashboard entities](docs/getting-started.md#nova-on-your-dashboards) |

The panel works with a keyboard, a screen reader and touch, and has twelve colour themes.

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

## Choosing an AI

Each of Nova's jobs (conversation, reasoning, camera analysis and so on) can use a different AI, so you can mix cloud and local.

- **Cloud** (Groq, Anthropic, OpenAI, Gemini) is the easiest start. Your requests go to that provider, and you pay its normal rates.
- **Local** (Ollama) keeps requests on your own network and has no charge per request, but needs a computer with a decent graphics card.

If the internet drops, Nova still handles routine events and simple commands such as "turn on the lamp" or "lock the door". You can change AI any time in Setup → AI Models. [The AI roles](docs/getting-started.md#the-ai-roles) explains what each job does.

## Privacy

Everything Nova learns stays in your Home Assistant. There is no Nova cloud service and no telemetry, and most of what it logs or learns is deleted after 90 days at the latest.

Data leaves your network only for the features you use: the AI provider you chose, a cloud text to speech service, or extras you turn on, such as web research, email, weather feeds and travel times. With Ollama and the local Piper voice, and none of those extras, nothing leaves.

Wearable and sleep data never go to a cloud AI. Camera pictures aren't kept, apart from the last 40 from confirmed intrusions. [Privacy and your data](docs/privacy.md) has the full list.

## Languages

The panel and the setup dialog are in English and 20 other languages. Nova follows Home Assistant's language, and you can choose another in Setup → General. Nine of the translations haven't been checked by a native speaker yet, and safety alerts are translated into nine languages besides English. [Translating Nova](docs/translating.md) lists them and explains how to help.

## Common questions

**Nova doesn't speak.** Check that the room has a speaker in Setup → Room Speakers. Then check Notifications only and quiet hours.

**A camera tile is blank.** Nest cameras need an extra step. See [Camera setup](docs/camera-setup.md#nest-cameras).

**Nova talks too much.** Turn on Notifications only in Setup → General, or set quiet hours. Critical safety alerts still speak.

**Nova said nothing about something I expected.** Open Activity → Decisions to see what it saw and why it stayed quiet.

**Something isn't working.** Run Setup Doctor in Setup → Health & Diagnostics.

**The panel looks old after an update.** Refresh it with Ctrl+Shift+R (Cmd+Shift+R on a Mac).

## Guides

- [Getting started](docs/getting-started.md): setup, AI models, a tour of the panel, dashboard entities, updating and removing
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
- [Energy](docs/energy.md): the Energy page, running on solar, the car and the battery
- [Host health](docs/host-health.md): watching the machine Nova runs on
- [Settings reference](docs/settings-reference.md): every setting
- [Privacy and your data](docs/privacy.md): what is stored and what leaves
- [How Nova works](docs/how-nova-works.md): for developers and the curious
- [Translating Nova](docs/translating.md): help add or fix a language
- [Roadmap](docs/roadmap.md): ideas under consideration

## Project status

Nova is a solo project and changes quickly. Releases can include breaking changes, so read the [changelog](CHANGELOG.md) before you update.

Found a bug or have an idea? Issues and pull requests are welcome.

## Credit and licence

Nova includes work originally created by sam3gp8 and is distributed under the [MIT License](LICENSE).
