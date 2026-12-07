# Smart EV Charger Optimizer — Capabilities by Home Setup

Smart EV Charger Optimizer automatically adapts its UI, entities, and charging strategies to the hardware and sensors you configure. You do **not** need solar, a home battery, an EV cloud integration, or HVAC sensors to use it—each additional input unlocks smarter energy-saving behavior, while unused controls stay hidden to keep your dashboard clean.

---

## Energy Hardware Comparison

| Capability / Period | Solar + Battery *(Full)* | Solar Only *(No Battery)* | No Solar, No Battery *(Grid / ToU)* |
|---|---|---|---|
| **Energy Inputs Needed** | PV Power + Home Battery SOC *(+ optional House Consumed or Net Grid Power)* | PV Power *(+ optional House Consumed or Net Grid Power)* | None required *(optional House Consumed / Net Grid sensor for baseload telemetry)* |
| **Morning Solar (`07:00–12:00`)** | **Excess solar + battery priority**: starts when PV ≥ `3.0 kW`, house load ≤ `3.0 kW`, and Home Battery SOC ≥ `25%` (`5%` stop hysteresis). Optional `09:00–12:00` **Morning Battery-Assist Boost** floors current to `11 A` when battery SOC `> 10%`. | **Excess solar**: starts whenever PV ≥ `3.0 kW` and house load ≤ `3.0 kW` (all home-battery SOC gates are skipped automatically). | **Idle (avoids daytime grid draw)**: waits for your Free / Super-Off-Peak window, Overnight Emergency window, or Manual `Boost`. |
| **Free / Super-Off-Peak Window (`12:00–15:00`, optional)** | Sets charger current to max (`32 A`). With **Auto-Charge in Free Window** ON, charges up to `free_window_max_ev_soc` (`100%` default); when OFF, leaves start/stop to your charger's built-in schedule or manual start. | Identical — maximizes free-period charging at `32 A` regardless of clouds. | Identical — ideal for midday free-energy plans (e.g., OVO Free 3) or off-peak tariff windows. |
| **Afternoon Solar (`15:00–16:30`)** | **Battery-first excess solar**: only charges EV when Home Battery SOC ≥ `80%`, EV SOC ≤ `70%` (if EV SOC configured), and HVAC is not cooling—so late solar tops up the home battery before evening peak. | **Excess solar with EV cap**: charges from afternoon excess solar while EV SOC ≤ `70%` (if configured) and HVAC is not cooling—home battery SOC check skipped. | **Idle**: avoids pre-peak paid grid charging. |
| **Evening Peak Cutoff (`16:30–00:00`)** | Immediately stops EV charging to protect peak tariffs & home battery, then resets charger current to `32 A` at `18:00` ready for off-peak/overnight sessions. | Identical — prevents accidental peak grid charging and resets current to `32 A` at `18:00`. | Identical — acts as a hard peak-tariff shutoff guard and resets current to `32 A` at `18:00`. |
| **Overnight Emergency Top-Up (`05:00–05:58`, optional)** | If EV is plugged in and cached EV SOC `< 35%`, charges at max current (`32 A`) and sends a notification, then automatically stops & notifies at `05:58` before off-peak ends. | Identical. | Identical — ensures you never wake up to a critically low EV battery. |
| **Current Regulation (`number.*` entity)** | **Dynamic Excess Solar** (`(PV − house baseload) / (V × phases)`, 1P or 3P) or **Stepped** (`6 A` / `11 A`) during solar windows; `32 A` in Free / Emergency / Boost windows. | Identical (without morning battery-assist boost). | Automatically switches between `32 A` for Free / Emergency / Boost windows and stops during peak cutoff *(solar current sliders hidden)*. |
| **Cloud Anti-Flicker Debouncing** | `60 s` start delay (bypassed on plug-in / `Reserving`) and `120 s` stop delay through brief cloud dips (`60 s` current cooldown to protect Modbus/API relays). | Identical. | Not needed for solar; immediate dispatch for tariff windows, HVAC shedding, and peak cutoff. |
| **HVAC Load-Shedding *(optional)*** | Immediately pauses EV charging (bypassing stop delay) if configured `climate.*` entities run in blocking modes (`heat`, `cool`, `heat_cool`, `auto`) during guarded hours (`14:00–11:00`). | Identical. | Identical — prevents tripping main breakers or stacking high-draw loads when HVAC runs. |
| **Dry-Run Mode (Advise Only)** | Enabled by default; simulates all rules **even when the car is unplugged** and records `[DRY RUN]` actions + `Recommended Charging Action` without touching hardware. Turning Dry-Run **OFF** enforces plug-in detection. | Identical. | Identical. |
| **Entities Automatically Shown** | All sensors, switches, selects, and threshold sliders (solar + battery + EV + HVAC). | Solar sensors & sliders shown; **Home Battery SOC sliders & Morning Battery Boost switch hidden**. | Clean core tariff/schedule/mode/EV/HVAC controls only; **all solar & home-battery entities hidden**. |

