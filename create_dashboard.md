# Creating a Smart EV Charger Optimizer Dashboard in Home Assistant

This guide shows how to build a dedicated **Smart EV** dashboard in Home Assistant using **100% built-in cards** (no custom HACS frontend cards required). It gives you:

- Master **Charging Mode**, **Solar Current Control**, **Automation**, and **Dry-Run Mode** toggles
- One-tap buttons for **Evaluate Now**, **Pause 1h**, and **Resume**
- A live **Dry-Run Action Inspector** showing the exact `[DRY RUN]` / live actions, plain-English decision reason, and recent action history
- Feature switches and live-tunable threshold sliders (Solar PV start, House Load limit, Morning/Afternoon Battery SOC floors, EV SOC targets, Amps)
- A 24-hour **History Graph** comparing recommended vs. actual EV charger state & amperage during Dry-Run

---

## Step 1: Create a New Dashboard

1. In Home Assistant, go to **Settings → Dashboards**.
2. Click **+ Add Dashboard** (bottom right) and choose **New dashboard from scratch**.
3. Configure:
   - **Title**: `Smart EV`
   - **Icon**: `mdi:ev-station`
   - **Show in sidebar**: Enabled
4. Click **Create**, then open **Smart EV** from the left sidebar.

---

## Step 2: Paste the Dashboard YAML

1. Click the **pencil icon (Edit Dashboard)** in the top right.
2. Click the **three-dot menu (⋮)** in the top right → **Raw configuration editor**.
3. Replace the contents with the YAML below and click **Save** (then click **X** and **Done**).

