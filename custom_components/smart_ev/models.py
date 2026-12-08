"""Pure-Python data models for Smart EV Charger Optimizer."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any

from .const import (
    ChargingMode,
    CurrentControlMode,
    DEFAULT_AFTERNOON_MAX_EV_SOC,
    DEFAULT_AFTERNOON_MIN_HOME_SOC,
    DEFAULT_AFTERNOON_SOLAR_END,
    DEFAULT_AFTERNOON_SOLAR_START,
    DEFAULT_AUTOMATION_ENABLED,
    DEFAULT_CHARGING_MODE,
    DEFAULT_CONSUMED_INCLUDES_EV_LOAD,
    DEFAULT_CURRENT_CONTROL_MODE,
    DEFAULT_CURRENT_UPDATE_COOLDOWN_SECONDS,
    DEFAULT_DRY_RUN,
    DEFAULT_EMERGENCY_END,
    DEFAULT_EMERGENCY_MIN_EV_SOC,
    DEFAULT_EMERGENCY_START,
    DEFAULT_ENABLE_EMERGENCY_CHARGING,
    DEFAULT_ENABLE_FREE_WINDOW,
    DEFAULT_ENABLE_HVAC_LOAD_SHEDDING,
    DEFAULT_ENABLE_MORNING_BATTERY_BOOST,
    DEFAULT_EVENING_CURRENT_RESET_TIME,
    DEFAULT_FREE_WINDOW_AUTO_CHARGE,
    DEFAULT_FREE_WINDOW_END,
    DEFAULT_FREE_WINDOW_MAX_EV_SOC,
    DEFAULT_FREE_WINDOW_START,
    DEFAULT_GRID_VOLTAGE,
    DEFAULT_HIGH_SOLAR_MAX_LOAD_KW,
    DEFAULT_HIGH_SOLAR_POWER_KW,
    DEFAULT_HOME_SOC_HYSTERESIS,
    DEFAULT_HVAC_GUARD_END,
    DEFAULT_HVAC_GUARD_START,
    DEFAULT_MAX_CHARGING_CURRENT,
    DEFAULT_MAX_HOUSE_LOAD_KW,
    DEFAULT_MIN_CHARGING_CURRENT,
    DEFAULT_MIN_SOLAR_POWER_KW,
    DEFAULT_MORNING_BOOST_MIN_HOME_SOC,
    DEFAULT_MORNING_BOOST_START,
    DEFAULT_MORNING_MIN_HOME_SOC,
    DEFAULT_MORNING_SOLAR_END,
    DEFAULT_MORNING_SOLAR_START,
    DEFAULT_PEAK_CUTOFF_START,
    DEFAULT_PHASES,
    DEFAULT_SOLAR_MAX_CURRENT,
    DEFAULT_START_DELAY_SECONDS,
    DEFAULT_STOP_DELAY_SECONDS,
    DEFAULT_STOP_HOUSE_LOAD_KW,
    StrategyMode,
)


def parse_hhmm(value: str | time, fallback: str = "00:00") -> time:
    """Parse an HH:MM or HH:MM:SS string into a datetime.time object."""
    if isinstance(value, time):
        return value
    raw = str(value or fallback).strip()
    parts = raw.split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        second = int(parts[2]) if len(parts) > 2 else 0
        return time(hour=hour, minute=minute, second=second)
    except (ValueError, IndexError):
        fb = fallback.split(":")
        return time(hour=int(fb[0]), minute=int(fb[1]))


def in_time_window(now_time: time, start: time, end: time) -> bool:
    """Return True if now_time is inside [start, end), supporting overnight wrap-around."""
    if start == end:
        return False
    if start < end:
        return start <= now_time < end
    # Wrap-around window (e.g., 14:00 -> 11:00 or 16:30 -> 00:00)
    return now_time >= start or now_time < end


@dataclass
class EvConfig:
    """All tunable settings for the Smart EV charging decision engine."""

    automation_enabled: bool = DEFAULT_AUTOMATION_ENABLED
    dry_run: bool = DEFAULT_DRY_RUN
    has_solar: bool = True
    charging_mode: ChargingMode = DEFAULT_CHARGING_MODE
    current_control_mode: CurrentControlMode = DEFAULT_CURRENT_CONTROL_MODE

    # Feature flags
    enable_free_window: bool = DEFAULT_ENABLE_FREE_WINDOW
    free_window_auto_charge: bool = DEFAULT_FREE_WINDOW_AUTO_CHARGE
    enable_emergency_charging: bool = DEFAULT_ENABLE_EMERGENCY_CHARGING
    enable_hvac_load_shedding: bool = DEFAULT_ENABLE_HVAC_LOAD_SHEDDING
    enable_morning_battery_boost: bool = DEFAULT_ENABLE_MORNING_BATTERY_BOOST

    # Electrical parameters
    phases: int = DEFAULT_PHASES
    grid_voltage: int = DEFAULT_GRID_VOLTAGE
    consumed_includes_ev_load: bool = DEFAULT_CONSUMED_INCLUDES_EV_LOAD

    # Schedule windows
    morning_solar_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_MORNING_SOLAR_START)
    )
    morning_solar_end: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_MORNING_SOLAR_END)
    )
    morning_boost_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_MORNING_BOOST_START)
    )
    free_window_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_FREE_WINDOW_START)
    )
    free_window_end: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_FREE_WINDOW_END)
    )
    afternoon_solar_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_AFTERNOON_SOLAR_START)
    )
    afternoon_solar_end: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_AFTERNOON_SOLAR_END)
    )
    peak_cutoff_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_PEAK_CUTOFF_START)
    )
    evening_current_reset_time: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_EVENING_CURRENT_RESET_TIME)
    )
    emergency_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_EMERGENCY_START)
    )
    emergency_end: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_EMERGENCY_END)
    )
    hvac_guard_start: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_HVAC_GUARD_START)
    )
    hvac_guard_end: time = field(
        default_factory=lambda: parse_hhmm(DEFAULT_HVAC_GUARD_END)
    )

    # Power & SOC thresholds
    min_solar_power_kw: float = DEFAULT_MIN_SOLAR_POWER_KW
    high_solar_power_kw: float = DEFAULT_HIGH_SOLAR_POWER_KW
    max_house_load_kw: float = DEFAULT_MAX_HOUSE_LOAD_KW
    stop_house_load_kw: float = DEFAULT_STOP_HOUSE_LOAD_KW
    high_solar_max_load_kw: float = DEFAULT_HIGH_SOLAR_MAX_LOAD_KW

    morning_min_home_soc: float = DEFAULT_MORNING_MIN_HOME_SOC
    morning_boost_min_home_soc: float = DEFAULT_MORNING_BOOST_MIN_HOME_SOC
    afternoon_min_home_soc: float = DEFAULT_AFTERNOON_MIN_HOME_SOC
    home_soc_hysteresis: float = DEFAULT_HOME_SOC_HYSTERESIS

    afternoon_max_ev_soc: float = DEFAULT_AFTERNOON_MAX_EV_SOC
    free_window_max_ev_soc: float = DEFAULT_FREE_WINDOW_MAX_EV_SOC
    emergency_min_ev_soc: float = DEFAULT_EMERGENCY_MIN_EV_SOC

    # Current bounds (Amps)
    min_charging_current: int = DEFAULT_MIN_CHARGING_CURRENT
    solar_max_current: int = DEFAULT_SOLAR_MAX_CURRENT
    max_charging_current: int = DEFAULT_MAX_CHARGING_CURRENT

    # Debouncing & anti-flicker delays (seconds)
    start_delay_seconds: int = DEFAULT_START_DELAY_SECONDS
    stop_delay_seconds: int = DEFAULT_STOP_DELAY_SECONDS
    current_update_cooldown_seconds: int = DEFAULT_CURRENT_UPDATE_COOLDOWN_SECONDS


@dataclass
class EvSnapshot:
    """Normalized point-in-time sensor readings fed into the EV engine."""

    now: datetime
    pv_power_kw: float | None = None
    consumed_power_kw: float | None = None
    grid_power_kw: float | None = None  # Positive = import, Negative = export
    home_battery_soc: float | None = None

    # Charger state & telemetry
    charger_is_charging: bool = False
    charger_is_ready: bool = True
    charger_state_raw: str | None = None
    charger_current_a: float | None = None
    charger_power_kw: float | None = None
    just_plugged_in: bool = False

    # EV telemetry (cached_ev_soc falls back to persisted value when live sensor sleeps)
    ev_soc_live: float | None = None
    cached_ev_soc: float | None = None
    ev_plugged_in: bool | None = None

    # Conflicting HVAC loads
    hvac_active_modes: dict[str, str] = field(default_factory=dict)
    hvac_blocking_active: bool = False
    hvac_cooling_active: bool = False

    # Override state
    override_until: datetime | None = None


@dataclass
class EngineState:
    """Mutable stateful tracking across evaluation ticks (anti-flicker & emergency tracking)."""

    solar_start_eligible_since: datetime | None = None
    solar_stop_eligible_since: datetime | None = None
    emergency_session_active: bool = False
    last_current_change_at: datetime | None = None
    last_commanded_current_a: int | None = None
    last_strategy: StrategyMode = StrategyMode.IDLE


@dataclass
class EvDecision:
    """Output of a single Smart EV engine evaluation."""

    strategy: StrategyMode
    reason: str
    active_window: str
    # Desired charger state: True = start, False = stop, None = do not touch start/stop
    desired_charging: bool | None = None
    # Desired output current in Amps (None = do not change current)
    target_current_a: int | None = None
    # Calculated telemetry for diagnostic sensors
    excess_solar_kw: float | None = None
    house_baseload_kw: float | None = None
    estimated_ev_kw: float = 0.0
    effective_ev_soc: float | None = None
    # Optional notification trigger: "emergency_start" | "emergency_stop" | None
    notify_event: str | None = None
    notify_message: str | None = None
    # Whether debounce timer is currently holding back a start or stop transition
    pending_transition: str | None = None
    # Extra diagnostic metadata
    diagnostics: dict[str, Any] = field(default_factory=dict)
