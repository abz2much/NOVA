## [13.1.0] - 2027-01-01

### Added
- **Nova can do things at a set time.** Say or type "turn off the heater in 10 minutes", "turn on the porch light at 7pm", "set the hall temperature to 20 tomorrow at 7am" or "turn on the desk fan for an hour". 13.0.1 refused these. It works for lights, plugs, switches, fans and heating temperatures, up to 7 days ahead, with or without the AI. Ask "what timed actions are waiting" to see them, and "cancel the timed action for the heater" to stop one.
- **Timed actions survive a restart.** If Nova wasn't running at the time, it still switches things off or puts them back, up to 24 hours late. It doesn't switch things on late. It tells you instead.
- **Locks, doors, covers and alarms can't be timed.** Nova checks your account's permissions when you ask and again when the time comes.

### Changed
- **Nova no longer guesses when it doesn't understand part of a command.** "Turn on the heater at half seven", "turn on the heater in 10" and "turn on the heater and turn off the lights" used to act at once on the part Nova knew. Nova's quick commands now need to understand every word. If they don't, the AI takes over. If the AI can't be reached, Nova says so and changes nothing.

### Fixed
- **Half degrees are kept, and a temperature never dims a light.** "Set the hall thermostat to 20.5" set 20, or dimmed a light called Hall to 20%. "Set the hall to 20" now sets a thermostat called Hall. If a light has that name too, say "20 degrees" or "thermostat".
- **A device named like a time no longer makes Nova act at once.** With a device called "Tonight", "turn off the tree tonight" switched the tree off straight away.
- **Nova can no longer freeze Home Assistant while closing its AI connections.** With unlucky timing, a reload, a shutdown or a change of AI provider could leave Nova in an endless loop that blocked everything else.
- **The AI is no longer told that its follow-ups can control devices.** They can only look and report, so it could promise something that never happened.

## [13.0.1] - 2027-01-01

### Fixed
- **Nova switches the device you name.** With a plug called "Christmas Tree" and a light called "Christmas Tree Lights", "turn off Christmas tree" switched the lights. Nova now looks for a device with exactly the name you said before it tries a light with a similar name. This also works with "my", "please", "switch", "plug" or "fan", and with the room, as in "turn off Christmas tree in the living room". If two devices that aren't lights share the name, Nova asks which one. A room's name still means its lights. "Turn off" with a lock's name no longer reaches a thermostat with a similar name.
- **Nova no longer acts straight away on a timed command.** "Turn off the heater in 10 minutes" switched it off at once, because Nova's quick commands ignored the time. Nova can't do timed actions yet, so it now says so and changes nothing. Reminders work as before.

## [13.0.0] - 2027-01-01

Nova now tells Home Assistant who asked, and more of its actions are for administrators only. If someone in your home isn't an administrator, read the first two entries before you update.

### Changed
- **Ten more Nova actions are for administrators only:** `nova.remember`, `nova.forget`, `nova.observer_start`, `nova.observer_stop`, `nova.sentinel_start`, `nova.sentinel_stop`, `nova.database_purge`, `nova.backup`, `nova.train_doorbell_backlog`, and `nova.lockdown` when it ends a lockdown. A dashboard button or script that uses one stops working for anyone who isn't an administrator. Automations that start by themselves still work, anyone can still start a lockdown, and anyone can still ask Nova in Chat to remember or forget something.
- **Nova keeps to each account's limits.** If you limit what an account may control in Home Assistant, that person can no longer control those devices by typing to Nova. Before, Nova did it for them.

### Added
- **Home Assistant's history names who asked.** When you type a request to Nova, the device's history shows your account. Voice satellites don't send one, so spoken commands still name nobody.

## [12.0.2] - 2027-01-01

### Fixed
- **Nova stops everything it runs when Home Assistant shuts down.** 12.0.1 said this was fixed, but it stopped only one of Nova's listeners. The repairs watcher, update approvals, reminders and others could still log "Executor shutdown has been called" during a slow shutdown. Nova now stops all its timers and listeners just before Home Assistant closes. Smoke, leak and alarm announcements keep working until then.
- **Nova also stops cleanly when Home Assistant shuts down while Nova is still loading.** Its timers and listeners used to stay on.

## [12.0.1] - 2027-01-01

Nova is now in the HACS default store, so you can install it by searching for "Nova AI Assistant". You no longer need to add it as a custom repository.

### Fixed
- **The setup list tells you to install the voice apps yourself.** It still said Nova installs them, which stopped in 12.0.0. Corrected in every language.
- **Nova no longer logs errors while Home Assistant shuts down.** It stops listening for device changes just before Home Assistant stops the part that handles them.

### Documentation
- The README is shorter, and its install steps use the store. The dashboard entity list is now in Getting started, along with how to remove Nova and which files it leaves behind.
- The guides use the panel's current page names: Setup and Activity, where some still said Settings and Logs.

## [12.0.0] - 2026-12-31

Nova no longer installs apps or runs repair fixes, and it reads your automations, exposed devices and voices only through what Home Assistant offers other integrations. Some checks it did before are gone (see below).

### Removed
- **Nova no longer installs the voice apps.** Setup links to Piper, Whisper and openWakeWord instead, and you install them in Home Assistant. Nova can still create the voice pipeline for you.
- **Nova no longer runs a repair fix.** Remove and Keep it are gone. You still get each repair explained, and **Open Repairs** takes you to it.
- **The security watch no longer reports failed logins, whether failed logins are blocked, or automation webhooks open to the internet.** Home Assistant doesn't share these with integrations. Its own notification still tells you about a failed login.

### Changed
- **Nova learns what your automations do by watching them run.** It no longer reads their settings. It still hides a suggestion an automation already covers, and still ignores what an automation does at a set time, once it has seen that happen in the last 30 days. Until then, it names the automations that use the same device.
- **Nova recognises a suggestion you added by its name**, or, if you renamed it first, by the devices it uses when you save it within an hour of copying it.
- **The diagnostics download shows only settings that can't identify anyone.** People, trackers, calendars, zones and users appear as `person_1`, `user_1` and so on. Camera names stay.

### Fixed
- **Nova reads its saved settings, your routines and its panel files in the background**, also while it reloads, so Home Assistant no longer waits for them.

## [11.0.1] - 2026-12-31

### Fixed
- **Nova no longer holds up Home Assistant while it works on camera pictures.** Checking, shrinking and tiling pictures now runs in the background.
- **The health check reads Nova's conversation store in the background**, for the same reason.
- **Weather warning times use the time zone Home Assistant has already loaded**, instead of reading it from disk again.

## [11.0.0] - 2026-12-28

Nova no longer installs updates or restarts Home Assistant, and camera events are now real Home Assistant entities. If an automation of yours uses a `camera_event.` entity, it needs a small change (see below).

### Removed
- **Nova no longer installs updates or restarts Home Assistant.** Install now, Later and Restart are gone from the phone message and from Needs you. You still get each Marketplace and HACS update explained, and **Open update** takes you to it in Home Assistant, where you install it.

### Changed
- **Camera events are event entities.** Each place a camera watches gets one on Nova's device, such as "Driveway camera event", the first time a camera there sees something. What Nova has already learned is kept, except for areas whose names have accents or aren't in Latin letters: Nova starts learning their camera patterns again.
- **Suggestions that start from a camera event need that entity first.** One you already have may show as advice, with nothing to copy, until a camera there has seen something and Nova has checked your routines again.
- **Automations that use `camera_event.` entities stop working until you change them.** Those entities are gone. Use the new event entity as the trigger, and check its `event_type` for what was seen, such as `person` or `package_delivered`.
- **Nova only changes the Assist pipeline it created.** Before, it changed any pipeline with "nova" in its name or voice. Pipelines made before this version are left as they are. If one is named Nova but uses another agent, choose Nova as its conversation agent in Settings, Voice assistants.
- **Email checks the mail server's certificate.** A server with a self-signed or expired certificate, or one for a different host name, no longer connects with "Use SSL" on.
- **Nest, Z-Wave and Home Assistant Cloud are read the way Home Assistant offers them to other integrations**, not from their internal data.

### Fixed
- **Nest events are matched to their camera.** On current Home Assistant versions Nova never found the match, so it missed the picture that comes with a Nest event.
- **The diagnostics download leaves out more personal details:** your hazard location and areas, the titles you gave people, the people hidden from Voice ID, and the words people said to Nova.
- **Areas in any alphabet are kept apart in camera learning.** Areas with names in Cyrillic, Chinese or Japanese were all treated as one place.
- **The buttons under Repairs and Updates are easier to tap**, and a screen reader says which update each one is for.

## [10.1.0] - 2026-12-27

### Changed
- **The alarm alert says what set the alarm off.** When another alarm panel or an automation triggers your alarm, the alarm lists no sensor, and Nova only said "The alarm is going off." It now names another panel that went off first and what your cameras detected around that time, with a snapshot: "The alarm was triggered. Garden Hub went off first. The Drive camera saw an animal." If it finds nothing, it says it can't tell. This works with any camera whose detections are on the camera's own device in Home Assistant, and there is nothing to set up. If several cameras share one device, such as a recorder, Nova names the device and attaches no snapshot, because it can't tell which camera it was.
- **With no sensor listed, the alert can come a few seconds later than before**, while Nova waits up to 5 seconds for a camera detection. All its checks still take 8 seconds at most.
- **A sensor that trips the alarm is named as the cause:** "The alarm was triggered by Back Door."

## [10.0.1] - 2026-12-26

### Fixed
- **"Heading to bed?" is no longer sent when nobody is home.** Nova holds it back when everyone is away, or when your chosen alarm is armed away and nobody shows as home. If someone comes home later that night, they still get it.

## [10.0.0] - 2026-12-22

Nova no longer writes to your own Home Assistant files. Two things work differently, and some buttons and actions are gone.

### Removed
- **Nova no longer adds automations itself.** Approve, Always, Stop Always and Undo are gone from the panel and the phone. Use **Copy and open editor** in Needs you instead: paste the automation into Home Assistant's editor and save it.
- **The actions `nova.create_automation` and `nova.suggestion_accept`.** Remove them from your own automations, scripts and dashboard buttons. `nova.suggestion_dismiss` still works.
- **Adding a suggestion by chat.** Nova still lists suggestions and can dismiss one, and tells you to add it from Needs you.

**Automations you already have stay.** Everything Nova added in earlier versions stays in your automations and keeps running. One set to Always stops updating itself; change it in the automation editor.

### Changed
- **Suggestions are handed to you ready to paste.** Each one is checked by Home Assistant first. After you save it, Nova notices and shows under Created by Nova whether it runs, even if you edited or renamed it. On the phone, a new suggestion has Open and Reject.
- **Keys are kept in Nova's own settings in Home Assistant**, not in `secrets.yaml`. They move by themselves at the first start, so you don't type them again. Home Assistant keeps these settings unencrypted in its `.storage` folder and in its backups, as it does for its own integrations.
- **Old lines in `secrets.yaml` can go.** Nova doesn't edit the file. A notice in Settings, Repairs names the lines you can delete, and `secrets.yaml.nova.bak` if you have it. A line may be named only after the next restart. Keep the email password and the n8n key if you use them: Nova still reads those two from `secrets.yaml`.
- **Removing Nova removes the keys in its settings.** Old lines still in `secrets.yaml` are used again if you reinstall.
- **Saving a key no longer sends you to your default dashboard.** The panel stays open while Nova reloads.
- **Scenes are checked too.** Nova no longer suggests turning on a scene that holds a lock, an alarm, or a door, garage or gate cover, or one that doesn't say what it holds. Suggestions Nova would refuse are no longer shown.

### Fixed
- **Runs are still counted after you rename an automation.**
- **A suggestion you have added can no longer be dismissed**, which could make it be added and counted twice.
- **Home Assistant no longer pauses while Nova saves.** Nova now saves its history, intrusion log, mode and settings in the background. Before, a busy database could freeze Home Assistant for several seconds.
- **Home Assistant's log no longer holds setting values.** A camera or server address with a password in it could end up there. Only the setting's name is logged now.
- **What Nova says and remembers stays out of Home Assistant's log.** Parts of replies, briefings, alerts, remembered facts and camera descriptions were written there. Nova's own log in the panel still shows them.
- **Intrusion photos sent to your phone are always cleaned up.** Deleting the temporary copy no longer logs an error, and copies left behind by a restart are removed.

