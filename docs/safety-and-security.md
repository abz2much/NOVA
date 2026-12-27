# Nova Safety and Security

Nova watches for intruders, things left open, and household hazards such as
smoke, carbon monoxide, leaks and freezing pipes. This guide covers what it
needs, what it does by itself, and what it never does without you.

## What it does

- **Hazards.** A smoke, gas, carbon monoxide or water leak sensor is treated
  as critical. It is announced whatever the sensor is called, and no mute or
  quiet hours can silence it. This works on every install, with the
  Observer on or off (since 8.41.0), and goes to the phones as well.
- **Freezing pipes.** When the outdoor temperature reaches 35°F (about 2°C)
  Nova warns once. At 20°F (about −7°C) it raises a critical alert.
- **Left open (Sentinel).** A door open for 10 minutes, a window for 30, a
  garage door for 15, or a door lock unlocked for 20, gets a reminder. A
  garage door counts whether Home Assistant shows it as a sensor or as a
  cover. It repeats at the same interval, so a door says 10, then 20, then
  30 minutes.
  Appliance doors (an oven, microwave or fridge) are left out: a sensor
  with the **Appliance** label, or an appliance name, gets no reminder. An
  **Entry Point** label keeps it in.
  Door and window reminders stay quiet when it is above 10°C outside.
- **Garage or no garage.** Nova shows garage settings and wording only when
  your home has a garage: a garage door cover or sensor, or an area named
  Garage. Set **Setup → Home & Extras → Home layout → Garage** to Yes or
  No to choose yourself. This only changes what you see. Lockdown, the night
  sweep and intrusion check every door the same way whatever it says. The
  basement works the same way: its floor and door rows show only when there
  is an area or floor named Basement or Cellar, a floor below ground level,
  or a mapped basement door, unless you set **Basement** to Yes or No.
- **Intrusion.** Motion inside while the household is away starts an
  investigation. Nova tells you once and keeps watching. It raises the full
  alarm, on every speaker and device, only when it confirms an intruder: a
  real way in through the house, or a person seen on an indoor camera. If
  nobody answers in time without that proof, it sends a softer notice asking
  you to check.
