# Privacy and your data

This page is for anyone who wants to know what Nova stores, where it keeps
it, and what ever leaves your home network.

Nova is local first. Everything it learns and stores stays inside your Home
Assistant, mostly in the `nova/` folder of Home Assistant's config directory
(`/config/nova/` on Home Assistant OS and Container). Nova follows whatever
config directory Home Assistant reports, so it never writes outside it.
There is no Nova cloud and no telemetry. Nova never sends anything anywhere
on its own initiative.

## What the assistant can see

Home Assistant lets you choose which devices its voice assistants can see:
Settings, Voice assistants, Expose. With **Only what Assist can see** on
(Setup, General), Nova's chat and voice follow the same list. A device you
haven't exposed isn't named in what Nova sends the AI, the AI can't look it
up or control it, and Nova's offline commands don't find it by name or room.

Some things still see every device, because missing one could leave the home
unsafe: safety monitoring, "is the house secure?", lockdown and the goodnight
routine. "Lock all doors" and "close all blinds" also cover every lock and
cover, so none is left unlocked or open while Nova says it is done. A voice
phrase you linked to a script or scene still runs it.

The switch is on for new installs. An install from before 9.10.0 keeps it off,
so nothing changes until you turn it on.

## How long anything is kept

Nothing Nova learns, logs or caches is kept for more than 90 days. Once a
day Nova deletes what is older and shrinks the files to match. That covers
what it said, the action log, the Decisions view, AI use totals, learned
facts and links still waiting for review, removed links, replaced
suggestions, finished reminders, timed actions, follow-ups and goals,
routines not seen, copies of chat turns in memory search (30 days, like
chats), trials
nobody has used, learned device and convenience models, the intrusion log,
the doorbell log, camera summaries, the habit and reasoning caches, the
fault history and `nova.log`. Chats and the activity log go after 30 days.

What you chose stays until you remove it: facts you stated or confirmed,
links you confirmed, your documents, your face roster, mutes, approvals,
repeating reminders, open goals, suggestions you added or dismissed (so
a dismissed one is never offered again) and routine alert patterns you
stopped.

## What is stored, and where

### Learned routines

- Learned behaviour lives in `patterns.db` (the state changes and commands
  Nova uses to suggest automations), the per person routines table, and the
  reasoning cache. All of it is local SQLite. State changes and commands are
  deleted after 90 days (`data_retention_days` can make that 7 to 90), and
  the database file is shrunk when they are.
- State change records keep a limited note of what caused each change. That
  lets Nova leave out changes made by an automation you already have,
  instead of learning them as a household routine.
- Camera detections that matter (from Eufy, Frigate, Nest or Nova's own
  vision) go into the same table as a short, structured record: the kind of
  thing seen, the camera or area, the source, a confidence number only when
  the source gave one, and a resident's name only when Nova's recognition
  has a fresh, confident match for that camera. Nova never stores an image,
  a face print, the raw data from the camera system or the raw answer from a
  vision model.

### Knowledge and memory

- Curated facts live in `knowledge.db`. Conversation history and
  conversation memory are local SQLite too. Each is kept for the right
  conversation or person, not searched across everyone. You can edit and
  erase them from the panel.
- Memory and documents use Nova's own SQLite search. A `nova_memory` folder
  from a version before 8.40.0 (the old ChromaDB store) is left on disk, and
  still goes into backups, until you delete it.
- With semantic search turned on, each confirmed fact also gets a vector
  (`fact_vectors` in `knowledge.db`) so Nova can find it by meaning. The
  fact text is sent only to the Ollama server you set up, and forgetting a
  fact deletes its vector too.

### Chat

Chat keeps one thread per Home Assistant user, with the conversation
id `nova_chat_` followed by the user's id. A thread can only be used by its own
user.

- Each message and reply is a row in `conversations.db` and is also kept in
  Nova's conversation memory, like any other conversation. Rows are purged
  after 30 days, or sooner if `data_retention_days` is set below 30.
- **NEW CHAT** clears your thread in memory and deletes your rows for it from
  `conversations.db` at once. Other people's threads are not touched.
- The messages shown in the panel are kept in the browser page only, and are
  gone when it is reloaded.
- If your account has a person entity, Nova can use what it knows about that
  person in the thread. If not, Chat uses household facts only and nothing
  personal.
- Chat replies are never spoken.

### Relations

Nova keeps a small map of how things relate, for example "house member owns
bike" or "child's room adjacent_to hallway", in `knowledge.db`.

- Every relation starts as pending, whoever or whatever proposed it. Only a
  person confirming it in Needs you makes it live.
- Nova can't confirm a relation, and there is no tool for it to do so. It
  can only propose one, drop a pending one, and look up confirmed ones.
  Facts are different: Nova can still confirm a pending fact with you in
  conversation.
- Only confirmed relations reach the AI, as a short fenced block of up to 12
  links, or the lookup tool.
- Nothing works out relations by itself.
- The table holds at most 500 live links. At that limit new proposals are
  refused, and nothing is removed to make room.
- A relation you remove stays removed for 90 days, unless you state it again
  yourself.

### Decisions and activity

- `decisions.db` holds the Decisions view's evidence, confidence and the
  feedback you gave. Each Observer alert decision leaves one short entry: the
  event, the reading it used, only the facts it relied on (who was home,
  asleep, quiet hours, with their source and time) and what delivery did. The
  home's full state is never copied in. Routine alerts (anticipation alerts
  and what happened to each) are kept here for 90 days.
- Home's cards are built from live readings and kept in memory
  only. The reminders card uses `nova/get_reminders`, which sends only each
  reminder's label, time and whether it is due.
- Timed actions are kept in `reminders.db`: the device, what to do, when, and
  the Home Assistant account that asked. Finished ones are deleted after 90
  days.