### If you go back to 9.x
Version 9.x moves the keys back into `secrets.yaml`, and 10.0.0 picks them up again when you return. These cases need care:
- If `secrets.yaml` still holds an older key, 9.x uses that one. Type a key you changed in 10.0.0 again.
- A key you cleared in 10.0.0 works again on 9.x while its old line is in `secrets.yaml`.
- A key you cleared in 10.0.0 and then saved on 9.x must be typed again in 10.0.0.
- 9.x can't see a Voice ID token saved only in 10.0.0, and 10.0.0 ignores a token you changed or cleared on 9.x.
- A key changed on 9.x can be ignored in 10.0.0 if `secrets.yaml` was damaged when 9.x started.

## [9.16.3] - 2026-12-22

### Changed
- **"Turn off the lights" means the room you are in.** Said to a voice satellite with a room, a light, switch or fan command that names no room now acts in that room instead of the whole house. Say "all the lights" for the whole house. Typed requests, locks and covers, and rooms with none of those devices work as before.

### Fixed
- **OpenAI's GPT-5.4 and newer can control your home.** OpenAI no longer lets these models use tools the way Nova asked, so they could not control devices. Nova now uses OpenAI's Responses API for them and asks OpenAI not to store the conversation. Older models, custom endpoints and the default model are unchanged.
- **Briefings give the day's high and low again.** Nova now asks Home Assistant for the forecast; the attribute it used to read was removed.
- **A gate post is not post.** Doorbell descriptions that mention a gate, lamp, fence or sign post, a letter box, a toy box and similar no longer raise a parcel or post alert. Nor does an AI reply that sends "false" as text.
- **A new briefing time applies at once**, without restarting Home Assistant.
- **Outdoor sensors no longer count as occupied rooms**, so a presence sensor on the driveway does not put someone in a room.

## [9.16.2] - 2026-12-19

### Fixed
- **Release notes links accept only web addresses.** Update approvals now drop any `release_url` that does not start with `https://` or `http://`, both when reading updates and when drawing Needs you.

## [9.16.1] - 2026-12-19

### Fixed
- **A slow update install no longer holds up update approvals.** Nova waits at most 10 minutes for each install and 30 seconds for release notes. A slower install is not stopped: it carries on in Home Assistant, and the reply and the panel say it is still installing.
- **A failed install says why**, with the first line of Home Assistant's reason, cleaned of secrets.
- **Needs you lists waiting updates straight after a restart**, instead of staying empty for five minutes.
- **An install button can never restart Home Assistant.** Each button now only does its own job.
- **Nova's own update is installed last** also when it follows commits instead of releases.

## [9.16.0] - 2026-12-19

### Changed
- **Update approvals cover every Marketplace and HACS update**, not only integrations: dashboard cards, themes and the rest now reach administrators' phones too, with Install now and Later. Cards and themes usually need no restart, so Nova only asks to restart when the store says one is needed.

## [9.15.0] - 2026-12-18

### Added
- **Integration updates, explained and installed on your yes.** Turn on Update approvals in Setup and new Marketplace and HACS integration updates reach administrators' phones in one message, each summarised in a line or two from its release notes, with any warning. Install now installs them as the administrator who tapped; Later leaves them in Needs you and Nova does not ask again. When an install needs a restart, Nova asks once more, and Home Assistant restarts only on that second tap. Needs you lists the waiting updates and restart for administrators. Off by default.

### Changed
- **The repairs watcher leaves out restart repairs from Nova's own installs**, so you are not told twice. Restarts needed after an update you installed yourself are still sent as before.

## [9.14.0] - 2026-12-18

### Added
- **Ask why an automation didn't run.** With Home Assistant 2026.12 or newer, administrators chatting with Nova get Home Assistant's own trace tools, which read an automation's or script's last runs. They only read. Passwords, tokens and home addresses are hidden from what they return, and the AI reads it as quoted data, not instructions. Other people and voice requests not linked to an administrator do not get them.

### Changed
- **Error text sent to the AI no longer holds secrets or home addresses.** When an action fails, its error text goes to the AI so it can explain the problem. Passwords in addresses, basic and bearer credentials, tokens, webhook ids, IP addresses (also with a port), MAC addresses and local hostnames are now hidden first. Entity ids such as zone.home and version numbers stay. Nova's own device control, weather, memory and specialist tools now send the same safe text instead of the raw error. The diagnostics download also hides bearer and basic credentials and JWTs, and the security watch masks an IP address that has a port.

### Fixed
- **Home Assistant's own tools reach the AI with their inputs again.** Home Assistant no longer ships the library Nova used to describe tool inputs, so on every supported version tools such as turn on and turn off reached the AI with no inputs listed. Nova now uses the same converter as Home Assistant's own AI integrations.
- **Home Assistant tool results reach the AI as data.** They were sent as Python text, and a tool that reported a failure was logged as a success.
- **Repair rename hints are kept when a device renames many entities at once.** Saves made at the same moment overwrote each other.
- **A new repair is sent once.** A run still waiting on its explanation could overlap the next minute's run, and both sent the same repair.
- **Rename hint dates use Home Assistant's time zone**, not the system's.
- **An offline lock, alarm or camera keeps its real offline time through a restart.** Home Assistant resets each device's "last changed" time when it restarts, so a lock offline for days read as offline since the restart, and with an offline limit above 30 minutes it was alerted again as new. Nova now remembers when each device went offline. The message says "Offline since 3 Dec, 14:20", in Home Assistant's time zone, instead of a minute count.
- **"Snooze always" holds for an offline device.** The message included a minute count that changed on every check, which ended the snooze within five minutes and sent the alert again.

## [9.13.4] - 2026-12-18

### Fixed
- **Setup Doctor no longer reads a file on Home Assistant's main loop.** The room speaker and camera override checks look up renames in a file, so they now run in the background, like the entity check.
- **The Needs you badge counts repairs from the start.** Before, waiting repairs were left out of the badge until you opened Needs you.
- **An entity renamed back is no longer called renamed.** Renaming A to B and then back to A made repair details say A was "renamed to B".

## [9.13.3] - 2026-12-18

### Fixed
- **Turning the repairs watcher off and on lists the repairs again.** Before, Needs you stayed empty until a repair changed or Home Assistant restarted.
- **A repair that stays open a long time is not sent twice.** The watcher now saves what it has told you after every check, so a repair open more than 90 days that closes and comes back is still known.
- **Setup Doctor names renamed speakers and camera overrides.** A missing room speaker or camera override now says "renamed to X on date", as missing entities already did.

## [9.13.2] - 2026-12-18

### Fixed
- **A handled repair leaves Needs you at once.** After Remove, Keep it or Ignore works, the repair drops off the list straight away instead of staying until the next check.
- **Keep it no longer asks first.** Only Remove is red and asks "Run this fix?". Keep it only hides the repair, so it is a plain button.

## [9.13.1] - 2026-12-18

### Fixed
- **The repairs watcher now runs.** In 9.13.0 it stopped at its first check with "'NovaRuntime' object has no attribute 'repairs_watch'", so no repair reached a phone and Needs you showed none. Nova now has a place to keep the watcher.

## [9.13.0] - 2026-12-18

### Added
- **Repairs watcher.** New Home Assistant repairs reach administrators' phones in plain words. One new repair gets one message; several at once get one summary that opens Needs you. Nova never restarts Home Assistant and never runs a fix that isn't on its safe list. The safe list is 12 of Spook's tidy-up fixes, such as removing an empty area or a deleted member from a group, and each gets Remove and Keep it buttons. A repair with no fix gets Ignore. Every message has Open Repairs. Off by default: turn on **Repairs watcher** in Setup → Anticipation & Memory. Administrators also see the repairs on Needs you. See [Safety and security](docs/safety-and-security.md#home-assistant-repairs).
- **Missing entities name their new ID.** Nova remembers entity renames for 90 days, so Setup Doctor and the repairs watcher say "renamed to light.new on 3 Dec" when something points at an old ID.

## [9.12.2] - 2026-12-14

### Fixed
- **Intrusion snapshots no longer block Home Assistant while they write to disk.** Making the snapshot folder, saving the picture and clearing out old pictures now all happen in the background, not on Home Assistant's main loop.
- **The doorbell backlog scan no longer blocks Home Assistant while it writes its log.** Each analysed event is now added to the doorbell log in the background, not on Home Assistant's main loop.

## [9.12.1] - 2026-12-13

### Fixed
- **Home Assistant backups no longer fail when a Nova database closes mid-backup.** On a Home Assistant OS or Supervised install, the backup copies Nova's folder file by file. If Nova closed its last connection to a database during the copy, SQLite deleted that database's temporary -shm file and the whole backup stopped with "No such file or directory". Nova now keeps each of its databases open from the moment a backup starts until it ends.

## [9.12.0] - 2026-12-11

### Added
- **Daily AI limit.** A new field in Setup → AI Models caps the tokens Nova sends to cloud AI providers in a day, with today's use shown under it. 0, the default, is no limit. Over the limit, cloud calls stop until local midnight: chat and voice answer from Nova's offline commands and say why when they can't, and the phones set up for Nova's alerts get one message that day. A stopped call doesn't count as the provider failing, so Nova doesn't go into offline mode for it. Local models, camera analysis and camera reasoning, sentinel alerts and connection tests are never counted or stopped. See the [settings reference](docs/settings-reference.md).

## [9.11.2] - 2026-12-11

### Fixed
- **Three Security checks no longer pass when they couldn't look.** They now show under "Not checked" with the reason:
  - **UPnP/IGD port mappings**, while Home Assistant's "Number of port mapping entries (IPv4)" sensor is off. It's off by default.
  - **Guest Wi-Fi while nobody is home**, when your router's integration doesn't report guest Wi-Fi. UniFi Network does.
  - **Z-Wave security classes and Z-Wave inclusion**, while Z-Wave JS is set up but hasn't loaded. A home without Z-Wave JS has nothing to check, as before.

### Changed
- **Security findings use Home Assistant's current names.** They now say "Home Assistant Link" instead of "Home Assistant Cloud", and "app" instead of "add-on". The fixes point to Remote access in Settings, Home Assistant Link, and to an app's Configuration tab, under Network.

## [9.11.1] - 2026-12-11

### Changed
- **The "Not checked" list in Security, Security checks, is readable.** Each row now gives the check's name (such as "App host ports" or "IP banning and login attempts threshold") and, underneath, says in plain words why it couldn't run, for example that the UPnP/IGD integration isn't set up, or that apps need Home Assistant OS. Before, it showed the check's internal id and a fact key such as "needs upnp". Translated in all 20 panel languages. Which checks run and how they decide is unchanged.

## [9.11.0] - 2026-12-11