- **Lockdown.** When the alarm is armed, Nova can lock the doors and close
  the covers it controls. It is off until you turn it on. With it on, Nova
  also locks the doors and closes open covers at night while the household
  is asleep. The night sweep closes only door, garage and gate covers that
  can close. It never closes windows, blinds, shutters or curtains, which may
  be the way out of a room in a fire, and never touches anything you have
  excluded from Nova. A cover with no device class is not closed either, so
  give a garage, door or gate cover that device class in Home Assistant. The armed lockdown closes doors, garages, windows and
  gates. About 25
  seconds later the night sweep checks each one, and only says the house is
  secured when every lock reads locked and every cover reads closed. Anything
  that did not take is named and sent to your phones once, then left alone
  until morning. If you unlock or open something the sweep secured, it
  leaves it alone until morning too, and tells you once. It never sends more
  than 12 commands in an hour. Doors and windows
  it cannot close are named so you can close them by hand; a fridge or
  cabinet door, a sensor on your exclude list, or a shed door is not. A door
  or window whose sensor cannot be read is named too ("I can't tell if it's
  closed"), and lockdown never says the home is fully secured while one is.
- **Packages.** A package taken from the door while nobody is home is sent to
  your phones, as well as spoken.

## What it needs

- [ ] **People in Home Assistant**: a person entity for each resident, with a
  phone or other tracker linked to it. Nova uses them to know the house is
  empty.
- [ ] **Motion or presence sensors indoors**, and door and window contact
  sensors.
- [ ] **For hazards**: smoke, gas, carbon monoxide or moisture sensors. For
  freeze alerts, a weather entity, or a sensor named outdoor or outside.
- [ ] **A phone notify service** in Configure, Rooms and speakers, "Phone notify service",
  and the devices to alert in the panel's **Setup → Notifications** card.
- [ ] **Optional: an alarm panel.** One Alarmo panel is found automatically.
  With anything else, pick it in **Setup → Security Alarm**.
- [ ] **Optional: ground floor areas** in Configure, Rooms and speakers,
  "Ground floor areas (for night time intrusion alerts)".

## Who counts as home

Every part of Nova (intrusion, lockdown, packages, briefings and offers)
uses one answer to who is home:

- **Home** when a person reads home, or a device tracker linked to a person
  reads home.
- **Away** when every person reads away (not home, or another zone).
- **Unknown** otherwise, for example a person reading unknown. Unknown is
  never treated as away.
- A device tracker not linked to a person, such as a TV or a hub, does not
  count. If you have no person entities at all, Nova uses your device
  trackers instead.
- Motion never decides who is home.

And one answer to what the alarm means:

| Alarm state | Means |
|---|---|
| Armed away, armed vacation | Nobody should be moving about |
| Armed home, armed night, armed custom bypass | Residents are expected to move about |
| Disarmed, arming, pending, disarming, triggered, unavailable | Says nothing either way |

## One picture of the house

Every 30 seconds Nova takes one snapshot of the house: who is home, the
alarm, whether the house is asleep, quiet hours, what is open or unlocked,
whether lockdown is on, and any open situations. Everything Nova decides in
that moment uses the same snapshot. Anything it cannot read is treated as
unknown, never as away or secure.

## After a restart

Nova saves what it is in the middle of to `nova/situations.json`, so a
restart or a settings reload does not lose it:

- an intrusion investigation carries on (if it was saved in the last 10
  minutes) and can still confirm, without a second first alert;
- a parcel already on the step is not announced again, and its pickup is
  still noticed (saved in the last 24 hours);
- the freeze warning is not repeated.

If the file is missing or damaged, Nova starts fresh, as it always did.

## How alerts reach you

Every proactive message goes through one delivery path (since 8.44.0). It
applies the same rules in the same order, then decides whether the message is
spoken, sent to your phones, or both:

1. **Critical** always speaks and always goes to the phones. Nothing holds it.
2. A **mute**, **shush**, the hourly limit or a repeat holds the message.
   Messages Nova always pushes, such as weather warnings, still reach the
   phones.
3. With the **Announcements** switch off, nothing is spoken. High messages
   still go to the phones.
4. In **quiet hours**, or while the house is **asleep**, nothing is spoken. A
   high message goes to the phones instead. An everyday (medium or low) alert
   is dropped, not sent to the phones. Messages you set yourself, such as a
   reminder, also go to the phones.
5. With **Notifications only** on, the message goes to the phones instead of
   the speakers. If no phone can take it, Nova speaks it after all.

A reminder or briefing you set yourself ignores shush and the Announcements
switch. Quiet hours still apply unless you chose the time yourself. A repeat
within the repeat window is held even when the words differ, because each
message can carry a label.

Each kind keeps its own details:

| Alert | Spoken | Sent to phones |
|---|---|---|
| Intrusion, lockdown, freeze, offers | Below critical, not while asleep or in quiet hours | High and critical |
| Household events (doors, appliances' problems and so on) | When someone is home and awake, outside quiet hours; critical always | When nobody is home, or high and critical |
| An appliance finishing | When someone is home and awake | When nobody is home, or high |
| Left open reminders | Not in quiet hours or while asleep, unless urgent | Always |
| Earthquakes, weather, disasters | Outside quiet hours, by your warning levels | Always |
| Packages and mail | Outside quiet hours, with announcements on | A package taken while nobody is home, quiet hours or not |
| Doorbell and camera events | When notable | Only when they cannot be spoken and are high |

The outcome of every proactive message (who sent it, whether it was spoken
or pushed, and why not when it was held) is recorded in the activity log.
Safety alerts also go to the Decision Record.

A medium alert while nobody is known to be home, such as "Front Door is
unlocked while nobody appears to be home", goes to your phones. That covers
everyone away and presence unknown (for example a person reading unknown, or
no person entities set up).

"Someone is home" for household events comes from your people and the
trackers linked to them. Intrusion, lockdown, offers and appliances still
also count live motion when choosing speakers, so an intruder's movement
after the alarm goes off is still spoken.

## How intrusion decides

- While the alarm is **armed away or on vacation**, the alarm watches the
  house and Nova trusts it. Motion alone never starts Nova's own
  investigation, and Nova's general alerts don't announce it either. A
  sensor still on from you walking out is not mistaken for someone inside.
  This assumes your alarm (for example Alarmo) watches the sensors you care
  about in away mode.
- **When your alarm goes off**, Nova sends one critical alert, spoken in the
  house and pushed to every phone. It says which sensor tripped (Alarmo's
  `open_sensors`) and, if a camera covers that room on your floor plan,
  what Nova's vision check sees there: a person, no one, or that it couldn't
  tell. The snapshot comes with it.
- **When the alarm lists no sensor**, because another alarm panel or an
  automation set it off, Nova says what it can tell: another panel that went
  off first, and what your cameras detected from 15 seconds before the alarm
  to 5 seconds after, with a snapshot from the first camera. For example: "The
  alarm was triggered. Garden Hub went off first. The Drive camera saw an
  animal." If it finds nothing, it says it can't tell what triggered the
  alarm. Nova reports these as facts, not as proof that one caused the other.
  - This works for any camera whose detection event or detection sensor is on
    the camera's own device in Home Assistant. A detection that arrives more
    than 5 seconds after the alarm is missed, and so is a sensor that went on
    and off again before it, unless the camera also has a detection event.
  - A detection event only keeps its latest detection. If a camera saw a
    person and then a pet before the alarm, Nova knows only about the pet.
  - A camera that reconnects just before or after the alarm with its sensor
    already on can look like a new detection.
  - If several cameras share one device, such as a recorder, Nova can't tell
    which one it was. It names the device and attaches no snapshot.
  - The snapshot is a live picture, so what the camera saw may have moved on.
- All these checks together take 8 seconds at most, and a slow or broken
  camera never stops the alert.
- The alarm's entry countdown (`pending`) as you come home is not an alarm,
  so Nova says nothing. Other alarm panels, such as camera hubs kept in sync
  with your chosen alarm, are not announced separately.
- Otherwise intrusion only runs when the residents are away, or their
  presence is unknown. Someone reading home always wins. It never runs on
  the mere absence of motion.
- Bare motion while away is not enough. Nova also needs an open door or
  window, or an alarm armed for home, before it opens an investigation. Pets
  and robot vacuums are the reason.
- At night it needs a real breach: an exterior door or window open. If you
  set ground floor areas, only those count.
- Outdoor motion never starts an indoor intrusion.
- A camera's car, animal or package sensor never counts. Nor does a motion
  sensor on your exclude list. Real motion and person sensors do.
- With **Require confinement for intrusion monitoring** on, Nova only watches
  while a lockdown is on or the alarm is armed.
- Appliance and cabinet doors never count as a way in: a fridge, freezer,
  oven, dishwasher, washing machine, dryer, microwave or cabinet. Nor does
  anything on your exclude list.
- Nova reads your own Home Assistant labels, on the entity or its device,
  and they beat any guess from a name. Labels are matched by name or id,
  ignoring case, spaces and hyphens:
  - **Appliance**: never a way in.
  - **Entry Point**: an outside door or window, always a way in.
  - **Group**: a sensor that repeats others, such as a floor's motion
    group. It never counts as a way in or as someone moving, so one person
    is not counted twice. A Home Assistant group is recognised by its member
    list even without the label.
- When someone is home and the alarm is armed home, night or custom bypass,
  or the household is asleep, walking from room to room never confirms an
  intrusion. Only the alarm itself going off, or a person on camera that
  Nova's vision check confirms, does. Everyone away works as before.
- In that same case, the first "Motion at … while the house is secured"
  alert, and the later "couldn't reach you" notice, go to your phone only,
  not the speakers. The alarm going off while you're out, everyone away and
  a confirmed intrusion still use the speakers.

In **Security** you can press **I'M LOOKING (HOLD)** to stop the
automatic escalation, or **CALL OFF (FALSE ALARM)**. Calling off an intrusion
is always confirmed, and when you ask by voice or type it (in Chat, Assist
or the companion app) it needs a tap on your phone.

## Chat

Any Home Assistant user can use Chat, as with Assist. Everything Nova
does from there passes the same authority check as every other request, with
one extra rule. When a Chat message leads to unlocking a door, opening a
cover, garage door or door, disarming the alarm or calling off an intrusion,
Nova sends a request to the phone of the person who typed it and waits for
their tap. This holds even when **Voice confirmation** is off.

- Only the phone linked to the person entity for that account is asked, not
  the whole household.
- If that account has no person, or the person has no phone, Nova refuses the
  action and says why in the reply.
- A refused, unanswered or failed tap means the action is not done.
- Locking, closing, lights and heating need no tap.
- A message can be up to 1000 characters. You can send 20 a minute, one at a
  time. Over the limit, Chat says "You're sending too fast, wait a moment".

### Typing anywhere else

The same rule covers text typed outside Chat (since 9.8.0): Home Assistant's
own Assist dialog, the companion app, and `conversation.process`. Unlocking,
opening, disarming or calling off an intrusion asks the phone of the person
who typed it, whatever **Voice confirmation** is set to. A spoken yes on a
speaker is never enough for these.

- A request with no person behind it, such as an automation calling
  `conversation.process`, is refused, because there is no phone to ask. Call
  the lock, cover or alarm service directly from the automation instead.
- Everything else typed outside Chat works as it always did.

### Scripts, scenes and automations that unlock

The voice and typing rules also cover a script, scene or automation that
would unlock, open or disarm something inside itself (since 9.11.0). Before
running one asked for by voice or a typed message, Nova reads what it does:
every step, steps inside choices, repeats and other scripts it calls, and the
states a scene sets. If any step unlocks a door, opens a cover or garage door,
or disarms the alarm, it needs the same phone tap as asking for that directly.

- A script Nova can't read in full, such as one whose action is a template,
  or one it can't find, is treated as one that unlocks.
- Scripts that only lock, close, arm or set lights need no tap.
- Running one from the Nova panel, or from Home Assistant itself, is
  unchanged.

## Asking for a security check

Ask "is the house secure?", "did I leave anything open?" or "check security",
by voice or in Chat. Nova runs `security_audit`, which reads states only and
changes nothing, and lists what needs attention, most serious first:

- **High:** a door, window or garage door open, or a lock unlocked, while
  nobody is home.
- **Medium:** an alarm disarmed while nobody is home; an alarm, lock or door
  sensor Nova cannot read, so it cannot tell if the door is open or locked.
- **Low:** a camera that is offline.

Open doors and unlocked locks are only flagged when nobody is home, because
they are normal when someone is in. With no readable person entity Nova
cannot tell whether anyone is home, so it says that and judges none of them.
Locks you have exempted from lockdown are left out.

## The security watch

Every five minutes Nova checks Home Assistant itself, your Zigbee, Z-Wave
and Matter radios, and your network. It only reads: it never changes a
setting, a device or your router.

**What it checks**

- **Home Assistant:** a new administrator or long-lived token, tokens older
  than 90 days, failed logins, remote access through Home Assistant Link,
  apps that listen on network ports or have protection mode off,
  automation webhooks open to the internet, trusted networks that skip the
  password, failed logins that are not blocked, new devices Home Assistant
  found but nobody set up, updates waiting for a lock, alarm or camera, and
  a lock, alarm or camera offline for 30 minutes. It also warns when a
  voice assistant other than Nova can unlock things, and when a lock, door
  or alarm is exposed to Alexa or Google while Home Assistant Link is
  logged in.
- **Radios:** Zigbee (ZHA or Zigbee2MQTT) or Z-Wave left open to new
  devices, a Z-Wave device that joined without strong security, a new radio
  device, and firmware waiting for a radio stick.
- **Network:** a device your router has not seen before, guest Wi-Fi in use
  while nobody is home, UniFi port forwards, router firmware waiting, UPnP
  on, a device opening a port through UPnP, and your public address
  changing.

Each part needs something to read. Network devices come from any router
integration that tracks devices (UniFi, FRITZ!Box, ASUSWRT, Nmap and
others). Port forwards need UniFi. UPnP needs Home Assistant's UPnP
integration. A check that has nothing to read is listed under **Not
checked**, never reported as safe.

**How it tells you**

The first check learns what is there today and sends one summary to your
phone. After that a change sends one phone message, never spoken. A new
finding is sent once; one that stays (such as remote access being on) is
sent again at most once a day, so switch off any check you do not need
(see Settings below). During quiet hours a low finding, and a daily
reminder of a problem already reported, wait until quiet hours end; a new
medium or high finding is sent at once. If no phone took a message, Nova tries again an hour
later. With no phone chosen in Notifications nothing is sent, and the
Security page still shows everything. A router or radio added later is
learned the same quiet way, with one line saying Nova now watches it, so
its devices are never reported as new.

A new network device is reported after it has been there 5 minutes. It is
medium, or high when nobody is home or during quiet hours. Its phone
message has two buttons: **Trust** (it is yours, never report it again)
and **Snooze 1 day**. Only administrators' phones get the buttons, and
only an administrator's tap counts; other phones get the message alone.
A tap works straight after a restart. A device the
router has seen for a week, or one another integration already knows by
its network address, is never reported as new. Network addresses are
stored only as keys made with a secret for this home, never as the
addresses themselves.

**Where to see it**

**Security → Security checks** shows the last check: what needs a look,
most serious first, with how to fix it, and Trust and Snooze for a new
device. **Snooze always** (it asks first) stops a finding being reported
for good, for something you have chosen to keep, such as remote access.
It covers what the finding held when you snoozed it: if that changes (a
new public webhook, another port forward, one more old token), Nova
reports it again. A one-off event, such as a failed login, has no Snooze
always, because the next one may be an attack.
Snoozed findings are listed under **Snoozed**, each with **Unsnooze** to
turn it back on.
Checks that couldn't run are listed under **Not checked**, each with its
name and the reason, such as an integration that isn't set up. A check
that can't look is listed there too, rather than passing: UPnP port
mappings while Home Assistant's port mapping sensor is off (it is off by
default), guest Wi-Fi when your router doesn't report it (UniFi Network
does), and Z-Wave while Z-Wave JS is set up but not loaded. Only administrators see names and fixes; others see a short
title per check. The phone message names the device or account; its copy
in the activity log, which every panel user can read, uses only the short
titles. Ask "is the house secure?" and Nova adds the same
findings to its answer.

