# Nova Cameras and Faces

Nova can tell you when a visitor is still waiting at the door, watch the porch for packages and mail, remember what the cameras described,
and know which faces belong to the people who live here. Every part of this
is optional.

## What it does

- **Visitor still waiting.** Nova says nothing when the doorbell rings, and
  makes no AI call: your own automations announce the ring. If you turn on
  **Visitor still waiting**, Nova speaks only when a camera still sees a person
  between one and three minutes after the ring, the front door has stayed shut
  and someone is home: "Alex is still at Front Door", or "Someone is still at
  Front Door" when the camera gave no name. Nova names the camera's area (its
  own, else its device's), or the camera's name when it has no area
  (since 8.91.1). A new ring starts the minute again.
  A camera that can't detect people never triggers it, and if Nova can't tell
  whether anyone is home, it stays silent. Off by default (since 8.91.0).
- **Names from the camera.** When a camera names the person it saw (the Anker
  eufy Integration does), Nova uses that name for recognition, with no AI call.
- **Packages and mail.** Once you turn on Package Watch, Nova watches the
  cameras you choose for a package or mail, and says when one arrives, is left out, or
  is taken.
- **Scene memory.** If you turn it on, Nova keeps the words its cameras
  produced, so it can answer "where did I last see my keys?" or "what has
  changed in the hallway since yesterday?".
- **Faces.** Nova reads names from Frigate or Double Take, and keeps a list of
  the residents.
- **On request.** Ask Nova to look at a camera and describe what it sees, or
  to tell you who it recognises at the door.
- **Learning.** Camera detections feed Nova's routine learning, for example
  "a person usually appears at the front door around this time".

## What it needs

- [ ] **Cameras in Home Assistant.** Any `camera.*` entity works.
- [ ] **A vision model**, set in **Setup → AI Models**. Any provider that
  reports image support works, including a local Ollama vision model.