### Changed
- **A script, scene or automation that unlocks needs the phone tap too.** Asked for by voice or typed in Chat, Assist or the companion app, Nova now reads what one would do before running it: every step, nested and called scripts included, and the states a scene sets. If it would unlock a door, open a cover or garage door, or disarm the alarm, it needs the same phone tap as asking for that directly. One Nova can't read in full (a templated action, or one it can't find) is treated the same way. Scripts that only lock, close, arm or set lights are unchanged, and so is running anything from the Nova panel. See [Safety and security](docs/safety-and-security.md#scripts-scenes-and-automations-that-unlock).

## [9.10.0] - 2026-12-10

### Added
- **Only what Assist can see.** A new switch in Setup, General. With it on, Nova's chat and voice follow the devices you exposed to Assist in Home Assistant: a device you haven't exposed isn't named to the AI, the AI can't look it up or control it, and Nova's offline commands don't find it by name or room. Safety monitoring, "is the house secure?", lockdown and the goodnight routine still see every device, "lock all doors" and "close all blinds" still cover every lock and cover, and a voice phrase you linked still runs its script or scene. On for new installs; an existing install keeps it off until you turn it on. See [Privacy](docs/privacy.md#what-the-assistant-can-see).

## [9.9.0] - 2026-12-10

### Changed

- **Restoring a backup is for administrators.** `nova.restore` now refuses a
  user who is not an administrator. Automations can still call it.
- **Restore reads only Nova's own backups.** The archive must be in
  `/config/nova_backups`, including after links and `..` are followed. A
  backups folder that is itself a link to another disk still works.
- **An archive that holds anything but Nova's state is refused whole.** One
  file outside Nova's own list, a full path, or a name that climbs with `..`
  stops the restore before anything is written or any database side file is
  cleared. Before, such files were written into the config folder.
- **A plan step can't send a notification to someone it didn't name.**
  `target` joins the keys a plan step's settings may not carry, so a notify
  step can't add recipients that were never checked.
- **The panel's fonts ship with Nova.** Plus Jakarta Sans and IBM Plex Mono
  are served from Nova's own folder, so opening the panel no longer asks
  Google Fonts for anything, and the panel looks the same without internet.

## [9.8.0] - 2026-12-10

### Breaking
- **Nova no longer unlocks, opens or disarms for a request with no user behind it.** An automation that calls `conversation.process` to unlock a door, open a garage or cover, disarm the alarm or call off an intrusion is now refused, with a reply that says so. Call the lock, cover or alarm service directly from the automation instead.

### Changed
- **Typed requests to unlock, open or disarm need a tap on your phone.** The phone tap that Chat already needed now also applies to text typed into Home Assistant's own Assist dialog and the companion app. Unlocking a door, opening a cover, garage door or door, disarming the alarm and calling off an intrusion go to the phone of the person who typed it, and wait for their tap. This holds whatever **Voice confirmation** is set to: a spoken yes on a speaker is no longer enough for these when the request was typed. A refused, unanswered or failed tap means the action is not done. Locking, closing, lights and heating need no tap. Voice requests keep their own rule.

## [9.7.1] - 2026-12-09

### Changed
- **Plain names instead of sentences.** Settings, modes and statuses now read as names. Energy levels are **Advisory**, **Opt-in** and **Autonomous** again. Device modes are **Peak**, **Solar** and **Solar + battery**; the car has **Solar**, **Solar + off-peak** and **Fast**; the home battery has **Forecast**. Fields read **Minimum charge**, **Maximum charge**, **Ready by**, **Min/Max current**, **Min/Max runtime**, **Battery reserve** and similar. A device's status is one word or two, such as **Waiting for solar** or **Eased**. Saved settings are unchanged.
- **The Activity feed** shows **Spoken:**, **Phone:**, **Held:** and **Checked:** instead of first-person sentences, and car charger lines are short (**Car charger restored: mode changed.**).
- **Empty lists** say **No patterns yet**, **Nothing muted** and the like, and the home screen says **All clear**.
- **The energy note sensor** is shorter, for example "Used 4.0 kWh (same as yesterday). Solar 3.0 kWh (+50% vs yesterday)." An automation that matches its old sentence needs updating.
- **Outlook advice titles** are **Cheap window top up**, **Battery hold** and **High usage**.
- Text that pointed to "Settings" or "the Memory tab" now points to Setup and Knowledge.

## [9.7.0] - 2026-12-09

### Added
- **Nova can ease the peak with your energy devices.** Under Energy devices, Nova finds a car charger, hot water and a heat pump (or you pick them). At the peak it turns the charger down, then pauses it; sets hot water to its Never colder than (48 °C by default); and lowers the heat pump 2 °C (never below 16 °C). It never touches household appliances, or a device that shares a device with a camera, alarm, lock or siren. Every device starts **Off**. Tell me only says what Nova would do; Ask first asks one question per peak, and only an admin's Yes counts; Do it acts. Every change goes through Nova's safety check and is saved, so a restart puts things back. If you change a device yourself, Nova leaves it.
- **Run on spare sun.** Hot water and the heat pump can run on sun you would otherwise send to the grid, in the order you set under Spare sun priority, with hours a day at least and at most. If the least isn't met by sunset, **Finish overnight from** can run them in your cheap hours or on the home battery. **Run on spare sun, battery may help** lets the battery help above its buffer (50%).
- **Charging the car.** The car charger has **Sun**, **Sun + cheap hours** and **Now**, with **At least** and **Up to** (kWh per plug-in, kept over a restart), **Charge by**, the lowest and highest current, and **Battery may help the car**. The current follows the spare sun; the battery is never counted as spare sun unless it may help. No grid charge starts in a high price band. If you change the charger yourself, Nova leaves it until the car is unplugged. Leaving a car mode puts the charger back as it was.
- **The home battery can follow the outlook.** A new Home battery card: **Follow the outlook** charges the battery from the grid in the cheap window before a dull day and holds its charge for the expensive hours, through the battery's mode select (found, or picked) and the options you choose for Normal, Charge and Hold. During a peak it does neither. Nova never sells battery power.
- Every energy setting is on the Energy page, in all 20 languages. See [Energy](docs/energy.md).

### Removed
- **The Appliances list** and its card on the Energy page. A saved list is ignored. Finished cycles are still announced from an appliance's own status entity and from sensors you set up.
- **The wording-only peak offer.** It is replaced by the real easing above.
- **A mode no longer raises the energy level.** The hidden setting that did this is gone; only you set the level.

## [9.6.2] - 2026-12-08

### Fixed
- **You can leave Nova on a phone.** Nova filled the screen with no way out but Back. It now has Home Assistant's menu button at the top left on a phone (or whenever Home Assistant's sidebar is hidden), which opens the sidebar as Home Assistant's own pages do.
- **One Back leaves Nova.** Each tap on a place added a Back step, so after opening five places you pressed Back five times to leave. A tap now changes the address without adding a step. A refresh or a bookmark still opens the same place.

## [9.6.1] - 2026-12-08

### Fixed
- **Stop on a regular departure now sticks.** A departure was named by its usual time to the minute, and that time is an average that moves as days are added, so one habit made a new Routine alerts row every time it moved a minute (04:08, 04:09, 04:10, 04:11) and a stopped one came back. It is now named by its half hour (weekday 04:00). Reminders and their timing are unchanged.
- **Stop on a calendar leave-time reminder covers every event with that name.** Each date of a weekly event, and each event's second reminder, was its own row, so stopping "Ballet" only stopped one date. Now there is one row per event name.
- **No routine alert for a device Home Assistant no longer has.** A removed or renamed device could still be named in "you usually turn … on around now" until the next analysis cleared its routine.
- **Patterns quiet for 14 days leave the Routine alerts list.** Stopped ones stay, so they can be restarted.

## [9.6.0] - 2026-12-08

### Changed
- **One path for routine alerts; the shadow comparison is gone.** Anticipation alerts ("usually has activity by now", routine start, departure reminder, comings and goings, heading home) were judged twice: by delivery, and in shadow by a "new path" that could be switched on per pattern after 14 days and 10 comparisons. The new path used the same rules as delivery, so it always agreed and switching changed nothing. Each alert now goes through delivery once. **Switch to new**, **Back to current**, "Ready to switch" and the side by side verdicts are removed, and no second verdict is stored. A pattern that was switched on just follows the one path now; in practice nothing it says changes.
- **Activity, Shadow is now Activity, Routine alerts.** One row per learned pattern, each with a **Stop** button (**Restart** once stopped). The "Stop this pattern?" question after two Not helpful phone ratings in a row stays. Old links to the view still open it.

## [9.5.1] - 2026-12-07

### Fixed
- **Activity, Shadow: each pattern has its own row.** The name no longer runs into the message. The message uses the full width, the stats sit under it, and the button stays on one line beside the row (under it on a phone). The state ("Ready to switch", "Shadow") is a small label beside the name and is translated. The "since" date follows the panel's language. Two routines with the same sentence now show their hour ("around 19:00"), so they can be told apart.

## [9.5.0] - 2026-12-07

### Added
- **Lights left on when everyone is out.** When lights are still on 10 minutes after everyone has left, on at least 5 days in the last 30, Nova suggests turning them off when everyone leaves: Home Assistant's `zone.home` at 0 for 10 minutes. Only lights count, never switches, and people with no tracker never stop it. The panel labels it **Saves energy**.

### Changed
- **Only what a person operates is a daily habit.** Lights, switches, fans, covers, locks, climate and media players. A sensor seeing people, a door contact or an alarm mode no longer becomes a daily routine or an observed fact ("Fridge occupancy turns on around 19:05").

### Fixed
- **Stored noise is now cleaned up even when the analysis no longer finds it.** Routines and observed facts the rules leave out, or about an entity that no longer exists, are removed at the next analysis. A fact whose name two entities share is left alone. Facts you told Nova are never touched.
- **Analyze now sends new suggestions to your phone**, as the scheduled analysis does. Before, only the scheduled one did.
- **Undo on the phone works.** Installing a suggestion never saved its trial record, which Undo uses to find the automation, so Undo answered "There is nothing to undo". Suggestions installed before this fix still have no trial; remove those from the panel.
- **Plain text AI keys leave the integration's saved settings.** A key Home Assistant kept in Nova's config entry, in plain text in `.storage`, now moves to `secrets.yaml` when Nova starts: written and read back first if `secrets.yaml` has none, or simply removed when `secrets.yaml` already holds the key Nova uses. The panel's Gemini tile now reads the key from `secrets.yaml`.
- **Security watch, small fixes from the code review:**
  - Trust and Snooze buttons go only to administrators' phones; other phones get the message alone.
  - A tap in the first minutes after a restart now counts.
  - Trust works only on network devices, as the buttons and the panel offer.
  - A new account, token or radio device whose finding was snoozed is mentioned again when the snooze ends. Before, it was learned while snoozed and never mentioned again.
  - Locks, alarms or garage doors exposed to Alexa or Google are reported only while Home Assistant Cloud is logged in, since those assistants reach Home Assistant only through it.
  - The IP banning check is now called `ip_ban_off` (it was `http_proxy_misconfigured`). Its stored state and a Setup switch that turned it off carry over.
  - A tap changes the panel's report on Home Assistant's event loop, not from a background thread.
  - The AI's security audit reads the same report view as the panel.
- **Fewer false "may overlap" notes on suggestions.** An automation with a template only in a spoken message, a condition or a trigger no longer counts as one Nova cannot compare. It still does when a template can choose what it controls (its action, target, or an entity, device or area in its data), as do blueprints. On one real home the note went from 47 automations to 2.
- **Ready for Home Assistant 2027.8 and 2027.9.** The security watch and the Nest camera lookup no longer use two device registry calls Home Assistant is removing.

## [9.4.0] Learning only what people do

### Fixed
- **Fewer pointless suggestions and routines.** Nova learned anything that repeated, so it suggested automations for things that already happen on their own. It now leaves out:
  - a device on its own timer: a camera spotlight that motion turns on and that turns off the same few seconds later every time;
  - Home Assistant's own housekeeping, such as the nightly backup and updates;
  - changes an automation makes when the device reports them back with no link to the automation: up to 90 seconds after the automation acts on that entity or on another entity of the same device;
  - daily routines an enabled automation already carries out at about that time (within 30 minutes) on that device. This also applies to history Nova has already collected.
- What Nova already learned from these is removed at the next analysis: waiting suggestions are retired, and the routines and observed facts they made are deleted. A device's own timer or housekeeping loses every routine of that entity; a routine an automation carries out loses only that one. Facts you told Nova are never touched.

## [9.3.0] Approve suggestions from your phone

### Added
- **New suggestions reach your phone.** After each analysis pass, administrators get one message: the strongest new suggestion with **Approve**, **Always** and **Reject** buttons, and how many more wait in the panel. Each suggestion is sent once. Nothing is sent in quiet hours. Only an administrator's tap counts, and a suggestion already handled in the panel is left alone. **Setup → Anticipation & Memory → Send suggestions to my phone** turns it off.
- **Undo.** After an install, the message offers **Undo** for 24 hours. It removes the automation from Home Assistant (only ones Nova made) and dismisses the suggestion.
- **Always** approves a suggestion, and later versions of the same automation install without asking. For example, a habit that moves from 18:00 to 18:30 is swapped in, and you get a message with Undo. Undo puts the previous version back and turns Always off. **Stop Always** in Knowledge, Created by Nova turns it off at any time.

## [9.2.0] Security watch

### Added
- **Security watch.** Every five minutes Nova checks Home Assistant, your Zigbee, Z-Wave and Matter radios, and your network, and only reads. Home Assistant: new administrators and tokens, old tokens, failed logins, Home Assistant Cloud remote access, add-ons on network ports or with protection mode off, public webhooks, trusted networks that skip the password, updates for locks, alarms and cameras, those devices offline, and locks or doors exposed to Alexa or Google or to a voice assistant other than Nova. Radios: pairing left open, weak Z-Wave security, new devices, radio stick firmware. Network: new devices on any router integration that tracks them, guest Wi-Fi while nobody is home, UniFi port forwards, router firmware, UPnP and the public address.
- The first check learns what is there and sends one summary. After that each change sends one phone message, never spoken; a finding that stays is repeated at most once a day. In quiet hours a low finding and a daily reminder wait for the morning; a new medium or high finding is sent at once. A router or radio added later is learned quietly too. With no phone chosen nothing is sent, and a message no phone took is tried again an hour later.
- A new network device's message has **Trust** and **Snooze 1 day** buttons. Only an administrator's tap counts. The **nova.security_trust_device** action does the same.
- **Security → Security checks** shows the last check, worst first, with fixes. **Snooze always** (it asks first) stops a finding being reported for good, as long as it stays the same: a new webhook, port forward or old token reports it again. A one-off event such as a failed login cannot be snoozed for good. A snoozed finding moves to **Snoozed**, where **Unsnooze** turns it back on. Names and fixes are for administrators only. The phone message names the device or account, but its copy in the activity log uses only short titles without names. **Setup → Security Watch** turns the whole watch, each group and each single check on or off, and sets token age, offline time and how long a new device may stay.
- "Is the house secure?" now includes these findings.

### Fixed
- On a phone, a long entity name in a drop-down (for example Energy, Home meter) no longer makes the page scroll sideways. Energy and Setup now fit the screen.
- The Snoozed and Not checked lists in Security checks no longer touch each other.

## [9.1.0] The panel matches the mockup

### Changed
- **The rail runs the full height of the page**, with Nova's mark and name at the top, and the page title sits beside it. Cards now fill the width beside the rail. On Home the title reads **Command Center**; on other places it names the place. The footer line is gone.
- **Home**: Ask Nova is a plain row. **Operational Mode** has its own card beside Quick Actions.
- **Cards on Home** no longer shows a card that is already orbiting Nova (security, who is home, energy, indoor, weather).
- **Cards sit side by side** where the mockup pairs them: Faces and Residents in Security; Today and Battery, then Outlook and Appliances in Energy, with Energy Management last; Goals and your automations in Knowledge.
- **Activity** has one card at the top with every view, Nova feed first. Activity now opens on the **Nova feed**; old links that name a log view still open that view.
- **Knowledge** has a card at the top with a chip for each part. A chip scrolls to that part and moves focus to it.
- **Phone bar**: the current place is shown as coloured text. **Menu** shows Energy's live figure and the number of Setup problems.

### Added
- **Needs you** has a summary card: how many things wait for your yes, a line on what they are, and filters for All, Suggestions, Facts and Links. Problems Setup Doctor found are listed there too, with **Open in Setup**. When you open Needs you and Setup Doctor has not run yet, Nova runs it once; it only reads.

### Fixed
- The Needs you badge in the rail now counts the same things as the Needs you summary.

## [9.0.0] Eight places, one menu

### Breaking
- **The ten tabs and the Command Center dock are replaced by eight places.** On a wide screen they sit in a rail on the left: Home, Security and Energy; Needs you, Chat, Activity and Knowledge; and Setup apart at the bottom. On a phone, or when Home Assistant's layout is narrow, a bar at the bottom holds Home, Needs you, Chat, Security and Menu, and Menu lists the other four. The look, the cards and the twelve themes are unchanged. Old links to `/nova` still open Home.

### Where things went
- **Command Center** is now **Home**: the hero, then Ask Nova, Quick Actions (with Operational Mode) and Areas.
- **Intrusion** and **Faces** are now **Security**, with Camera Watch from the dock. **Open intrusion log** opens the Intrusion log in Activity.
- **Suggestions**: new suggestions are in **Needs you**; Created by Nova, Filtered by AI review and your existing automations are in **Knowledge**, the long lists folded.
- **Memory**: facts and relations waiting for a yes are in **Needs you**; What Nova Knows, Relations and Person Routines are in **Knowledge**, with Goals from the dock.
- **Logs** is now **Activity**, with the Nova feed from the dock at the top.
- **Settings** is now **Setup**. Its list also holds **Health & Diagnostics** (Cognitive Core and the old Diagnostics tab) and **Muted** (from the dock).
- **Chat** and **Energy** are unchanged.

### Added
- **Every place has its own address**, so Back, Forward, a refresh and a bookmark open the same place. Focus moves to the new place's heading, and a **Skip to content** link comes first.
- **Badges.** Needs you counts what waits for your yes (9+ above nine) and says so once each time the count goes up. Security shows a dot during an intrusion or a triggered alarm. Setup shows a dot when Setup Doctor, already run, found a problem; Nova never runs it just for the dot.
- **Helpful empty states.** Security with no alarm and no cameras offers **Set up an alarm** and **Add cameras**; Needs you says "Nothing needs you right now."; Knowledge says how Nova learns.

### Changed
- Every place's cards sit in one column with the same spacing. Rail items are at least 44 px tall.
- Needs you keeps up while it is open: a new suggestion, fact or relation shows up without leaving the page, and what you are typing in an edit box stays. Its buttons are 44 px tall.
- The Activity log view you pick is kept in the address, so a refresh or a shared link opens the same view.
- Ctrl, Cmd or middle-click on a place opens it in a new browser tab.
- The setting **Cards on the Command Center** is now **Cards on Home**.
- The README pictures show the new layout.

## [8.91.1] Visitor still waiting names the area

### Changed
- **Visitor still waiting says where, not which camera.** It now names the camera's area in Home Assistant ("Alex is still at Front door") instead of the camera's own name ("Alex is still at Front Door Bell Main lens"). It uses the camera's own area, else its device's area; with no area it says the camera's name as before.

## [8.91.0] A ring is quiet; Nova speaks only if a visitor is still waiting

### Changed
- **Nova no longer speaks or calls an AI when the doorbell rings.** Before, every press ran up to two vision calls and Nova described the visitor, which doubled any ring announcement your own automations already make. This applies to every camera. The ring's training log and parcel check, which ran inside that analysis, are gone too. A ring is still recorded for routine learning, as a person at the door, with no AI call.
- **New: Visitor still waiting** (Settings → Cameras, off by default). After a ring, Nova speaks only when the camera still sees a person between one and three minutes later, the front door has stayed shut and someone is home: "Alex is still at Front Door", or "Someone is still at Front Door" without a name. A second ring restarts the minute; opening the door cancels it. A camera that can't detect people never triggers it, and neither does a home where Nova can't tell whether anyone is in. It has its own speaker list; with none picked it uses the announcement speakers.
- **Visitor Learning makes no AI call.** A stranger (Eufy) or a person (Nest) is logged from the camera's own report.
- **Every camera that sees people counts for Visitor still waiting:** Eufy (either integration), Nest and Frigate. A name the doorbell gives on a ring also reaches recognition.

### Added
- **The Anker eufy Integration's detection event is used.** Its kind (person, known face, stranger) feeds stand-down, Visitor Learning and Visitor still waiting, and the name it gives a known face reaches recognition, with no AI call.

### Fixed
- **The arrival briefing is still spoken when the AI call fails.** Nova now says the gathered facts in plain words instead of dropping the welcome.

## [8.90.1] Steady host readings are no longer stale

### Fixed
- **A host reading that holds steady is no longer marked stale.** Nova judged a reading's age by when its value last changed, so disk, swap and memory pressure, which rarely change, went stale after 10 minutes. Host health then said "partial" on a healthy host and stopped watching those readings, so a slowly filling disk would not raise an alert. Nova now uses when the sensor last reported, which moves on every report even with the same value.

## [8.90.0] Nothing stale: 90 days at most, handled items hidden

### Changed
- **Nothing Nova learns, logs or caches is kept past 90 days.** Once a day Nova now deletes older entries from what it said, the action log, the Decisions view, AI use totals, learned facts and links still waiting for review, removed links, dismissed and replaced suggestions, finished reminders, follow-ups and goals, unused automation trials, learned device and convenience models, the intrusion log, the doorbell log, camera summaries, the habit and reasoning caches, the device model, routines no longer seen, the fault history and `nova.log`. Copies of chat turns in memory search now go after 30 days, like the chats. Before, many of these were only capped by count, or never trimmed. What you chose stays until you remove it: facts you stated or confirmed, confirmed links, your documents, faces, mutes, approvals, repeating reminders, open goals, installed or dismissed suggestions (a dismissed one is never offered again) and convenience patterns you stopped or switched on.
- **`data_retention_days` now runs from 7 to 90 days** (it was up to 365), and the convenience comparison is kept for 90 days, not 180.
- **A handled intrusion leaves the Intrusion Log.** Marking an event Real or False alarm hides it. Calling off or acknowledging an alert hides every event of that incident; only the first alert is labelled, so it counts once for learning. The log only lists events still waiting for you. After you label an event it stays for 10 seconds with **Undo**, in case of a mis-tap. The counter shows how many are waiting. Labels still teach Nova for 90 days (it was 30).
- **Finished and failed goals leave the Goals panel.** Only active goals are listed.

### Fixed
- **The intrusion card's "learned benign patterns" line only counts labels that still teach**: ones a person gave, in the last 90 days. It counted every label ever given, so it could claim patterns that quieted nothing.
- **Snapshot pictures are no longer saved into the intrusion log file.** Opening the log added each picture to the stored events, and the next save wrote them to disk.
- **A routine that is still happening stays in Memory** when an automation already covers it, or the suggestion review holds it back.
- **Room speakers saved as text work again.** A `room_speakers` setting saved from the panel as JSON text broke speaker routing and hid the problem in setup health. Settings stored as JSON text are now read as JSON everywhere.
- **Learned person routines expire.** A routine not seen for 30 days is removed after the next analysis, and the Memory tab has a button to forget one. A forgotten routine is not learned back for 90 days; after that it can return if it is still happening. So routines from a camera you no longer use go away.
- **Included entities match exactly**, and announcement speakers saved as text are read as a list, not one letter at a time.

## [8.89.3] Host health shows uptime

### Fixed
- **Host health now shows how long the host has been up.** System Monitor gives the time the host last booted, not a number, so Nova never read it: Uptime showed a dash and host health always said "partial" on a healthy host. Nova now works out the uptime in days from the boot time.

## [8.89.2] Settings clear, learning respects exclusions, local models act

### Fixed
- **A field you clear in Configure is now cleared.** Home Assistant's form leaves out a field you empty, so Nova kept the old value, for example a notify service or a custom directive. A field left out now goes back to its default: empty for most text boxes, Nova's default for a model, quiet hours or the email folder.
- **"Run analysis now" no longer learns from excluded entities.** Live learning already skipped them, but the history import that runs first brought them back in.
- **The learning window is 30 days, not 31.** The cutoff was written in a different time format from the stored times, so the whole cutoff day counted.
- **A document is indexed once.** A file from a watch folder or a panel upload was indexed as it arrived and then again by the next library scan, doubling the work and any embedding calls. Re-indexing the whole library from the panel had the same effect on the next scan.
- **Frigate face names are heard.** Frigate names a face while it tracks a person, so the name arrives on later event updates, which Nova ignored. Each tracked person is now announced once per name, and once more when an unsure naming becomes confident, where before Frigate 0.16's face updates could announce the same person after every recognition attempt.
- **A local model that writes a tool call as text now has it run, not spoken.** When the whole reply is one call to a tool Nova offered, it runs through the same permission and confirmation checks as any call. A reply shaped like a call that cannot be run gets one more go, then a short "I couldn't carry that out" instead of the raw text. Ordinary replies such as "Done (3 lights off)" are left alone.

## [8.89.1] Excluded sensors stay quiet, arrivals are not break-ins

### Fixed
- **Coming home no longer reads as a door opening in an empty house.** Your phone can mark you home several seconds after the front door opens (14 seconds in one real case), so Nova said "while no one is home" about you arriving. When a door or window opens with nobody home, Nova now waits up to 30 seconds for presence to catch up. If someone turns up home, it treats it as an arrival and stays quiet. A critical opening is never held back.
- **Fridge, microwave and oven doors, and sensor groups, no longer count as ways into the house.** Nova's pattern check marked every door as an access point, so appliance doors and groups that repeat other sensors were sent on for an AI judgement (over 60 times in one day). It now uses the same rules as the intruder alerts: your **Appliance**, **Entry Point** and **Group** labels first, then the name.
- **A sensor you excluded is no longer announced.** When Nova's pattern check found an event unusual, it let the event past the filter that holds your exclusions, so an excluded group such as "Ground Floor Doors" was still said ("Ground Floor Doors is open while no one is home"). Exclusions now always hold. A smoke, CO, gas or leak alarm turning on still gets through.

## [8.89.0] Short, whole spoken lines and a doorbell that is never silent

### Fixed
- **Nova no longer reads out a cut-off sentence.** Every AI service now reports when a reply stopped at its length limit. Briefings, the door-left-open alert and a camera look you asked for keep only the sentences they finished ("Welcome home, sir. It is Sunday, 25 October, 12" is now "Welcome home, sir."). If nothing finished, the door alert uses its plain line.
- **Doorbell and camera alerts are one short sentence.** A notable scene is said in one sentence of at most 20 words. If the camera's reasoning step fails or gives a reply Nova can't read, Nova says only the first sentence of what the camera saw, when it is finished and 20 words or fewer ("No one is visible in any of the three frames."). Otherwise it says "Someone rang the doorbell." for a press, or that the camera picked something up but Nova couldn't make it out. It no longer reads out the whole long description. The full description is still logged.
- **Oven, microwave and fridge doors no longer count as doors left open.** These report themselves as doors, so Nova said things like "Microwave Door has been open for 30 minutes." The left-open alert now skips any sensor with the **Appliance** label, or with an appliance name (oven, microwave, fridge, freezer, dishwasher, washer, dryer, cabinet). An **Entry Point** label still wins over the name.
- **A doorbell press is never silent.** When Nova can't get a look at the door (no picture, or the vision call fails), it now says "Someone rang the doorbell, but I couldn't get a look." Before, it said nothing.
- **Claude models no longer spend short jobs on hidden thinking.** Sonnet 5.5, Haiku 5.5, Sonnet 5 and Opus 5 think by default, and that thinking counts against the reply's length limit, which is why camera and briefing replies were cut. Camera reasoning, vision, briefings, the classifier, the package check and suggestion review now turn thinking off. The conversation keeps it, and so does the camera check the intrusion and alarm alerts rely on.

### Changed
- **Package photo checks use only the cameras you choose.** Nova used to guess porch cameras from their names, so it could check a camera that doesn't see the parcels and skip the one that does. Each camera in **Settings → Cameras** now has a **Check for parcels** switch, off at first. Until you turn one on, no picture check runs. A camera with its own package sensors (Eufy) is never photo-checked: it shows "Uses its own package sensors" instead of the switch.

## [8.88.0] Minimum Home Assistant is now 2026.10.0

### Changed
- **Nova now needs Home Assistant 2026.10.0 or newer.** It said 2024.10.0 before, but nothing tested that, and Home Assistant before 2026.10 pins a `wyoming` library older than the 1.10.2 Nova needs. If you run an older Home Assistant, HACS will stop offering Nova updates until you update Home Assistant. Nova 8.87.2 stays installed and keeps working as it is.
- The README and the getting-started guide now say how to install from Home Assistant's built-in Marketplace (2026.11 and newer) as well as HACS (2026.10), and that any OpenAI-compatible server works as a provider.
- The two blueprints now state Home Assistant 2026.10.0 as their minimum too.
- CI now runs the integration tests against Home Assistant 2026.10.0 itself, as well as the newest version it can test. A check keeps the stated minimum the same in every place.
- Unit tests run on Python 3.14 only. Every Home Assistant Nova supports runs on 3.14.

## [8.87.2] Voice setup stops using the Supervisor token

### Fixed
- **No more "Deprecated use of the Supervisor API token" Repair.** The voice add-on setup (Piper, Whisper, openWakeWord) called the Supervisor at `http://supervisor` with `SUPERVISOR_TOKEN`. Supervisor 2026.12 reports this, and Home Assistant 2027.6 removes it. Nova now uses Home Assistant's own Supervisor client, which goes over the Supervisor's socket from Home Assistant 2026.12. On older Home Assistant the client works as before.
- Whether Home Assistant runs under the Supervisor is now read from its hassio integration, not from the token.

### Changed
- An add-on is installed through the add-on store only. The second route, `/addons/<slug>/install`, is gone.
- An install or start request that times out (older Home Assistant gives up after 10 seconds) no longer counts as a failure. The Supervisor carries on, so Nova keeps waiting: up to 5 minutes for an install and 60 seconds for a start, as before.
- A refused install or start is now logged as a warning.

## [8.87.1] The act retry respects caution

### Fixed
- **The retry no longer pushes a cautious model to act.** In 8.87.0, a device command answered with words and no tool call got one more try. If the model had held back ("I won't do that without your confirmation", "I'd rather not", "for safety that needs your phone"), it was still told to act. Those replies now stand. Every action was, and still is, checked by policy and confirmation.
- **A held voice phrase is not overridden.** When a voice phrase was held for confirmation, Nova tells the agent to run only that phrase. The retry could tell it to use another tool instead. It is now off for that turn.

## [8.87.0] Safer night lock-up, honest replies and briefings

### Changed
- **The night sweep closes only doors, garages and gates.** With Automatic lockdown on, the sweep used to close every open cover while the house slept, blinds, shutters and windows included. Those can be the way out of a room in a fire, so it now closes only door, garage and gate covers, and only ones that can close. A cover with no device class is no longer closed: give a garage, door or gate cover that device class in Home Assistant. Blinds you want closed at night need your own automation. The armed lockdown is unchanged.
- **Learned suggestions never unlock or open a way in.** Nova no longer turns a habit into an automation that unlocks a door, disarms the alarm, or opens, toggles or moves a door, garage, gate or unclassified cover. Such a suggestion stays as advice, and approving an older one marks it read without installing it.

### Fixed
- **The night sweep acted on entities excluded from Nova.** Excluded locks and covers are now left alone, as everywhere else Nova picks entities by itself.
- **Nova could say a device was done when nothing ran.** When a model answered a device command with words and no tool call, that "done" was passed on. Nova now asks the model once more to act, and if it still does not, says it couldn't do it. English commands only for now, and only when no tool at all ran in that turn.
- **A briefing could call the house secure while something was open.** A "secure" or "all clear" claim while a door, window or lock is listed open or unlocked now swaps the briefing for the plain facts. English wording only for now.
- **Briefings missed garages and gates that exist only as a cover.** Open door, garage, gate and window covers are now listed. A sensor and a cover with the same name are listed once; with different names they may both appear.

## [8.86.0] Anker eufy cameras and package photo checks

### Added
- **Eufy cameras through the Anker eufy Integration.** Nova now finds cameras and doorbells from the Anker eufy Integration as well as eufy_security, by unique ID, so a rename never breaks it. It watches their package, vehicle and pet sensors and the doorbell's press event, and takes event snapshots from their last-event image. A press counts only when the event's time is new and under a minute old, so a restart, reload or rename never rings. A doorbell with two lenses is watched once, through its main lens. That integration has no face sensors, and its person sensor fires for anyone, so Nova does not use it as a known face.
- **Package photo checks switch.** Settings, Cameras. On by default, as before. Off stops Package Watch from taking camera pictures (one vision call per camera per check) and leaves only cameras' own package sensors. A check you ask for by camera name still runs.

### Fixed
- **A doorbell with its own package sensor was checked by picture.** With the Anker eufy Integration, Nova did not see the doorbell's package sensors, so it paid for a picture check of every front camera, several times an hour.

## [8.85.16] Token totals and cost

### Added
- **Provider Activity shows total tokens and an estimated cost.** The card on the Diagnostics tab showed only average tokens per call. It now also shows each model's total tokens in and out for the day. If you set `ai_prices` in `config.json` (your price per million tokens for each model, for example `{"openai/gpt-4o": {"input": 2.5, "output": 10}}`) it shows an estimated cost too, in the symbol set by `ai_price_currency` (`$` by default). Nova ships no prices, so a model you have not priced shows no cost. The two new lines are in English in every language for now.

## [8.85.15] Security check

### Added
- **Ask Nova whether the house is secure.** A new read-only tool, `security_audit`, answers "is the house secure?" or "did I leave anything open?". It lists open doors, windows and garage doors, unlocked locks, a disarmed alarm, and sensors, locks, alarms or cameras it cannot read, most serious first. Open and unlocked things are only flagged when nobody is home. With no readable person entity it says it cannot tell and judges none of them. Locks exempted from lockdown are left out. It changes nothing.

## [8.85.14] Answer a spoken question

### Added
- **A spoken alert that asks a question can listen for the answer.** Off by default: set `proactive_question_listen` to `true` in `config.json`. When an ordinary alert ends in a question mark, the microphone of the satellite in that room opens once the speaker has finished, and Nova is told what it just asked, so "Yes" is understood. It never opens a microphone in another room, and never for high or critical alerts.

### Fixed
- **A satellite reopen can now carry background to the answer.** The extra text Home Assistant passes when it reopens a satellite was ignored, so a bare "Yes" had no question to answer. Nova now adds it to what the model sees for that turn, up to 400 characters.

## [8.85.13] Data retention

### Added
- **A setting for how long learned history is kept.** `data_retention_days` in `config.json` (7 to 365, 90 by default, the same as before). The daily clean-up deletes pattern history older than that. Chats and the activity log stay at 30 days, or at this setting if it is lower.

### Fixed
- **The databases now shrink after the daily clean-up.** Deleting old rows left `patterns.db` and `conversations.db` as big as they were. Nova now compacts each one after it deletes rows from it.

## [8.85.12] Smaller fixes from the review

### Fixed
- **One failing AI tier can no longer shut the conversation.** The cloud model that Nova uses for deciding about events and the one you talk to shared one circuit breaker, so two failures in the first switched both to local only for a minute. Each now has its own. The diagnostics list the state of every breaker.
- **A face restored after a restart no longer stands intrusion monitoring down.** The person detections that could contradict it were not saved, so the restored face proved nothing. It can still count against standing down.
- **A person seen by a Nest camera, or a stranger flagged by a Eufy camera, now counts when Nova decides whether to stand down.** Before, only Frigate people did. This works even when Camera Watch is off.
- **Leave alerts see every event, not only the one a calendar is showing.** While one event is running, the next one on that calendar was invisible. Nova now asks each calendar for the next three hours.
- **Nova's voice is asked to speak your language.** Before, no language was sent, so a French household got French text read by an English voice. Nova now sends its output language when the voice lists it, and changes nothing for English or for a voice that does not list it.
- **Solar status counts every battery and every grid connection.** It used only the first of each. Power is added up and the battery level is the average of those that report one.
- **A failing panel command no longer hides the rest.** Each command is registered on its own, and one that cannot be registered is named in the log as a warning.
- **The Logs tab draws its category icons instead of using emoji.** The icons are drawn, named for screen readers, and follow the theme colours.
- **A bad confidence score from Double Take, or a camera name in capitals from Frigate, is handled.** A score that cannot be read counts as low and never stands anything down. A camera written `Front_Door` now matches `camera.front_door`.
- **Actions in one tick go out most urgent first.** Critical, then high, medium and low.
- **A scheduled follow-up that cannot run now says so.** Before, it failed silently.
- **Two different people saying the same words at the same moment are no longer merged into one request.**
- **A spoken thermostat setting of zero is accepted.** It was treated as no setting.
- **A single camera frame is shrunk before it goes to the vision model,** as several frames already were.
- **The reasoning cache is saved off the event loop,** and the mode file is written by one writer at a time, atomically.
- **Learned alias text goes into the prompt on one line and is cut short.**
- **Safety alerts now come in Polish, Russian and Ukrainian too.** Freeze, intrusion and lockdown alerts, titles included, are written in ten languages. The wording avoids grammar that would depend on a device's name or gender.
- **Spoken yes and no answers, and the voice-phrase guards, work in the other nine languages.** The whole answer must still be on the list ("oui mais pas maintenant" is not a yes). A "no" is read in any of these languages, but a "yes" that confirms a risky action, such as unlocking, is still English only. A negation, an opposite word ("open" and "close") or a question still stops a flexible voice phrase from matching, in French, German, Spanish, Italian, Dutch, Portuguese, Polish, Russian and Ukrainian.
- **One daily limit on the camera analyses Nova starts itself.** A fault that made every camera fire could run up an unlimited bill with a paid vision model. The default is 300 a day over all cameras; change it with `vision_daily_limit`, or set 0 for no limit. Motion clips, quiet visitor notes and the package check count. A doorbell press, a request you make and the security alarm never do.
- **Cameras keep the road and the neighbours out of what they describe and remember.** The vision prompt now covers the household's own property and its entrances, and an empty or off-property scene is not kept in scene memory. Anyone or anything that comes onto the property, or stops at it, is still described. The security alarm's own camera check is not changed: it still sees the whole picture.
- **The panel is fully translated in Danish, Finnish, Italian, Norwegian Bokmål, Portuguese, Romanian, Slovak, Turkish and Ukrainian.** They were about 38% done. Checks in CI now keep all 20 languages complete. The setting text about safety alerts now names all ten alert languages.

### Changed
- **Every module is now type-checked, not only the 84 in the architecture packages.** That is 268 files in all. It found a few real gaps, now closed: a safety investigation tick that started with none open, the learning log called before its logger existed, and the energy, solar and briefing code that could meet an empty value.
- **The release is published only after the Validate checks have passed on the merge commit.** The release workflow now waits for them, up to 45 minutes, and publishes nothing if they fail or do not finish. If that happens, fix the problem and run the workflow again by hand from the Actions tab.

**Good to know:**
- The voice language is always the household's output language, not the language of each reply. A reply in another language is read by the voice for the household's language.
- A Eufy plain "person" sensor is not counted as an unexplained person, because Nova treats it as a known face.
- The Logs tab icons have not been looked at in a real browser, only checked by the smoke test.
- The `main` branch has no branch protection on GitHub, so nothing forces checks to pass before a merge. That is a repository setting.
- The nine new panel translations, and the Polish, Russian and Ukrainian safety alerts, were written without a native speaker reading them. The alert wording is plain on purpose, but a reader should check it.
- The daily camera limit is kept in memory. It starts again at midnight and when Home Assistant restarts.
- In the yes and no lists, the Polish casual "no" (meaning "yeah") is read as English "no", the safe reading.

## [8.85.11] A lock that misses its command is tried again

### Fixed
- **During a lockdown, a lock that does not take the lock command is now tried again.** Radio and battery locks sometimes miss a command, and Nova sent it once and gave up. Each lock is now tried up to 3 times. If the command itself fails, it is sent again after 5 seconds, after every other lock has had its first try, so one stubborn lock never holds up the rest. If the command was accepted but the lock still reads unlocked at the 25 second check, it is sent again up to twice more, and only then do you get the critical alert, which now says how many times Nova tried.
- **Nova still never fights a person.** A lock is sent the command again only if it has not changed state since Nova's last command. A lock that locked and was then unlocked again is someone's doing, and the existing critical alert applies as before. A door, garage door or gate is never retried, because a repeated close could shut it on someone.

## [8.85.10] Smoke, CO, gas and leak alarms no longer go quiet

### Fixed
- **An alarm that is already on when Nova starts is now announced.** Nova announced a smoke, carbon monoxide, gas or leak alarm only at the moment the sensor turned on, so one already on when Nova started or restarted was never mentioned. It is now announced once, as a critical alert, saying it is still active.
- **An alarm that stays on is repeated.** Every 5 minutes while the sensor stays on, up to 6 times (about 30 minutes), as critical alerts, then Nova stops. Before, it spoke once and never again.
- **Nova says when an alarm has cleared.** When the sensor goes back to a normal reading after being on for at least a minute, you get one message, pushed to your phones and spoken unless the house is asleep. A sensor that goes unavailable is dropped quietly, because a dead battery is not an all clear. Your own entity exclusions still apply.

**Good to know:** a faulty detector stuck on will speak once at start, up to 6 more times in the first half hour, and once more after each restart or reload of Nova.

## [8.85.9] Safer backups, and fewer phantom people at night

### Fixed
- **A backup no longer copies Nova's databases while they may be changing.** Nova's databases use write-ahead logging, and a backup that copied the files as they stood could catch one half written, and copied the `-wal` and `-shm` files at different moments from the database itself. Each database now goes into the backup as a consistent snapshot taken with SQLite's own backup, without those side files. Anything that is not a real SQLite database is copied as it is.
- **Restoring a backup clears the leftover `-wal` and `-shm` files next to a database it replaces.** A leftover one belongs to the old database and must not be applied to the restored one.
- **Camera descriptions are told to be careful at night.** At night, and in infrared (black and white) pictures, shadows, insects close to the lens, spider webs and glare often look like people, and a person described by mistake was spoken aloud as one. Every camera description now says a person is present only when a person's shape is clearly visible, and says something is unclear when it is not sure. Whether Nova is right is still up to the model, so a wrong call can still happen.

## [8.85.8] No more doubled or lost announcements

### Fixed
- **Two alerts at the same moment are no longer both spoken.** Nova checks that it has not just said something, then takes seconds to reach the speakers, and only afterwards notes what it said. A second alert checking in that gap passed the same check, so the same thing was said twice. An alert now holds its place while it is being delivered. A place nobody gives up is dropped after a minute.
- **A reply to a speaker that fails is no longer lost.** When a voice satellite's reply was sent to a paired speaker, Nova told the satellite to stay quiet without checking that the speaker played it. If every speaker failed, nobody heard the reply. The satellite now speaks it instead. Replies sent to a speaker may take a moment longer to finish, because Nova waits to hear whether it played.
- **A doorbell check and an Eufy "delivered" event close together no longer both announce the same package.** Checks of one camera now run one at a time, so the second sees what the first recorded.

## [8.85.7] Who can search chats and test cameras

### Fixed
- **Only an admin can search Nova's conversation memory over the panel connection.** `nova/search_memory` let any signed-in user search every resident's past chats, with no limit on the length of the search or the number of results. It is now admin only, with a 200 character search and at most 20 results. The Nova panel itself never used it, so nothing in the panel changes.
- **Only an admin can run a camera's diagnostic, and only on a real camera, once a minute per camera.** Any signed-in user could run it, it accepted any entity as if it were a camera, and it can wake a camera's stream for up to 30 seconds. The Diagnose button works as before for admins, and shows a message if you press it again within a minute.

### Not changed
- **The panel's main data feed (`nova/get_panel_data`) is still open to every signed-in user.** It carries lockdown, intrusion, camera and alarm panel state. Hiding it would break the panel for household members who are not admins, so it stays an accepted risk, as decided on 13 September.

## [8.85.6] Fewer lost alerts

### Fixed
- **Weather, earthquake and natural disaster alerts are no longer repeated after every restart, and a failed send is tried again.** Nova marked each one as told when it fetched it, before sending, and only kept that in memory. A send that failed was lost for good, and a restart told you everything still active a second time. An alert is now marked told only once it was spoken or pushed, and the list is saved to `hazard_seen.json`. Earthquakes still look back one hour, so a gap longer than an hour can still miss one.
- **Tamper, safety and problem sensors are no longer lost when the AI provider is down.** They had no rule, so each one was sent to the AI to judge, and if it could not answer the event vanished. A tamper or safety sensor turning on is now flagged high urgency, and a problem sensor medium, without asking the AI.
- **The hourly limit on AI calls no longer drops entry and unlock events.** It counted every event, including the many a rule settles without any AI call, so after 30 busy events in an hour a door opening or an unlock could be dropped. It now counts, and holds back, only the events that need an AI call.

## [8.85.5] Safer doors, alarms and reminders

### Fixed
- **Releasing a door latch by voice now needs a phone tap**, the same as unlocking. The "release the latch" command (`lock.open`) was missing from the lists, so a copied voice could have opened a latched door.
- **Nova now tells you when it cannot tell which alarm is yours.** With more than one Alarmo panel and none chosen, Nova announced no alarm and did no automatic lockdown, and said nothing about it. Settings, Repairs now shows "Nova needs you to choose your home alarm" until you pick one under Settings, Security alarm in the Nova panel.
- **Only an admin can use `nova.create_automation`.** It can write lock and cover actions, and any logged in user could call it. Automations and scripts, which have no user, still work.
- **Nova's AI can no longer confirm its own memories.** It could save a fact and confirm it in the same turn, so text from a poisoned email or web page could plant a fact. Only you can confirm one, in the Memory tab. The AI can still reject one.
- **Searching Nova's memory works with apostrophes, commas and hyphens.** A search such as "Sam's dog" found nothing, with no sign that anything was wrong.
- **An alert held back while you slept no longer counts as heard.** After three days of the same alert Nova goes quiet about it. It counted a day when it decided to send, so an alert held back three nights running could go quiet without you ever hearing it. A day now counts only once the alert was delivered.
- **An alert that went quiet speaks again after 30 days.** It stayed quiet for ever, even for a real fault weeks later. It then needs three days running to go quiet again.
- **A reminder is marked done only once it was delivered.** If it reached no speaker and no phone, it was marked done anyway and lost. Nova now tries again every 5 minutes, and gives up, with a warning in the log, a day after it was due.

### Changed
- **A reminder set for when you are home now goes to your phone if nobody is home.** Before, it waited, with no message, until someone came in. A reminder no phone could take stays due and is tried again.

## [8.85.4] Nova tells you when its safety monitoring is down

### Fixed
- **A failed start of Nova's safety monitoring is no longer silent.** If the part that watches for smoke, carbon monoxide, leaks and intruders failed to start, or the link between your alarm and lockdown failed, Nova only wrote a line in the log and carried on as if all was well. Now Settings, Repairs shows "Nova's safety monitoring is not running", names what failed and why, and removes the notice by itself once it starts cleanly. After fixing the cause, reload Nova.
- **A half-started safety monitor no longer reports that it is running.** If its start failed partway, Nova still counted it as running with nothing behind it. It is now stopped cleanly.

## [8.85.3] Nova's learning history no longer grows forever

### Fixed
- **Nova's record of what happens in your home is now trimmed.** It kept every state change and every command for ever, so `patterns.db` only ever grew. The daily clean-up now removes anything older than 90 days, which is as far back as anything Nova learns from looks. **After updating:** the first clean-up deletes everything older than 90 days in one go. Conversations are still kept for 30 days.

## [8.85.2] No more endless waiting on an AI provider

### Fixed
- **A stalled AI provider no longer freezes Nova.** Calls to Groq, OpenAI, Claude and a custom endpoint had no time limit, so a provider that stopped answering could hold up chat or the reasoning loop for minutes, with two silent retries on top. Each call now gives up after 60 seconds and retries once at most. Gemini and Ollama already had limits.

## [8.85.1] Nothing left running

### Fixed
- **Nova no longer leaves timers running after it unloads.** The reminder checker, the door and window watcher and Nova's other background work are now also stopped by Home Assistant itself when Nova unloads or reloads. Before, if Nova's internal state was lost, a reload could start a second reminder checker, so a reminder could be announced twice.
- **The recent faces log is saved straight away when Nova unloads**, instead of by a timer that could fire after Nova had gone.

### Behind the scenes
- Nova's tests now run against the newest Home Assistant and the newest Anthropic, OpenAI and Groq libraries on every change. There are new tests for a leak alarm being announced in a real Home Assistant, and for each AI library answering, calling a tool and taking an image. Both kinds would have caught the HA 2026.11 problems fixed in 8.85.0 before they reached a home. A twice-weekly preview also runs the tests against the next Home Assistant beta.

## [8.85.0] Working again on Home Assistant 2026.11

### Fixed
- **Nova talks to Claude again on Home Assistant 2026.11.** HA 2026.11 moved to version 2 of the Anthropic library, which refuses the `temperature` setting before anything is sent. Every Anthropic call failed (chat, cameras, package checks, classifier, briefings), and chat only said "I'm experiencing connectivity issues with my reasoning systems". Nova now retries once without `temperature` and stops sending it on that connection.
- **Leak, smoke, carbon monoxide and gas alarms, and your alarm going off, are announced again.** HA 2026.11 refuses to start a task from a background thread, and Nova started these announcements from one, so they were silently dropped. They now go through Home Assistant's event loop.
- **Logs now say what kind of local error a provider call hit** (for example "malformed_response, TypeError"), so a library problem is easy to spot. The error's own text is still never logged.

### Changed
- **Pick your home load sensor.** Energy tab, Energy Management, Home load sensor. Nova used the first sensor named like "Home Consumption"; on some systems (EcoFlow PowerOcean cloud) that one reads 0 W all night. When you pick one, the energy status, its advice, the over peak offer and the appliance monitor all use it, and a picked sensor that stops reporting shows as no reading instead of a guess. The status line says which sensor is in use and whether it was picked or guessed.
- **The cost fields list only sensors in a currency.** A price per kWh saved there was read as today's cost (0.40 €/kWh became "€0.40 today"). Now it is ignored with a warning, and Nova uses its own estimate. A cost sensor counts when its unit is a currency on its own (€, EUR, £...) or it is `monetary` without a "per" unit. **After updating:** a cost sensor with no unit, or with a rate unit such as `GBP/kWh`, is no longer used, so the daily report switches to Nova's estimate. Check the warning under the cost fields on the Energy tab.

## [8.84.1] Alerts that never go quiet

### Fixed
- **Nova no longer stops telling you about a package.** After the same alert came up three days running, Nova said "I'll stop mentioning it" and went quiet. That also silenced the alert for a package removed while you're away, since delivered and removed share one camera.
- **The same now holds for the doorbell, camera alerts, door, window and security sensor alerts, and doors, windows and garage doors left open.** Before, only locks, covers, alarms and emergencies were safe. Any of these that had already gone quiet come back.

## [8.83.1] The circles always show

### Fixed
- **Nova's core, rings and arcs on the Command Center sometimes never appeared,** however often the page was refreshed, until you opened another tab and came back (changing the theme did that). Home Assistant can hand the panel its data before putting it on the page; the first draw then ran on a canvas that wasn't on the page yet, and the animation stopped for good. The circles now start as soon as the panel is on the page.

## [8.83.0] When the alarm goes off

### Changed
- **When your chosen alarm goes off, Nova says where and what the camera sees.** One critical alert, spoken and pushed to every phone: which sensor tripped (from Alarmo's `open_sensors`), and, if a camera covers that room on the floor plan, what Nova's vision check sees there (a person, no one, or that it couldn't tell), with the snapshot. The camera check waits at most 8 seconds, and a slow or broken camera never stops the alert. Before, Nova only said "a security alert has been triggered. Immediate attention required."
- With a security alarm chosen, other alarm panels (such as camera hubs kept in sync with it) are no longer announced separately, so one alarm is one alert.

### Fixed
- **Coming home no longer sounds like an emergency.** Nova treated the alarm's entry countdown (`pending`) as the alarm going off and announced it at critical level every time someone came home to an armed house.

## [8.82.0] Nova reads your labels

### Changed
- **Nova reads your Home Assistant labels for what a sensor is, and they beat any guess from its name.** A label counts whether it is on the entity or on its device (most homes label devices). Matched by name or id, ignoring case, spaces and hyphens.
  - **Appliance:** never a way into the house (a fridge or oven door).
  - **Entry Point:** an outside door or window, always a way in.
  - **Group:** a sensor that repeats others, such as a floor's motion group. It never counts as a way in or as someone moving. A Home Assistant group is recognised by its member list even without the label.
- **Excluded labels** (Settings, Excluded Entities) now also match a label on the entity's device.

### Fixed
- A floor or room group sensor could count as a second room, so one person in the kitchen looked like movement through two places, which is what an intrusion check looks for.

## [8.81.0] Nova trusts your alarm when you're out

### Changed
- **While the alarm is armed away or on vacation, Nova leaves motion to the alarm.** Before, Nova ran its own check next to the alarm. A motion or presence sensor still on from you walking out (a presence sensor can stay on for minutes) looked like someone in an empty, armed house. On 25 Oct the kitchen presence sensor stayed on 3 minutes after the alarm armed. Now motion alone never starts Nova's own investigation while armed away, and Nova's general alerts don't announce it either. When the alarm goes off, Nova alerts as before.
- Everything else is unchanged: armed home and night, the house asleep, everyone away with the alarm off, homes with no alarm, smoke, CO, leaks and the night sweep. An investigation already open before the alarm armed keeps running.
- This assumes your alarm (for example Alarmo) watches the sensors you care about in away mode.

## [8.80.2] Security card counts door locks only

### Fixed
- **The Security card on the Command Center counted every lock in Home Assistant**, including a thermostat's child lock, so it could show "0/2" locked with every door shut and the alarm armed. It now leaves out the locks that lockdown leaves out (Settings, Security Alarm, locks left out of lockdown), the same list the briefing and lockdown use. With no door locks left, the card shows the alarm and doors instead.

## [8.80.1] Departure reminder at midnight

### Fixed
- **A leave-time reminder could come twice around midnight.** Nova remembered "already reminded today", so for an event just after midnight the reminder given before midnight was given again once the date changed. It now remembers the event itself, so each event is reminded about once.
- Some intrusion tests failed at random. The test stand-in for Home Assistant could give two state changes the same time, so a door opened after the alarm was armed looked as if it was open when it was armed. Its clock now always moves forward. Nova's own intrusion logic is unchanged.

## [8.80.0] Light themes

### Added
- **Oriel's six light themes:** Classic (warm stone and sage, Oriel's own look), Violet Mist, Berry Sky, Quantum Ice, Pine Mist and Ember. Cards are white frosted glass over a softly shaded page, with near-black text; the theme colour marks the open tab, "on" states, links and Nova's core and rings.
- Every text and status colour stays readable in every theme (4.5:1 or better). The log colours, made for dark themes, are drawn darker in light ones.

### Changed
- Nova's dot in the top corner keeps a light highlight in every theme.
- The README's theme picture shows all twelve.

## [8.79.0] Nova's core and rings

### Changed
- **The head on the Command Center is replaced by Nova's core and rings:** a glowing core inside two turning rings, in the theme's colour, the same mark as the icon.
- **It shows Nova's mood.** At rest it turns slowly and breathes. While Nova is thinking, the rings spin fast and the core pulses. When it speaks, ripples spread from the core. When a card pops up, the rings brighten on that side. When the house is asleep, it goes dim and slow. The big arcs round it turn at the same pace.
- **It is drawn with plain canvas 2D**, so the page is lighter on a tablet and no longer needs WebGL. The 3D head and the older 2D head are removed.
- The Settings line for the pop-up cards says "beside Nova" instead of "beside the head", in all 20 languages.
- The README pictures show the new look.

### Fixed
- Three guides gave the wrong pop-up card timings; they now say a new card every 9 seconds, each shown for 8.
- A panel test for the pop-up cards could fail at random in CI when the page redrew during it. The stand-in for the 3D head it needed is gone with the head.

## [8.78.0] Oriel's themes

### Changed
- **The themes are Oriel's six dark ones:** Deep Teal (still the default), Midnight Signal, Plum Dusk, Cocoa Bark, Forest Mint and Slate Harbour. Each is built from a base and an accent colour by the same rules as Oriel, so both look like one family.
- **Cards are frosted glass** over a softly lit page, with shadows, instead of flat blocks of one colour.
- **Text is neutral.** It is no longer tinted with the theme colour, and the greeting is no longer painted in it. The accent now marks only what matters: the open tab, "on" states, links and focus, the arcs and the head.
- **Energy sits on a dark panel** on the Command Center. Solar and home keep their own colours in every theme; the battery takes the theme colour.
- The README's theme picture shows the new six.

### Removed
- **Twilight Denim, Pine Mist, Smoked Lilac and the old orange Classic.** If one of them was picked, the panel shows Deep Teal. Oriel's Classic and its light themes come in a later release.

## [8.77.1] New icon and README pictures

### Changed
- **A new icon** in the new look: a teal ball with two broken arcs, like the arcs round the head, on a dark round badge. Home Assistant and HACS show it in place of the orange ball.
- **The README shows the panel as it is now:** real screenshots of the Command Center, the Nova panel and the five colour themes, taken from a made-up test home. The three old drawings are gone.

### Fixed
- **The dock's panels scroll with a dark scrollbar** in the theme's colours, instead of the browser's bright default one.

## [8.77.0] The dock and Nova's feed

### Added
- **A bar of five buttons at the bottom of the Command Center:** Home, Nova, Areas, Goals and More. Each one but Home opens a panel that slides up over the lower part of the hero, so the head stays in view. Tap the button again, Home, Close or Esc to shut it. With "reduce motion" on, panels appear without sliding.
- **Nova's panel says what Nova did in plain sentences**, such as "I told you: the back door is open" or "I worked on your goal …". Changes it noticed and let pass become one quiet line. The panel writes these itself, so they cost no AI calls. A number on the button counts what is new since you last opened it.
- **Ask Nova** in the same panel sends a question through the Chat conversation and shows the answer there, with "Open chat" for a longer talk.
- The activity log now tells the panel what kind each entry is and whether Nova said it out loud.

### Changed
- **The long column of cards under the hero is gone.** Areas and Goals have their own panels; Operational Mode, Quick Actions, Cognitive Core, Camera Watch and Muted are under More.
- **The line under the greeting** uses the same plain sentences instead of the raw activity entry.
- The old Activity list is replaced by the Nova panel; **See everything** opens the Logs tab.

## [8.76.0] A new Command Center

### Added
- **The head is in the middle**, with three broken arcs turning slowly round it in opposite directions. They fade behind the greeting so the words stay clear, and stand still when your device asks for less motion.
- **Five live cards round the head:** Security, Who's home, Energy, Indoor and Weather. They update with the rest of the panel, and a number that changes counts up to its new value. Tap one to see more beside the head.
- **Nova's latest line** under the greeting: the newest entry from the Activity feed, which slides in when a new one arrives.

### Changed
- **Pop-up cards appear beside the head instead of covering the greeting.** When one ends it shrinks into its live card, which glows.
- **On a phone** the cards sit under the head in two columns, without the arcs.
- The guide said a pop-up card stays 15 seconds and comes every 20; it stays 8 and comes every 9, and the guide now says so.

## [8.75.1] Buttons in normal case

### Changed
- **About 60 buttons and view switches are no longer written in capitals:** Dismiss, Say hello, Open settings, Add goal, Cancel, Delete, Refresh, Send, Save, Brief me now, the Logs views and the rest. Short status badges (RUNNING, ARMED, KNOWN), ON and OFF, and the log codes in the filter row stay in capitals.
- **The welcome card's step buttons say "View"** instead of OPEN, since "Open" is also how a door's state is shown.
- Every new label is translated in all 20 languages. "Clear" now means clearing something, not a clear sky; several languages had the weather word.

### Fixed
- **A panel test for adding a resident was passing for the wrong reason.** It found the word RESIDENT in the button's own label, not in the updated row. It now checks that the row offers "Remove resident".

## [8.75.0] One font, bigger text

### Changed
- **One font, Plus Jakarta Sans, for headings, text and numbers.** The serif and the second sans font are no longer loaded, and the monospace font is kept only for automation code. Numbers line up in columns.
- **Bigger, easier text on one size scale** (12, 14, 16, 20, 24, 32, 48). Most text was 11 or 12px across 16 different sizes; now nothing is under 12px and buttons are 14px.
- **Three corner sizes** instead of fourteen, so cards, tiles and buttons match.
- **Chip buttons are no longer forced into capitals.** Mode and energy-agency chips start with a capital letter. Some button labels are still written in capitals; they change in a later release.

## [8.74.0] Colour themes

### Added
- **Pick the panel's colours in Settings → General → Theme.** Deep Teal is the new default; Twilight Denim, Pine Mist and Smoked Lilac are the other choices, and **Classic** keeps the warm ember and gold look from before. The whole panel changes at once, the hologram head included, and the head keeps running while it does.
- Every theme was worked out from one base and accent colour and checked: text, status colours and the log colours all reach 4.5:1 or better on the cards they sit on.

### Changed
- **Every colour the panel draws now comes from the theme.** Before, about 70 colours were written straight into the code; the energy flow now has its own four colours in every theme, so solar, grid, house and battery stay apart.

## [8.73.1] Floor plan editor without dragging

### Added
- **Pick an item to change it without dragging.** Tap or click a room, zone, corner, camera or device pin. A bar above the plan shows its name, arrows that move it a foot at a time, Wider, Narrower, Taller and Shorter for a room, Delete, and Open controls for a device. This is the way to delete on an iPhone, which has no right-click.
- **The plan works with the keyboard.** Tab reaches each room, zone, camera and pin, and a screen reader says its name. The arrow keys move it, Shift and an arrow move it five feet, Alt and an arrow resize a room, Delete removes it, Enter opens a device's controls and Escape lets go.
- **A Rooms list** under the plan renames a room, changes its type from a menu, or removes it. An interior door or doorway on a renamed room follows the new name.

### Changed
- **+ Add Room and + Outdoor Zone no longer ask questions in pop-ups.** They add "Room 2", "Zone 2" and so on, and put you in the new name in the Rooms list, ready to type over. The type is picked from a menu there instead of typed in.
- **Deleting a corner asks first**, and a shape always keeps three corners.
- **Five labels screen readers say are now translated**: the battery picture, Forget, and the three fields of a Memory link. Before, the string check missed labels written straight into the markup.


### Added
- **The floor plan editor works with a finger or a pen.** Drag a room, corner, camera or device pin with one finger. Pinch with two fingers to zoom, and move two fingers to pan. One finger on empty space still scrolls the page, so the plan never traps you. Before, touching the plan scrolled the page and nothing could be moved.
- **Bigger handles on a touch screen.** Corners, camera dots, pins and the resize handle catch a finger about 22px away, at any zoom.
- **+ and − zoom buttons** beside Fit.
- **"Unsaved changes."** shows beside Save Layout after an edit, and Save says "Saved." when it is done.

### Changed
- **Reset Default asks first.** Before, one click replaced your saved plan.
- **A click that barely moves is a click, not a drag.** Clicking a room no longer nudges it or redraws the plan, and tapping a pin opens its controls without moving it.
- **A drag keeps going past the edge of the plan.** Before, it stopped where the pointer left the plan.
- **Zooming in or out to the limit no longer squashes the plan.** Width and height now stop together.
- **The hint is right.** It said "double-click an edge to add a corner"; a single click on the small circle on the edge does it. A phone shows a hint for fingers instead.

## [8.72.1] Better on a phone

### Changed
- **The tabs are one row on a phone** that you can swipe sideways, instead of three rows. The open tab is moved into view.
- **Lockdown sits in the top bar**, beside the Nova name, instead of on a row of its own.
- **The head comes first.** The welcome card now sits under the head, so a phone shows live status straight away. On a phone the head starts about a third of the way down the first screen; before, it was below the first screen.
- **Appliance rows stack on a phone**: the name on its own row, then type, entity and watts.
- **Fields have labels you can see.** Goals, Memory's Teach form, Faces, appliances, camera names and the exit door name show their label above the field instead of only as a hint that disappears when you type. Fields under a section heading, like the exclusion lists, are named by that heading. Search boxes and the chat box keep their hint.

## [8.72.0] The panel tells you when something fails

### Added
- **A failure is shown on screen.** Saving a setting, a Quick Action, a lockdown change, a camera, document or memory action and the others now show "That didn't work:" and the reason at the bottom of the panel. Before, most of them only wrote to the browser console. Screen readers read the message out.
- **Quick Actions and service tests say "Done."** when they ran, and their button waits while they run.
- **An entity id that is not in the list says so**, instead of nothing happening. So does a document over 25 MB, and Brief me now with no announcement speakers chosen.
- **Call Off, Forget and removing a link ask first.**

### Changed
- **Destructive buttons are red**: Call Off, Forget, Reject, Remove, Forget everything, Clear credential, Disable all cameras and Reset Default.
- **"Blanket shush is on" is the first thing on the Command Center**, above the head, instead of below Quick Actions. It is read out once, not on every refresh.

## [8.71.1] Easier to read and tap

### Changed
- **Faint text is easier to read.** Timestamps, hints and OFF buttons now meet the 4.5:1 contrast standard on every background. Selected chips use dark text on orange, like the selected tab.
- **No text smaller than 11px**, and descriptions and help text are 12px.
- **Bigger buttons.** Every button is at least 24px. On a touch screen every button, menu and field is at least 44px, including the small ✕ buttons.

## [8.71.0] Panel works with a screen reader

### Added
- **Screen readers can find their way round the panel.** Panel titles are headings. Every field is named by its label. Every ON/OFF button says which setting it is and whether it is on. The current tab is marked. Chat replies are read out as they arrive.
- **A visible focus ring** shows where you are when you use the keyboard. Disabled buttons now look disabled.
- **Room feature icons are drawn icons with names** (Speaker, Lock, Water leak…) instead of emoji. A room's light button names the room, and each camera and goal button names its camera or goal.
- **Decisions in Logs open from the keyboard.** The detail scrolls into view and takes focus; Close takes you back to the row.

## [8.70.3] Keyboard focus kept

### Fixed
- **Keyboard focus stays where you were.** Saving a setting, switching tabs, or the dashboard's 20 second refresh used to drop focus to the top of the page. Focus now goes back to the same control, and the search box keeps your caret where it was.

## [8.70.2] Panel fixes

### Fixed
- **The Intrusion Log loads when you open the tab.** Before, it showed "Loading…" until you pressed Refresh.
- **Opening Settings no longer redraws the page four extra times.** The card statuses it reads on the first visit now redraw it once, together, so text you start typing is not wiped.
- **The panel no longer redraws itself once for no reason on first load in English.** On the Command Center this also stops the head restarting.
- **Long help text sits under its setting.** "Nova speaks", Garage and Basement no longer squeeze their help into a narrow column beside the menu.
- **Setup checks on the welcome card read on one line**: the name of the check, then what is wrong.

## [8.70.1] Camera summaries kept through a restart

### Fixed
- **Camera summaries survive a restart.** Nova saves the newest 20 and loads them back at start, so the Camera summary entity and the briefing are no longer blank after Home Assistant restarts.

## [8.70.0] Nova on your dashboards

### Added
- **Nova entities.** The Nova device now has Status, Quiet, Nap ends, Lockdown, Last announcement, Next reminder, Briefing, Camera summary, Energy note and Suggestions, so any dashboard can show what Nova is doing. They update when something changes; only Energy note refreshes on a timer, every 30 minutes.
- **Timed shush.** `nova.shush` takes `minutes` (1 to 1440) and lifts itself when the time is up, even across a restart.
- **Suggestion services.** `nova.suggestion_accept` and `nova.suggestion_dismiss` act on a suggestion by its id, the same as the panel. Admin users only.

### Changed
- **The latest briefing is kept**, so the Briefing entity can show its text.

## [8.69.1] Open windows while armed home or night

### Fixed
- **Open windows no longer count as a break in while armed home or night.** A door or window only backs up an intrusion if it opened after the alarm armed and, with ground floor areas set, is on the ground floor. A window left open before arming stays ignored even if its sensor drops out and comes back. Armed away and vacation work exactly as before.
- **No "open while the alarm is armed" message when armed home or night.** It now only comes when armed away or on vacation.

## [8.69.0] Faster, quieter start up

### Fixed
- **No more blocking warning at start up.** Nova reads its saved lockdown state without holding up Home Assistant. Lockdown works exactly as before.
- **Memory database connections are always closed**, even after an error.

### Changed
- **Nothing you will notice.** The test suite and contributor guide were tidied.

## [8.68.0] Internal tidy

### Fixed
- **Camera analysis help text.** The Frames field of nova.analyze_camera said 2 to 4 frames; it takes up to 6, and now says so.

### Changed
- **Nothing else you will notice.** Service definitions, blueprints and project tooling were tidied. Your services, blueprints and automations work exactly as before. The audit now says when its names check is skipped, and the issue forms ask for what helps fix a problem.

## [8.67.0] Floor plan editor fixes

### Fixed
- **Opening width and camera range.** Changing an opening's width or a camera's range in the floor plan editor did nothing. Both now save, in feet or metres.
- **Device pins kept.** Removing a camera or an opening also removed the first device pin on that floor. It no longer does.
- **Empty or broken floors.** A layout file with a broken floor is now refused instead of breaking the editor. A floor with no rooms keeps its camera and pin controls, and a property line drawn on it now appears next to the plan.
- **Memory tab.** A fact taught before the list had loaded was saved but not shown. A person's routines heading with & or quotes in the name now shows correctly.

### Changed
- **Nothing else you will notice.** Parts of the panel were tidied, and some Italian and Portuguese wording reads more naturally. The CLEAR button now reads as an action in both. The floor plan, memory and intrusion views work as before.

## [8.66.2] Internal tidy

### Changed
- **Nothing you will notice.** Sixty test files were tidied and now check more cases. Nova works exactly as before.

## [8.66.1] Internal tidy

### Changed
- **Nothing you will notice.** Twenty test files were tidied and now check more cases. Nova works exactly as before.

## [8.66.0] No false error from the appliance monitor when Nova stops

### Fixed
- **No false error in the Home Assistant log.** If you saved your appliances in the Energy tab and the monitor then had nothing to watch, the next time Nova was reloaded with the Observer on, Home Assistant logged "Unable to remove unknown job listener" with a traceback. Appliance monitoring itself was not affected. The monitor now forgets a listener once it has removed it, so the error no longer appears.

### Changed
- **Nothing you will notice.** Internal code tidy in five files. Voice recognition, cameras, alerts, appliance monitoring and offline decisions work exactly as before.

## [8.65.2] Internal tidy

### Changed
- **Nothing you will notice.** Internal code tidy in eighteen files. Alerts, announcements, voice, the panel and the AI tools work exactly as before.

## [8.65.1] Internal tidy, and a fix for the outdoor temperature

### Changed
- **Nothing you will notice.** Internal code tidy in twelve files. Chat, voice, memory, automations and the AI tools work exactly as before.

### Fixed
- **Outdoor temperature.** If the first outdoor temperature sensor had no reading (unavailable or unknown), Nova stopped looking and acted as if there was no outdoor temperature, even when another outdoor sensor was fine. It now tries the next one. This feeds the freeze risk alert and the door left open temperature check.

## [8.65.0] Change Nova's banter by voice

### Added
- **Say "full banter", "dry banter" or "plain banter".** Nova changes its banter level and answers in kind, for example "Full banter, sir. Do try to keep up." It works by voice and in the Chat tab, with or without "Nova" in front, and needs no AI, so it also works offline.
- **It saves the same setting as the panel.** The Banter level under Settings changes too, and the choice survives a restart.
- **A mode with its own tone still wins.** In movie mode, for example, Nova saves your choice and says "Saved, sir. Movie mode keeps me on plain banter until it ends." Your level applies once the mode ends.
- **Unchanged:** urgent and serious messages are always plain, whatever the level.

## [8.64.0] The Command Center rotation is faster and its cards are easier to read

### Changed
- **The small grey text on the cards is easier to read.** The caption (for example LOCKED), the row labels (Security alarm, Doors) and the small time line now use a lighter grey (contrast 5.8, it was 3.1) and are slightly bigger (11.5 and 13 pixels, were 10.5 and 12). The bright figures are unchanged, and so is the rest of the panel.
- **Each step of the rotation now lasts 8 seconds, not 15.** A card stays on for 8 seconds and the next step follows one second later (the cycle is 9 seconds, it was 16). The greeting steps move at the same pace. The first card still comes about 15 seconds after the page opens.

## [8.63.0] The Command Center greets you in different ways

### Changed
- **The hero word is no longer always "Hello."** It now picks from a short list: "Hello.", "Hi, I'm Nova.", "Nova here.", "At your service.", "All good here.", and "Good morning.", "Good afternoon." or "Good evening." at the right hours. It never picks the same one twice in a row. "Thinking…" and "Goodnight." are unchanged.
- **The greeting is now part of the rotation.** Before, the head sat alone for 5 seconds between cards and said "Hello." Now the rotation has a greeting step in front of every third card, and a card is followed by the next step after one second (the cycle is 16 seconds, a card stays 15).
- **Translations:** the new greetings are translated in the eleven complete panel languages. In the other nine they stay English for now, like "Hello." and "Goodnight."
- **Unchanged:** the "Cards on the Command Center" setting still turns the rotation off. With it off, the hero keeps one greeting, picked when the page opens.

## [8.62.0] Tool and service errors no longer pass raw error text on

### Changed
- **The AI's tool replies and a few service results now give a short safe error.** When a tool failed, the reply carried the raw error text, which can include file paths, host names or library detail. It now says the error type, for example "KeyError (details are in the Home Assistant log)", and the full error goes to the log. Home Assistant's own error messages are kept as they are, because Home Assistant gives the AI the same text for its own tools. Nova's own fixed messages (for example from the automation installer) are kept too.
- **Where this applies:** all the agent tools (control, home, cameras, memory, environment, safety modes, communications, automation, diagnostics) and the results of the camera analysis, goals, follow ups, agenda, conversation summary, voice confirmation test and automation install.
- **Not changed:** the error detail on the panel's health pages (setup health, service health, speech to text, embeddings). It is short, already hides your host address, and tells you why something is down.

## [8.61.0] The unused local voice command code is removed

### Removed
- **Code left over from `nova.speak` and `nova.process_intent` is gone.** Those services were removed in 8.60.0, and nothing else used the local intent router, the entity lock registry or the state ledger, so they are deleted. The state ledger's startup check goes too: it only ever tracked actions the router took, and the 8.60.0 start already cleared anything left over. Nothing about the audit, your spoken confirmations or continued conversations changes.
- **Your `state_ledger.jsonl` is left on disk.** Nothing reads it any more. It is still included in Nova backups.

## [8.60.0] nova.speak and nova.process_intent are removed

### Removed
- **`nova.speak` and `nova.process_intent` are gone.** They were retired in 8.40.0 and each call raised a Repairs notice. Use `tts.speak` to say something and `conversation.process` to run a phrase. The yes/no window that `nova.speak` could open went with them. Your spoken confirmations (locks, the Executive Assistant, Marketing) are separate and are unchanged, and so are continued conversations.
- **The infrastructure audit is unchanged.** It still speaks its alerts the same way. A few internal pieces that only these two services used (the local intent router, its entity lock registry and the startup hold for `nova.speak` calls) are now unused and will go in a later release.

## Earlier versions

Releases before 8.60.0 are in [docs/changelog-archive.md](docs/changelog-archive.md).
