# Nova Voice and Speakers

Nova talks through Home Assistant's voice pipeline and speaks its alerts on
the speakers you choose. This guide covers the voice set up, which speaker
Nova uses where, the language it speaks, and how it addresses people.

## What it does

- Answers you through the Assist pipeline, on a voice satellite or in chat.
- Speaks alerts and briefings in the room they matter to, or on the whole
  house speakers for broadcasts.
- Speaks in the language you choose, and addresses whoever is home by the
  name they prefer.
- Removes markdown from anything it speaks, so lists and bold text read as
  plain sentences.

## What it needs

- [ ] **A voice pipeline.** Install Piper, Whisper and openWakeWord in Home
  Assistant. On Home Assistant OS or Supervised, Setup → Anticipation &
  Memory links to them. Turn on "Create the voice pipeline" there, and at
  the next restart Nova creates an Assist pipeline with itself as the
  conversation agent. Nova never installs an app or changes a pipeline it did
  not create. On Container or Core, create the pipeline in
  **Settings → Voice Assistants**.
- [ ] **Optional: voice satellites**, such as ESP32-S3 boards running Assist
  or Wyoming satellites. Google speakers work for replies and announcements.
- [ ] **Speakers in Home Assistant**, as media players.
- [ ] **One speaker per room** in **Setup → Room Speakers**.

## Which speaker Nova uses

- **Room Speakers.** The one speaker Nova may use in each room, plus a
  general fallback. Nova never speaks through any other device in that room.
- **Satellite → Speaker.** An override for a satellite that should not use
  its room's speaker.
- **Announcement Speakers.** The speakers whole house broadcasts use, such as
  briefings and Sentinel alerts.
- **Urgency.** A critical alert goes to the broadcast speakers. Below
  critical, quiet hours, sleep and "Notifications only" stop speech: a high
  alert goes to your phone instead, and an everyday alert is dropped. See
  [Presence and alerts](presence-and-alerts.md).

## Commands for the room you are in

Say "turn off the lights" to a voice satellite and Nova changes only the
lights in that satellite's room. The same goes for switches and fans. For
the whole house, say "all the lights".

- The satellite's device needs an area in Home Assistant. Without one, or in
  a room with none of those devices, the command covers the whole house.
- Locks, blinds and garage doors, and anything typed in chat, are not
  narrowed to a room.

## Timed actions

