# Smart EV Charger Optimizer (Home Assistant Custom Integration)

A hardware-agnostic, HACS-compatible Home Assistant custom integration (`smart_ev`) that automates **excess solar EV charging**, **dynamic charging current regulation**, **home battery SOC protection**, **free-energy / time-of-use windows**, **HVAC load-shedding**, **persistent EV SOC caching**, and **overnight low-SOC emergency top-up**—with **Dry-Run (Advise Only) Mode** and **anti-cloud-flicker debouncing**.

See [CAPABILITIES.md](CAPABILITIES.md) for a full side-by-side breakdown of how the integration behaves across **Solar + Battery**, **Solar Only**, and **No-Solar / Grid-Only** homes, and [create_dashboard.md](create_dashboard.md) for a ready-to-paste Home Assistant dashboard.

## Works With Any Hardware (First-Class Sigenergy Support)

Configured 100% through the Home Assistant UI (with native **Reconfigure** support to swap chargers, inverters, or vehicles later):

- **EV Charger Control Patterns**:
  - **Start & Stop Buttons** (*Sigenergy AC Charger*, etc.) — presses your configured `button.*` start/stop entities with Modbus-safe command debouncing.
  - **On/Off Switch** (*Wallbox, OCPP, Tesla, Easee, OpenEVSE, Shelly*) — toggles a single `switch.*` entity.
  - **Mode Select** (*MyEnergi Zappi*, etc.) — selects your configured Start/Stop options on a `select.*` entity.
  - **Optional Output Current Slider (`number.*`)** — supports both **Dynamic Excess Solar** (`PV − house baseload`, 1P or 3P) and **Stepped** amp regulation.
- **Any Solar Inverter / Home Battery / Meter** (*Sigenergy, Fronius, Enphase, SolarEdge, Sungrow, Tesla Powerwall, GoodWe, Shelly*):
  - Automatically normalizes **`W`, `kW`, and `MW`** power sensors.
  - Works with either a **House Consumed Power** sensor (handling whether it includes or excludes EV charger load) OR a **Net Grid Power** sensor (with an invert-sign toggle).
  - Works seamlessly **with or without a home battery**—battery threshold controls are hidden automatically if no battery sensor is configured.
- **Optional EV Telemetry & Load-Shedding**:
  - **Built-in EV SOC Caching**: Automatically persists the last valid EV battery percentage (`> 0%`) to HA storage so sleeping vehicles (e.g. BYD, Tesla, Hyundai/Kia) retain their SOC across polls and restarts.
  - **Real-Time HVAC Load-Shedding**: Subscribes to state changes on any `climate.*` entities and pauses EV charging immediately when heating/cooling starts during guarded hours.
  - **Optional Notifications**: Supports any `<domain>.<service>` accepting `message` (e.g. `rest_command.notify_callmebot` or `notify.mobile_app_phone`) for overnight emergency charging alerts.

## Optimization Priority State Machine

1. **Master Switch / Temporary Override / Manual Mode (`Auto`, `Solar Only`, `Boost`, `Off`)**.
2. **Overnight Emergency Low-SOC Top-Up** *(default `05:00–05:58`, configurable)*:
   - If EV is plugged in and cached EV SOC `< 35%`, starts charging at max current (`32 A`) and sends a notification.
   - Automatically stops at `05:58` (before off-peak ends) and sends an off notification.
3. **Evening Peak Cutoff** *(default `16:30–00:00`)*:
   - Stops EV charging during evening peak hours and resets charger output current to max (`32 A`) at `18:00` so off-peak/overnight sessions are ready.
4. **Free / Super-Off-Peak Tariff Window** *(default `12:00–15:00`, toggleable)*:
   - Sets charger current to max (`32 A`).
   - Optionally auto-starts charging via the **Auto-Charge in Free Window** switch (off by default so built-in charger schedules or manual control still work undisturbed).
5. **HVAC Load-Shedding Guard** *(default `14:00–11:00` + afternoon cooling)*:
   - Immediately pauses EV charging whenever configured HVAC systems enter blocking modes (`heat`, `cool`, `heat_cool`, `auto`) during guarded hours.