```yaml
title: Smart EV
views:
  - title: Optimizer
    path: optimizer
    icon: mdi:ev-station
    type: masonry
    cards:
      # 1. Master Controls & Quick Actions
      - type: vertical-stack
        cards:
          - type: entities
            title: Master Controls
            show_header_toggle: false
            entities:
              - entity: select.smart_ev_charger_optimizer_charging_mode
                name: Charging Mode
              - entity: select.smart_ev_charger_optimizer_solar_current_control_mode
                name: Solar Current Control
              - entity: switch.smart_ev_charger_optimizer_automation_enabled
                name: Automation Enabled
              - entity: switch.smart_ev_charger_optimizer_dry_run_mode_advise_only
                name: Dry-Run Mode (Advise Only)
              - type: divider
              - entity: sensor.smart_ev_charger_optimizer_active_strategy
                name: Active Strategy
              - entity: sensor.smart_ev_charger_optimizer_active_tariff_window
                name: Active Window
              - entity: sensor.smart_ev_charger_optimizer_recommended_charging_action
                name: Recommended Action
              - entity: sensor.smart_ev_charger_optimizer_target_charging_current
                name: Target Current

          - type: horizontal-stack
            cards:
              - type: button
                name: Evaluate Now
                icon: mdi:refresh
                tap_action:
                  action: perform-action
                  perform_action: smart_ev.force_evaluate
              - type: button
                name: Pause 1h
                icon: mdi:pause-circle-outline
                tap_action:
                  action: perform-action
                  perform_action: smart_ev.set_temporary_override
                  data:
                    minutes: 60
              - type: button
                name: Resume
                icon: mdi:play-circle-outline
                tap_action:
                  action: perform-action
                  perform_action: smart_ev.set_temporary_override
                  data:
                    minutes: 0

      # 2. Live Intelligence & Dry-Run Action Inspector
      - type: markdown
        title: Live Decision & Planned Actions
        content: >
          {% set s = 'sensor.smart_ev_charger_optimizer_active_strategy' %}
          {% set dry = state_attr(s, 'dry_run') %}
          **Mode:** {{ 'DRY-RUN (Advise Only — ignoring plug state)' if dry else 'ACTIVE CONTROL' }}  
          **Strategy:** `{{ states(s) }}` | **Window:** `{{ states('sensor.smart_ev_charger_optimizer_active_tariff_window') }}`  
          **Recommended Action:** `{{ states('sensor.smart_ev_charger_optimizer_recommended_charging_action') }}` | **Target Current:** {{ states('sensor.smart_ev_charger_optimizer_target_charging_current') }} A  
          **Excess Solar:** {{ states('sensor.smart_ev_charger_optimizer_excess_solar_power') }} kW | **House Baseload:** {{ states('sensor.smart_ev_charger_optimizer_house_baseload_power') }} kW  
          **Cached EV SOC:** {{ states('sensor.smart_ev_charger_optimizer_cached_ev_battery_soc') }}% | **Plugged In:** {{ state_attr(s, 'car_plugged_in') }}

          **Reason:**  
          {{ state_attr('sensor.smart_ev_charger_optimizer_decision_reason', 'full_reason') or states('sensor.smart_ev_charger_optimizer_decision_reason') }}

          {% set actions = state_attr(s, 'last_actions') or [] %}
          **Last Planned / Executed Actions:**
          {% if actions %}
          {% for a in actions %}
          - {{ a }}
          {% endfor %}
          {% else %}
          - {{ states('sensor.smart_ev_charger_optimizer_last_action') }}
          {% endif %}

      # 3. Telemetry & Status Indicators
      - type: entities
        title: Solar, EV & Guard Status
        show_header_toggle: false
        entities:
          - entity: binary_sensor.smart_ev_charger_optimizer_charging_recommended
            name: Charging Recommended
          - entity: binary_sensor.smart_ev_charger_optimizer_solar_surplus_charging
            name: Solar Surplus Charging
          - entity: binary_sensor.smart_ev_charger_optimizer_hvac_load_shedding_active
            name: HVAC Load-Shedding Active
          - entity: binary_sensor.smart_ev_charger_optimizer_emergency_charging_active
            name: Emergency Charging Active
          - type: divider
          - entity: sensor.smart_ev_charger_optimizer_excess_solar_power
            name: Excess Solar Power
          - entity: sensor.smart_ev_charger_optimizer_house_baseload_power
            name: House Baseload Power
          - entity: sensor.smart_ev_charger_optimizer_cached_ev_battery_soc
            name: Cached EV Battery SOC
          - entity: sensor.smart_ev_charger_optimizer_last_action
            name: Last Action

      # 4. Feature Toggles & Live Thresholds
      - type: entities
        title: Features & Thresholds
        show_header_toggle: false
        entities:
          - entity: switch.smart_ev_charger_optimizer_free_tariff_window_enabled
          - entity: switch.smart_ev_charger_optimizer_auto_charge_in_free_window
          - entity: switch.smart_ev_charger_optimizer_overnight_low_soc_emergency_charging
          - entity: switch.smart_ev_charger_optimizer_hvac_load_shedding
          - entity: switch.smart_ev_charger_optimizer_morning_battery_assist_boost
          - type: divider
          - entity: number.smart_ev_charger_optimizer_min_solar_pv_to_start
          - entity: number.smart_ev_charger_optimizer_max_house_load_to_start
          - entity: number.smart_ev_charger_optimizer_morning_min_home_battery_soc
          - entity: number.smart_ev_charger_optimizer_afternoon_min_home_battery_soc
          - entity: number.smart_ev_charger_optimizer_afternoon_max_ev_soc_target
          - entity: number.smart_ev_charger_optimizer_overnight_emergency_ev_soc_threshold
          - entity: number.smart_ev_charger_optimizer_min_charging_current
          - entity: number.smart_ev_charger_optimizer_max_solar_charging_current
          - entity: number.smart_ev_charger_optimizer_max_boost_free_window_current

      # 5. Dry-Run vs Actual Charger Comparison (24h)
      # Replace the sigen_* entities below if you use a different EV charger
      - type: history-graph
        title: Dry-Run vs Actual Charger (24h)
        hours_to_show: 24
        entities:
          - entity: sensor.smart_ev_charger_optimizer_recommended_charging_action
            name: Smart EV Recommended
          - entity: sensor.sigen_ac_charger_system_state
            name: Actual Charger State
          - entity: sensor.smart_ev_charger_optimizer_target_charging_current
            name: Smart EV Target (A)
          - entity: number.sigen_ac_charger_charger_output_current
            name: Actual Charger Limit (A)
```

> **Note:** If you didn't configure optional sensors (e.g. home battery, EV SOC, or HVAC), simply remove those hidden entities from cards 3 and 4 so no "Entity not found" rows appear.