Give a command a time and Nova saves it, then does it when the time comes.
This works in Chat and by voice, but by voice Home Assistant may take the
command before Nova (see
[When Home Assistant takes it first](#when-home-assistant-takes-it-first)).
Put the command first, as in the table, and it works without the AI. Said
another way, such as "turn the lamp off in 10 minutes", it goes to the AI.

| You say | Nova does |
| --- | --- |
| "Turn off the lamp in 10 minutes" | Turns it off then |
| "Turn on the porch light at 7pm", "set the hall temperature to 20 tomorrow at 7am" | Does it then |
| "Turn on the desk fan for an hour", "turn on the lamp until 9pm" | Turns it on now and off afterwards |
| "Turn on the lamp at 7pm for an hour" | Turns it on at 7pm and off at 8pm |
| "What timed actions are waiting?" | Lists them |
| "Cancel the timed action for the lamp", "cancel all timed actions" | Cancels them |

- It works for lights, plugs, switches, fans and heating temperatures.
- It never works for locks, covers, alarms, scenes, scripts or media. Nova
  also refuses a switch with a word such as door, gate, garage, lock or alarm
  in its name, because it may open or guard something. A group with one in it
  is refused too. Nova can't tell what a switch does if its name doesn't say.
- Nova needs one set time, up to 7 days ahead. It changes nothing for "later",
  "every day", "on Friday", "at sunset", "if I'm out" or "when I leave".
- "At 7" means the next 7 o'clock, morning or evening. With "tomorrow", Nova
  asks which one you mean.
- Asking again for the same device and action replaces the earlier time. Up to
  50 can wait at once.
- "For an hour" needs something to go back to. If Nova can't read how the device
  is set now, it says so and changes nothing.
- After "for an hour", Nova puts the device back only if nobody has changed it
  since.
- If a second "for" on the same device does the opposite, both ends still count.
  "On for 30 minutes" and then "off for 10 minutes" turns it back on after the
  10, and off when the 30 are up.
- Timed actions survive a restart. If Nova wasn't running at the time, it still
  switches things off or puts them back, up to 24 hours late. It doesn't switch
  things on late. It tells you instead.
- If the device isn't responding, Nova tries for 5 minutes and then tells you.
- Nova checks again when the time comes. If you can no longer control the
  device, or it is no longer shared with Nova, nothing happens and Nova says so.

### When Home Assistant takes it first

Home Assistant has delayed commands and timers of its own. When **Prefer
handling commands locally** is on in your Assist pipeline, it checks each
command before Nova and keeps the ones it understands. This covers voice and
Home Assistant's own Assist box, not Nova's Chat. The switch is in
**Settings → Voice assistants**, inside the pipeline, and is on by default
when you create a pipeline there.

| You say | Who takes it with the switch on |
| --- | --- |
| "Turn off the lamp in 10 minutes", "in 1 hour" | Home Assistant |
| "Set a timer for 5 minutes" | Home Assistant |
| "Turn off the lamp at 7pm", "in an hour", "for 30 minutes" | Nova |

A reply such as "Command will be executed in 10 minutes" comes from Home
Assistant, even though you hear it in the same voice. For a delayed command
like that one:

- Nova doesn't know about it, so it can't list or cancel it. "Cancel all
  timers" doesn't cancel it either.
- Home Assistant forgets it if it restarts.
- When the time comes, Home Assistant sends the command to Nova as if you had
  just said it.

With the switch off, everything in this table goes to Nova.

## The voice

Nova speaks with Home Assistant's default voice and never forces one of its
own. By default it uses a free local Piper voice. Turn on **Use Home
Assistant default voice** and it uses the speech engine of your preferred
Assist pipeline instead, for example Home Assistant Cloud or ElevenLabs.

## Voice phrases

Link something you say to something Nova runs. Say "Nova, the house is
cold" and Nova runs your heating boost script. Set them up in **Setup →
Voice & Speakers → Voice Phrases**.

### Add a phrase

1. Press **+ Add a voice phrase**.
2. Give it a name, such as "House is cold".
3. Add up to 10 ways of saying it: "the house is cold", "I'm cold", "it's
   freezing in here".
4. Pick what to run: a script, an automation, a scene, a shell command, or
   **Advanced** for any other service Nova may use, with entity ids and
   JSON data.
5. Optional: the reply. Empty means "Done". `{addr}` adds ", sir" or however
   Nova addresses whoever is home; `{honorific}` adds just that word.
6. Save. Then try a few sentences in **Try a sentence**. It shows which
   phrase would match and never runs anything.

### Flexible or exact

- **Exact** needs the same words. Case, punctuation, "Nova" at the start and
  "please" are ignored, and "I'm" is the same as "im" or "I am".
- **Flexible** (the default) also allows small differences: "the house is a
  bit cold" matches "the house is cold", and a one letter slip in a longer
  word is fine. It refuses near misses on purpose:
  - **Opposites.** "Turn off the heating" never matches "turn on the
    heating". This also means "the house is cold, warm it up" matches
    nothing, because "warm" is the opposite of "cold".
  - **Not.** "The house is not cold" or "isn't cold" never matches.
  - **Questions.** "Is the house cold?" never matches.
  - **Long sentences.** A sentence that only contains your phrase among many
    other words does not match.
  - **Ties.** If two phrases match equally well, neither runs.

### Let the AI pick it by meaning

Turn on **Let the AI pick this by meaning** and the AI may run the phrase
when what you said clearly means it, even if the words differ ("it's a bit
nippy in here"). Only phrases with this on are shown to the AI, at most 50,
and never a shell command. The AI can only run a phrase you set up; it can
never add or change one.

### Safety

- Every target goes through Nova's usual permission check, and every run is
  in Activity.
- **Say it exactly and it runs.** Saying one of a phrase's sayings word for
  word counts as your OK, so it runs straight away, by voice or in Chat, even
  with Voice Confirmation on. "Nova" at the start, punctuation and "I'm"
  against "I am" don't matter.
- **A looser match asks first** when Voice Confirmation is on and the phrase
  runs a script, an automation or a scene. On a voice satellite Nova asks
  itself, with just the phrase's name ("House is cold?"); say yes on the same
  satellite (see [Confirming by voice](#confirming-by-voice)). In Chat it is
  handed to the AI to ask, so Activity shows two rows for it: the
  phrase's own row, blocked as "handed to agent", and the row of the tool
  that asked. The card's "Asks first" note is about these looser matches.
- **Unlock, open and disarm** (and toggling or setting the position of a
  cover) still need a tap on your phone when asked by voice or in Chat,
  even when you say the phrase exactly. A phrase
  can't ask for that tap, so such a phrase runs nothing there: Nova says it
  needs confirming and can't ask for that right now. Say it the usual way
  instead ("unlock the front door"). Saying a phrase exactly never skips any
  question for unlock, open, disarm or calling off an intrusion.
- A phrase with several targets runs only when every target is allowed. If
  one needs confirming, none of them runs.
- Nova only says what it sent. Home Assistant can't say when a script has
  finished, so the reply never claims it worked.
- If a phrase needs confirming and Nova is offline, it says it can't ask
  right now and runs nothing.

### Shell commands

Nova never runs files itself. A shell command phrase calls one of Home
Assistant's own `shell_command` services, set up in `configuration.yaml`.
It runs without asking, and the AI can never pick it.

To make one ask first, turn on Voice Confirmation, then add the command to
`voice_confirm_entities` in `/config/nova/config.json`, and reload Nova
(**Settings → Devices & Services → Nova → ⋮ → Reload**):

```json
"voice_confirm_entities": ["shell_command.heat_boost"]
```

This only works while Voice Confirmation is on. The same list exempts an
entity from asking when you write it with a `!`, such as
`"!script.heating_boost"`.

### Offline

Matching and running happen on your Home Assistant, so phrases work in the
Chat and while the AI is offline. Only picking by meaning needs the AI.

### What comes first

1. Home Assistant answers first when it can. A sentence trigger in one of
   your own automations with the same words wins. So does anything Home
   Assistant handles itself when **Prefer handling commands locally** is on
   in your Assist pipeline, including some
   [timed commands](#when-home-assistant-takes-it-first).
2. Then your voice phrases.
3. Then Nova's own built in commands, such as "turn on the kitchen light".
4. Then the AI.

## Confirming by voice

With **Voice Confirmation** on, Nova asks before it runs a scene, a script,
an automation or anything else that needs your OK. When you asked on a voice
satellite:

1. Nova asks in its own reply, on the same speaker its replies to that
   satellite use (your **Satellite → Speaker** pairing, else the room's
   speaker). For a voice phrase it asks with just the phrase's name, such as
   "House is cold?"; otherwise its reply ends with "Shall I go ahead?". It
   never plays a separate question in another room.
2. The satellite keeps listening for your answer, even with **Continued
   conversation** off. When the reply plays on a separate speaker, the mic
   opens once the speaker has finished.
3. Say **yes** ("Yes", "go ahead", "do it") on the **same satellite** within
   60 seconds, and Nova runs it. Say **no** ("No", "cancel") and it won't.
   Anything else drops the question, and Nova answers what you said as
   usual.

What to know:

- Only the satellite you were asked on can say yes. A yes on another
  satellite, in Chat or in the panel does nothing, and leaves the
  question waiting.
- A yes that confirms a risky action, such as unlocking, is accepted in English
  only. A no is accepted in the languages Nova writes its alerts in.
- If two satellites hear your yes at the same moment, the one that hears it
  first can take it and nothing runs. Ask again.
- The question waits 60 seconds and is forgotten on a restart.
- Unlock, open and disarm, toggling or setting the position of a cover, and
  calling off an intrusion, still need a tap on your phone by voice. A spoken
  yes never replaces that tap.
- A yes runs what a voice phrase, or a scene, script or automation, held. Other
  actions that need confirming (a device, a plan, a mode, or one of Home
  Assistant's own tools) still ask in the reply. For those, say the full
  request again after Nova asks.
- Activity shows the run as "approved".

### Answering after Nova reopens the mic

When Nova keeps a satellite listening after its own question (for example
"Shall I raise both to 22 degrees?"), your answer continues that same
conversation, so a plain "Yes" is understood. This lasts 60 seconds and only
on that satellite.

### Answering a question in a spoken alert

Off by default. Set `proactive_question_listen` to `true` in `config.json`
and a spoken alert that ends in a question mark (for example "The garage door
is still open. Shall I close it?") opens the microphone of the satellite in
that room once the speaker has finished. Nova is told the question it just
asked, so a plain "Yes" is understood.

- It only listens on a satellite that spoke the alert or sits in the same
  area as the speaker that did. With none, nothing opens.
- High and critical alerts never wait for an answer.
- Nothing is spoken twice: the alert is said once, then the microphone opens.

Replies on a voice satellite are kept to one or two short sentences, and
never talk about voice phrases, tools or how Nova works. Chat replies are
unchanged.

## Voice ID

Nova Voice ID is Nova's own speech to text. It needs the Nova Voice ID app,
installed from [github.com/abz2much/nova-voice-id](https://github.com/abz2much/nova-voice-id).
The app passes your speech to the Whisper app and gives back Whisper's words
unchanged. From app 0.2.0 it also says whose voice it heard. Nova logs that on
every voice turn and, once you turn it on, uses it to tell who is speaking
(see "Telling who is speaking" below). It is off by default.

1. Install and start the Nova Voice ID app.
2. In Nova, open **Setup → Voice & Speakers → Voice ID**. The app fills in
   its address and token when Nova finds it. If it doesn't, paste the address
   from the app's log (it looks like `tcp://<name>:10350`) and the token from
   the app's Configuration tab. The status says **Connected**, with the app's
   version and Whisper's models.
3. Pick a **Fallback speech to text**, usually your Whisper entity.
4. In Home Assistant, open **Settings → Voice assistants**, pick your
   assistant, and set its speech to text to **Nova Voice ID**.

If the app is stopped or can't be reached, Nova hands the audio to the
fallback, so voice keeps working. If the app stops halfway through a
sentence, that one request fails; say it again. Activity shows one STT
line per request (app, fallback or error, and how long it took) and, for each
voice turn, a **VOICE** line with the app's result: status, best match,
scores, seconds of speech and the satellite. Never your words. Settings →
Diagnostics shows a **Voice ID** row.

A value you type in the address or token field always wins. The app only
fills a field that is empty or still holds what it filled in last time.

### Telling who is speaking

**Speaker recognition** in the Voice ID card is off by default.
With it off, Nova behaves as before and the VOICE lines just collect scores. Turn it on once the scores look right (see "Tuning" below). Then, on a
voice turn:

- A **known** voice is the strongest sign of who is talking. It counts for
  more than "only one person is home", so if Alice is home alone but the app
  knows Bob's voice, Nova takes it to be Bob.
- A short or unsure follow up on the **same satellite** within 60 seconds of a
  known one keeps that speaker, more weakly. It never carries across
  satellites.
- Nova tells the AI who it thinks is speaking, as a hint ("not sure" when the
  app wasn't sure), so replies and "who am I?" use the right name.
- "Remember that I like…" is filed against that person.
- The VOICE line ends with Nova's decision, for example
  `→ Bob (home_prior+voice, 0.93)`.
- Nova also uses that person for which private facts it brings into the
  conversation and for the conversation history, just as it does with who is
  home and faces.

**Voice is a hint, never a key.** Unlocking, opening a door, disarming and
calling off an intrusion ignore voice completely and still need a tap on your
phone. A spoken "yes" to a confirmation works exactly as it did. Voice never
logs anyone in, and typed Chat always uses the person you are logged in as.

### Learning from everyday use

**Improve voices from everyday use** sits under the identity switch and is off
by default. It needs "Speaker recognition" on and the Nova Voice
ID app 0.3.0 or newer. When it's on, Nova adds a sample from an ordinary voice
command to that person's voice, so it keeps up with how they sound day to day
(a cold, a new room, the morning voice). It only does this when it is very
sure who spoke:

- the app is sure it's that person, with a good score, and the command lasted
  at least 2 seconds;
- something other than voice agrees, on its own: they are the only one home,
  a camera clearly saw their face, or they are the only one seen in that
  satellite's room, and nobody else is likely to be there;
- it was an ordinary command on a voice satellite that Nova answered, not
  Chat, a recording, a short follow up, a "yes" or "no" to a question, a
  sentence another satellite already answered, or speech Nova ignored;
- the reply has already been given. Learning never slows Nova down and never
  changes an answer.

The app has its own limits on top: the person needs at least 3 recorded
samples, it takes at most 3 learned samples a day per person, and at most 16
in all. Learned samples never replace recorded ones. Activity shows
`… + learned` when one is saved and `… learn refused (refused)` when the app
turned one down.

**To undo it**, press **Remove learned** next to the person. Their recorded
samples stay. The People list shows both counts, for example "8 recorded, 2
learned".

### Tuning

The app decides the status with its own options (in the app's Configuration
tab, not in Nova): `t_known`, `t_maybe`, `m_gap`, `sure_speech_s` and
`min_speech_s`. Use the VOICE lines in Activity to set them:

- Look at `score` for your own commands. Set `t_known` a little below the
  lowest score you see for yourself, and above the scores for other people.
- With two or more people enrolled, `margin` is how far ahead the best match
  was. Raise `m_gap` if people get mixed up; lower it if you often see
  `not_sure` for yourself.
- Short commands come back `not_sure` or `short` when they're under
  `sure_speech_s` or `min_speech_s`. That's expected: the follow up carry
  covers them on the same satellite.
- Turn the switch on once the scores for each person stay clearly apart.

### Recording a voice

The People list shows everyone in Home Assistant (`person.*`), with how many
samples the app has for them. **Hide** tucks away accounts that aren't real
people.

1. Pick the satellite under **Record on**, then press **Record voice** next to
   the person.
2. The satellite says "{name}, after the wake word, please say: …". Say the
   wake word, then the sentence. Nova never reopens the mic, so say the wake
   word each time.
3. Nova answers on that satellite with the next sentence, or "Sorry, once
   more please" when the sample was too short or sounded like someone else.
   After two tries it moves on to another sentence.
4. After 8 samples it says "Thanks, {name}, that's done." The card shows the
   progress as it goes, and **Cancel** stops it.

Record each person on every satellite, because rooms sound different. While a
recording runs, only the turns from that satellite go to it; the others work
as usual. A recording turn never runs a voice phrase, a command or the AI.
After 5 minutes it stops by itself, and it stops after three turns in a row that bring no voice result (the app is down, or that satellite's voice assistant doesn't use Nova Voice ID). Samples already saved are kept.

The sentences are plain ones, never commands or questions, because Home
Assistant answers some sentences itself before Nova hears them.

### Deleting a voice

**Delete voice** removes that person's voice and recordings from the app,
after you confirm. **Delete all voice data** removes everyone's, after two
confirmations.

### Where voice data lives

Only in the Nova Voice ID app, never in Nova. Nova keeps the app's address and
token in its own settings in Home Assistant. The voice
result for a request lives only for that request, and the log lines hold
numbers and ids, not audio or words.

**Backups.** The app leaves voice data (profiles, recordings and scores) out
of Home Assistant backups, so voices never leave the machine, even inside a
backup file. After restoring a backup, or on a new machine, record each
person's voice again. The token is in the backup, so Nova keeps working.

## What it works out by itself

- The satellites and Cast devices it can use, for the speaker cards.
- **Who is home, for the address.** With exactly one person home, Nova uses
  their own address. With nobody home, or more than one person, it uses no
  address at all rather than guess.

## What it will never do on its own

- Use a speaker you have not assigned to a room.
- Force a voice of its own.
- Act on a spoken unlock, or a spoken garage opening, toggle or position
  change, without a tap on your phone. See
  [Safety and security](safety-and-security.md).

## Limits

- Continued conversation (keeping the microphone open after a reply) is off
  by default.
- "Nova speaks" changes the words Nova writes and speaks. It does not change
  which voice is used, Home Assistant's language, or the panel. Nova asks the
  voice to speak that language when the voice says it can. A voice that cannot
  keeps its own default, and English always does. Safety notifications are
  translated into English, French, German, Spanish, Italian, Dutch, Portuguese,
  Polish, Russian and Ukrainian. In other languages they stay English.

## Troubleshooting

| You see | What it means | What to do |
|---|---|---|
| "No rooms found yet." | Home Assistant has no areas | Create areas and assign devices to them. |
| "No satellites found." | No Assist satellites in Home Assistant | Add one, or ignore this card. |
| "No Cast devices found." | No Cast speakers for broadcasts | Add one, or use Room Speakers only. |
| Nova speaks on a TV in that room | That TV is the room's assigned speaker | Pick another in **Setup → Room Speakers**. |
| The voice changed after an update | Nova follows Home Assistant's default voice | Set the voice in your Assist pipeline. |
| A voice phrase does nothing | Another phrase ties with it, the words are a near miss, or Home Assistant answered first | Try the sentence in **Try a sentence**, and check your automations for a sentence trigger with the same words. |
| A phrase says it needs confirming | Voice Confirmation is on, or it unlocks, opens or disarms | Answer the question. For unlock, open or disarm, ask the usual way and tap your phone. |
| You said yes and nothing ran | The yes was on another satellite, came after 60 seconds, or another satellite heard it first | Ask again, and answer on the same satellite. |
| "The app's token doesn't match" | The token in Nova isn't the app's | Copy the token from the app's Configuration tab into the Voice ID card. |
| A recording turn ran a command instead | Home Assistant handled the sentence itself | Use the sentences Nova asks for, word for word. |
| Nova names the wrong person | The app's thresholds let someone else's voice count as known | Check the VOICE lines' scores and raise `t_known` or `m_gap` in the app, or turn the switch off. |
| The Voice ID status says Unreachable | The app is stopped, or the address is wrong | Start the app, and paste the address from its log again. Voice still works through the fallback. |
| Voice stopped working after picking Nova Voice ID | The app is down and no fallback is set | Pick a fallback in the Voice ID card. |

## Settings

Panel, **Setup → General**:

| Setting | What it does |
|---|---|
| Announcements | Master switch for proactive speech. Your own reminders and briefings ignore it. |
| Nova speaks | The language Nova talks and writes in. Auto follows Home Assistant, including its region, such as Brazilian Portuguese, Canadian French, Latin American Spanish, Swiss German or Traditional Chinese. |
| Language | The panel's language. Auto follows Home Assistant. Translated in all 20 panel languages. |

Panel, **Setup → Room Speakers**, **Satellite → Speaker** and
**Announcement Speakers**: see above.

Panel, **Setup → Voice Phrases**: the on/off switch for all phrases, and
your phrases. See [Voice phrases](#voice-phrases).

Panel, **Setup → Person Honorifics**: what Nova calls each person when they
are home alone, or a custom address.

Panel, **Setup → Nova Character & Research**: **Banter level**, from
Plain (no wit) through Dry (occasional wit, the default) to Full (expressive
wit). Urgent or grave events are always spoken plainly.

Panel, **Setup → Anticipation & Memory**:

| Setting | What it does |
|---|---|
| Use Home Assistant default voice | Use your preferred Assist pipeline's speech engine. Off by default. |
| Continued conversation | Keep listening for a follow up after Nova answers. Off by default. |
| Follow me between rooms | Reopen the microphone where you moved to. Needs two or more satellites. |

Panel, **Setup → Voice & Speakers → Voice ID**:

| Setting | What it does |
|---|---|
| App address (`voice_id_uri`) | The Nova Voice ID app's address. Filled in by the app; a value you type wins. |
| App token | The app's token, kept in Nova's own settings. Filled in by the app; a value you type wins. |
| Fallback speech to text (`voice_id_fallback_stt`) | Used when the app can't be reached. |
| Speaker recognition (`voice_id_identity`) | A known voice helps decide who is talking. A hint, never a key. Off by default. |
| Improve voices from everyday use (`voice_id_learning`) | Adds a sample from everyday use when Nova is very sure who spoke. Needs the switch above and app 0.3.0. Off by default. |

In **Configure → Core**, "Call me" is the default address when no person
specific one applies. **Configure → Rooms and speakers** holds the
"Broadcast speakers".

## See also

- [Translating Nova](translating.md): languages and how to help
