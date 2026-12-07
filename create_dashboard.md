# Smart EV Charger Optimizer — Dashboard YAML

Paste this card stack into any Home Assistant Lovelace view (**Edit Dashboard → Add Card → Manual**):

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Smart EV Charger Optimizer
    show_header_toggle: false
    entities:
      - entity: select.smart_ev_charger_optimizer_charging_mode
        name: Charging Mode
      - entity: select.smart_ev_charger_optimizer_solar_current_control_mode
        name: Solar Current Control
      - entity: switch.smart_ev_charger_optimizer_automation_enabled
        name: Automation Enabled
      - entity: switch.smart_ev_charger_optimizer_dry_run_mode_advise_only
        name: Dry-Run (Advise Only)
      - type: divider
      - entity: sensor.smart_ev_charger_optimizer_active_strategy
        name: Active Strategy
      - entity: sensor.smart_ev_charger_optimizer_recommended_charging_action
        name: Recommended Action
      - entity: sensor.smart_ev_charger_optimizer_last_action
        name: Last Action (Live / Dry-Run)
      - entity: sensor.smart_ev_charger_optimizer_active_tariff_window
        name: Active Window
      - entity: sensor.smart_ev_charger_optimizer_decision_reason
        name: Decision Reason
      - entity: sensor.smart_ev_charger_optimizer_excess_solar_power
        name: Excess Solar
      - entity: sensor.smart_ev_charger_optimizer_house_baseload_power
        name: House Baseload
      - entity: sensor.smart_ev_charger_optimizer_target_charging_current
        name: Target Current
      - entity: sensor.smart_ev_charger_optimizer_cached_ev_battery_soc
        name: Cached EV SOC

  - type: history-graph
    title: Dry-Run vs Actual Charger Comparison (24h)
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
```
