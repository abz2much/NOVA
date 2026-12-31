# Nova Routines and Suggestions

Nova learns the household's habits and uses them in a few ways: leave alerts
for calendar events, reminders about usual routines, small offers such as
turning a light on, suggested automations, daily briefings, and modes that
change how chatty it is.

## What it does

- **Leave alerts.** Off until you turn on **Departure alerts**. For an
  upcoming calendar event with a real place, one heads up says when to leave
  on foot, by public transport and by car.
- **Routine and presence reminders.** "You usually turn the Kitchen Light on
  around now." "You usually leave around 12:00." Each is said once, and only
  while that person is home.
- **Offers.** It is dark in a room with someone in it: "Shall I turn the
  lights on?" A light has been on for 90 minutes in an empty room: "Shall I
  turn it off?" The heating or cooling is running while nobody is home:
  "Would you like me to set it back to save energy?"
- **Suggested automations.** Patterns Nova sees become suggestions in
  **Needs you**, for you to add or dismiss.
- **Briefings.** A morning and an evening summary, and a welcome briefing
  when someone gets home.
- **Modes.** Party, movie, guest, away and focus change how much Nova speaks
  and offers. There is also a lab mode for chosen rooms, and you can add
  modes of your own.

## What it needs

- [ ] **Calendars in Home Assistant**, for leave alerts, and **Departure
  alerts** turned on in Setup → Anticipation & Memory. Each event needs a
  location that is a real place.
- [ ] **Optional: the Google Maps Travel Time integration**, for walking and
  public transport times. Driving falls back to a travel sensor, then an open
  source router, then the departure lead.
- [ ] **Light sensors (lux) in rooms**, for the dark room offer.
- [ ] **A thermostat with an eco preset**, for the heating offer to ask.
- [ ] **Time.** Routines and suggestions need several days of history.

## Leave alerts

- Nova looks at events starting in the next three hours, and checks every 30
  seconds.
- Only events with a real place count. An event with no location, a meeting
  link, "Online", "Zoom" or "Teams", a phone number, "TBC", or your own home
  gets no alert. All day events never do.
- Journeys start from home while anyone is home. Only when nobody is home does
  Nova use the first person with a position.
- After the first alert, Nova reminds you again at a later leave time only if
  everyone who was home is still home.
- Nova makes at most 40 Google lookups a day and reuses each answer for a
  while.

## Offers and earned trust

- Nova asks one question at a time and waits for a yes or no. The same offer
  is not repeated for 30 minutes.
- An offer is only made when Nova can really do it. A thermostat with no eco
  preset gets a plain "the heating is running but no one's home" with no
  question. A dark room with no working light gets nothing.
- **Earned trust.** After you say yes to the same offer 3 times, with Nova at
  least 80% confident, it may do that one thing by itself next time and tell
  you it did.
- A mode such as party, movie or away can switch offers off.

## Suggested automations

- Nova learns from lights, locks, thermostats and similar devices. Doors and
  windows, presence and arrivals, button presses, and motion are opt in.
- A suggestion needs real evidence: several separate days, timing that
  clusters, recent activity, and for "after A, do B", A followed by B most of
  the time. Suggestions only link things in the same area, arrivals and
  departures excepted.
- Nova compares each suggestion with the automations Home Assistant already
  has. It hides one that repeats what it has seen an automation do in the last
  30 days. If an automation only uses the same device, or Nova hasn't seen it
  run yet, the suggestion names it, so look at both before you add one.
