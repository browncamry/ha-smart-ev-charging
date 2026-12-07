"""DataUpdateCoordinator, unit normalization, state caching, and generic charger dispatch."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AFTERNOON_MAX_EV_SOC,
    CONF_AFTERNOON_MIN_HOME_SOC,
    CONF_AFTERNOON_SOLAR_END,
    CONF_AFTERNOON_SOLAR_START,
    CONF_AUTOMATION_ENABLED,
    CONF_CHARGER_CHARGING_STATES,
    CONF_CHARGER_CONTROL_TYPE,
    CONF_CHARGER_CURRENT_ENTITY,
    CONF_CHARGER_POWER_SENSOR,
    CONF_CHARGER_READY_STATES,
    CONF_CHARGER_SELECT,
    CONF_CHARGER_SELECT_START_OPTION,
    CONF_CHARGER_SELECT_STOP_OPTION,
    CONF_CHARGER_START_BUTTON,
    CONF_CHARGER_STATE_SENSOR,
    CONF_CHARGER_STOP_BUTTON,
    CONF_CHARGER_SWITCH,
    CONF_CHARGING_MODE,
    CONF_CONSUMED_INCLUDES_EV_LOAD,
    CONF_CONSUMED_POWER_SENSOR,
    CONF_CURRENT_CONTROL_MODE,
    CONF_CURRENT_UPDATE_COOLDOWN_SECONDS,
    CONF_DRY_RUN,
    CONF_EMERGENCY_END,
    CONF_EMERGENCY_MIN_EV_SOC,
    CONF_EMERGENCY_START,
    CONF_ENABLE_EMERGENCY_CHARGING,
    CONF_ENABLE_FREE_WINDOW,
    CONF_ENABLE_HVAC_LOAD_SHEDDING,
    CONF_ENABLE_MORNING_BATTERY_BOOST,
    CONF_EVENING_CURRENT_RESET_TIME,
    CONF_EV_PLUG_SENSOR,
    CONF_EV_SOC_SENSOR,
    CONF_FREE_WINDOW_AUTO_CHARGE,
    CONF_FREE_WINDOW_END,
    CONF_FREE_WINDOW_MAX_EV_SOC,
    CONF_FREE_WINDOW_START,
    CONF_GRID_INVERT_SIGN,
    CONF_GRID_POWER_SENSOR,
    CONF_GRID_VOLTAGE,
    CONF_HIGH_SOLAR_MAX_LOAD_KW,
    CONF_HIGH_SOLAR_POWER_KW,
    CONF_HOME_BATTERY_SOC_SENSOR,
    CONF_HOME_SOC_HYSTERESIS,
    CONF_HVAC_BLOCKING_MODES,
    CONF_HVAC_ENTITIES,
    CONF_HVAC_GUARD_END,
    CONF_HVAC_GUARD_START,
    CONF_MAX_CHARGING_CURRENT,
    CONF_MAX_HOUSE_LOAD_KW,
    CONF_MIN_CHARGING_CURRENT,
    CONF_MIN_SOLAR_POWER_KW,
    CONF_MORNING_BOOST_MIN_HOME_SOC,
    CONF_MORNING_BOOST_START,
    CONF_MORNING_MIN_HOME_SOC,
    CONF_MORNING_SOLAR_END,
    CONF_MORNING_SOLAR_START,
    CONF_NOTIFY_SERVICE,
    CONF_PEAK_CUTOFF_START,
    CONF_PHASES,
    CONF_PV_POWER_SENSOR,
    CONF_SOLAR_MAX_CURRENT,
    CONF_START_DELAY_SECONDS,
    CONF_STOP_DELAY_SECONDS,
    CONF_STOP_HOUSE_LOAD_KW,
    ChargerControlType,
    ChargingMode,
    CurrentControlMode,
    DEFAULT_AFTERNOON_MAX_EV_SOC,
    DEFAULT_AFTERNOON_MIN_HOME_SOC,
    DEFAULT_AFTERNOON_SOLAR_END,
    DEFAULT_AFTERNOON_SOLAR_START,
    DEFAULT_AUTOMATION_ENABLED,
    DEFAULT_CHARGER_CHARGING_STATES,
    DEFAULT_CHARGER_CONTROL_TYPE,
    DEFAULT_CHARGER_READY_STATES,
    DEFAULT_CHARGER_SELECT_START_OPTION,
    DEFAULT_CHARGER_SELECT_STOP_OPTION,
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
    DEFAULT_GRID_INVERT_SIGN,
    DEFAULT_GRID_VOLTAGE,
    DEFAULT_HIGH_SOLAR_MAX_LOAD_KW,
    DEFAULT_HIGH_SOLAR_POWER_KW,
    DEFAULT_HOME_SOC_HYSTERESIS,
    DEFAULT_HVAC_BLOCKING_MODES,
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
    DEFAULT_SCAN_INTERVAL_SECONDS,
    DEFAULT_SOLAR_MAX_CURRENT,
    DEFAULT_START_DELAY_SECONDS,
    DEFAULT_STOP_DELAY_SECONDS,
    DEFAULT_STOP_HOUSE_LOAD_KW,
    DOMAIN,
    StrategyMode,
)
from .engine import SmartEvEngine
from .models import EvConfig, EvDecision, EvSnapshot, parse_hhmm

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1
COMMAND_DEBOUNCE_SECONDS = 15

_PLUGGED_TRUE_STATES = {"on", "true", "1", "plugged", "plugged_in", "connected", "charging"}
_PLUGGED_FALSE_STATES = {"off", "false", "0", "unplugged", "disconnected", "not_connected"}


def _parse_csv_states(raw: str | list[str] | None, fallback: str) -> set[str]:
    """Normalize a comma-separated string or list of state names into lowercase set."""
    if isinstance(raw, list):
        items = raw
    else:
        items = str(raw if raw is not None else fallback).split(",")
    return {item.strip().lower() for item in items if item and item.strip()}


class SmartEvCoordinator(DataUpdateCoordinator[EvDecision]):
    """Coordinator that collects normalized sensors, runs SmartEvEngine, and dispatches commands."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL_SECONDS),
        )
        self.entry = entry
        self.engine = SmartEvEngine()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}_{entry.entry_id}_state"
        )

        # Persisted runtime state
        self.cached_ev_soc: float | None = None
        self.cached_ev_soc_updated_at: datetime | None = None
        self.override_until: datetime | None = None

        # Transient dispatch tracking
        self._just_plugged_in: bool = False
        self._last_dispatch_charging: bool | None = None
        self._last_dispatch_at: datetime | None = None
        self.last_action: str = "Initialized"
        self.last_actions: list[str] = []
        self.action_history: list[dict[str, Any]] = []
        self.last_action_at: datetime | None = None
        self._unsub_listeners: list[CALLBACK_TYPE] = []

    # ------------------------------------------------------------------
    # Hardware configuration helpers
    # ------------------------------------------------------------------
    def _cfg(self, key: str, default: Any = None) -> Any:
        """Read from options first, then entry data, then default."""
        if key in self.entry.options:
            return self.entry.options[key]
        if key in self.entry.data:
            return self.entry.data[key]
        return default

    @property
    def dry_run(self) -> bool:
        return bool(self._cfg(CONF_DRY_RUN, DEFAULT_DRY_RUN))

    @property
    def automation_enabled(self) -> bool:
        return bool(self._cfg(CONF_AUTOMATION_ENABLED, DEFAULT_AUTOMATION_ENABLED))

    @property
    def has_solar(self) -> bool:
        return bool(self._cfg(CONF_PV_POWER_SENSOR))

    @property
    def has_home_battery(self) -> bool:
        return bool(self._cfg(CONF_HOME_BATTERY_SOC_SENSOR))

    @property
    def has_ev_soc(self) -> bool:
        return bool(self._cfg(CONF_EV_SOC_SENSOR))

    @property
    def has_charger_current(self) -> bool:
        return bool(self._cfg(CONF_CHARGER_CURRENT_ENTITY))

    @property
    def has_hvac(self) -> bool:
        return bool(self._cfg(CONF_HVAC_ENTITIES))

    def build_config(self) -> EvConfig:
        """Construct EvConfig from ConfigEntry data + options."""
        try:
            charging_mode = ChargingMode(
                str(self._cfg(CONF_CHARGING_MODE, DEFAULT_CHARGING_MODE))
            )
        except ValueError:
            charging_mode = DEFAULT_CHARGING_MODE

        try:
            current_mode = CurrentControlMode(
                str(self._cfg(CONF_CURRENT_CONTROL_MODE, DEFAULT_CURRENT_CONTROL_MODE))
            )
        except ValueError:
            current_mode = DEFAULT_CURRENT_CONTROL_MODE

        return EvConfig(
            automation_enabled=bool(
                self._cfg(CONF_AUTOMATION_ENABLED, DEFAULT_AUTOMATION_ENABLED)
            ),
            dry_run=bool(self._cfg(CONF_DRY_RUN, DEFAULT_DRY_RUN)),
            has_solar=self.has_solar,
            charging_mode=charging_mode,
            current_control_mode=current_mode,
            enable_free_window=bool(
                self._cfg(CONF_ENABLE_FREE_WINDOW, DEFAULT_ENABLE_FREE_WINDOW)
            ),
            free_window_auto_charge=bool(
                self._cfg(CONF_FREE_WINDOW_AUTO_CHARGE, DEFAULT_FREE_WINDOW_AUTO_CHARGE)
            ),
            enable_emergency_charging=bool(
                self._cfg(
                    CONF_ENABLE_EMERGENCY_CHARGING, DEFAULT_ENABLE_EMERGENCY_CHARGING
                )
            ),
            enable_hvac_load_shedding=bool(
                self._cfg(
                    CONF_ENABLE_HVAC_LOAD_SHEDDING, DEFAULT_ENABLE_HVAC_LOAD_SHEDDING
                )
            ),
            enable_morning_battery_boost=bool(
                self._cfg(
                    CONF_ENABLE_MORNING_BATTERY_BOOST,
                    DEFAULT_ENABLE_MORNING_BATTERY_BOOST,
                )
            ),
            phases=int(self._cfg(CONF_PHASES, DEFAULT_PHASES)),
            grid_voltage=int(self._cfg(CONF_GRID_VOLTAGE, DEFAULT_GRID_VOLTAGE)),
            consumed_includes_ev_load=bool(
                self._cfg(
                    CONF_CONSUMED_INCLUDES_EV_LOAD, DEFAULT_CONSUMED_INCLUDES_EV_LOAD
                )
            ),
            morning_solar_start=parse_hhmm(
                self._cfg(CONF_MORNING_SOLAR_START, DEFAULT_MORNING_SOLAR_START),
                DEFAULT_MORNING_SOLAR_START,
            ),
            morning_solar_end=parse_hhmm(
                self._cfg(CONF_MORNING_SOLAR_END, DEFAULT_MORNING_SOLAR_END),
                DEFAULT_MORNING_SOLAR_END,
            ),
            morning_boost_start=parse_hhmm(
                self._cfg(CONF_MORNING_BOOST_START, DEFAULT_MORNING_BOOST_START),
                DEFAULT_MORNING_BOOST_START,
            ),
            free_window_start=parse_hhmm(
                self._cfg(CONF_FREE_WINDOW_START, DEFAULT_FREE_WINDOW_START),
                DEFAULT_FREE_WINDOW_START,
            ),
            free_window_end=parse_hhmm(
                self._cfg(CONF_FREE_WINDOW_END, DEFAULT_FREE_WINDOW_END),
                DEFAULT_FREE_WINDOW_END,
            ),
            afternoon_solar_start=parse_hhmm(
                self._cfg(CONF_AFTERNOON_SOLAR_START, DEFAULT_AFTERNOON_SOLAR_START),
                DEFAULT_AFTERNOON_SOLAR_START,
            ),
            afternoon_solar_end=parse_hhmm(
                self._cfg(CONF_AFTERNOON_SOLAR_END, DEFAULT_AFTERNOON_SOLAR_END),
                DEFAULT_AFTERNOON_SOLAR_END,
            ),
            peak_cutoff_start=parse_hhmm(
                self._cfg(CONF_PEAK_CUTOFF_START, DEFAULT_PEAK_CUTOFF_START),
                DEFAULT_PEAK_CUTOFF_START,
            ),
            evening_current_reset_time=parse_hhmm(
                self._cfg(
                    CONF_EVENING_CURRENT_RESET_TIME, DEFAULT_EVENING_CURRENT_RESET_TIME
                ),
                DEFAULT_EVENING_CURRENT_RESET_TIME,
            ),
            emergency_start=parse_hhmm(
                self._cfg(CONF_EMERGENCY_START, DEFAULT_EMERGENCY_START),
                DEFAULT_EMERGENCY_START,
            ),
            emergency_end=parse_hhmm(
                self._cfg(CONF_EMERGENCY_END, DEFAULT_EMERGENCY_END),
                DEFAULT_EMERGENCY_END,
            ),
            hvac_guard_start=parse_hhmm(
                self._cfg(CONF_HVAC_GUARD_START, DEFAULT_HVAC_GUARD_START),
                DEFAULT_HVAC_GUARD_START,
            ),
            hvac_guard_end=parse_hhmm(
                self._cfg(CONF_HVAC_GUARD_END, DEFAULT_HVAC_GUARD_END),
                DEFAULT_HVAC_GUARD_END,
            ),
            min_solar_power_kw=float(
                self._cfg(CONF_MIN_SOLAR_POWER_KW, DEFAULT_MIN_SOLAR_POWER_KW)
            ),
            high_solar_power_kw=float(
                self._cfg(CONF_HIGH_SOLAR_POWER_KW, DEFAULT_HIGH_SOLAR_POWER_KW)
            ),
            max_house_load_kw=float(
                self._cfg(CONF_MAX_HOUSE_LOAD_KW, DEFAULT_MAX_HOUSE_LOAD_KW)
            ),
            stop_house_load_kw=float(
                self._cfg(CONF_STOP_HOUSE_LOAD_KW, DEFAULT_STOP_HOUSE_LOAD_KW)
            ),
            high_solar_max_load_kw=float(
                self._cfg(CONF_HIGH_SOLAR_MAX_LOAD_KW, DEFAULT_HIGH_SOLAR_MAX_LOAD_KW)
            ),
            morning_min_home_soc=float(
                self._cfg(CONF_MORNING_MIN_HOME_SOC, DEFAULT_MORNING_MIN_HOME_SOC)
            ),
            morning_boost_min_home_soc=float(
                self._cfg(
                    CONF_MORNING_BOOST_MIN_HOME_SOC, DEFAULT_MORNING_BOOST_MIN_HOME_SOC
                )
            ),
            afternoon_min_home_soc=float(
                self._cfg(CONF_AFTERNOON_MIN_HOME_SOC, DEFAULT_AFTERNOON_MIN_HOME_SOC)
            ),
            home_soc_hysteresis=float(
                self._cfg(CONF_HOME_SOC_HYSTERESIS, DEFAULT_HOME_SOC_HYSTERESIS)
            ),
            afternoon_max_ev_soc=float(
                self._cfg(CONF_AFTERNOON_MAX_EV_SOC, DEFAULT_AFTERNOON_MAX_EV_SOC)
            ),
            free_window_max_ev_soc=float(
                self._cfg(CONF_FREE_WINDOW_MAX_EV_SOC, DEFAULT_FREE_WINDOW_MAX_EV_SOC)
            ),
            emergency_min_ev_soc=float(
                self._cfg(CONF_EMERGENCY_MIN_EV_SOC, DEFAULT_EMERGENCY_MIN_EV_SOC)
            ),
            min_charging_current=int(
                self._cfg(CONF_MIN_CHARGING_CURRENT, DEFAULT_MIN_CHARGING_CURRENT)
            ),
            solar_max_current=int(
                self._cfg(CONF_SOLAR_MAX_CURRENT, DEFAULT_SOLAR_MAX_CURRENT)
            ),
            max_charging_current=int(
                self._cfg(CONF_MAX_CHARGING_CURRENT, DEFAULT_MAX_CHARGING_CURRENT)
            ),
            start_delay_seconds=int(
                self._cfg(CONF_START_DELAY_SECONDS, DEFAULT_START_DELAY_SECONDS)
            ),
            stop_delay_seconds=int(
                self._cfg(CONF_STOP_DELAY_SECONDS, DEFAULT_STOP_DELAY_SECONDS)
            ),
            current_update_cooldown_seconds=int(
                self._cfg(
                    CONF_CURRENT_UPDATE_COOLDOWN_SECONDS,
                    DEFAULT_CURRENT_UPDATE_COOLDOWN_SECONDS,
                )
            ),
        )

    # ------------------------------------------------------------------
    # Lifecycle, persistence, and real-time listeners
    # ------------------------------------------------------------------
    async def async_load_persisted_state(self) -> None:
        """Load persisted EV SOC cache and override timestamp from HA storage."""
        stored = await self._store.async_load()
        if not isinstance(stored, dict):
            return

        soc = stored.get("cached_ev_soc")
        if isinstance(soc, (int, float)) and 0 < float(soc) <= 100:
            self.cached_ev_soc = float(soc)

        soc_ts = stored.get("cached_ev_soc_updated_at")
        if isinstance(soc_ts, str):
            self.cached_ev_soc_updated_at = dt_util.parse_datetime(soc_ts)

        override_ts = stored.get("override_until")
        if isinstance(override_ts, str):
            parsed = dt_util.parse_datetime(override_ts)
            if parsed is not None and parsed > dt_util.now():
                self.override_until = parsed

        if isinstance(stored.get("emergency_session_active"), bool):
            self.engine.state.emergency_session_active = stored[
                "emergency_session_active"
            ]

    async def _async_save_persisted_state(self) -> None:
        """Persist cached EV SOC, override timer, and emergency session state."""
        await self._store.async_save(
            {
                "cached_ev_soc": self.cached_ev_soc,
                "cached_ev_soc_updated_at": (
                    self.cached_ev_soc_updated_at.isoformat()
                    if self.cached_ev_soc_updated_at
                    else None
                ),
                "override_until": (
                    self.override_until.isoformat() if self.override_until else None
                ),
                "emergency_session_active": self.engine.state.emergency_session_active,
            }
        )

    def async_setup_listeners(self) -> None:
        """Attach real-time state listeners for immediate HVAC shedding and EV plug-in."""
        self.async_remove_listeners()

        hvac_entities = list(self._cfg(CONF_HVAC_ENTITIES) or [])
        if hvac_entities:
            self._unsub_listeners.append(
                async_track_state_change_event(
                    self.hass, hvac_entities, self._handle_hvac_state_change
                )
            )

        charger_state_entity = self._cfg(CONF_CHARGER_STATE_SENSOR)
        if charger_state_entity:
            self._unsub_listeners.append(
                async_track_state_change_event(
                    self.hass, [charger_state_entity], self._handle_charger_state_change
                )
            )

        ev_plug_entity = self._cfg(CONF_EV_PLUG_SENSOR)
        if ev_plug_entity:
            self._unsub_listeners.append(
                async_track_state_change_event(
                    self.hass, [ev_plug_entity], self._handle_ev_plug_change
                )
            )

        ev_soc_entity = self._cfg(CONF_EV_SOC_SENSOR)
        if ev_soc_entity:
            self._unsub_listeners.append(
                async_track_state_change_event(
                    self.hass, [ev_soc_entity], self._handle_ev_soc_change
                )
            )

    def async_remove_listeners(self) -> None:
        """Detach all real-time state listeners."""
        for unsub in self._unsub_listeners:
            unsub()
        self._unsub_listeners.clear()

    @callback
    def _handle_hvac_state_change(self, event: Event) -> None:
        """Trigger immediate re-evaluation when HVAC mode changes."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        blocking = _parse_csv_states(
            self._cfg(CONF_HVAC_BLOCKING_MODES), DEFAULT_HVAC_BLOCKING_MODES
        )
        if str(new_state.state).lower() in blocking:
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _handle_charger_state_change(self, event: Event) -> None:
        """Trigger immediate evaluation when charger enters a ready/reserving state."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        ready_states = _parse_csv_states(
            self._cfg(CONF_CHARGER_READY_STATES), DEFAULT_CHARGER_READY_STATES
        )
        if str(new_state.state).lower() in ready_states:
            self._just_plugged_in = True
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _handle_ev_plug_change(self, event: Event) -> None:
        """Trigger immediate evaluation when EV is plugged in."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        if str(new_state.state).lower() in _PLUGGED_TRUE_STATES:
            self._just_plugged_in = True
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _handle_ev_soc_change(self, event: Event) -> None:
        """Update cached EV SOC as soon as the vehicle reports a valid reading."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        val = self._parse_float_state(new_state.state)
        if val is not None and 0 < val <= 100:
            if self.cached_ev_soc != val:
                self.cached_ev_soc = val
                self.cached_ev_soc_updated_at = dt_util.now()
                self.hass.async_create_task(self._async_save_persisted_state())

    # ------------------------------------------------------------------
    # Option & service mutations
    # ------------------------------------------------------------------
    async def async_set_option(self, key: str, value: Any) -> None:
        """Update a single option on the config entry and re-evaluate immediately."""
        new_options = dict(self.entry.options)
        new_options[key] = value
        self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        await self.async_request_refresh()

    async def async_set_temporary_override(self, minutes: int) -> None:
        """Pause automated control for N minutes (0 clears the override)."""
        if minutes <= 0:
            self.override_until = None
            self.last_action = "Temporary override cleared"
        else:
            self.override_until = dt_util.now() + timedelta(minutes=minutes)
            self.last_action = f"Temporary override set for {minutes} min"
        self.last_action_at = dt_util.now()
        await self._async_save_persisted_state()
        await self.async_request_refresh()

    async def async_reset_cached_ev_soc(self, soc: float | None = None) -> None:
        """Clear or manually set the persisted EV SOC cache."""
        if soc is None:
            self.cached_ev_soc = None
            self.cached_ev_soc_updated_at = None
            self.last_action = "Cached EV SOC cleared"
        else:
            self.cached_ev_soc = max(0.0, min(100.0, float(soc)))
            self.cached_ev_soc_updated_at = dt_util.now()
            self.last_action = f"Cached EV SOC set to {self.cached_ev_soc:.0f}%"
        self.last_action_at = dt_util.now()
        await self._async_save_persisted_state()
        await self.async_request_refresh()

    # ------------------------------------------------------------------
    # Core update loop
    # ------------------------------------------------------------------
    async def _async_update_data(self) -> EvDecision:
        """Collect normalized sensor readings, evaluate engine, and dispatch actions."""
        now = dt_util.now()
        config = self.build_config()

        prev_emergency = self.engine.state.emergency_session_active
        prev_cached_soc = self.cached_ev_soc

        snapshot = self._collect_snapshot(now)
        # Consume one-shot plug-in flag after building snapshot
        self._just_plugged_in = False

        decision = self.engine.evaluate(snapshot, config)
        await self._async_dispatch(now, snapshot, config, decision)

        # Persist if cached EV SOC or emergency session state changed
        if (
            self.cached_ev_soc != prev_cached_soc
            or self.engine.state.emergency_session_active != prev_emergency
        ):
            await self._async_save_persisted_state()

        return decision

    def _collect_snapshot(self, now: datetime) -> EvSnapshot:
        """Read and unit-normalize all configured Home Assistant entities."""
        pv_kw = self._read_power_kw(self._cfg(CONF_PV_POWER_SENSOR))
        consumed_kw = self._read_power_kw(self._cfg(CONF_CONSUMED_POWER_SENSOR))
        grid_kw = self._read_power_kw(self._cfg(CONF_GRID_POWER_SENSOR))
        if grid_kw is not None and bool(
            self._cfg(CONF_GRID_INVERT_SIGN, DEFAULT_GRID_INVERT_SIGN)
        ):
            grid_kw = -grid_kw

        home_battery_soc = self._read_float(self._cfg(CONF_HOME_BATTERY_SOC_SENSOR))
        charger_current_a = self._read_float(self._cfg(CONF_CHARGER_CURRENT_ENTITY))
        charger_power_kw = self._read_power_kw(self._cfg(CONF_CHARGER_POWER_SENSOR))

        # Charger state
        charger_state_raw: str | None = None
        charger_is_charging = False
        charger_is_ready = True

        charger_state_entity = self._cfg(CONF_CHARGER_STATE_SENSOR)
        if charger_state_entity:
            st = self.hass.states.get(charger_state_entity)
            if st is not None and st.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                charger_state_raw = str(st.state)
                state_lc = charger_state_raw.lower()
                charging_states = _parse_csv_states(
                    self._cfg(CONF_CHARGER_CHARGING_STATES),
                    DEFAULT_CHARGER_CHARGING_STATES,
                )
                ready_states = _parse_csv_states(
                    self._cfg(CONF_CHARGER_READY_STATES),
                    DEFAULT_CHARGER_READY_STATES,
                )
                charger_is_charging = state_lc in charging_states
                charger_is_ready = charger_is_charging or (state_lc in ready_states)
        else:
            # Fallback: inspect switch state if switch-controlled, else last dispatched state
            control_type = self._cfg(
                CONF_CHARGER_CONTROL_TYPE, DEFAULT_CHARGER_CONTROL_TYPE
            )
            if control_type == ChargerControlType.SWITCH and self._cfg(
                CONF_CHARGER_SWITCH
            ):
                sw = self.hass.states.get(self._cfg(CONF_CHARGER_SWITCH))
                if sw is not None:
                    charger_state_raw = sw.state
                    charger_is_charging = sw.state == STATE_ON
            elif charger_power_kw is not None:
                charger_is_charging = charger_power_kw > 0.5
            elif self._last_dispatch_charging is not None:
                charger_is_charging = self._last_dispatch_charging

        # EV live SOC + persistent caching
        ev_soc_live = self._read_float(self._cfg(CONF_EV_SOC_SENSOR))
        if ev_soc_live is not None and 0 < ev_soc_live <= 100:
            self.cached_ev_soc = ev_soc_live
            self.cached_ev_soc_updated_at = now

        ev_plugged_in = self._read_ev_plug(self._cfg(CONF_EV_PLUG_SENSOR))

        # HVAC conflict inspection
        blocking_modes = _parse_csv_states(
            self._cfg(CONF_HVAC_BLOCKING_MODES), DEFAULT_HVAC_BLOCKING_MODES
        )
        hvac_active_modes: dict[str, str] = {}
        hvac_blocking_active = False
        hvac_cooling_active = False

        for entity_id in self._cfg(CONF_HVAC_ENTITIES) or []:
            st = self.hass.states.get(entity_id)
            if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                continue
            mode_lc = str(st.state).lower()
            hvac_active_modes[entity_id] = mode_lc
            if mode_lc in blocking_modes:
                hvac_blocking_active = True
            if mode_lc == "cool":
                hvac_cooling_active = True

        return EvSnapshot(
            now=now,
            pv_power_kw=pv_kw,
            consumed_power_kw=consumed_kw,
            grid_power_kw=grid_kw,
            home_battery_soc=home_battery_soc,
            charger_is_charging=charger_is_charging,
            charger_is_ready=charger_is_ready,
            charger_state_raw=charger_state_raw,
            charger_current_a=charger_current_a,
            charger_power_kw=charger_power_kw,
            just_plugged_in=self._just_plugged_in,
            ev_soc_live=ev_soc_live,
            cached_ev_soc=self.cached_ev_soc,
            ev_plugged_in=ev_plugged_in,
            hvac_active_modes=hvac_active_modes,
            hvac_blocking_active=hvac_blocking_active,
            hvac_cooling_active=hvac_cooling_active,
            override_until=self.override_until,
        )

        # ------------------------------------------------------------------
        # Hardware command dispatch
        # ------------------------------------------------------------------
    def _record_action(self, now: datetime, action_text: str, dry_run: bool) -> None:
        """Record a live or dry-run action into the rolling history."""
        self.last_action = action_text
        self.last_action_at = now
        self.action_history.append(
            {
                "timestamp": now.isoformat(),
                "dry_run": dry_run,
                "action": action_text,
            }
        )
        if len(self.action_history) > 15:
            self.action_history = self.action_history[-15:]

    async def _async_dispatch(
        self,
        now: datetime,
        snapshot: EvSnapshot,
        config: EvConfig,
        decision: EvDecision,
    ) -> None:
        """Apply current setpoint, start/stop command, and notifications (or simulate in dry-run)."""
        tick_actions: list[str] = []

        force_current = decision.strategy in (
            StrategyMode.FREE_WINDOW_CHARGING,
            StrategyMode.FREE_WINDOW_STANDBY,
            StrategyMode.EMERGENCY_CHARGING,
            StrategyMode.MANUAL_BOOST,
            StrategyMode.PEAK_CUTOFF,
        )

        # 1. Output current adjustment (apply before starting so charger ramps cleanly)
        if self.has_charger_current and self.engine.should_apply_current_change(
            now,
            decision.target_current_a,
            snapshot.charger_current_a,
            config,
            force=force_current,
        ):
            assert decision.target_current_a is not None
            action_msg = await self._async_apply_current(
                now, decision.target_current_a, config.dry_run
            )
            if action_msg:
                tick_actions.append(action_msg)

        # 2. Start / Stop charging dispatch
        if decision.desired_charging is not None:
            needs_change = decision.desired_charging != snapshot.charger_is_charging
            # Prevent double-pressing buttons while Modbus/API state is still catching up
            recently_dispatched_same = (
                self._last_dispatch_charging == decision.desired_charging
                and self._last_dispatch_at is not None
                and (now - self._last_dispatch_at).total_seconds()
                < COMMAND_DEBOUNCE_SECONDS
            )
            if needs_change and not recently_dispatched_same:
                action_msg = await self._async_apply_charging_state(
                    now, decision.desired_charging, config.dry_run
                )
                if action_msg:
                    tick_actions.append(action_msg)

        # 3. Optional notifications (e.g., emergency EV charging start/stop)
        if decision.notify_event and decision.notify_message:
            action_msg = await self._async_send_notification(
                decision.notify_message, config.dry_run
            )
            if action_msg:
                tick_actions.append(action_msg)

        if tick_actions:
            self.last_actions = tick_actions
            self._record_action(now, " | ".join(tick_actions), config.dry_run)

    async def _async_apply_current(
        self, now: datetime, target_amps: int, dry_run: bool
    ) -> str | None:
        """Set the charger output current number entity."""
        entity_id = self._cfg(CONF_CHARGER_CURRENT_ENTITY)
        if not entity_id:
            return None

        if dry_run:
            msg = f"[DRY RUN] Would set {entity_id} to {target_amps} A"
            self.engine.record_current_change(now, target_amps)
            _LOGGER.info(msg)
            return msg

        await self.hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": target_amps},
            blocking=True,
        )
        self.engine.record_current_change(now, target_amps)
        msg = f"Set charger current to {target_amps} A"
        _LOGGER.info("Smart EV: %s (%s)", msg, entity_id)
        return msg

    async def _async_apply_charging_state(
        self, now: datetime, should_charge: bool, dry_run: bool
    ) -> str | None:
        """Start or stop charging using the configured charger control adapter."""
        control_type = str(
            self._cfg(CONF_CHARGER_CONTROL_TYPE, DEFAULT_CHARGER_CONTROL_TYPE)
        )
        verb = "Start" if should_charge else "Stop"

        domain: str | None = None
        service: str | None = None
        service_data: dict[str, Any] = {}

        if control_type == ChargerControlType.START_STOP_BUTTONS:
            btn = self._cfg(
                CONF_CHARGER_START_BUTTON if should_charge else CONF_CHARGER_STOP_BUTTON
            )
            if btn:
                domain = "button"
                service = "press"
                service_data = {"entity_id": btn}
        elif control_type == ChargerControlType.SWITCH:
            sw = self._cfg(CONF_CHARGER_SWITCH)
            if sw:
                domain = "switch"
                service = "turn_on" if should_charge else "turn_off"
                service_data = {"entity_id": sw}
        elif control_type == ChargerControlType.SELECT:
            sel = self._cfg(CONF_CHARGER_SELECT)
            option = self._cfg(
                CONF_CHARGER_SELECT_START_OPTION
                if should_charge
                else CONF_CHARGER_SELECT_STOP_OPTION,
                DEFAULT_CHARGER_SELECT_START_OPTION
                if should_charge
                else DEFAULT_CHARGER_SELECT_STOP_OPTION,
            )
            if sel and option:
                domain = "select"
                service = "select_option"
                service_data = {"entity_id": sel, "option": option}

        if not domain or not service:
            _LOGGER.warning(
                "Smart EV: Cannot %s charging — control entity not configured for type '%s'",
                verb.lower(),
                control_type,
            )
            return None

        if dry_run:
            msg = (
                f"[DRY RUN] Would {verb.lower()} charging via {domain}.{service} "
                f"({service_data.get('entity_id')})"
            )
            self._last_dispatch_charging = should_charge
            self._last_dispatch_at = now
            _LOGGER.info(msg)
            return msg

        await self.hass.services.async_call(
            domain, service, service_data, blocking=True
        )
        self._last_dispatch_charging = should_charge
        self._last_dispatch_at = now
        msg = f"{verb} charging dispatched ({service_data.get('entity_id')})"
        _LOGGER.info("Smart EV: %s", msg)
        return msg

    async def _async_send_notification(self, message: str, dry_run: bool) -> str | None:
        """Send an optional notification via any <domain>.<service> accepting message."""
        raw_service = self._cfg(CONF_NOTIFY_SERVICE)
        if not raw_service or "." not in str(raw_service):
            return None

        domain, service = str(raw_service).strip().split(".", 1)
        if dry_run:
            msg = f"[DRY RUN] Would notify {domain}.{service}: {message}"
            _LOGGER.info(msg)
            return msg

        try:
            await self.hass.services.async_call(
                domain, service, {"message": message}, blocking=False
            )
            return f"Notified {domain}.{service}"
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "Smart EV: Failed to send notification via %s.%s", domain, service
            )
            return None

    # ------------------------------------------------------------------
    # Sensor parsing & unit normalization
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_float_state(raw_state: Any) -> float | None:
        if raw_state in (None, "", STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        try:
            return float(raw_state)
        except (TypeError, ValueError):
            return None

    def _read_float(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None:
            return None
        return self._parse_float_state(st.state)

    def _read_power_kw(self, entity_id: str | None) -> float | None:
        """Read a power sensor and normalize W / kW / MW to kW."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None:
            return None
        val = self._parse_float_state(st.state)
        if val is None:
            return None

        unit = str(st.attributes.get("unit_of_measurement", "kW")).strip().lower()
        if unit == "w":
            return round(val / 1000.0, 3)
        if unit == "mw":
            return round(val * 1000.0, 3)
        # Default / kW
        return round(val, 3)

    def _read_ev_plug(self, entity_id: str | None) -> bool | None:
        """Read an optional EV plug binary_sensor or sensor."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        val = str(st.state).strip().lower()
        if val in _PLUGGED_TRUE_STATES or val == STATE_ON:
            return True
        if val in _PLUGGED_FALSE_STATES or val == STATE_OFF:
            return False
        return None