The **nova.security_trust_device** action trusts a device by its key, for
administrators only.

## Home Assistant repairs

Off by default. Turn on **Repairs watcher** in **Setup → Anticipation &
Memory**.

When Home Assistant lists a new repair, Nova tells the administrators' own
phones. It waits 5 minutes after a restart, and until nothing has changed
for a minute, so a burst of repairs becomes one message. One new repair gets
its own message; several get one summary that opens **Needs you**.

Each message explains the repair in plain words. The first time Nova sees a
kind of repair, it asks the Suggestion Review model to explain it. It sends
only Home Assistant's own wording for that kind, with the blanks left empty:
never your entity names, areas or values. Nova fills the blanks in itself,
and keeps the explanation for that kind until it goes 90 days unused. With
no AI, the message uses Home Assistant's own text.

What each repair offers:

| Repair | Buttons |
|---|---|
| A fix on Nova's safe list | Remove, Keep it, Open Repairs |
| Any other fix | Open Repairs |
| No fix | Ignore, Open Repairs |

The safe list is 12 of Spook's fixes, each checked against Spook's code:
an empty area, an empty floor, an unused label, a dashboard resource listed
twice, and references to deleted entities in a person, a group, a min/max
helper, an area's temperature or humidity sensor, and the energy settings.
Each of them looks again before it removes anything. Fixes that delete a
helper, a blueprint, integration code or statistics are not on it. The
repairs watcher never restarts Home Assistant and never opens a fix that is
not on the list.

