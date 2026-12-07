"""Coordinator tests covering unit normalization, Sigenergy buttons, generic switch, SOC caching, and dry-run."""

from __future__ import annotations

from datetime import datetime
import unittest

from tests.ha_stubs import FakeConfigEntry, FakeHass, install_ha_stubs

_CURRENT_NOW = datetime(2026, 6, 15, 10, 0, 0)
install_ha_stubs(now_fn=lambda: _CURRENT_NOW)

from custom_components.smart_ev.const import (  # noqa: E402
    CONF_CHARGER_CONTROL_TYPE,
    CONF_CHARGER_CURRENT_ENTITY,
    CONF_CHARGER_SELECT,
    CONF_CHARGER_SELECT_START_OPTION,
    CONF_CHARGER_SELECT_STOP_OPTION,
    CONF_CHARGER_START_BUTTON,
    CONF_CHARGER_STATE_SENSOR,
    CONF_CHARGER_STOP_BUTTON,
    CONF_CHARGER_SWITCH,
    CONF_CONSUMED_POWER_SENSOR,
    CONF_DRY_RUN,
    CONF_EV_PLUG_SENSOR,
    CONF_EV_SOC_SENSOR,
    CONF_GRID_INVERT_SIGN,
    CONF_GRID_POWER_SENSOR,
    CONF_HOME_BATTERY_SOC_SENSOR,
    CONF_HVAC_ENTITIES,
    CONF_NOTIFY_SERVICE,
    CONF_PV_POWER_SENSOR,
    CONF_START_DELAY_SECONDS,
    CONF_STOP_DELAY_SECONDS,
    ChargerControlType,
    StrategyMode,
)
from custom_components.smart_ev.coordinator import SmartEvCoordinator  # noqa: E402


def _set_now(dt_val: datetime) -> None:
    global _CURRENT_NOW
    _CURRENT_NOW = dt_val


