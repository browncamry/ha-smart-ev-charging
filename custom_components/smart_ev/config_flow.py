"""Multi-step Config flow, Reconfigure flow, and Options flow for Smart EV Charger Optimizer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    CONF_AFTERNOON_SOLAR_END,
    CONF_AFTERNOON_SOLAR_START,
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
    CONF_CONSUMED_INCLUDES_EV_LOAD,
    CONF_CONSUMED_POWER_SENSOR,
    CONF_CURRENT_UPDATE_COOLDOWN_SECONDS,
    CONF_DRY_RUN,
    CONF_EMERGENCY_END,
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
    CONF_MORNING_BOOST_MIN_HOME_SOC,
    CONF_MORNING_BOOST_START,
    CONF_MORNING_SOLAR_END,
    CONF_MORNING_SOLAR_START,
    CONF_NOTIFY_SERVICE,
    CONF_PEAK_CUTOFF_START,
    CONF_PHASES,
    CONF_PV_POWER_SENSOR,
    CONF_START_DELAY_SECONDS,
    CONF_STOP_DELAY_SECONDS,
    CONF_STOP_HOUSE_LOAD_KW,
    ChargerControlType,
    DEFAULT_AFTERNOON_SOLAR_END,
    DEFAULT_AFTERNOON_SOLAR_START,
    DEFAULT_CHARGER_CHARGING_STATES,
    DEFAULT_CHARGER_CONTROL_TYPE,
    DEFAULT_CHARGER_READY_STATES,
    DEFAULT_CHARGER_SELECT_START_OPTION,
    DEFAULT_CHARGER_SELECT_STOP_OPTION,
    DEFAULT_CONSUMED_INCLUDES_EV_LOAD,
    DEFAULT_CURRENT_UPDATE_COOLDOWN_SECONDS,
    DEFAULT_DRY_RUN,
    DEFAULT_EMERGENCY_END,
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
    DEFAULT_MORNING_BOOST_MIN_HOME_SOC,
    DEFAULT_MORNING_BOOST_START,
    DEFAULT_MORNING_SOLAR_END,
    DEFAULT_MORNING_SOLAR_START,
    DEFAULT_PEAK_CUTOFF_START,
    DEFAULT_PHASES,
    DEFAULT_START_DELAY_SECONDS,
    DEFAULT_STOP_DELAY_SECONDS,
    DEFAULT_STOP_HOUSE_LOAD_KW,
    DOMAIN,
    NAME,
)


def _time_selector() -> selector.TimeSelector:
    return selector.TimeSelector()


def _time_default(raw: Any, fallback: str) -> str:
    """Normalize HH:MM into HH:MM:SS for Home Assistant TimeSelector."""
    val = str(raw or fallback).strip()
    if len(val) == 5 and val.count(":") == 1:
        return f"{val}:00"
    return val


def _entity_selector(
    domain: str | list[str],
    multiple: bool = False,
    device_class: str | None = None,
) -> selector.EntitySelector:
    kwargs: dict[str, Any] = {"domain": domain, "multiple": multiple}
    if device_class is not None:
        kwargs["device_class"] = device_class
    return selector.EntitySelector(selector.EntitySelectorConfig(**kwargs))


def _opt_entity(
    key: str,
    defaults: dict[str, Any],
) -> Any:
    """Create a vol.Optional key with suggested_value if previously configured."""
    current = defaults.get(key)
    if current:
        return vol.Optional(key, description={"suggested_value": current})
    return vol.Optional(key)


def _clean_optional_fields(data: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    """Ensure cleared optional keys are stored as None / empty list cleanly."""
    cleaned = dict(data)
    for key in keys:
        if key not in cleaned:
            cleaned[key] = None
    return cleaned


class SmartEvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a multi-step config and reconfigure flow for Smart EV Charger Optimizer."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._reconfigure_entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SmartEvOptionsFlowHandler(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1: Charger control pattern and electrical configuration."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_charger()

        return self.async_show_form(
            step_id="user",
            data_schema=self._build_step1_schema(self._data),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Allow users to swap charger, inverter, or EV sensors cleanly."""
        self._reconfigure_entry = self._get_reconfigure_entry()
        if not self._data:
            self._data = dict(self._reconfigure_entry.data)

        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_charger()

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._build_step1_schema(self._data),
        )

    async def async_step_charger(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2: Configure EV charger control and state entities."""
        control_type = str(
            self._data.get(CONF_CHARGER_CONTROL_TYPE, DEFAULT_CHARGER_CONTROL_TYPE)
        )
        errors: dict[str, str] = {}

        if user_input is not None:
            cleaned = _clean_optional_fields(
                user_input,
                [
                    CONF_CHARGER_STATE_SENSOR,
                    CONF_CHARGER_CURRENT_ENTITY,
                    CONF_CHARGER_POWER_SENSOR,
                ],
            )
            if control_type == ChargerControlType.START_STOP_BUTTONS:
                if not cleaned.get(CONF_CHARGER_START_BUTTON) or not cleaned.get(
                    CONF_CHARGER_STOP_BUTTON
                ):
                    errors["base"] = "missing_charger_controls"
            elif control_type == ChargerControlType.SWITCH:
                if not cleaned.get(CONF_CHARGER_SWITCH):
                    errors["base"] = "missing_charger_controls"
            elif control_type == ChargerControlType.SELECT:
                if not cleaned.get(CONF_CHARGER_SELECT):
                    errors["base"] = "missing_charger_controls"

            if not errors:
                self._data.update(cleaned)
                return await self.async_step_energy()

        schema_dict: dict[Any, Any] = {}
        if control_type == ChargerControlType.START_STOP_BUTTONS:
            schema_dict[
                vol.Required(
                    CONF_CHARGER_START_BUTTON,
                    default=self._data.get(CONF_CHARGER_START_BUTTON, vol.UNDEFINED),
                )
            ] = _entity_selector("button")
            schema_dict[
                vol.Required(
                    CONF_CHARGER_STOP_BUTTON,
                    default=self._data.get(CONF_CHARGER_STOP_BUTTON, vol.UNDEFINED),
                )
            ] = _entity_selector("button")
        elif control_type == ChargerControlType.SWITCH:
            schema_dict[
                vol.Required(
                    CONF_CHARGER_SWITCH,
                    default=self._data.get(CONF_CHARGER_SWITCH, vol.UNDEFINED),
                )
            ] = _entity_selector("switch")
        elif control_type == ChargerControlType.SELECT:
            schema_dict[
                vol.Required(
                    CONF_CHARGER_SELECT,
                    default=self._data.get(CONF_CHARGER_SELECT, vol.UNDEFINED),
                )
            ] = _entity_selector("select")
            schema_dict[
                vol.Required(
                    CONF_CHARGER_SELECT_START_OPTION,
                    default=self._data.get(
                        CONF_CHARGER_SELECT_START_OPTION,
                        DEFAULT_CHARGER_SELECT_START_OPTION,
                    ),
                )
            ] = str
            schema_dict[
                vol.Required(
                    CONF_CHARGER_SELECT_STOP_OPTION,
                    default=self._data.get(
                        CONF_CHARGER_SELECT_STOP_OPTION,
                        DEFAULT_CHARGER_SELECT_STOP_OPTION,
                    ),
                )
            ] = str

        schema_dict[_opt_entity(CONF_CHARGER_STATE_SENSOR, self._data)] = (
            _entity_selector(["sensor", "binary_sensor"])
        )
        schema_dict[
            vol.Optional(
                CONF_CHARGER_CHARGING_STATES,
                default=self._data.get(
                    CONF_CHARGER_CHARGING_STATES, DEFAULT_CHARGER_CHARGING_STATES
                ),
            )
        ] = str
        schema_dict[
            vol.Optional(
                CONF_CHARGER_READY_STATES,
                default=self._data.get(
                    CONF_CHARGER_READY_STATES, DEFAULT_CHARGER_READY_STATES
                ),
            )
        ] = str
        schema_dict[_opt_entity(CONF_CHARGER_CURRENT_ENTITY, self._data)] = (
            _entity_selector("number")
        )
        schema_dict[_opt_entity(CONF_CHARGER_POWER_SENSOR, self._data)] = (
            _entity_selector("sensor", device_class="power")
        )

        return self.async_show_form(
            step_id="charger",
            data_schema=vol.Schema(schema_dict),
            errors=errors,
        )

    async def async_step_energy(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 3: Configure solar PV, house consumption / grid, and home battery sensors."""
        if user_input is not None:
            cleaned = _clean_optional_fields(
                user_input,
                [
                    CONF_PV_POWER_SENSOR,
                    CONF_CONSUMED_POWER_SENSOR,
                    CONF_GRID_POWER_SENSOR,
                    CONF_HOME_BATTERY_SOC_SENSOR,
                ],
            )
            self._data.update(cleaned)
            return await self.async_step_extras()

        schema = vol.Schema(
            {
                _opt_entity(CONF_PV_POWER_SENSOR, self._data): _entity_selector(
                    "sensor", device_class="power"
                ),
                _opt_entity(CONF_CONSUMED_POWER_SENSOR, self._data): _entity_selector(
                    "sensor", device_class="power"
                ),
                _opt_entity(CONF_GRID_POWER_SENSOR, self._data): _entity_selector(
                    "sensor", device_class="power"
                ),
                vol.Optional(
                    CONF_GRID_INVERT_SIGN,
                    default=bool(
                        self._data.get(CONF_GRID_INVERT_SIGN, DEFAULT_GRID_INVERT_SIGN)
                    ),
                ): bool,
                _opt_entity(CONF_HOME_BATTERY_SOC_SENSOR, self._data): _entity_selector(
                    "sensor"
                ),
            }
        )

        return self.async_show_form(step_id="energy", data_schema=schema)

    async def async_step_extras(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 4: Configure optional EV telemetry, HVAC load-shedding, and notifications."""
        if user_input is not None:
            cleaned = _clean_optional_fields(
                user_input,
                [
                    CONF_EV_SOC_SENSOR,
                    CONF_EV_PLUG_SENSOR,
                    CONF_NOTIFY_SERVICE,
                ],
            )
            cleaned[CONF_HVAC_ENTITIES] = list(user_input.get(CONF_HVAC_ENTITIES) or [])
            dry_run = bool(cleaned.pop(CONF_DRY_RUN, DEFAULT_DRY_RUN))
            self._data.update(cleaned)

            if self._reconfigure_entry is not None:
                new_options = dict(self._reconfigure_entry.options)
                new_options[CONF_DRY_RUN] = dry_run
                return self.async_update_reload_and_abort(
                    self._reconfigure_entry,
                    data=self._data,
                    options=new_options,
                )

            return self.async_create_entry(
                title=NAME,
                data=self._data,
                options={CONF_DRY_RUN: dry_run},
            )

        dry_run_default = (
            bool(self._reconfigure_entry.options.get(CONF_DRY_RUN, DEFAULT_DRY_RUN))
            if self._reconfigure_entry is not None
            else DEFAULT_DRY_RUN
        )

        schema = vol.Schema(
            {
                _opt_entity(CONF_EV_SOC_SENSOR, self._data): _entity_selector("sensor"),
                _opt_entity(CONF_EV_PLUG_SENSOR, self._data): _entity_selector(
                    ["binary_sensor", "sensor"]
                ),
                vol.Optional(
                    CONF_HVAC_ENTITIES,
                    default=self._data.get(CONF_HVAC_ENTITIES, []),
                ): _entity_selector("climate", multiple=True),
                vol.Optional(
                    CONF_HVAC_BLOCKING_MODES,
                    default=self._data.get(
                        CONF_HVAC_BLOCKING_MODES, DEFAULT_HVAC_BLOCKING_MODES
                    ),
                ): str,
                vol.Optional(
                    CONF_NOTIFY_SERVICE,
                    default=self._data.get(CONF_NOTIFY_SERVICE) or "",
                ): str,
                vol.Required(
                    CONF_DRY_RUN,
                    default=dry_run_default,
                ): selector.BooleanSelector(),
            }
        )

        return self.async_show_form(step_id="extras", data_schema=schema)

    @staticmethod
    def _build_step1_schema(defaults: dict[str, Any]) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(
                    CONF_CHARGER_CONTROL_TYPE,
                    default=str(
                        defaults.get(
                            CONF_CHARGER_CONTROL_TYPE,
                            DEFAULT_CHARGER_CONTROL_TYPE.value,
                        )
                    ),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(
                                value=ChargerControlType.START_STOP_BUTTONS.value,
                                label="Start & Stop Buttons (Sigenergy AC Charger, etc.)",
                            ),
                            selector.SelectOptionDict(
                                value=ChargerControlType.SWITCH.value,
                                label="On/Off Switch (Wallbox, OCPP, Tesla, Easee, OpenEVSE)",
                            ),
                            selector.SelectOptionDict(
                                value=ChargerControlType.SELECT.value,
                                label="Mode Select (MyEnergi Zappi, etc.)",
                            ),
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_PHASES,
                    default=str(defaults.get(CONF_PHASES, DEFAULT_PHASES)),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value="1", label="Single-phase (1P)"),
                            selector.SelectOptionDict(value="3", label="Three-phase (3P)"),
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_GRID_VOLTAGE,
                    default=int(defaults.get(CONF_GRID_VOLTAGE, DEFAULT_GRID_VOLTAGE)),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=110, max=260, step=1, unit_of_measurement="V", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_CONSUMED_INCLUDES_EV_LOAD,
                    default=bool(
                        defaults.get(
                            CONF_CONSUMED_INCLUDES_EV_LOAD,
                            DEFAULT_CONSUMED_INCLUDES_EV_LOAD,
                        )
                    ),
                ): bool,
            }
        )


class SmartEvOptionsFlowHandler(OptionsFlow):
    """Options flow for tuning schedule windows, advanced thresholds, and debounce timers."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    def _opt(self, key: str, default: Any) -> Any:
        if key in self._entry.options:
            return self._entry.options[key]
        if key in self._entry.data:
            return self._entry.data[key]
        return default

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Edit schedule windows, feature toggles, and debounce timings."""
        if user_input is not None:
            merged = dict(self._entry.options)
            merged.update(user_input)
            return self.async_create_entry(title="", data=merged)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_DRY_RUN,
                    default=bool(self._opt(CONF_DRY_RUN, DEFAULT_DRY_RUN)),
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_ENABLE_FREE_WINDOW,
                    default=bool(
                        self._opt(CONF_ENABLE_FREE_WINDOW, DEFAULT_ENABLE_FREE_WINDOW)
                    ),
                ): bool,
                vol.Required(
                    CONF_FREE_WINDOW_AUTO_CHARGE,
                    default=bool(
                        self._opt(
                            CONF_FREE_WINDOW_AUTO_CHARGE, DEFAULT_FREE_WINDOW_AUTO_CHARGE
                        )
                    ),
                ): bool,
                vol.Required(
                    CONF_ENABLE_EMERGENCY_CHARGING,
                    default=bool(
                        self._opt(
                            CONF_ENABLE_EMERGENCY_CHARGING,
                            DEFAULT_ENABLE_EMERGENCY_CHARGING,
                        )
                    ),
                ): bool,
                vol.Required(
                    CONF_ENABLE_HVAC_LOAD_SHEDDING,
                    default=bool(
                        self._opt(
                            CONF_ENABLE_HVAC_LOAD_SHEDDING,
                            DEFAULT_ENABLE_HVAC_LOAD_SHEDDING,
                        )
                    ),
                ): bool,
                vol.Required(
                    CONF_ENABLE_MORNING_BATTERY_BOOST,
                    default=bool(
                        self._opt(
                            CONF_ENABLE_MORNING_BATTERY_BOOST,
                            DEFAULT_ENABLE_MORNING_BATTERY_BOOST,
                        )
                    ),
                ): bool,
                vol.Required(
                    CONF_MORNING_SOLAR_START,
                    default=_time_default(
                        self._opt(CONF_MORNING_SOLAR_START, DEFAULT_MORNING_SOLAR_START),
                        DEFAULT_MORNING_SOLAR_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_MORNING_SOLAR_END,
                    default=_time_default(
                        self._opt(CONF_MORNING_SOLAR_END, DEFAULT_MORNING_SOLAR_END),
                        DEFAULT_MORNING_SOLAR_END,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_MORNING_BOOST_START,
                    default=_time_default(
                        self._opt(CONF_MORNING_BOOST_START, DEFAULT_MORNING_BOOST_START),
                        DEFAULT_MORNING_BOOST_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_FREE_WINDOW_START,
                    default=_time_default(
                        self._opt(CONF_FREE_WINDOW_START, DEFAULT_FREE_WINDOW_START),
                        DEFAULT_FREE_WINDOW_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_FREE_WINDOW_END,
                    default=_time_default(
                        self._opt(CONF_FREE_WINDOW_END, DEFAULT_FREE_WINDOW_END),
                        DEFAULT_FREE_WINDOW_END,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_AFTERNOON_SOLAR_START,
                    default=_time_default(
                        self._opt(
                            CONF_AFTERNOON_SOLAR_START, DEFAULT_AFTERNOON_SOLAR_START
                        ),
                        DEFAULT_AFTERNOON_SOLAR_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_AFTERNOON_SOLAR_END,
                    default=_time_default(
                        self._opt(CONF_AFTERNOON_SOLAR_END, DEFAULT_AFTERNOON_SOLAR_END),
                        DEFAULT_AFTERNOON_SOLAR_END,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_PEAK_CUTOFF_START,
                    default=_time_default(
                        self._opt(CONF_PEAK_CUTOFF_START, DEFAULT_PEAK_CUTOFF_START),
                        DEFAULT_PEAK_CUTOFF_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_EVENING_CURRENT_RESET_TIME,
                    default=_time_default(
                        self._opt(
                            CONF_EVENING_CURRENT_RESET_TIME,
                            DEFAULT_EVENING_CURRENT_RESET_TIME,
                        ),
                        DEFAULT_EVENING_CURRENT_RESET_TIME,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_EMERGENCY_START,
                    default=_time_default(
                        self._opt(CONF_EMERGENCY_START, DEFAULT_EMERGENCY_START),
                        DEFAULT_EMERGENCY_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_EMERGENCY_END,
                    default=_time_default(
                        self._opt(CONF_EMERGENCY_END, DEFAULT_EMERGENCY_END),
                        DEFAULT_EMERGENCY_END,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_HVAC_GUARD_START,
                    default=_time_default(
                        self._opt(CONF_HVAC_GUARD_START, DEFAULT_HVAC_GUARD_START),
                        DEFAULT_HVAC_GUARD_START,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_HVAC_GUARD_END,
                    default=_time_default(
                        self._opt(CONF_HVAC_GUARD_END, DEFAULT_HVAC_GUARD_END),
                        DEFAULT_HVAC_GUARD_END,
                    ),
                ): _time_selector(),
                vol.Required(
                    CONF_HIGH_SOLAR_POWER_KW,
                    default=float(
                        self._opt(CONF_HIGH_SOLAR_POWER_KW, DEFAULT_HIGH_SOLAR_POWER_KW)
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1.0, max=30.0, step=0.5, unit_of_measurement="kW", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_STOP_HOUSE_LOAD_KW,
                    default=float(
                        self._opt(CONF_STOP_HOUSE_LOAD_KW, DEFAULT_STOP_HOUSE_LOAD_KW)
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1.0, max=25.0, step=0.5, unit_of_measurement="kW", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_HIGH_SOLAR_MAX_LOAD_KW,
                    default=float(
                        self._opt(
                            CONF_HIGH_SOLAR_MAX_LOAD_KW, DEFAULT_HIGH_SOLAR_MAX_LOAD_KW
                        )
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.5, max=15.0, step=0.1, unit_of_measurement="kW", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_MORNING_BOOST_MIN_HOME_SOC,
                    default=float(
                        self._opt(
                            CONF_MORNING_BOOST_MIN_HOME_SOC,
                            DEFAULT_MORNING_BOOST_MIN_HOME_SOC,
                        )
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=100, step=5, unit_of_measurement="%", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_HOME_SOC_HYSTERESIS,
                    default=float(
                        self._opt(CONF_HOME_SOC_HYSTERESIS, DEFAULT_HOME_SOC_HYSTERESIS)
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=25, step=1, unit_of_measurement="%", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_FREE_WINDOW_MAX_EV_SOC,
                    default=float(
                        self._opt(
                            CONF_FREE_WINDOW_MAX_EV_SOC, DEFAULT_FREE_WINDOW_MAX_EV_SOC
                        )
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=20, max=100, step=5, unit_of_measurement="%", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_START_DELAY_SECONDS,
                    default=int(
                        self._opt(CONF_START_DELAY_SECONDS, DEFAULT_START_DELAY_SECONDS)
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=600, step=15, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_STOP_DELAY_SECONDS,
                    default=int(
                        self._opt(CONF_STOP_DELAY_SECONDS, DEFAULT_STOP_DELAY_SECONDS)
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=600, step=15, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_CURRENT_UPDATE_COOLDOWN_SECONDS,
                    default=int(
                        self._opt(
                            CONF_CURRENT_UPDATE_COOLDOWN_SECONDS,
                            DEFAULT_CURRENT_UPDATE_COOLDOWN_SECONDS,
                        )
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=600, step=15, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX
                    )
                ),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