---

## Solar Current Control Modes *(Solar + Battery & Solar Only)*

When a charger output current entity (`number.*`) is configured alongside a PV sensor, you can switch live between two regulation modes via `select.smart_ev_charger_optimizer_solar_current_control_mode`:

| Mode | How Target Amps Are Calculated | Best For |
|---|---|---|
| **Dynamic Solar (`dynamic_solar`, default)** | Computes `excess_kw = PV − house_baseload` (subtracting active EV draw when `consumed_includes_ev_load` is enabled) and sets `floor(excess_kw × 1000 / (V × phases))`, clamped to `[min_current, solar_max_current]`. | Smoothly tracking available solar across 1-phase (`230 V`) or 3-phase (`690 V` equivalent) chargers with minimal grid import/export waste. |
| **Stepped (`stepped`)** | Uses `solar_max_current` (`11 A`) when Morning Battery Boost is active (`09:00–12:00`, battery `> 10%`) or when `PV > 7.0 kW` and house load `< 3.1 kW`; otherwise holds `min_current` (`6 A`). | Ultra-conservative stepping with minimal Modbus/API current updates. |

---

## Optional Add-Ons *(Work Across All Three Setups)*

| Optional Input | What It Unlocks | When Omitted |
|---|---|---|
| **EV Battery SOC Sensor** *(e.g. `sensor.byd_sealion_7_battery_level`)* | • Persistent **Cached EV Battery SOC** (survives sleeping vehicles & HA restarts)<br>• Afternoon EV SOC cap (`70%`) & Free Window SOC target (`100%`)<br>• Overnight Low-SOC Emergency Top-Up (`< 35%`) | Cached EV SOC sensor, EV SOC sliders, and Emergency Charging switch are hidden. |
| **EV Plugged-In Sensor** *(e.g. `binary_sensor.byd_sealion_7_plug`)* | Explicit live-mode plug-in detection + instant plug-in evaluation trigger (ignored in Dry-Run mode so you can test while away). | Falls back to your charger's system state sensor (`Reserving` / `Connected` / `Charging` vs `Available` / `Idle`). |
| **HVAC Entities (`climate.*`)** | Real-time state-change listener that immediately pauses EV charging when heating/cooling starts during guarded hours (`14:00–11:00`) or afternoon cooling. | `HVAC Load-Shedding` switch and binary sensor are hidden. |
| **Notification Service** *(e.g. `rest_command.notify_callmebot` or `notify.mobile_app_*`)* | Alerts when Overnight Emergency Charging turns ON or OFF (and on 18:00 safety stop). | Silent operation; all events still recorded on `sensor.*_last_action`. |

---

## Supported EV Charger Control Patterns

| Control Type | Example Hardware | How Smart EV Controls It |
|---|---|---|
| **Start & Stop Buttons** | **Sigenergy AC Charger** (`button.sigen_ac_charger_start_charging` / `stop_charging`) | Presses start/stop buttons with a `15 s` Modbus command debounce so slow state polls never double-press. |
| **On/Off Switch** | Wallbox, OCPP, Tesla, Easee, OpenEVSE, Shelly | Calls `switch.turn_on` / `switch.turn_off`. |
| **Mode Select** | MyEnergi Zappi and mode-driven EVSEs | Calls `select.select_option` with your configured Start (e.g., `Fast`) and Stop (e.g., `Stop`) options. |
