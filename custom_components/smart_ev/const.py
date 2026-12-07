"""Constants and configuration defaults for Smart EV Charger Optimizer."""

from __future__ import annotations

from enum import StrEnum

DOMAIN = "smart_ev"
NAME = "Smart EV Charger Optimizer"

PLATFORMS: list[str] = [
    "sensor",
    "binary_sensor",
    "switch",
    "number",
    "select",
]

# Services
SERVICE_FORCE_EVALUATE = "force_evaluate"
SERVICE_SET_OVERRIDE = "set_temporary_override"
SERVICE_RESET_EV_SOC = "reset_cached_ev_soc"

DEFAULT_SCAN_INTERVAL_SECONDS = 30


class ChargerControlType(StrEnum):
    """Supported EV charger start/stop control patterns."""

    START_STOP_BUTTONS = "start_stop_buttons"
    SWITCH = "switch"
    SELECT = "select"


class ChargingMode(StrEnum):
    """User-selectable top-level charging mode."""

    AUTO = "auto"
    SOLAR_ONLY = "solar_only"
    BOOST = "boost"
    OFF = "off"


class CurrentControlMode(StrEnum):
    """How target charging current is calculated during solar windows."""

    DYNAMIC_SOLAR = "dynamic_solar"
    STEPPED = "stepped"


class StrategyMode(StrEnum):
    """Active decision state produced by the Smart EV engine."""

    DISABLED = "disabled"
    OVERRIDE = "temporary_override"
    MANUAL_OFF = "manual_off"
    MANUAL_BOOST = "manual_boost"
    EMERGENCY_CHARGING = "emergency_charging"
    PEAK_CUTOFF = "peak_cutoff"
    PAUSED_HVAC = "paused_hvac_conflict"
    FREE_WINDOW_CHARGING = "free_window_charging"
    FREE_WINDOW_STANDBY = "free_window_standby"
    SOLAR_CHARGING = "solar_charging"
    PAUSED_EV_TARGET = "paused_ev_target_reached"
    PAUSED_LOW_HOME_BATTERY = "paused_low_home_battery"
    PAUSED_HIGH_HOUSE_LOAD = "paused_high_house_load"
    PAUSED_INSUFFICIENT_SOLAR = "paused_insufficient_solar"
    UNPLUGGED = "unplugged"
    IDLE = "idle"


# ---------------------------------------------------------------------------
# Entity & hardware configuration keys (stored in ConfigEntry.data)
# ---------------------------------------------------------------------------
CONF_CHARGER_CONTROL_TYPE = "charger_control_type"
CONF_CHARGER_START_BUTTON = "charger_start_button"
CONF_CHARGER_STOP_BUTTON = "charger_stop_button"
CONF_CHARGER_SWITCH = "charger_switch"
CONF_CHARGER_SELECT = "charger_select"
CONF_CHARGER_SELECT_START_OPTION = "charger_select_start_option"
CONF_CHARGER_SELECT_STOP_OPTION = "charger_select_stop_option"
CONF_CHARGER_STATE_SENSOR = "charger_state_sensor"
CONF_CHARGER_CHARGING_STATES = "charger_charging_states"
CONF_CHARGER_READY_STATES = "charger_ready_states"
CONF_CHARGER_CURRENT_ENTITY = "charger_current_entity"
CONF_CHARGER_POWER_SENSOR = "charger_power_sensor"

# Electrical properties
CONF_PHASES = "phases"
CONF_GRID_VOLTAGE = "grid_voltage"
CONF_CONSUMED_INCLUDES_EV_LOAD = "consumed_includes_ev_load"

# Solar / home power / home battery entities
CONF_PV_POWER_SENSOR = "pv_power_sensor"
CONF_CONSUMED_POWER_SENSOR = "consumed_power_sensor"
CONF_GRID_POWER_SENSOR = "grid_power_sensor"
CONF_GRID_INVERT_SIGN = "grid_invert_sign"
CONF_HOME_BATTERY_SOC_SENSOR = "home_battery_soc_sensor"