A tap counts only from an administrator, within 24 hours, and only while
the repair is unchanged. Otherwise Nova replies "That repair was already
handled." Administrators also see the repairs on **Needs you**, with the
same buttons. Other users don't see them, as on Home Assistant's own
Repairs page.

Nova also remembers entity renames for 90 days. When a repair or Setup
Doctor names an entity that no longer exists, Nova adds "renamed to … on …"
if it saw the rename.

## Marketplace and HACS updates

Off by default. Turn on **Update approvals** in **Setup → Anticipation &
Memory**.

When anything from the Marketplace (Home Assistant 2026.11 and newer) or
HACS has a new version, Nova tells the administrators' own phones:
integrations, dashboard cards, themes and every other kind the store
offers. Not Home Assistant itself, the operating system, apps or device
firmware. Like repairs, it waits 5
minutes after a restart and until nothing has changed for a minute, so
several updates become one message. The first time you turn it on, every
update already waiting comes in one message.

Each update is summarised in a line or two from its release notes: what
changes, and any warning such as a breaking change, a manual step or a
minimum Home Assistant version. The Suggestion Review model writes it.
Release notes are written by whoever publishes the update, so the AI
reads them as quoted text, never as instructions, and a summary with a link
in it is thrown away. With no AI, or no release notes, the message just
says "Update to" and the version.