- Provider Activity keeps daily totals: number of calls, model, token counts
  and timings. It never keeps the questions, answers, tool details, images
  or keys behind a call.

### Documents

Anything you put in `/config/nova/documents` for Nova to search, plus its
index and vectors. Nova only ever reads inside that folder.

### Scene memory

Off by default, and you choose to turn it on. When on, Nova keeps the text
of what its cameras described, never images or faces, in `scene_memory.db`,
so it can answer "where did I last see my keys?". Entries expire after 14
days by default (you can choose 1 to 90 in Setup), each camera keeps a
limited number, and Setup has a button to forget everything. Questions
you ask about a camera are never stored.

### Camera pictures

Pictures Nova looks at on request are not kept. The one exception is
confirmed intrusion snapshots: Nova keeps the last 40 for the panel's review
and labelling history. They are stored privately under `/config/nova/`,
never in a folder a web browser can reach, and the panel only gets them over
its own signed in connection. A photo in a push notification is a short
lived, cryptographically signed copy that expires and deletes itself.
Recording is Frigate's job, and under your control.

### Faces

The Faces card's list of residents is saved in `nova/face_roster.json`, names
only, and readable only by Home Assistant's own user. Nova has no face
engine of its own and keeps no face images.

### Voices

With the Nova Voice ID app, voice samples and the voice profiles made from
them live only in the app, on your own machine. Nova keeps none: no audio,
no voice prints. It holds the app's address and token in
its settings, and, for a single request, the app's result (who it thinks
spoke, and how sure it is), which is logged as numbers and ids, never words.

To delete voice data, use **Setup → Voice & Speakers → Voice ID**:

- **Delete voice** next to a person removes their profile and recordings.
- **Remove learned** removes only the samples learned from everyday use. The
  ones you recorded stay.
- **Delete all voice data** removes everyone's.

**Backups.** The app leaves voice data out of Home Assistant backups, so
voices never leave the machine, even inside a backup file. After restoring a
backup, or moving to a new machine, record each person's voice again. The
app's token is in the backup, so Nova keeps working.

### Wearables

Off by default. When you turn it on, Nova reads the wearable sensors Home
Assistant already has, for comfort context, such as being quieter when a
sleep sensor says you are resting. This context only reaches the AI when you
use a local Ollama provider. With a cloud provider (Groq, OpenAI, Anthropic
or Gemini) it is held back completely, so heart rate and sleep readings
never leave your network. It is not medical: Nova never diagnoses, raises
alarms about, or interprets a reading clinically. Anything worrying is for
your own device or a medical professional.

### Keys and files

- AI provider keys and the Voice ID token live in Nova's own settings in Home
  Assistant (its config entry). Home Assistant does not encrypt these: they
  are plain text in its `.storage` folder, and in its backups unless you
  encrypt those. Home Assistant's own integrations keep their keys the same
  way.
- Nova never shows a saved key again, only whether one is set. Removing Nova
  removes the keys in its settings.
- Nova never writes `secrets.yaml`. It reads it for keys that earlier versions
  put there, and for two you add yourself if you use those features: the email
  password and the n8n key.
- After the update to 10.0.0, a notice in **Settings → Repairs** names the old
  lines you can delete from `secrets.yaml`. If you once had a
  `secrets.yaml.nova.bak`, an older Nova made it and it holds keys too: delete
  it as well.
- Nova's config file and its state backups are readable only by Home
  Assistant's own user.
- Only an administrator, or an automation, can make or restore a state backup.
  The archive must be in `/config/nova_backups`, and it may hold only Nova's own
  files. An archive with anything else in it is refused whole, and nothing
  is written.
- Errors shown to the AI and the panel carry only the type of error, not
  file paths or library details. Diagnostics downloads show only settings
  that can't identify anyone, such as switches and numbers. People, trackers,
  calendars, zones and Home Assistant users appear as `person_1`, `user_1` and
  so on. Passwords, tokens and web addresses are removed from every value,
  including error lines and the log tails, and so are the words people said
  to Nova or typed. Camera names stay.

## What leaves your network

Only what the features you turn on need:

- The AI and vision providers you chose, for the messages Nova sends them.
  For Gemini, Nova keeps the conversation itself and asks Google not to
  store it (`store` is off on every request). Google still processes what
  Nova sends under its own terms, as with any cloud provider.
- The text to speech service you chose, if it isn't the local Piper voice.
- Only if you turn them on:
  - web research, through DuckDuckGo or your own SearXNG;
  - read only email, over IMAP;
  - hazard feeds: Met Éireann, a CAP feed you set, or the USGS, NWS and
    NASA EONET feeds;
  - Google Maps travel times for leave alerts, through Home Assistant's own
    integration;
  - the public OpenStreetMap router (`router.project-osrm.org`), when departure
    alerts are on and you have set no routing server of your own. It receives
    the start and end coordinates of a journey. Set your own OSRM URL to avoid
    this;
  - the optional n8n specialist bridges.

Each one is used only when the feature that needs it runs. Home Assistant,
not Nova, holds the keys for the integrations it uses.

Opening the panel contacts no other site: its fonts ship with Nova.

## What never leaves

- If you run everything through Ollama and a local text to speech voice,
  nothing leaves your own network.
- Wearable and sleep data never go to a cloud AI.
- Voice samples and profiles never leave the Nova Voice ID app's machine,
  and are left out of backups.
- Camera images are never stored, apart from confirmed intrusion snapshots,
  which stay on your machine.
- Nova never sends anything to a Nova service, because there isn't one.

## See also

- [Memory and knowledge](memory-and-knowledge.md): facts, relations and documents
- [Cameras and faces](cameras-and-faces.md): scene memory and faces
- [How Nova works](how-nova-works.md): storage and security in more detail