# Optional EV telemetry, HVAC conflict, and notification entities
CONF_EV_SOC_SENSOR = "ev_soc_sensor"
CONF_EV_PLUG_SENSOR = "ev_plug_sensor"
CONF_HVAC_ENTITIES = "hvac_entities"
CONF_HVAC_BLOCKING_MODES = "hvac_blocking_modes"
CONF_NOTIFY_SERVICE = "notify_service"

# ---------------------------------------------------------------------------
# Runtime switches, modes & tunable options (stored in ConfigEntry.options)
# ---------------------------------------------------------------------------
CONF_AUTOMATION_ENABLED = "automation_enabled"
CONF_DRY_RUN = "dry_run"
CONF_CHARGING_MODE = "charging_mode"
CONF_CURRENT_CONTROL_MODE = "current_control_mode"

CONF_ENABLE_FREE_WINDOW = "enable_free_window"
CONF_FREE_WINDOW_AUTO_CHARGE = "free_window_auto_charge"
CONF_ENABLE_EMERGENCY_CHARGING = "enable_emergency_charging"
CONF_ENABLE_HVAC_LOAD_SHEDDING = "enable_hvac_load_shedding"
CONF_ENABLE_MORNING_BATTERY_BOOST = "enable_morning_battery_boost"

# Schedule windows (HH:MM strings)
CONF_MORNING_SOLAR_START = "morning_solar_start"
CONF_MORNING_SOLAR_END = "morning_solar_end"
CONF_MORNING_BOOST_START = "morning_boost_start"
CONF_FREE_WINDOW_START = "free_window_start"
CONF_FREE_WINDOW_END = "free_window_end"
CONF_AFTERNOON_SOLAR_START = "afternoon_solar_start"
CONF_AFTERNOON_SOLAR_END = "afternoon_solar_end"
CONF_PEAK_CUTOFF_START = "peak_cutoff_start"
CONF_EVENING_CURRENT_RESET_TIME = "evening_current_reset_time"
CONF_EMERGENCY_START = "emergency_start"
CONF_EMERGENCY_END = "emergency_end"
CONF_HVAC_GUARD_START = "hvac_guard_start"
CONF_HVAC_GUARD_END = "hvac_guard_end"

# Thresholds & amps
CONF_MIN_SOLAR_POWER_KW = "min_solar_power_kw"
CONF_HIGH_SOLAR_POWER_KW = "high_solar_power_kw"
CONF_MAX_HOUSE_LOAD_KW = "max_house_load_kw"
CONF_STOP_HOUSE_LOAD_KW = "stop_house_load_kw"
CONF_HIGH_SOLAR_MAX_LOAD_KW = "high_solar_max_load_kw"
CONF_MORNING_MIN_HOME_SOC = "morning_min_home_soc"
CONF_MORNING_BOOST_MIN_HOME_SOC = "morning_boost_min_home_soc"
CONF_AFTERNOON_MIN_HOME_SOC = "afternoon_min_home_soc"
CONF_HOME_SOC_HYSTERESIS = "home_soc_hysteresis"
CONF_AFTERNOON_MAX_EV_SOC = "afternoon_max_ev_soc"
CONF_FREE_WINDOW_MAX_EV_SOC = "free_window_max_ev_soc"
CONF_EMERGENCY_MIN_EV_SOC = "emergency_min_ev_soc"

CONF_MIN_CHARGING_CURRENT = "min_charging_current"
CONF_SOLAR_MAX_CURRENT = "solar_max_current"
CONF_MAX_CHARGING_CURRENT = "max_charging_current"

# Debouncing & safety delays
CONF_START_DELAY_SECONDS = "start_delay_seconds"
CONF_STOP_DELAY_SECONDS = "stop_delay_seconds"
CONF_CURRENT_UPDATE_COOLDOWN_SECONDS = "current_update_cooldown_seconds"

