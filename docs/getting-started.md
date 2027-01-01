# Nova Getting Started

Nova is a Home Assistant integration. It runs inside Home Assistant, talks
through your voice pipeline, and keeps an eye on the house. This guide covers
installing it, choosing AI models, where each setting lives, and a short tour
of the panel. Each main feature has its own guide, listed at the end.

## What it needs

- [ ] **Home Assistant 2026.10.0 or newer.**
- [ ] **A way to install community integrations.** From Home Assistant
  2026.11 it is built in: the Marketplace, under Settings → Marketplace. On
  2026.10 you need [HACS](https://hacs.xyz).
- [ ] **At least one AI provider**: a key for Groq, Anthropic, OpenAI or
  Gemini, the address of an Ollama server on your network, or any
  OpenAI-compatible server. You can use more than one.
- [ ] **For voice:** install Piper, Whisper and openWakeWord in Home
  Assistant. On Home Assistant OS or Supervised, Setup → Anticipation &
  Memory links to them; turn on "Create the voice pipeline" there and
  restart. See [Voice and speakers](voice-and-speakers.md).

Cameras, faces, energy and the rest are optional. Add them later.
[What Nova includes](product-scope.md) lists what is core and what is
optional.

## Installing

1. Search for "Nova AI Assistant" and install it, then restart Home
   Assistant. In 2026.11 and newer, search in **Settings → Marketplace**. In
   2026.10, search in HACS.
2. Go to **Settings → Devices & Services → Add Integration → Nova**.
3. **Set up Nova.** Enter a key for each cloud provider you use (Groq API key,
   Anthropic API key, OpenAI API key, Gemini API key), your Ollama address,
   or both.
4. **Choose a provider for each role.** Setup has five roles: Conversation,
   Classifier, Reasoning, Camera reasoning and Vision. Vision also offers
   "Not now (set up later)". The panel's AI Models card calls Conversation
   "Main Agent" and adds a sixth role, Suggestion Review.
5. **Choose a model for each role.** Nova fills in a sensible choice and tests
   each one, including a small test picture for Vision.

Keys are kept in Nova's own settings in Home Assistant, one per provider (see
[Keys and files](privacy.md#keys-and-files)). If Nova finds an old Nova
`config.json`, it imports it and skips these screens.

When setup finishes, a "Nova is ready" notification lists anything that needs
attention. Nova also appears in the sidebar.

## Updating and removing Nova

**To update**, install the new version in the Marketplace or HACS and restart
Home Assistant. Then refresh the browser with `Ctrl+Shift+R` (`Cmd+Shift+R` on
a Mac) so the new panel loads.

**To remove Nova**, delete it under **Settings → Devices & Services → Nova**,
then uninstall it in the Marketplace or HACS and restart Home Assistant. Your
data stays, so you can install Nova again and carry on. To erase it, delete
these from Home Assistant's config folder:

- `nova/`: settings, learned routines, facts, chats and documents. Copy out
  any documents you want to keep first.
- `nova.db`: conversation memory and the document index.
- `nova_backups/`: backups you made with the `nova.backup` action.
- `nova_memory/`: only there if you used a version before 8.40.0.
- `nova_persona.txt`: only there if you wrote your own character for Nova.

An Assist pipeline Nova created also stays. Delete it in **Settings → Voice
assistants**.

## The AI roles

- **Conversation:** talks to you and uses Nova's tools.
- **Classifier:** a cheap first look at each home event.
- **Reasoning:** the deeper look when an event might matter.
- **Camera reasoning:** text only reasoning about what cameras saw.
- **Vision:** looks at camera pictures. It needs a model whose provider
  reports image support. Any provider works, including a local Ollama vision
  model.

To change them later, use the panel's **Setup → AI Models** card. It has
profiles (Hybrid and Local Text move background work to Ollama), a separate
OpenAI-compatible endpoint, and an Ollama context length. Changes are staged
until you press **Apply**. Nova checks them, saves them and reloads itself.
The check is one small test call for each self-hosted role and for each cloud
role you changed. If a self-hosted role fails its test, nothing is saved. If a
cloud role fails, the settings are saved and a message names the role to check,
so a busy provider never stops you saving.

## Where settings live

There are two places.

- **The Nova panel, Setup.** Most day to day settings, in cards grouped by
  task, with a search box.
- **Configure.** In **Settings → Devices & Services → Nova → Configure**:
  - **Core:** "Call me", the directive, your own directive, the conversation
    model, and "Let Nova control the home".
  - **Rooms and speakers:** bedrooms, ground floor areas, the broadcast
    speakers and the phone notify service.
  - **Observer:** observer mode, its model tiers and quiet hours.
  - **Credentials:** add or clear each provider's key.
  - **Identity:** who is speaking. See [Voice recognition](voice-recognition.md).
  - **Email:** the read only inbox. See [Memory and knowledge](memory-and-knowledge.md).

A few advanced settings have no control in either place and are only set in
`/config/nova/config.json`. The guides say when that is the case.

## A tour of the panel

The panel has eight places. On a wide screen they sit in a rail down the left,
in two groups, with Setup apart at the bottom. On a phone, or when Home
Assistant's layout is narrow, a bar at the bottom holds Home, Needs you, Chat,
Security and Menu; Menu lists Energy, Activity, Knowledge and Setup. On a
phone, the menu button at the top left opens Home Assistant's own sidebar, so
you can leave Nova from any place. Every place has its own address, so a
refresh and a bookmark open the same place. Moving between places doesn't add
Back steps: one Back leaves Nova, however many places you opened. Old links to
the panel still open Home.

Home group:

- **Home.** Nova's core and rings with live cards round it, then a line to
  ask Nova something, Operational Mode beside Quick Actions, and Areas.
- **Security.** The intrusion status, Camera Watch and Faces (the faces
  recently named and your list of residents). **Open intrusion log** opens
  the Intrusion log in Activity, which lists only events still waiting for
  you. After you label one it stays for 10 seconds with **Undo**, then leaves.
  See [Cameras and faces](cameras-and-faces.md).
- **Energy.** See [Energy](energy.md).

Nova group:

- **Needs you.** Everything waiting for your yes: Learned Opportunities (new
  automation suggestions), facts Pending Confirmation, and relations waiting
  for a yes. A summary card at the top counts them and has a filter for each
  kind. When Setup Doctor finds a problem it shows here too, with **Open in
  Setup**. A number on the item counts what waits. See
  [Routines and suggestions](routines-and-suggestions.md).
- **Chat.** Type to Nova from the panel. Any Home Assistant user can use it,
  and each person has their own thread. A message can be up to 1000
  characters, you can send 20 a minute, and one at a time. To unlock a door,
  open a cover, garage door or door, disarm the alarm or call off an
  intrusion from here, Nova sends a request to your phone and waits for your
  tap, so link your phone to your person entity. NEW CHAT clears your
  thread. See [Safety and security](safety-and-security.md#chat).
- **Activity.** One card of views at the top: the Nova feed (what Nova did,
  in plain sentences, and the view that opens first), Decisions, Spoken
  History, Actions, the Intrusion log, System Log and Routine alerts (the
  alerts Nova learned from your routines, each with a Stop button, see
  [Presence and alerts](presence-and-alerts.md#routine-alerts)).
- **Knowledge.** A card at the top with a button for each part, then What
  Nova Knows, Relations, Person Routines, and Goals beside the automations:
  Created by Nova, then Filtered by AI review and your Existing Home Assistant
  Automations, folded until you open them.

Apart:

- **Setup.** The setting cards. Its list also holds **Health &
  Diagnostics** (Cognitive Core, core services, Setup Doctor, Provider
  Activity, HOMER, a read only helper that looks into "why is this broken"
  questions, and Presence sensors) and **Muted** (what you asked Nova to
  stop announcing). A dot on Setup means Setup Doctor found a problem.

A dot on Security means an intrusion or a triggered alarm.

Home is Nova's only dashboard. In the middle is Nova itself: a
glowing core inside turning broken rings, in the theme's colour, the same mark
as the icon. It shows what Nova is doing. At rest it turns slowly and
breathes; while Nova is thinking the rings spin fast and the core pulses;
when it speaks, ripples spread from the core; when a card pops up, the rings
brighten on that side; and when the house is asleep it goes dim and slow.

Bigger broken arcs turn round it, at the same pace as its mood, with
five live cards: Security (locks, the alarm or doors), Who's home, Energy
(solar now and the battery), Indoor (temperature and humidity) and Weather.
Tap one to see more beside Nova. Under the greeting is Nova's latest
line, the newest of the sentences in the Nova panel (below). On a phone or a narrow window
the five cards sit under Nova in two columns, without the arcs. With
"reduce motion" turned on in your device, the arcs and cards stay still.

While the house is awake, a card of live figures also comes round beside the
head. The first appears about 15 seconds after the page opens. Each card stays
for 8 seconds and a new one comes every 9; when it ends it shrinks into its
live card, which glows. The cards are the date and time, the next calendar
event and reminders due in the next 24 hours. Energy, security, who is home,
the weather and the indoor temperature already orbit Nova, so they are not
repeated; tap one of those to see its card. A card with nothing to show is
skipped. Cards
stay quiet while the house is asleep, while something is happening on the
head, when the page is hidden and on every other place. Tap a card to dismiss
it. When you ask Nova about energy, a card of the real figures shows at once
for 30 seconds. Turn the rotation off under **Setup → General → Cards on
Home**.

Under the hero, **Ask Nova** sends a question through the same conversation as
Chat and shows the answer there, with a link to open Chat. What Nova did is
listed in **Activity**'s Nova feed, in plain sentences: what it told you, what
it sent to your phone, what it kept quiet about, devices that needed a second
try, and work on your goals and follow-ups. Changes it noticed and let pass
are grouped into one line. These sentences are written by the panel, so they
cost no AI calls.

The Areas panel shows every room Nova watches,
with icons for what each room has, temperature and humidity trends, and a
light switch. A first run checklist shows the main setup steps, and the
Lockdown control asks before it acts.

**Setup → Home & Extras → Home layout** holds the number of stories,
whether you have a garage and a basement, which entity is each door, and the
exit doors you leave the house by. Garage and basement rows only appear when
your home has them.

You draw the house in **Setup → Home & Extras → Floor Plan Editor**:
rooms, outdoor zones, the property line,
windows, doors and dormers, camera positions, and a background image whose
opacity you can change. You can export the plan as JSON to back it up or move
it to another install, and import it again. The editor can also estimate how
much each camera covers.

It works with a mouse, a pen, a finger or the keyboard. With a mouse, drag to
move, scroll or use **+** and **−** to zoom, drag empty space to pan, and
right-click to delete. On a phone or tablet, drag an item with one finger,
pinch with two fingers to zoom and move two fingers to pan; one finger on
empty space still scrolls the page.

Tap or click a room, zone, corner, camera or device pin to pick it. A bar
above the plan then shows its name, with arrows to move it a foot at a time,
Wider, Narrower, Taller and Shorter for a room, and Delete. With the keyboard,
Tab moves from item to item on the plan; the arrow keys move the one you are
on (Shift moves it further), Alt and the arrow keys resize a room, Delete
removes it and Enter opens a device's controls.

The **Rooms** list under the plan renames a room, changes its type or
removes it. **+ Add Room** and **+ Outdoor Zone** add a numbered room or zone
and put you in its name, ready to type over.

Changes are kept only once you press **Save Layout**: until then the editor
says "Unsaved changes." **Reset Default** asks before it replaces your plan.

**Doorbell Training** is a card in the Cameras group of Setup.

Every button and field in the panel tells a screen reader what it is and
whether it is on. With the keyboard, a visible ring shows where you are, and
focus stays in place after you save.

## Nova on your dashboards

Nova adds these entities to its device, so any dashboard or automation can use
them.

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
| Camera event | what a camera last saw at one place, such as a person, a vehicle or a delivered package |

Each place a camera watches gets its own camera event entity, such as
"Driveway camera event", the first time a camera there sees something. To use
one as an automation trigger, check its `event_type` for what was seen.

Two actions are handy for dashboard buttons. `nova.shush` takes `minutes` to
lift itself later. `nova.suggestion_dismiss` dismisses a suggestion by its id.

Some actions are for administrators only:

- `nova.remember` and `nova.forget`
- `nova.lockdown`, to end a lockdown; anyone can start one
- `nova.observer_start`, `nova.observer_stop`, `nova.sentinel_start` and
  `nova.sentinel_stop`
- `nova.backup`, `nova.restore` and `nova.database_purge`
- `nova.train_doorbell_backlog`, which is also **Scan backlog** in the panel
- `nova.suggestion_dismiss` and `nova.security_trust_device`

An automation that starts by itself can use all of them. A dashboard button or
script that uses one is refused when someone who isn't an administrator presses
it. Anyone can still ask Nova in Chat to remember or forget something.

## What it will never do on its own

- Install an automation without your approval.
- Unlock a door, or open, toggle or move a garage door or other cover,
  because of a voice command or a Chat message alone. That always needs a tap
  on your phone.
- Replace a model you saved because a provider's model list did not show it.

## When something is not working

Start with **Setup › Health & Diagnostics**.

- **Setup Doctor** checks your setup and gives a plain fix for each problem.
  It looks at entity references, room speakers, camera overrides, the
  notification services, the Assist pipeline, person entities, the
  integrations Nova needs, saving to disk, the AI roles and Nova's own
  services. It only reads. It never changes anything for you, and it needs a
  Home Assistant admin account.
- **Provider Activity** shows how many AI calls each role made, with the
  model, timings and token totals, and an estimated cost for any model you
  have priced (see `ai_prices` in the settings reference). It never shows
  what was asked or answered. To cap cloud AI use, set **Daily AI limit**
  in Setup → AI Models: over it, cloud AI pauses until midnight and chat
  and voice use Nova's offline commands. Camera checks, alerts and local
  models are never counted or paused.
- **HOMER** is a read only helper. Ask Nova "why is this device
  unavailable?" or "why is Nova slow?" and it looks into it, then tells you
  the likely cause, how sure it is, and what to try next.

To see why Nova did or did not say something, open **Activity → Decisions**.
Each decision shows what Nova saw, how sure it was and which model decided.
**Activity → Actions** lists every command Nova sent
and whether it was confirmed.

## Troubleshooting

| You see | What to do |
|---|---|
| A provider fails its test during setup | Check the key, or that the Ollama address answers from Home Assistant. You can pick another model or provider on the same screen. |
| "Nova is ready" lists problems | Each line has a suggested fix. Run Setup Doctor again in Setup → Health & Diagnostics. |
| The panel looks old after an update | Refresh with `Ctrl+Shift+R`. |
| Vision is "Not now" | Add a vision capable model later in Setup → AI Models. |

## The feature guides

- [Safety and security](safety-and-security.md)
- [Cameras and faces](cameras-and-faces.md)
- [Weather warnings](weather-warnings.md)
- [Voice and speakers](voice-and-speakers.md)
- [Presence and alerts](presence-and-alerts.md)
- [Routines and suggestions](routines-and-suggestions.md)
- [Memory and knowledge](memory-and-knowledge.md)
- [Voice recognition](voice-recognition.md)
- [Energy](energy.md)

More pages:

- [Camera setup](camera-setup.md)
- [Host health](host-health.md)
- [Settings reference](settings-reference.md)
- [Privacy and your data](privacy.md)
- [How Nova works](how-nova-works.md)
- [Translating Nova](translating.md)
- [Roadmap](roadmap.md)
