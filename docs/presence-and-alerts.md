# Nova Presence and Alerts

Nova keeps track of who is home, which rooms are occupied and whether the
house is asleep. It uses that to decide whether something is worth saying,
where to say it, and when to send it to your phone instead. This guide also
covers how to quieten Nova.

## What it does

- **Who is home.** From your person entities, and their phones or other
  trackers.
- **Which rooms are occupied.** From motion, occupancy and presence sensors in
  each Home Assistant area.
- **Whether the house is asleep.** From the sleep state you set, or
  automatically from bedroom occupancy and quiet hours.
- **What is worth saying.** With the Observer on (it is off by default), it
  looks at home events. A cheap first pass decides what deserves a closer
  look, and most decisions are made locally without a cloud call. Safety
  alarms do not need it.
  A door or window opening while nobody is home waits up to 30 seconds for
  someone's phone to say they are home, so your own arrival is not read as
  someone coming into an empty house. Sensors you excluded, appliance doors
  and sensor groups are never treated as ways in.
- **How to say it.** Out loud in the right room, on the broadcast speakers, or
  on your phone, depending on urgency, quiet hours, sleep and your settings.

## What it needs

- [ ] **A person entity for each resident**, with a tracker.
- [ ] **Areas in Home Assistant**, with motion, occupancy or presence sensors
  assigned to them.
- [ ] **Bedrooms and quiet hours** in **Configure**: Rooms and speakers,
  "Bedrooms", and Observer, "Quiet hours start" and "Quiet hours end".
- [ ] **Your phone**: "Phone notify service" in Configure, Rooms and speakers, and the
  devices in the panel's **Setup → Notifications** card.

## What counts as someone being here

- A person entity reading home, or an active motion, occupancy or presence
  sensor.
- A camera's car, animal or package sensor never counts as a person. For
  example `binary_sensor.garage_car_occupancy` says a car is in view, not that
  someone is there. Those detections still work as their own events.
- An entity you exclude in **Setup → Excluded Entities** is ignored here
  too.

## How alerts reach you