class TestSmartEvCoordinator(unittest.IsolatedAsyncioTestCase):
    """Integration tests for SmartEvCoordinator with stubbed Home Assistant."""

    def _sigenergy_entry(self, *, dry_run: bool = False) -> FakeConfigEntry:
        return FakeConfigEntry(
            data={
                CONF_CHARGER_CONTROL_TYPE: ChargerControlType.START_STOP_BUTTONS,
                CONF_CHARGER_START_BUTTON: "button.sigen_ac_charger_start_charging",
                CONF_CHARGER_STOP_BUTTON: "button.sigen_ac_charger_stop_charging",
                CONF_CHARGER_STATE_SENSOR: "sensor.sigen_ac_charger_system_state",
                CONF_CHARGER_CURRENT_ENTITY: "number.sigen_ac_charger_charger_output_current",
                CONF_PV_POWER_SENSOR: "sensor.sigen_inverter_pv_power",
                CONF_CONSUMED_POWER_SENSOR: "sensor.sigen_plant_consumed_power",
                CONF_HOME_BATTERY_SOC_SENSOR: "sensor.sigen_plant_battery_state_of_charge",
                CONF_EV_SOC_SENSOR: "sensor.byd_sealion_7_battery_level",
                CONF_EV_PLUG_SENSOR: "binary_sensor.byd_sealion_7_plug",
                CONF_HVAC_ENTITIES: ["climate.izone_controller_402001812"],
                CONF_NOTIFY_SERVICE: "rest_command.notify_callmebot",
            },
            options={
                CONF_DRY_RUN: dry_run,
                CONF_START_DELAY_SECONDS: 0,
                CONF_STOP_DELAY_SECONDS: 0,
            },
        )

    async def test_sigenergy_start_button_and_current_dispatch(self) -> None:
        _set_now(datetime(2026, 6, 15, 10, 0, 0))
        hass = FakeHass()
        hass.states.set("sensor.sigen_inverter_pv_power", "5.2", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_plant_consumed_power", "1.4", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_plant_battery_state_of_charge", "55")
        hass.states.set("sensor.sigen_ac_charger_system_state", "Reserving")
        hass.states.set("number.sigen_ac_charger_charger_output_current", "6")
        hass.states.set("sensor.byd_sealion_7_battery_level", "42")
        hass.states.set("binary_sensor.byd_sealion_7_plug", "on")
        hass.states.set("climate.izone_controller_402001812", "off")

        coord = SmartEvCoordinator(hass, self._sigenergy_entry(dry_run=False))
        await coord.async_request_refresh()

        self.assertEqual(coord.data.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertIn(
            (
                "number",
                "set_value",
                {"entity_id": "number.sigen_ac_charger_charger_output_current", "value": 11},
            ),
            hass.services.calls,
        )
        self.assertIn(
            ("button", "press", {"entity_id": "button.sigen_ac_charger_start_charging"}),
            hass.services.calls,
        )

    async def test_dry_run_makes_no_service_calls(self) -> None:
        _set_now(datetime(2026, 6, 15, 10, 0, 0))
        hass = FakeHass()
        hass.states.set("sensor.sigen_inverter_pv_power", "6.0", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_plant_consumed_power", "1.0", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_plant_battery_state_of_charge", "60")
        # Car is unplugged and charger is Available — Dry-Run still simulates!
        hass.states.set("sensor.sigen_ac_charger_system_state", "Available")
        hass.states.set("binary_sensor.byd_sealion_7_plug", "off")
        hass.states.set("number.sigen_ac_charger_charger_output_current", "6")

        coord = SmartEvCoordinator(hass, self._sigenergy_entry(dry_run=True))
        await coord.async_request_refresh()

        self.assertTrue(coord.dry_run)
        self.assertEqual(coord.data.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(coord.data.desired_charging)
        self.assertTrue(coord.data.diagnostics["dry_run_ignoring_plug_state"])
        self.assertEqual(hass.services.calls, [])
        self.assertEqual(len(coord.last_actions), 2)
        self.assertIn("DRY RUN", coord.last_action)
        self.assertEqual(len(coord.action_history), 1)
        self.assertTrue(coord.action_history[0]["dry_run"])

        # Turning Dry-Run OFF while still unplugged immediately switches to UNPLUGGED with no calls
        coord_live = SmartEvCoordinator(hass, self._sigenergy_entry(dry_run=False))
        await coord_live.async_request_refresh()
        self.assertEqual(coord_live.data.strategy, StrategyMode.UNPLUGGED)
        self.assertEqual(hass.services.calls, [])

    async def test_unit_normalization_watts_and_generic_switch_charger(self) -> None:
        _set_now(datetime(2026, 6, 15, 10, 0, 0))
        hass = FakeHass()
        # Fronius / Shelly style: Watts instead of kW, net grid export negative
        hass.states.set("sensor.pv_watts", "4800", {"unit_of_measurement": "W"})
        hass.states.set("sensor.grid_watts", "-3500", {"unit_of_measurement": "W"})
        hass.states.set("switch.wallbox_charging", "off")
        hass.states.set("number.wallbox_amps", "6")

        entry = FakeConfigEntry(
            data={
                CONF_CHARGER_CONTROL_TYPE: ChargerControlType.SWITCH,
                CONF_CHARGER_SWITCH: "switch.wallbox_charging",
                CONF_CHARGER_CURRENT_ENTITY: "number.wallbox_amps",
                CONF_PV_POWER_SENSOR: "sensor.pv_watts",
                CONF_GRID_POWER_SENSOR: "sensor.grid_watts",
                CONF_GRID_INVERT_SIGN: False,
            },
            options={CONF_DRY_RUN: False, CONF_START_DELAY_SECONDS: 0},
        )
        coord = SmartEvCoordinator(hass, entry)
        await coord.async_request_refresh()

        self.assertEqual(coord.data.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertAlmostEqual(coord.data.excess_solar_kw or 0.0, 3.5, places=2)
        self.assertIn(
            ("switch", "turn_on", {"entity_id": "switch.wallbox_charging"}),
            hass.services.calls,
        )

    async def test_select_charger_adapter(self) -> None:
        _set_now(datetime(2026, 6, 15, 17, 0, 0))  # Peak cutoff
        hass = FakeHass()
        hass.states.set("sensor.pv", "0.5", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.zappi_state", "Charging")
        hass.states.set("select.zappi_mode", "Fast")

        entry = FakeConfigEntry(
            data={
                CONF_CHARGER_CONTROL_TYPE: ChargerControlType.SELECT,
                CONF_CHARGER_SELECT: "select.zappi_mode",
                CONF_CHARGER_SELECT_START_OPTION: "Fast",
                CONF_CHARGER_SELECT_STOP_OPTION: "Stop",
                CONF_CHARGER_STATE_SENSOR: "sensor.zappi_state",
                CONF_PV_POWER_SENSOR: "sensor.pv",
            },
            options={CONF_DRY_RUN: False},
        )
        coord = SmartEvCoordinator(hass, entry)
        await coord.async_request_refresh()

        self.assertEqual(coord.data.strategy, StrategyMode.PEAK_CUTOFF)
        self.assertIn(
            (
                "select",
                "select_option",
                {"entity_id": "select.zappi_mode", "option": "Stop"},
            ),
            hass.services.calls,
        )

    async def test_ev_soc_caching_persists_when_vehicle_sleeps(self) -> None:
        _set_now(datetime(2026, 6, 15, 5, 0, 0))
        hass = FakeHass()
        hass.states.set("sensor.sigen_inverter_pv_power", "0", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_ac_charger_system_state", "Reserving")
        hass.states.set("binary_sensor.byd_sealion_7_plug", "on")
        hass.states.set("sensor.byd_sealion_7_battery_level", "30")

        entry = self._sigenergy_entry(dry_run=False)
        coord = SmartEvCoordinator(hass, entry)
        await coord.async_request_refresh()

        self.assertEqual(coord.cached_ev_soc, 30.0)
        self.assertEqual(coord.data.strategy, StrategyMode.EMERGENCY_CHARGING)
        self.assertIn(
            ("button", "press", {"entity_id": "button.sigen_ac_charger_start_charging"}),
            hass.services.calls,
        )
        self.assertTrue(
            any(
                dom == "rest_command" and srv == "notify_callmebot"
                for dom, srv, _ in hass.services.calls
            )
        )

        # Simulate restart & car sleeping (reports "unavailable")
        hass.states.set("sensor.byd_sealion_7_battery_level", "unavailable")
        coord2 = SmartEvCoordinator(hass, entry)
        await coord2.async_load_persisted_state()
        self.assertEqual(coord2.cached_ev_soc, 30.0)
        self.assertTrue(coord2.engine.state.emergency_session_active)

    async def test_hvac_turns_on_stops_sigenergy_charger(self) -> None:
        _set_now(datetime(2026, 6, 15, 15, 30, 0))
        hass = FakeHass()
        hass.states.set("sensor.sigen_inverter_pv_power", "5.5", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_plant_consumed_power", "2.0", {"unit_of_measurement": "kW"})
        hass.states.set("sensor.sigen_plant_battery_state_of_charge", "90")
        hass.states.set("sensor.sigen_ac_charger_system_state", "Charging")
        hass.states.set("climate.izone_controller_402001812", "cool")

        coord = SmartEvCoordinator(hass, self._sigenergy_entry(dry_run=False))
        await coord.async_request_refresh()

        self.assertEqual(coord.data.strategy, StrategyMode.PAUSED_HVAC)
        self.assertIn(
            ("button", "press", {"entity_id": "button.sigen_ac_charger_stop_charging"}),
            hass.services.calls,
        )


if __name__ == "__main__":
    unittest.main()