- [ ] **Recommended: [Frigate](https://frigate.video).** Its person and object
  detection is more reliable than a model guessing, and its snapshots are
  sharper.
- [ ] **Nest:** the official Google Nest integration. Nest streams expire, so
  [Camera setup](camera-setup.md) explains how to restream them through go2rtc.
- [ ] **Eufy:** the [eufy_security](https://github.com/fuatakgun/eufy_security)
  or the Anker eufy Integration. Nova finds each Eufy camera by itself and
  uses its own doorbell, person, face and package signals, with no vision call.
- [ ] **For faces:** Frigate face recognition or Double Take, and MQTT in
  Home Assistant.

## Packages and mail

- Nova checks pictures only from the cameras you choose: turn on **Check for
  parcels** for that camera in **Setup → Cameras** (since 8.89.0). None is
  chosen at first, so no picture check runs until you pick one. Choose the
  camera that sees where parcels are left.
- A porch motion sensor starts a check early. It counts as a porch sensor when
  its name includes `doorbell`, `porch`, `front` or `frontdoor`, and not a wide
  view word such as `yard`, `driveway`, `garden`, `street` or `garage`. A sensor
  named `mailbox`, `letterbox` or `postbox` announces mail.
- Each camera announces each kind (delivered, mail, removed, left out) at
  most once every 30 minutes.
- A camera with Eufy's own package sensors uses those with no vision call.
  It is never photo-checked, and shows "Uses its own package sensors" in
  place of **Check for parcels**.
- Each camera Nova checks by picture costs one vision call per check. Turn
  off **Package photo checks** to stop the picture checks entirely and rely
  only on cameras with their own package sensors (since 8.86.0).
- Nova recognises common carriers in Ireland, the UK and the US in what a
  camera describes: Amazon, UPS, FedEx, USPS, DHL, An Post, DPD, GLS, Evri,
  Hermes, Yodel, Parcelforce and Royal Mail, as well as the word "courier".

Sensors are found when Nova starts, so a new one needs a Nova reload.

## What it learns by itself

- Which cameras are indoors or outdoors. You can override this per camera in
  **Setup → Cameras**.
- Eufy cameras and their sensors, by their unique id, so renaming them is
  fine.
- Repeated camera patterns, once they show up over several days.

## What it will never do on its own

- Keep a picture it analysed. Confirmed intrusion pictures are the only
  exception.
- Store an image or a face. Scene memory keeps text only, and the Faces card
  in Security shows names only.
- Name a person from a guess. A name comes from Frigate or Double Take.
- Close an intrusion that is already open because a resident was seen.

## Faces and the intrusion stand down

In **Security**, on the **Faces** card, add each resident with **ADD RESIDENT**, using the name
exactly as Frigate or Double Take reports it. Case and spacing do not matter.

**Residents can stand down a new intrusion alert** is in **Setup →
Security Alarm**, and is off by default. When on, a resident recognised at or
above the recognition confidence on a camera in the last 3 minutes stops Nova
opening a NEW intrusion investigation. It does not apply if an unknown face or
an unexplained person was also seen. It never closes one that is already
open. A face can be a photo or a look alike, so treat it as a convenience, not
a security control.

## Limits

- Battery Nest cameras cannot give a still picture while idle. Nova falls back
  to its own snapshot path, but the restream described in
  [Camera setup](camera-setup.md#nest-cameras) works best.
- Packages are found by camera name. A camera with the word glued into a
  longer name may not be watched.
- Nova has no face engine of its own.
- Nova describes your own property and its entrances. People on the road or
  the pavement and the neighbours' land are left out of what it says and what
  it remembers. Anyone who comes onto the property, or stops at it, is
  described. The security alarm's own camera check is not limited this way.
- Camera analyses that Nova starts itself (motion clips and the package
  check) stop at 300 a day over all cameras, to keep a paid vision model from
  running up a bill. Set `vision_daily_limit` to change it, or to 0 for no
  limit. A request you make and the security alarm are never held back. A
  doorbell press makes no analysis at all (since 8.91.0). The count starts again at midnight and when Home
  Assistant restarts.

## Troubleshooting

| You see | What it means | What to do |
|---|---|---|
| A camera tile is blank or black | The camera gives no still picture | Press **DIAGNOSE** on that camera in Security. For Nest, use a restream and `camera_overrides`. |
| The porch camera is not checked for packages | It is not chosen for picture checks | Turn on **Check for parcels** for it in **Setup → Cameras**. |
| A new mailbox sensor is ignored | Sensors are found at start | Reload Nova. |
| The Faces card says no recognition source | Nova sees no Frigate or Double Take names | Set one up, with MQTT in Home Assistant. |
| No faces seen recently | Nobody has been recognised lately | Nothing to do. |

## Settings

Panel, **Setup → Cameras**:

| Setting | What it does |
|---|---|
| Camera Watch | Reacts to camera detections: logs known faces and strangers, announces a vehicle, and with the motion setting below, looks at Frigate detections. A doorbell press is never analysed (since 8.91.0). |
| Also analyze motion events | Also looks at Frigate detection events. Noisier. Off by default. |
| Package Watch | Watches for packages and mail at the door. Off until you turn it on (since 8.41.0). |
| Package photo checks | Lets Package Watch look at camera pictures (a vision call each). On by default. Off uses only cameras' own package sensors (since 8.86.0). |
| Check for parcels (on each camera) | Picks the cameras the picture check uses. Off for every camera at first (since 8.89.0). |
| Visitor Learning | Keeps a quiet log of strangers and known faces the camera reports. Never spoken, and no AI call (since 8.91.0). |
| Visitor still waiting | Speaks only when a person is still seen a minute after a ring, the door is shut and someone is home. Off by default. Pick its speakers below it; with none picked it uses the announcement speakers (since 8.91.0). |
| Face recognition source | Off (the default), Both (Double Take + Frigate), Frigate only, or Double Take only. Nothing listens for faces while it is off. |
| Recognition confidence | How sure a face match must be before Nova uses it. |
| Each camera | A name for Nova, and its location. AUTO shows what Nova worked out. |

Panel, **Setup → Doorbell Training**: the doorbell events (known faces the
camera reports, and any you scan in) and any recurring visitor patterns. **Scan backlog** reads older recorded events.

Panel, **Setup → Routine Learning**:

| Setting | What it does |
|---|---|
| Learn from camera detections | Feeds detections into routine learning. On by default. No images or faces stored. |
| Scene memory | Keeps what the cameras describe, as text. Off by default. |
| Keep scene memory for | How many days scene memory keeps, from 1 to 90. 14 by default. |
| Forget everything | Deletes all of scene memory. |

Only in `/config/nova/config.json`:

| Setting | What it does |
|---|---|
| `camera_overrides` | Takes every frame for a camera from another one, for example a Nest camera from its go2rtc restream: `{"camera.front_doorbell": "camera.front_doorbell_restream"}`. Merge it into the existing file. |

## See also

- [Camera setup](camera-setup.md): connecting Frigate, Eufy, Nest and go2rtc
- [Privacy and your data](privacy.md): what is kept from your cameras