The message has two buttons:

- **Install now** installs every update in that message, one at a time, as
  the administrator who tapped. Before each one Nova checks it is still the
  version you were shown; a newer one is skipped and left in **Needs you**.
  Nova's own update goes last. A reply lists what was installed, what
  failed and why, and what changed. Nova waits at most 10 minutes for each
  install; a slower one is not stopped, it carries on in Home Assistant and
  the reply says it is still installing.
- **Later** leaves them in **Needs you**. Nova does not ask about them
  again. A newer version of the same thing gets a new message.

When an install needs a restart, Nova asks once more (dashboard cards and
themes usually need none; refresh the browser to see a new card): **Restart now** or
**Later**. Nothing restarts without that second tap. Home Assistant checks
its configuration first and refuses to restart when it is broken; Nova then
replies with the first line of the reason. Later leaves the restart in
**Needs you** and on Home Assistant's own Repairs page. A restart needed
after an update you installed yourself stays with the repairs watcher, as
an ordinary repair with no restart button.

Nova does not back up before an install (the Marketplace offers no backup)
and does not roll back. If an update breaks something, install the previous
version from the Marketplace or HACS.

A tap counts only from an administrator, within 24 hours. Otherwise Nova
replies "Those updates were already handled." Administrators also see the
waiting updates on **Needs you**, with an Install button for each and a
Restart button, which asks first. Other users don't see them.

