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
**Peak only** for it under Energy devices.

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
| `energy_ev_switch_entity`, `energy_ev_plugged_entity` | The charger's on/off switch and plugged-in sensor. Found from the charger's device; not on the page. |
| `energy_device_modes` | Each device's mode: Off (the default) or Peak only. |
| `energy_hot_water_min_c` | In Energy devices: **Never colder than**, 48 °C by default. Nova never pauses a tank below it. |
| `energy_heat_pump_step_c` / `energy_heat_pump_floor_c` | How far Nova lowers the heat pump (2 °C) and its lowest setting (16 °C). Not on the page. |