# ---------------------------------------------------------------------------
# Defaults (calibrated to work out of the box for Sigenergy + TOU free window)
# ---------------------------------------------------------------------------
DEFAULT_CHARGER_CONTROL_TYPE = ChargerControlType.START_STOP_BUTTONS
DEFAULT_CHARGER_CHARGING_STATES = "charging"
DEFAULT_CHARGER_READY_STATES = (
    "reserving,connected,preparing,paused,ready,waiting,"
    "suspended_evse,suspended_ev"
)
DEFAULT_CHARGER_SELECT_START_OPTION = "Fast"
DEFAULT_CHARGER_SELECT_STOP_OPTION = "Stop"

DEFAULT_PHASES = 1
DEFAULT_GRID_VOLTAGE = 230
DEFAULT_CONSUMED_INCLUDES_EV_LOAD = True
DEFAULT_GRID_INVERT_SIGN = False
DEFAULT_HVAC_BLOCKING_MODES = "heat,cool,heat_cool,auto"

DEFAULT_AUTOMATION_ENABLED = True
DEFAULT_DRY_RUN = True
DEFAULT_CHARGING_MODE = ChargingMode.AUTO
DEFAULT_CURRENT_CONTROL_MODE = CurrentControlMode.DYNAMIC_SOLAR

DEFAULT_ENABLE_FREE_WINDOW = True
DEFAULT_FREE_WINDOW_AUTO_CHARGE = False
DEFAULT_ENABLE_EMERGENCY_CHARGING = True
DEFAULT_ENABLE_HVAC_LOAD_SHEDDING = True
DEFAULT_ENABLE_MORNING_BATTERY_BOOST = True

DEFAULT_MORNING_SOLAR_START = "07:00"
DEFAULT_MORNING_SOLAR_END = "12:00"
DEFAULT_MORNING_BOOST_START = "09:00"
DEFAULT_FREE_WINDOW_START = "12:00"
DEFAULT_FREE_WINDOW_END = "15:00"
DEFAULT_AFTERNOON_SOLAR_START = "15:00"
DEFAULT_AFTERNOON_SOLAR_END = "16:30"
DEFAULT_PEAK_CUTOFF_START = "16:30"
DEFAULT_EVENING_CURRENT_RESET_TIME = "18:00"
DEFAULT_EMERGENCY_START = "05:00"
DEFAULT_EMERGENCY_END = "05:58"
DEFAULT_HVAC_GUARD_START = "14:00"
DEFAULT_HVAC_GUARD_END = "11:00"

DEFAULT_MIN_SOLAR_POWER_KW = 3.0
DEFAULT_HIGH_SOLAR_POWER_KW = 7.0
DEFAULT_MAX_HOUSE_LOAD_KW = 3.0
DEFAULT_STOP_HOUSE_LOAD_KW = 5.0
DEFAULT_HIGH_SOLAR_MAX_LOAD_KW = 3.1
DEFAULT_MORNING_MIN_HOME_SOC = 25.0
DEFAULT_MORNING_BOOST_MIN_HOME_SOC = 10.0
DEFAULT_AFTERNOON_MIN_HOME_SOC = 80.0
DEFAULT_HOME_SOC_HYSTERESIS = 5.0
DEFAULT_AFTERNOON_MAX_EV_SOC = 70.0
DEFAULT_FREE_WINDOW_MAX_EV_SOC = 100.0
DEFAULT_EMERGENCY_MIN_EV_SOC = 35.0

DEFAULT_MIN_CHARGING_CURRENT = 6
DEFAULT_SOLAR_MAX_CURRENT = 11
DEFAULT_MAX_CHARGING_CURRENT = 32

DEFAULT_START_DELAY_SECONDS = 60
DEFAULT_STOP_DELAY_SECONDS = 120
DEFAULT_CURRENT_UPDATE_COOLDOWN_SECONDS = 60