## Checking what Nova did

Before any lock, cover, garage door or alarm command, Nova reads the device
again at that moment, for its own actions and for your requests, and again
after you say yes:

- A device that reads unknown, unavailable or jammed, or a door sensor or
  zone it cannot read, is refused. Nothing is sent, and Nova says why. Use the
  Home Assistant app for a device Nova cannot read.
- A device already locked, closed or armed that way gets no command. The
  Actions log says it was already secure.
- A lock whose door sensor reads open is skipped by lockdown and the night
  sweep, and reported. Your own request is warned about and asked first.
- Arming the alarm with doors or windows open asks first and names them.
- Scenes and scripts are not checked this way, because Nova cannot see inside
  them.

After Nova locks or closes something it checks the device afterwards: the
night sweep, lockdown, the voice "secure" reply and devices you ask it to
control. **Logs → Actions** shows verified, unverified or failed for each.
Scenes, scripts and automations are shown as "not checkable", because Nova
cannot see what they do.

## The decision log

Every safety decision is written to **Logs → Decisions** in the same form:
what Nova saw (who was home, the alarm, asleep, quiet hours), what it
concluded, what it did (spoken, sent to phones, or both) and why. Where a
decision sent commands (lockdown, the night sweep, the voice "secure" reply),
it lists their request ids, which match the entries in **Logs → Actions**. That covers
intrusion, lockdown, the night sweep, hazards, packages and doors left open.
Each entry also names the reading it was decided on, and keeps where each
fact came from and when (for example the person and the phone tracker that
put them at home).

