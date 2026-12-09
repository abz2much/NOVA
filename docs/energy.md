# Nova Energy

Nova's **Energy** page shows what your solar, battery and grid are doing, and
looks 36 hours ahead to give a few pieces of advice. It reads Home Assistant's
own Energy dashboard, so most of it needs no setup in Nova. This guide covers what
it needs, what it learns, and what it will not do.

## What the Energy page shows

- **Live.** A power flow diagram with solar, the house, the battery and the
  grid, and four tiles under it. It refreshes every 5 seconds while the page is
  open and the page is visible.
- **Outlook.** The next 36 hours: price bands, the expected sun and the planned
  battery level, then up to three pieces of advice and the best time for a big
  appliance. It refreshes at most every 5 minutes.
- **Today.** Solar made, home used, bought from and sold to the grid, battery
  charged and discharged, and self sufficiency, since midnight.
- **Battery.** The charge level, whether it is charging or discharging, the
  energy stored, and roughly how long until empty or full.
- **Energy Management.** Whole home power, the peak threshold, how much say
  Nova has over your energy devices at the peak, and optional cost sensors.
- **Energy devices.** Your car charger, hot water and heat pump, what Nova
  found for each, and whether Nova may ease it at the peak (see
  [Easing the peak](#easing-the-peak)).

Home also shows an energy card (solar made today, live solar
power, battery, sold to grid and home used) after you ask Nova about energy,
and as one of the cards that come round by themselves. It uses the same
readings as the Energy page.

## What Nova needs

- [ ] **The Energy dashboard is set up** (Settings → Dashboards → Energy) with
  your solar, grid and battery. Live, Today and Battery work from this alone.
- [ ] **Battery capacity is filled in** on the battery in the Energy dashboard.
  Without it, the stored energy, the time estimate and all battery advice are
  left out. Home Assistant added this field in 2026.8, so older versions have
  no battery advice.
- [ ] **A grid price that changes by time of day**, for tariff advice. Set the
  grid's import price to an entity (an `input_number`, a template sensor or a
  sensor from your supplier's integration). A fixed number means one price all
  day, so there is no cheaper time to suggest.
- [ ] **A solar forecast integration**, for advice that depends on the sun:
  [Forecast.Solar](https://www.home-assistant.io/integrations/forecast_solar/)
  (built into Home Assistant),
  [Open-Meteo Solar Forecast](https://github.com/rany2/ha-open-meteo-solar-forecast)
  or [Solcast PV Forecast](https://github.com/BJReplay/ha-solcast-solar)
  (both from HACS). If the Energy dashboard links one, Nova uses that one. If
  several are installed and none is linked, Nova picks one in that order and
  never adds two together. Solcast uses the estimate chosen in its own options,
  which is the middle (p50) estimate unless you changed it.
- [ ] **Energy sensors with long term statistics**: `state_class` of `total` or
  `total_increasing`. Wh, kWh and MWh are all fine.

### Example: a time of day price

A template sensor whose price follows the clock. The times and prices here are
made up; use your own, in your own currency. Add it to `configuration.yaml`,
restart, then pick it as the grid's import price in the Energy dashboard.

```yaml
template:
  - sensor:
      - name: "Electricity price"
        unit_of_measurement: "EUR/kWh"   # your currency per kWh
        state: >
          {% set h = now().hour %}
          {{ 0.10 if h < 7 else 0.25 if h < 16 else 0.40 if h < 20 else 0.25 }}
```

If weekends are priced differently, add a test on `now().weekday()`. Nova
learns weekdays and weekends separately when they differ.

## What it learns, and how long it takes

| What | From | Needs at least |
| --- | --- | --- |
| Your tariff times | 7 days of the price entity's history | 3 days |
| Your usual use by hour (weekdays and weekends) | 21 days of long term statistics | 7 days |
| How far the solar forecast runs high or low | 14 days of forecast and actual solar | 5 usable days |

Until the forecast check has 5 usable days, Nova trusts the forecast a little
less (it uses 85 percent of it). Days forecast under 2 kWh are not counted.
While anything is still learning, the Outlook card says so, for example
"Learning your usual usage: 3 of 7 days." It never makes up the missing part.
What it has learned is read again every 6 hours.

## Easing the peak

When the whole house goes over your peak, Nova can turn down the things that
use the most power and can wait: a car charger, hot water and a heat pump.
Nothing else. Household appliances (washer, dryer, oven, fridge) are never
touched.

**Every device starts Off.** Nova does nothing to a device until you choose
a mode for it under Energy devices. Every mode but Off lets Nova ease it at
the peak: the peak wins.

**How much say Nova has** is the level in Energy Management:

| Level | What happens at the peak |
| --- | --- |
| Tell me only (the default) | Nova writes in Activity what it would do, once per peak. Nothing is changed. |
| Ask first | Nova sends one "Ease the peak?" question to your phone per peak. An admin taps **Yes** and it eases. No answer, nothing happens. A peak counts as over once the house has been 10% under it for five minutes, so a house hovering round the line gets one question. |
| Do it | Nova eases without asking. |

**What it does, in order**, and only as much as the house is over:

1. Turns the car charger down, as far as its lowest current (usually 6 A),
   then pauses it.
2. Pauses the hot water, by setting the tank to its **Never colder than**
   temperature (48 °C unless you change it). A tank already colder than that,
   or already set at or below it, is left alone.
3. Lowers the heat pump by 2 °C, never below 16 °C, and only while it is
   heating. A heat pump that is cooling is left alone, because a lower
   setting would make it work harder.

If everything Nova may ease would cover less than a quarter of the excess,
it does nothing: easing would not help.

For example: your peak is 8 kW, the house is at 9.2 kW, and the car is
charging at 16 A. Nova turns the charger down to 10 A (about 1.4 kW less) and
leaves the rest alone.

**Putting things back.** Once the house has been at least 10% under the peak
for five minutes, Nova puts things back one at a time, the last eased first.
A device is never switched on and off again within a few minutes.

**You always win.** If you change an eased device yourself, Nova lets go of it
until the next peak. Lowering the level, or setting a device to Off, puts
back everything Nova eased.

**After a restart** Nova puts back anything it had eased before, if the device
still shows Nova's setting. If it shows something else, someone changed it, so
Nova leaves it. A device that is slow to come back is tried every 30 seconds
for 10 minutes.

**Finding the devices.** Nova finds each one from Home Assistant's own device
list: a water heater for hot water, a heating device whose model says "heat
pump", and a current setting (in amps) on a device that also reports its
power for the charger. If two fit, Nova leaves it empty rather than guess:
pick one. A device that also has a camera, alarm, lock or siren is never used,
even if you pick it.

Every change goes through Nova's safety check, like any other action. That
check never lets Nova turn off a switch whose name sounds like security
(garage, door, gate, lock, alarm, camera). So if your charger's on/off switch
is called something like "Garage charger", Nova can turn the charger down but
not pause it, and says so in Activity.

## Running on spare sun

Hot water and a heat pump can soak up sun you would otherwise send to the
grid. Choose **Run on spare sun** for the device under Energy devices. It
starts Off like every other mode. (The car charger has its own modes: see
Charging the car.)

**Run on spare sun, battery may help** is the same, except that the home
battery may help. Above **Battery helps only above** (50%), once at least
**Spare sun before the battery helps** (1200 W) goes to the grid, Nova may
start the device even if the sun alone does not cover it, and a short sun
does not stop it. Below that level it runs on the sun alone.

**What "run" means:**

- Hot water: a switch is turned on; a water heater is set to its **Sun
  target** (60 °C unless you change it).
- Heat pump: while it is heating, its setting goes up by 2 °C, never above
  its **Sun ceiling** (23 °C unless you change it).

When it stops, each goes back to the setting it had.

**When it starts.** Spare sun is what the house is sending to the grid,
read from the Energy dashboard. A device starts when that covers what it
draws: its largest draw Nova has seen, or 1 kW until Nova has seen one.
Nothing ever starts on the battery, and nothing starts during a peak.

**When it stops.** When the house starts buying from the grid, the device
lowest in the priority list stops first. It also stops when the panels make
less than it draws (even if the battery is covering the gap), at its daily
most, or when you change its mode. It runs at least 10
minutes once started and rests 5 minutes before starting again.

**Spare sun priority.** One list of the battery, hot water and heat pump,
moved with the up and down buttons. Nova gives the spare sun out from the
top. A device below the battery waits while the battery is charging. Below
**Battery fills first below** (30%), the battery always goes first. The
battery row shows only when the Energy dashboard has one.

**Daily run time.** **Run at least** and **Run at most** set hours a day
(0 means none and no limit). Nova counts only the time it ran the device.
The day starts again at sunrise (by Home Assistant's sun entity), or at
midnight if that entity has been removed.

**Finish overnight from.** If the device has not run its daily least by
sunset:

- **Off** (the default): it waits for the sun.
- **Cheap hours**: Nova runs it in your tariff's cheapest hours, until it
  has. It waits instead when the solar forecast says the sun still to come
  can cover it. This needs a price that changes by time of day (see the
  Outlook). Without one there are no cheap hours, and nothing runs.
- **Battery**: Nova runs it on the home battery. It stops when the battery
  is down to **Battery fills first below** (30%), does not start again
  below it, and stops at sunrise.

**The level.** Tell me only writes in Activity what Nova would start, once
a day. Ask first and Do it both run it: choosing Run on spare sun is your
yes, so there is no phone question for the sun.

**You always win.** A hot water switch you turned on yourself is never
turned off by Nova. At the peak, a device running on sun is eased like any
other, and later put back to your own setting. After a restart, a device Nova
was running is put back the same way as an eased one.

## Charging the car

The car charger has three more modes. Like every mode, it starts Off.

| Mode | What Nova does |
| --- | --- |
| **Sun** | Charges on spare sun only. The current follows the spare sun, between the lowest and highest current; below the lowest it pauses. At night it waits, unless **At least** is set: then it charges to it from the grid, at the current that finishes by **Charge by**. |
| **Sun + cheap hours** | Spare sun by day, as Sun. **At least** comes from the grid in your tariff's cheap hours before **Charge by**. If those are too short for it, Nova charges at the lowest current now, but never starts a grid charge in a high price band. Without a price that changes by time of day, it charges at night, at the current that finishes by Charge by. |
| **Now** | Full speed until **Up to**, or until the car is unplugged or you change the mode. |

- **At least** and **Up to** are kWh this time the car is plugged in (0
  means none and no limit). Nova counts them from the charger's power
  reading, and keep the count over a restart. They start again at zero when
  the plugged-in sensor goes off, or at Charge by on a charger without one.
  Up to stops every mode.
- **Battery may help the car** (on by default): in Sun and Sun + cheap
  hours, above **Battery helps only above** (50%) and while the sun makes at
  least 1200 W more than the house uses without the car, Nova charges at the
  highest current and the battery covers the rest. If the house then buys
  from the grid, Nova turns the car down by that much. Nova sends the
  battery nothing for this. Otherwise what the battery gives is never counted as
  spare sun, so the car never runs the battery down.
- Nova learns what the charger draws per amp (one phase or three) while it
  charges, and uses that to decide when to start again.
- If the safety check refuses to turn the charger's switch off, Nova turns
  it down to its lowest current instead and says so once.
- Nova starts or pauses the charger at most once every 5 minutes. A change
  under 1 A is not sent.
- **You always win.** If you change the charger yourself (its switch or
  its current), Nova leaves it until the car is unplugged (or until Charge
  by, without a plugged-in sensor) and says so once. A charger that takes a
  while to show what Nova sent is given 3 minutes first.
- Leaving a car mode (another mode, **Off**, or the level lowered to Tell me
  only) puts the charger back to how it was before the mode changed it.
  After that, Off sends it nothing. This is kept over a restart.
- Spare sun that hot water or the heat pump has just started on is not
  given to the car as well.
- During a peak, the charger is left to the peak.
- Activity gets a line when charging starts or pauses, not each time the
  current follows the sun.

## The home battery

The battery has one mode, **Follow the outlook**. It starts Off. Nova then
carries out the Outlook's two battery moves:

- **Top up in the cheap window** before a dull day: the battery charges from
  the grid from the window's start to its end, or until it has the kWh the
  Outlook asked for.
- **Hold the battery for the expensive hours**: the battery keeps its charge
  until they start.

The rest of the time the battery is in its normal mode. During a peak it
neither charges from the grid nor holds its charge: the peak wins.

Nova sets the battery through its mode select. **Battery mode control** is
found when one select with "mode" in its name sits on the device of the
Energy dashboard's battery; otherwise pick it. Then pick which of its options
means **Normal**, **Charge from the grid** and **Hold**. An option the
battery doesn't have is said once in Activity and never sent.

Nova puts the battery back to the option it had when the move ends, after a
restart, when you lower the level or when you turn Follow the outlook off.
If you change the battery yourself, Nova leaves it until the next day. As
with spare sun, choosing the mode is your yes: Tell me only says what it
would do, and Ask first and Do it both act.

Nova never sells battery power to the grid.

## What the Outlook will and will not do

Advice only. Nova never changes a device for the Outlook's advice, whatever
the Energy Management setting.

- **Top up in the cheap window.** In the evening, before a dull day, it may
  suggest charging the battery from the grid during the cheapest night rate.
- **Hold the battery for the expensive hours.** When the grid will be needed
  later at a dearer price, it may suggest using the grid now and keeping the
  battery for then.
- **Best time for a big appliance.** The cheapest two hours in the next day,
  using spare solar first. This is shown on the card, not announced.
- **Using more than usual today.** When today's use is well above what is
  usual by this time.

Battery advice stays silent unless it saves at least 0.20 in your currency, so
on a tariff with only a small gap between rates you will rarely see it. Nova
mentions a piece of advice at most every 6 hours, and a top up at most once a
day, through its normal announcements, so quiet hours, modes and mutes apply.
You can also ask: "should I charge the battery tonight?" or "when is the
cheapest time to run the dishwasher?"

## Known limits

- **Dynamic day ahead tariffs** (a new price every hour with no repeating
  pattern) are not modelled. Nova learns a repeating daily pattern.
- **A fixed price** gives no tariff advice.
- **No forecast integration** means no advice that depends on the sun.
- **Battery advice** needs the battery capacity, so Home Assistant 2026.8 or
  newer.
- Only the first grid source's price is used.
- **Run on spare sun** needs a grid reading in the Energy dashboard. Without
  one nothing starts, and anything running stops.
- Nova can only see that you turned hot water on yourself when it is a
  switch. A water heater you boosted yourself may be raised to its Sun target.

## Troubleshooting

| The card says | What it means | What to do |
| --- | --- | --- |
| "Learning your tariff times: 1 of 3 days." | Not enough price history yet. | Wait. It needs 3 days of the price entity in the recorder. |
| "Learning your usual usage: 3 of 7 days." | Not enough usage history yet. | Wait. Check the energy sensors keep long term statistics. |
| "Your tariff has one price all day, so there is no cheaper time to move use to." | The price never changes. | Use a price entity that changes by time of day (see the example). |
| "No solar forecast is set up, so advice that needs the sun is off." | No forecast integration was found. | Install Forecast.Solar, Open-Meteo Solar Forecast or Solcast, and link it in the Energy dashboard. |
| "Battery size is not known, so battery advice is off." | The battery has no capacity in the Energy dashboard. | Fill in the battery's capacity (Home Assistant 2026.8 or newer). |
| "Couldn't read energy data." | Reading the recorder failed. | Check the Recorder integration is running, then reopen the page. |
| Current draw reads 0 kW at night, or the wrong sensor is "In use". | The name guess picked the wrong sensor. Some systems (EcoFlow PowerOcean cloud, for one) have a "Home Consumption" sensor that only updates while the panels make power. | Pick the right sensor under Home load sensor. |
| "Several fit, so Nova won't guess. Pick one above." | More than one device fits, for example two water heaters. | Pick the right one under Energy devices. |
| "Run on spare sun: Nova starts it when the spare sun covers what it draws." but it never starts | Not enough goes to the grid, a device above it in Spare sun priority took the sun, the battery is charging and sits above it, or it has run its most today. | Check the Live panel's Grid reading and the order under Spare sun priority. |
| "Refused: it shares a device with a camera, alarm, lock or siren." | The picked entity is on a device with a security part. | Nova will not use it. Pick another, or leave it empty. |
| "Nova can't use this sensor as a cost, so it uses its own estimate." | The cost field holds a price per kWh, or a sensor that is gone. | Pick a sensor in a currency, or leave it on "Use Nova's estimate". |

The Outlook card is hidden when the Energy dashboard has no grid source with a
price.

## Settings

All on the Energy page, in Energy Management, unless noted.

| Setting | What it does |
| --- | --- |
| `energy_agency` | How much say Nova has over your energy devices at the peak: Tell me only (`advisory`, the default), Ask first (`opt_in`) or Do it (`autonomous`). It does not affect the Outlook, which only ever advises. |
| `energy_peak_watts` | The whole home peak, shown in kW and saved in watts. |
| `energy_home_meter_entity` | **Home load sensor**: the sensor that shows your whole home's power use (W or kW). Left on "Guess from sensor names", Nova looks for one named like "Home Consumption" or "Mains Power". Pick one when you have more than one, or when the guess is wrong. The status line under Current draw says which sensor is in use and whether it was picked or guessed. A picked sensor that stops reporting shows as no reading; Nova never falls back to a guess. |
| `energy_cost_today_entity` / `energy_cost_net_entity` | Optional sensors of your own for today's cost and net cost, picked from the sensors in a currency (€, EUR, £ and so on, or `monetary`). A price per kWh is not a cost: if one is saved here, Nova ignores it, shows a warning, and uses its own estimate. Without them, the daily report estimates cost from the Energy dashboard's price. |
| `energy_ev_current_entity`, `energy_hot_water_entity`, `energy_heat_pump_entity` | In Energy devices: the entity for each device. Left on "Find it for me", Nova finds it. |
| `energy_ev_switch_entity`, `energy_ev_plugged_entity` | In Energy devices: the charger's **On/off switch** and **Plugged-in sensor**. Left on "Find it for me", Nova finds them from the charger's device. |
| `energy_device_modes` | Each device's mode: Off (the default) or Peak only; for hot water and the heat pump also Run on spare sun, and Run on spare sun, battery may help; for the car charger also Sun, Sun + cheap hours and Now. |
| `energy_hot_water_min_c` | In Energy devices: **Never colder than**, 48 °C by default. Nova never pauses a tank below it. |
| `energy_heat_pump_step_c` / `energy_heat_pump_floor_c` | In Energy devices: **Lower by** (2 °C) and **Never lower than** (16 °C) for the heat pump. The step is also how far it goes up on spare sun. |
| `energy_hot_water_sun_c` / `energy_heat_pump_sun_max_c` | In Energy devices: the hot water's **Sun target** (60 °C) and the heat pump's **Sun ceiling** (23 °C). |
| `energy_hot_water_run_min_h`, `energy_hot_water_run_max_h`, `energy_heat_pump_run_min_h`, `energy_heat_pump_run_max_h` | In Energy devices: **Run at least** and **Run at most**, hours a day on spare sun (0 means none and no limit). |
| `energy_hot_water_overnight` / `energy_heat_pump_overnight` | In Energy devices: **Finish overnight from**, Off (the default), Cheap hours or Battery. |
| `energy_ev_at_least_kwh`, `energy_ev_up_to_kwh`, `energy_ev_charge_by`, `energy_ev_min_a`, `energy_ev_max_a`, `energy_ev_battery_help` | In Energy devices, for the car: **At least** and **Up to** (kWh this plug-in, 0 means none), **Charge by** (07:00), **Lowest current** (6 A), **Highest current** (0 means the charger's own), **Battery may help the car** (on). |
| `energy_battery_buffer_pct` / `energy_battery_help_gate_w` | In Spare sun priority: **Battery helps only above** (50%) and **Spare sun before the battery helps** (1200 W). |
| `energy_battery_mode`, `energy_battery_select_entity`, `energy_battery_option_normal`, `energy_battery_option_charge`, `energy_battery_option_hold` | In Home battery: Off (the default) or Follow the outlook, the battery's mode select (found when empty), and its options for Normal, Charge from the grid and Hold. |
| `energy_sun_order` / `energy_battery_floor_pct` | In Spare sun priority: the order of the battery, hot water and heat pump (battery first by default), and **Battery fills first below** (30%). |