6. **Excess Solar Charging Windows** *(Morning `07:00–12:00` & Afternoon `15:00–16:30` in `Auto`, or anytime in `Solar Only`)*:
   - Enforces time-of-day home battery minimums (default `25%` morning, `80%` afternoon) with `5%` stop hysteresis.
   - Enforces afternoon EV SOC cap (default `70%`) so late-afternoon solar prioritizes topping up the home battery before evening peak.
   - Scales charging amps dynamically to `PV − house baseload` (clamped to `[min_amps, solar_max_amps]`, with optional `09:00–12:00` morning battery-assist boost), or uses classic **Stepped** (`6 A` / `11 A`) mode.
   - Applies start (`60 s`) and stop (`120 s`) anti-cloud-flicker debouncing (immediately bypassed on EV plug-in / `Reserving` transition, and on HVAC/peak safety stops).

## Installation

### Manual Installation
1. Copy `custom_components/smart_ev` into `<config>/custom_components/smart_ev/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Smart EV Charger Optimizer**.

### HACS Custom Repository
1. Push this repository to GitHub.
2. In HACS → **Integrations → ⋮ → Custom repositories**, add the repo URL as category **Integration**.
3. Install **Smart EV Charger Optimizer** and restart Home Assistant.

## Reference Entity Mapping (Sigenergy + BYD + iZone)

| Setup Step & Field | Example Entity |
|---|---|
| **Charger Control Type** | `Start & Stop Buttons (Sigenergy AC Charger, etc.)` |
| **Phases / Voltage / Includes EV Load** | `1P` / `230 V` / `Enabled` |
| **Start Charging Button** | `button.sigen_ac_charger_start_charging` |
| **Stop Charging Button** | `button.sigen_ac_charger_stop_charging` |
| **Charger System State** | `sensor.sigen_ac_charger_system_state` (`Charging` / `Reserving`) |
| **Charger Output Current** | `number.sigen_ac_charger_charger_output_current` |
| **Solar PV Power** | `sensor.sigen_inverter_pv_power` (or `sensor.sigen_plant_pv_power`) |
| **House Consumed Power** | `sensor.sigen_plant_consumed_power` |
| **Home Battery SOC** | `sensor.sigen_plant_battery_state_of_charge` |
| **EV Battery SOC** *(optional)* | `sensor.byd_sealion_7_battery_level` |
| **EV Plugged-In** *(optional)* | `binary_sensor.byd_sealion_7_plug` |
| **HVAC Entities** *(optional)* | `climate.izone_controller_402001812` |
| **Notification Service** *(optional)* | `rest_command.notify_callmebot` |

## Safe Rollout (Dry-Run First)

1. Leave **Dry-Run Mode (Advise Only)** **ON** (`switch.smart_ev_charger_optimizer_dry_run_mode_advise_only`) for 24–48 hours while monitoring `sensor.smart_ev_charger_optimizer_active_strategy`, `recommended_charging_action`, `last_action`, `decision_reason`, and `target_charging_current`.
   - **While Dry-Run is ON**, plug-in status is intentionally **ignored** so you can verify how solar, battery, tariff, HVAC, and emergency charging rules behave even when your car is unplugged or away from home.
   - **When Dry-Run is turned OFF (Live Mode)**, plug-in status is **enforced** (via your EV plug sensor and/or charger state sensor)—if the car is not plugged in, the strategy reports `unplugged` and no charger commands are sent.
2. Disable your overlapping manual EV YAML automations:
   - `EV Charging: Automated solar charging`
   - `Emergency EV Charging: Off`
   - `Turn off EV charging when HVAC on`
   - `EV Charger: Set Current 32A` / `Set Current 11A`
   - `EV: Set last recorded SOC`
   - `EV: Overnight charging if low`
3. Turn **Dry-Run Mode** **OFF** to enable live control.
4. Click **Configure** on the integration card anytime to adjust schedule windows or debounce timers, or **Reconfigure** to swap charger/inverter entities.

## Services

- `smart_ev.force_evaluate` — Immediately re-evaluate all sensors and apply/simulate decisions.
- `smart_ev.set_temporary_override` — Pause automated control for `minutes` (`0` resumes immediately).
- `smart_ev.reset_cached_ev_soc` — Clear or manually overwrite the persisted EV SOC cache.

## Running Tests Locally

```bash
python -m unittest discover -s tests -v
```