With the Observer on, each decision it makes about an event also leaves one
short entry: the event, the reading, only the facts it used (who was home,
asleep, quiet hours), the rule and the reason, and the result. The result is
alerted, suppressed (Nova chose to speak but a rule held it) or ignored (Nova
chose to stay quiet), plus what delivery did. A critical hazard always gets
an entry. Routine events that never reach a decision, such as motion while
someone is home, get none and stay in the activity feed.

## What it learns from you

Nova only learns from things you confirmed: a Helpful or Not helpful tap on
an alert, saying "it's a false alarm", a real or false label on the
**Intrusion log**, and adding or dismissing a suggestion. Nothing it
guesses for itself changes how it behaves.

Saying "it's a false alarm" also teaches it. After three false alarms at the
same place and time of day, with none marked real, the first alert for that
pattern stays quiet. Nova still investigates, and a confirmed intrusion
always alerts. One "real" label stops it learning to ignore that pattern.

## What it learns by itself

- The single Alarmo panel, if there is one.
- Which sensors are outdoors, so they never start an indoor intrusion.
- Which locks guard a door. A thermostat's keypad lock is not one, for the
  left unlocked reminder. Lockdown, the night sweep and the "unlocked" lists
  in briefings skip only the locks you list under **Setup → Security
  Alarm → Locks left out of lockdown**. The list is empty unless you set it
  (an install from before 8.28.0 keeps the two locks it used to skip), and a
  change applies at once.

## What it will never do on its own

- Unlock a door, open a garage door or disarm the alarm because of a voice
  command alone, or because of a typed message alone (Chat, Assist or the
  companion app). That always needs a tap on your phone. Toggling a cover, or setting its position, counts
  as opening it (since 8.49.41). Toggling a switch that looks security related
  is treated like turning it off.
- Unlock, open, disarm, or run a scene or script by itself. When Nova acts on
  its own (lockdown, the night sweep, offers it trusts, a retry) it may only
  lock, close, and change lights or heating. Every action that can change a
  lock, cover, alarm, scene or script passes one authority check.
- Engage lockdown unless you turned on **Automatic lockdown**.
- Install an update or restart Home Assistant. Update approvals install
  only on an administrator's tap, and restart only on a second tap.
- Silence a critical alert. Mutes, the blanket shush and quiet hours never
  apply to one.
- Stop mentioning a lock, a cover (garage door, gate, door or blind), the
  alarm, a package, the doorbell or a camera, a door, window or security
  sensor, or a door, window or garage door left open, because it came up
  three days running. Other repeats go quiet after three days; these never do.
- Keep camera pictures. The one exception is up to 40 pictures from confirmed
  intrusions, stored privately for the Intrusion log.

## Limits

- Nova only knows the house is empty from person entities and the trackers
  linked to them, or an armed away alarm. Without them, intrusion stays quiet.
- Nova reads scripts, scenes and automations written in Home Assistant. A
  scene from another integration (Hue, say) is not read; it only sets that
  integration's own devices.
- Freeze alerts need an outdoor temperature.

## Troubleshooting