- Since 9.4.0 Nova only learns what people do. It leaves out:
  - a device acting on its own timer, such as a camera spotlight that motion
    turns on and that turns itself off the same few seconds later every time;
  - Home Assistant's own housekeeping, such as backups and updates;
  - a change an automation makes, including one a device reports back up to
    90 seconds later, or on another entity of the same device (an automation
    turns an AC's fan off, and the AC itself shows off a moment later);
  - a daily routine at about the time (within 30 minutes) an enabled
    automation changes that device by the clock. Nova works out the time from
    at least three days, and it must be the usual time for those days of the
    week. A time used on only one day of the week can be missed. An automation
    at sunset can look like a set time in the weeks when sunset barely moves.

  What Nova learned from these before is removed at the next analysis:
  waiting suggestions, routines and observed facts. Facts you told Nova stay.
- A daily habit is something a person operates: a light, switch, fan, cover,
  lock, climate or media player. A sensor seeing people (motion, occupancy),
  a door contact or an alarm mode is never a daily habit, though it can still
  trigger a suggestion. Routines and observed facts about those, or about an
  entity that no longer exists, are removed at the next analysis.
- **Lights left on when everyone is out.** When lights are still on 10
  minutes after everyone has left, on at least 5 days in the last 30, Nova
  suggests one automation: when Home turns 0 for 10 minutes, turn those
  lights off. Home counts people as Home Assistant's `zone.home` does, so a
  person with no tracker never stops it. Only lights count: a switch can be a
  camera, siren or freezer plug meant to stay on. The panel labels it Saves
  energy.
- A suggestion that would unlock a door, disarm the alarm or open a way in is
  not shown at all.

## Add a suggestion

Nova never writes your automations. It hands you a finished one, and you save
it in Home Assistant.

1. Open **Needs you** and find the suggestion. **See the automation** shows
   exactly what it would do.
2. Press **Copy and open editor**. Home Assistant checks the automation, Nova
   copies it, and the editor opens on a new automation.
3. Paste it and save. On a phone, choose **Edit in YAML**, select everything,
   then paste.

What happens next:

- Nova notices it was added. The suggestion leaves Needs you and appears in
  Knowledge under **Created by Nova**, which shows whether it actually runs.
- Nova recognises it by its name, such as "Nova · Hall Light on at 07:30".
  If you rename it first, save it within an hour of copying it and keep its
  devices, so Nova can still tell. Once Nova shows it as added you can change
  anything. If Nova doesn't notice it, dismiss the suggestion yourself.
- To change or remove it later, use Home Assistant's automation editor.
- **Dismiss** removes a suggestion, and Nova won't suggest it again. One you
  have added can't be dismissed.

## Suggestions on your phone

New suggestions also reach your phone, so you don't have to look in the panel.

- After each analysis pass, administrators get **one** message: the strongest
  new suggestion, and how many more wait in the panel. Each suggestion is sent
  once; if no phone took it, it is tried again after the next pass. Nothing is
  sent in quiet hours; it goes after the next pass instead.
- **Open** takes you to Needs you, where you can add it.
- **Reject** dismisses it, and Nova won't suggest it again.
- Only an administrator's tap counts. A suggestion you already handled in the
  panel is left alone.
- It needs the Home Assistant companion app on an administrator's phone, linked
  to that person.

## What it will never do on its own

- Add, change or remove an automation. You do that in Home Assistant.
- Suggest an automation that unlocks a door, disarms the alarm or opens,
  toggles or moves a door, garage, gate or unclassified cover. The same goes
  for a scene that holds a lock, an alarm or one of those covers, or that
  doesn't say what it holds. Set it up yourself if you want it.
- Say in a briefing that the house is secure or all clear while something is
  open or unlocked. That briefing is replaced by the plain facts.
- Act on an offer before it has earned your trust, or offer what it cannot
  do.
- Nag you back toward a less secure habit. A window that is usually open but
  is now closed stays closed and silent.
- Give a leave alert for an online event.

## Limits

- Leave alerts need the event's location. Nova does not look one up from the
  title.
- Routines need days of history, so a new install is quiet at first.
- Nova can't tell when an ordinary switch or button opens a gate or a garage.
  Read a suggestion before you save it.
- Google lookups are capped at 40 a day. After that, driving uses the
  fallbacks and walking and public transport are left out.

## Troubleshooting

| You see | What it means | What to do |
|---|---|---|
| No leave alert for an event | It has no real place, is all day, starts more than three hours ahead, or its calendar is excluded | Add an address as the event's location. |
| A leave alert for a calendar you do not care about | That calendar is included | Add it under "Calendars that never trigger a leave alert". |
| "I couldn't work out the travel time" | A route lookup failed | Nova used the departure lead instead. Check the Google integration. |
| No suggestions yet | Not enough history | Wait a few days, or opt in more signals in **Setup → Routine Learning**. |
| "Copy this, then add it in the automation editor" | The browser didn't let Nova copy, for example on a plain http address | Copy the selected text, then paste it into a new automation. |
| A suggestion is still waiting after you added it | It was renamed and saved more than an hour after you copied it, or its devices were changed | Dismiss the suggestion. Your automation stays. |

### Why didn't an automation run?

With Home Assistant 2026.12 or newer, an administrator can ask Nova in chat,
for example "why didn't the porch light automation run last night?". Nova
reads the automation's stored runs with Home Assistant's own trace tools and
explains what happened. It only reads them, never changes anything. Home
Assistant keeps the last five runs of each automation and script, and only
for one that has an id. Passwords, tokens and your home's addresses are hidden
from the trace before the AI sees it. Other people, and voice requests that
are not linked to an administrator, do not get these tools.

## Settings

Panel, **Setup → Anticipation & Memory**:

| Setting | What it does |
|---|---|
| Departure alerts | Leave alerts for calendar events. Off until you turn them on (since 8.41.0). |
| Leave alerts: walking, public transport, driving | Which ways of travelling to include. Walking and public transport need Google Maps Travel Time. |
| Time journeys with Google Maps Travel Time | Use that integration when it is set up. |
| Departure lead (min) | The lead used when no travel time is known. 30 by default. |
| Origin tracker | Where journeys start. Blank: home while anyone is home. |
| OSRM URL, Travel sensor | Your own routing server, or a sensor giving the travel time in minutes. |
| Calendars that never trigger a leave alert | For example birthdays or holidays. |
| Routine alerts | The routine reminders above. On by default. |
| Leave reminder (min) | How long before a person's usual departure to remind them. 15 by default. |
| Review suggestions with AI | Checks each new suggestion with the Suggestion Review model first. It can only reject. Off by default. |
| Adaptive suggestions | Adjust the suggestion bar from past feedback. Off by default. |
| Send suggestions to my phone | New suggestions go to administrators' phones with Open and Reject buttons. On by default (since 9.3.0). |

Panel, **Setup → Routine Learning**: "Learn doors & windows", "Learn
presence & arrivals" and "Learn button & remote presses" opt those signals
in. "Learn motion/presence triggers" is in Anticipation & Memory.

Panel, **Setup → Briefings**: **Morning** and **Evening** times (07:30 and
19:30 by default), each on or off (both off until you turn them on), **Only when someone's home**, and the
**Front door** whose opening starts a welcome briefing.

Panel, **Home → Operational Mode**: the active mode, and **Auto
(follow occupancy)**, which switches between normal and away as people come
and go. Party, movie and focus only allow critical announcements. Away keeps
security watching but switches convenience offers off.