Every proactive message follows the same rules in the same order. The full
list is in [Safety and security](safety-and-security.md#how-alerts-reach-you).

- **Critical** alerts (smoke, carbon monoxide, a leak, a confirmed intrusion)
  always speak, on the broadcast speakers, go to your phones, and pass every
  mute.
- During **quiet hours**, or while the house is **asleep**, nothing is spoken.
  A **high** alert goes to your phone instead. An everyday (medium or low)
  alert is dropped. A reminder you set yourself goes to your phone.
- With **Notifications only** on, every proactive message below critical goes
  to your phone instead of the speakers, reminders, package and camera
  announcements, scheduled briefings and the infrastructure audit included.
  If no phone can take it, Nova speaks it on the source's own speakers.
- With **Announcements** off, Nova speaks nothing proactive. High alerts still
  reach your phone. Reminders and briefings you set yourself are not held by
  this switch.

## What it learns by itself

- **Habituation.** If the same notification comes up three days running,
  Nova says "This has come up three days running, so I'll stop mentioning
  it." and then stays quiet about it. These are never quietened this way:
  intrusion, lockdown and freeze alerts, package, doorbell and camera alerts,
  door, window and security sensor alerts, doors and windows left open, and
  anything about a lock, cover or alarm.
- **Adaptive awareness**, if you turn it on. Routine alerts get Helpful and
  Not helpful buttons on your phone. Nova changes its timing only from your
  taps, and only after 5 alerts are rated. Muting or silence never counts.
- Each person's routines, shown in Knowledge under Person Routines.

## What it will never do on its own

- Mute a critical alert, even with a blanket shush on.
- Treat the absence of motion as proof that nobody is home.
- Count a car, an animal or a package as a person.
- Send wearable health data to a cloud model. See Wellbeing below.

## Muting

- **Shush** (`nova.shush`) mutes an entity or a category: appliances,
  doors_windows, presence, energy, security, climate, lights or schedule. With
  no arguments, it silences whatever Nova just said. Shush, mutes and the
  Announcements switch hold Observer, left open, appliance, host health and
  core alerts as well. High ones still reach your phone.
- **Unshush** (`nova.unshush`) undoes it. With no arguments it clears all
  mutes.
- Mutes survive a restart. **Setup › Muted** lists them with an Unmute
  button. When the blanket shush is on, a banner with an Unshush button is
  the first thing on every page.

## Limits

- Room presence depends on your sensors. A room with none is never occupied.
- Sleep in Auto needs bedroom areas, or Nova only knows quiet hours.
- Adaptive awareness needs rated alerts. With few ratings, nothing changes.

## Troubleshooting

| You see | What it means | What to do |
|---|---|---|
| Nova speaks in an empty house | Something reads as present: a motion sensor stuck on, or a tracker reading home | Check the sensor, or exclude it. |
| An alert came to the phone, not the speaker | Quiet hours, sleep, or Notifications only | Check the times in Configure, Observer, and **Setup → General**. |
| Nova went quiet about something | It came up three days running, or it is muted | Check the **Muted** card. Unshush it if needed. |
| "LOCAL-ONLY" on the Observer Tuning card | The cloud models are unreachable | Nova keeps working with its offline Local Mind until they return. |

## Settings

Panel, **Setup → General**:

| Setting | What it does |
|---|---|
| Announcements | Master switch for proactive speech. On by default. Your own reminders and briefings ignore it, and high alerts still go to your phone. |
| Notifications only | Send proactive alerts to your phone instead of speaking them. Critical safety alerts still speak. |
| Cards on Home | The rotating cards beside Nova's core. On by default. See [Getting started](getting-started.md#a-tour-of-the-panel). |
| Sentinel | Doors, windows and locks left open. Garage settings and wording show only when your home has a garage; see Setup → Home & Extras → Home layout → Garage (Auto, Yes or No). |
| Observer | AI event awareness. Off by default. |
| Cognition | Local first look at events, deciding what deserves deeper reasoning. |
| Rich Reasoning | Use the reasoning model first for medium and high priority events. |
| Sleep state | Auto (occupancy + quiet hours), Awake or Asleep. |

Panel, **Setup → Notifications**: the phones or services that get Nova's
alerts. Normal alerts go to every selected device.

Panel, **Setup → Excluded Entities**: entities, domains or labels Nova
should ignore. Presence detection, room routing, the observer and routine
learning all skip them. Nova can still control one if you ask by name. A
label counts whether it is on the entity itself or on its device.

Panel, **Setup → Observer Tuning**: live counts, the cloud link status,
and **Hourly Cap**, the most observer calls per hour (30 by default, 0 for
unlimited).

Panel, **Setup → Anticipation & Memory**:

| Setting | What it does |
|---|---|
| Adaptive awareness | Helpful and Not helpful buttons on routine alerts. Off by default. |
| Adaptive interruptions | Speak less after alerts are repeatedly marked unhelpful. Off by default. |

Panel, **Setup → Wellbeing Context**: lets Nova read a connected wearable
(heart rate, sleep, steps) so it can be quieter when you are resting. Context
only, not medical. Off by default. It only reaches the model when your main
model runs on a local Ollama server.

Only in `/config/nova/config.json`:

| Setting | What it does |
|---|---|
| `cognition_threshold` | How important an event must be before Nova escalates it. |

## Routine alerts

Anticipation alerts are convenience, not safety: "usually has activity by
now", routine start, departure reminder, comings and goings and heading
home. Each one goes through Nova's normal delivery once, and is kept for 90
days with what happened and why.

Open **Activity → Routine alerts** to see each pattern Nova learned, with
its latest message and when it started.

- **Stop** silences only that pattern and **Restart** brings it back. A
  regular departure is one pattern per half hour (weekday 08:30), so a
  usual time that moves by a minute stays the same pattern. A calendar
  leave-time reminder is one pattern per event name: stopping "Ballet"
  stops it for every Ballet event.
- A pattern with no alert for 14 days (a device that was removed, an event
  that ended) leaves the list. A stopped pattern stays, so you can restart
  it.
- No routine alert is given for a device Home Assistant no longer has.
- When your last two phone ratings of one pattern are both Not helpful, the
  view asks whether to stop that pattern. **Keep it** leaves it on and asks
  again only after two more Not helpful ratings in a row. Nothing stops on
  its own.
- Safety and security alerts are never on this list: anything critical,
  intrusion, lockdown and freeze alerts, any alert about a lock, a cover or
  the alarm, and the "less secure than usual" alert.
- Ratings come only from the Helpful and Not helpful buttons on your phone,
  not from the Decisions view.

Until 9.6.0 a second "new path" judged these alerts in shadow and could be
switched on per pattern. It used the same rules as delivery, so it always
agreed, and it was removed.

## See also

- [Settings reference](settings-reference.md): every setting in one place
- [Host health](host-health.md): alerts about the machine Nova runs on