| You see | What it means | What to do |
|---|---|---|
| No intrusion alert while away | Nova did not see the house as empty, or had no open door or armed alarm to back up the motion | Check everyone's person entity reads away, not unknown. |
| Intrusion alerts while someone is home | That person has no person entity, or their phone is not linked to it | Add one for each resident and link their phone. |
| A thermostat lock is ignored | It is not a door lock | Nothing to do. |
| Lockdown never engages | **Automatic lockdown** is off, or the alarm entity is not the one you arm | Check **Setup → Security Alarm**. |
| A door reminder does not come in summer | It is above 10°C outside | Nothing to do. |
| Nova says a request "has no user to ask" | Something with no Home Assistant user behind it, usually an automation calling `conversation.process`, asked Nova to unlock, open or disarm | Call the lock, cover or alarm service directly from the automation. |
| Chat says no phone is registered | Your Home Assistant account has no person entity, or that person has no phone with the companion app linked to it | Add a person for your account and link your phone to it. Chat refuses the action until you do. |

## Settings

Panel, **Setup → Security Alarm**:

| Setting | What it does |
|---|---|
| Security alarm | The one alarm panel Nova uses. "Auto detect a single Alarmo panel" by default. Every other panel is ignored. |
| Automatic lockdown | Lets the alarm and sleep mode lock doors and close covers. Off by default. |
| Require confinement for intrusion monitoring | Only watch for intruders while lockdown is on or the alarm is armed. |
| Residents can stand down a new intrusion alert | See [Cameras and faces](cameras-and-faces.md). Off by default. |

Panel, **Security**:

| Setting | What it does |
|---|---|
| Auto-escalate if no response after | How long an unanswered alert waits before the softer "please check" notice: 1, 2, 3, 5 or 10 minutes. 2 minutes by default. |
| Confirm Frigate person with Nova vision before alarming | Nova checks the picture itself before raising the alarm. On by default. |

Panel, **Setup → Sentinel Rules**: each left open rule can be turned on or
off. Panel, **Setup → General**: **Sentinel** turns all of them on or off.

Panel, **Setup → Voice Confirmation**: **Voice confirmation** asks out loud
before sensitive actions such as unlock, garage and disarm, and listens for a
spoken yes or no. Off by default. When you asked on a voice satellite, Nova
asks in its own reply on that satellite's speaker and keeps listening there;
only a yes on that same satellite counts (see
[Confirming by voice](voice-and-speakers.md#confirming-by-voice)). **Mode**
chooses the satellite's own audio or the room speaker for requests that did
not come from a satellite. An unlock, a garage opening, or a toggle or
position change of a cover, asked for by voice, still needs a tap on your
phone, whatever this setting says.

Panel, **Setup → Security Watch**:

| Setting | What it does |
|---|---|
| Security watch | Turns every check on or off. On by default. |
| Home Assistant, Zigbee, Z-Wave and Matter, Network | Turn each group of checks on or off. On by default. |
| Token age (days) | Report a long-lived token older than this. 90 by default, 7 to 3650. |
| Offline (minutes) | Report a lock, alarm or camera offline this long. 30 by default, 5 to 1440. |
| New device wait (minutes) | How long a new network device may stay before it is reported. 5 by default, 1 to 120. |
| Checks | One switch per check. A check switched off never runs and never sends anything. All on by default. |

Panel, **Setup → Anticipation & Memory**: **Repairs watcher** sends new
Home Assistant repairs to administrators' phones (see
[Home Assistant repairs](#home-assistant-repairs)). Off by default.
**Update approvals** sends new Marketplace and HACS updates to administrators'
phones, with Install now (see [Marketplace and HACS updates](#marketplace-and-hacs-updates)).
Off by default.

Only in `/config/nova/config.json`:

| Setting | What it does |
|---|---|
| `intrusion_require_corroboration` | `true` by default. `false` lets bare motion while away open an investigation. |

## See also

- [Settings reference](settings-reference.md): every setting in one place
- [How Nova works](how-nova-works.md): the safety rules in more detail
