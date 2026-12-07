"""Unit tests for the pure-Python SmartEvEngine."""

from __future__ import annotations

from datetime import datetime, timedelta
import unittest

from custom_components.smart_ev.const import (
    ChargingMode,
    CurrentControlMode,
    StrategyMode,
)
from custom_components.smart_ev.engine import SmartEvEngine
from custom_components.smart_ev.models import EvConfig, EvSnapshot


def dt(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 6, 15, hour, minute, second)


class TestSmartEvEngine(unittest.TestCase):
    """Verify solar surplus, battery priority, tariff windows, HVAC shedding, and emergency charging."""

    def test_morning_solar_start_with_debounce_and_plugin_bypass(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(start_delay_seconds=60)

        # First tick at 08:00: surplus available -> waits for 60s start delay
        d1 = engine.evaluate(
            EvSnapshot(
                now=dt(8, 0, 0),
                pv_power_kw=4.5,
                consumed_power_kw=1.2,
                home_battery_soc=40.0,
                charger_is_charging=False,
            ),
            cfg,
        )
        self.assertIsNone(d1.desired_charging)
        self.assertEqual(d1.pending_transition, "start")

        # 60 seconds later -> starts charging!
        d2 = engine.evaluate(
            EvSnapshot(
                now=dt(8, 1, 0),
                pv_power_kw=4.5,
                consumed_power_kw=1.2,
                home_battery_soc=40.0,
                charger_is_charging=False,
            ),
            cfg,
        )
        self.assertEqual(d2.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d2.desired_charging)
        # 4.5 - 1.2 = 3.3 kW -> 3300 / 230 = 14A -> clamped to solar_max_current (11A)
        self.assertEqual(d2.target_current_a, 11)

        # Fresh engine with just_plugged_in=True bypasses debounce immediately
        engine2 = SmartEvEngine()
        d_plug = engine2.evaluate(
            EvSnapshot(
                now=dt(8, 0, 0),
                pv_power_kw=4.5,
                consumed_power_kw=1.2,
                home_battery_soc=40.0,
                charger_is_charging=False,
                just_plugged_in=True,
            ),
            cfg,
        )
        self.assertEqual(d_plug.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_plug.desired_charging)

    def test_morning_home_battery_soc_guard_and_hysteresis(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(
            start_delay_seconds=0,
            stop_delay_seconds=0,
            morning_min_home_soc=25.0,
            home_soc_hysteresis=5.0,
        )

        # Below 25% -> do not start
        d_low = engine.evaluate(
            EvSnapshot(
                now=dt(8, 30),
                pv_power_kw=5.0,
                consumed_power_kw=1.0,
                home_battery_soc=20.0,
                charger_is_charging=False,
            ),
            cfg,
        )
        self.assertEqual(d_low.strategy, StrategyMode.PAUSED_LOW_HOME_BATTERY)
        self.assertIsNone(d_low.desired_charging)

        # While already charging with good PV, SOC 22% (above 25-5=20% hysteresis) keeps charging
        d_hold = engine.evaluate(
            EvSnapshot(
                now=dt(8, 35),
                pv_power_kw=5.0,
                consumed_power_kw=3.5,
                home_battery_soc=22.0,
                charger_is_charging=True,
                charger_current_a=11.0,
            ),
            cfg,
        )
        self.assertEqual(d_hold.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_hold.desired_charging)

        # Drops below hard hysteresis floor (19% < 20%) -> stops!
        d_stop = engine.evaluate(
            EvSnapshot(
                now=dt(8, 40),
                pv_power_kw=5.0,
                consumed_power_kw=3.5,
                home_battery_soc=19.0,
                charger_is_charging=True,
                charger_current_a=11.0,
            ),
            cfg,
        )
        self.assertEqual(d_stop.strategy, StrategyMode.PAUSED_LOW_HOME_BATTERY)
        self.assertFalse(d_stop.desired_charging)

    def test_afternoon_rules_ev_cap_home_soc_and_hvac_cool(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(start_delay_seconds=0, stop_delay_seconds=0)

        # 15:15 with EV SOC 75% (> 70%) -> stop
        d_ev_full = engine.evaluate(
            EvSnapshot(
                now=dt(15, 15),
                pv_power_kw=5.5,
                consumed_power_kw=1.5,
                home_battery_soc=95.0,
                cached_ev_soc=75.0,
                charger_is_charging=True,
            ),
            cfg,
        )
        self.assertEqual(d_ev_full.strategy, StrategyMode.PAUSED_EV_TARGET)
        self.assertFalse(d_ev_full.desired_charging)

        # 15:15 with EV SOC 60% and home battery 75% (< 80%) -> paused low battery
        d_batt = engine.evaluate(
            EvSnapshot(
                now=dt(15, 15),
                pv_power_kw=5.5,
                consumed_power_kw=1.5,
                home_battery_soc=75.0,
                cached_ev_soc=60.0,
                charger_is_charging=False,
            ),
            cfg,
        )
        self.assertEqual(d_batt.strategy, StrategyMode.PAUSED_LOW_HOME_BATTERY)

        # 15:15 with EV SOC 60%, home battery 90%, HVAC cooling -> paused HVAC
        d_hvac = engine.evaluate(
            EvSnapshot(
                now=dt(15, 15),
                pv_power_kw=5.5,
                consumed_power_kw=1.5,
                home_battery_soc=90.0,
                cached_ev_soc=60.0,
                charger_is_charging=True,
                hvac_cooling_active=True,
                hvac_blocking_active=True,
                hvac_active_modes={"climate.izone": "cool"},
            ),
            cfg,
        )
        self.assertEqual(d_hvac.strategy, StrategyMode.PAUSED_HVAC)
        self.assertFalse(d_hvac.desired_charging)

        # 15:15 with EV SOC 60%, home battery 90%, HVAC off -> charges!
        d_ok = engine.evaluate(
            EvSnapshot(
                now=dt(15, 15),
                pv_power_kw=5.5,
                consumed_power_kw=1.5,
                home_battery_soc=90.0,
                cached_ev_soc=60.0,
                charger_is_charging=False,
            ),
            cfg,
        )
        self.assertEqual(d_ok.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_ok.desired_charging)

    def test_free_window_standby_and_auto_charge(self) -> None:
        engine = SmartEvEngine()

        # Default: free_window_auto_charge=False -> sets 32A, does not force start/stop
        cfg_standby = EvConfig(free_window_auto_charge=False)
        d1 = engine.evaluate(EvSnapshot(now=dt(12, 30), pv_power_kw=1.0), cfg_standby)
        self.assertEqual(d1.strategy, StrategyMode.FREE_WINDOW_STANDBY)
        self.assertIsNone(d1.desired_charging)
        self.assertEqual(d1.target_current_a, 32)

        # With auto_charge=True -> starts at 32A
        cfg_auto = EvConfig(free_window_auto_charge=True, free_window_max_ev_soc=90.0)
        d2 = engine.evaluate(
            EvSnapshot(now=dt(12, 30), cached_ev_soc=60.0), cfg_auto
        )
        self.assertEqual(d2.strategy, StrategyMode.FREE_WINDOW_CHARGING)
        self.assertTrue(d2.desired_charging)
        self.assertEqual(d2.target_current_a, 32)

        # Free window target reached -> stops
        d3 = engine.evaluate(
            EvSnapshot(now=dt(14, 0), cached_ev_soc=92.0, charger_is_charging=True),
            cfg_auto,
        )
        self.assertEqual(d3.strategy, StrategyMode.PAUSED_EV_TARGET)
        self.assertFalse(d3.desired_charging)

    def test_peak_cutoff_and_evening_current_reset(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig()

        # 16:35 -> peak cutoff stops charger, current not yet reset to 32A
        d1 = engine.evaluate(
            EvSnapshot(now=dt(16, 35), charger_is_charging=True), cfg
        )
        self.assertEqual(d1.strategy, StrategyMode.PEAK_CUTOFF)
        self.assertFalse(d1.desired_charging)
        self.assertIsNone(d1.target_current_a)

        # 18:00 -> peak cutoff resets current to 32A and sends safety stop notification if still charging
        d2 = engine.evaluate(
            EvSnapshot(now=dt(18, 0), charger_is_charging=True), cfg
        )
        self.assertEqual(d2.strategy, StrategyMode.PEAK_CUTOFF)
        self.assertFalse(d2.desired_charging)
        self.assertEqual(d2.target_current_a, 32)
        self.assertEqual(d2.notify_event, "emergency_stop")

    def test_overnight_emergency_charging_lifecycle(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig()

        # 05:00, EV plugged in, SOC 28% (< 35%) -> starts at 32A + notifies ONCE
        d1 = engine.evaluate(
            EvSnapshot(
                now=dt(5, 0),
                ev_plugged_in=True,
                cached_ev_soc=28.0,
                charger_is_charging=False,
            ),
            cfg,
        )
        self.assertEqual(d1.strategy, StrategyMode.EMERGENCY_CHARGING)
        self.assertTrue(d1.desired_charging)
        self.assertEqual(d1.target_current_a, 32)
        self.assertEqual(d1.notify_event, "emergency_start")

        # 05:30, SOC now 38% -> continues until 05:58 without duplicate notification
        d2 = engine.evaluate(
            EvSnapshot(
                now=dt(5, 30),
                ev_plugged_in=True,
                cached_ev_soc=38.0,
                charger_is_charging=True,
            ),
            cfg,
        )
        self.assertEqual(d2.strategy, StrategyMode.EMERGENCY_CHARGING)
        self.assertTrue(d2.desired_charging)
        self.assertIsNone(d2.notify_event)

        # 05:58 -> window ends, stops charger + sends emergency_stop notification!
        d3 = engine.evaluate(
            EvSnapshot(
                now=dt(5, 58),
                ev_plugged_in=True,
                cached_ev_soc=45.0,
                charger_is_charging=True,
            ),
            cfg,
        )
        self.assertEqual(d3.strategy, StrategyMode.IDLE)
        self.assertFalse(d3.desired_charging)
        self.assertEqual(d3.notify_event, "emergency_stop")

    def test_hvac_load_shedding_window(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(start_delay_seconds=0, stop_delay_seconds=120)

        # 08:30 (inside 14:00-11:00 guard): HVAC heating -> immediate stop (no 120s wait!)
        d_shed = engine.evaluate(
            EvSnapshot(
                now=dt(8, 30),
                pv_power_kw=6.0,
                consumed_power_kw=2.0,
                home_battery_soc=60.0,
                charger_is_charging=True,
                hvac_blocking_active=True,
                hvac_active_modes={"climate.izone": "heat"},
            ),
            cfg,
        )
        self.assertEqual(d_shed.strategy, StrategyMode.PAUSED_HVAC)
        self.assertFalse(d_shed.desired_charging)

        # 11:30 (outside 14:00-11:00 guard): HVAC cooling does NOT block morning solar charging
        d_allow = engine.evaluate(
            EvSnapshot(
                now=dt(11, 30),
                pv_power_kw=6.0,
                consumed_power_kw=2.0,
                home_battery_soc=60.0,
                charger_is_charging=True,
                hvac_blocking_active=True,
                hvac_cooling_active=True,
                hvac_active_modes={"climate.izone": "cool"},
            ),
            cfg,
        )
        self.assertEqual(d_allow.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_allow.desired_charging)

    def test_stepped_vs_dynamic_current_regulation(self) -> None:
        engine = SmartEvEngine()

        # Stepped mode matching original YAML: 08:00 with PV 5kW -> 6A
        cfg_step = EvConfig(
            current_control_mode=CurrentControlMode.STEPPED,
            start_delay_seconds=0,
        )
        d_6a = engine.evaluate(
            EvSnapshot(
                now=dt(8, 0),
                pv_power_kw=5.0,
                consumed_power_kw=1.5,
                home_battery_soc=40.0,
            ),
            cfg_step,
        )
        self.assertEqual(d_6a.target_current_a, 6)

        # Stepped mode: 08:00 with PV 7.5kW and load 2.0kW -> 11A
        d_high = engine.evaluate(
            EvSnapshot(
                now=dt(8, 0),
                pv_power_kw=7.5,
                consumed_power_kw=2.0,
                home_battery_soc=40.0,
            ),
            cfg_step,
        )
        self.assertEqual(d_high.target_current_a, 11)

        # Stepped mode: 09:30 with home battery SOC 15% (>10%) -> 11A morning boost
        d_boost = engine.evaluate(
            EvSnapshot(
                now=dt(9, 30),
                pv_power_kw=4.0,
                consumed_power_kw=1.5,
                home_battery_soc=30.0,
            ),
            cfg_step,
        )
        self.assertEqual(d_boost.target_current_a, 11)

        # Dynamic mode with solar_max_current=32A on 1-phase 230V:
        # 5.0 kW PV - 1.0 kW house = 4.0 kW excess -> 4000 / 230 = 17 A
        cfg_dyn = EvConfig(
            current_control_mode=CurrentControlMode.DYNAMIC_SOLAR,
            solar_max_current=32,
            start_delay_seconds=0,
            enable_morning_battery_boost=False,
        )
        d_dyn = engine.evaluate(
            EvSnapshot(
                now=dt(10, 0),
                pv_power_kw=5.0,
                consumed_power_kw=1.0,
                home_battery_soc=50.0,
            ),
            cfg_dyn,
        )
        self.assertEqual(d_dyn.target_current_a, 17)
        self.assertAlmostEqual(d_dyn.excess_solar_kw or 0.0, 4.0, places=2)

    def test_cloud_dip_stop_debounce(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(stop_delay_seconds=120)

        # Charging at 10:00, cloud drops PV to 1.0 kW -> holds for 120s
        t0 = dt(10, 0, 0)
        d1 = engine.evaluate(
            EvSnapshot(
                now=t0,
                pv_power_kw=1.0,
                consumed_power_kw=2.5,
                home_battery_soc=50.0,
                charger_is_charging=True,
                charger_current_a=6.0,
            ),
            cfg,
        )
        self.assertEqual(d1.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d1.desired_charging)
        self.assertEqual(d1.pending_transition, "stop")

        # 120s later still low -> stops
        d2 = engine.evaluate(
            EvSnapshot(
                now=t0 + timedelta(seconds=120),
                pv_power_kw=1.0,
                consumed_power_kw=2.5,
                home_battery_soc=50.0,
                charger_is_charging=True,
                charger_current_a=6.0,
            ),
            cfg,
        )
        self.assertEqual(d2.strategy, StrategyMode.PAUSED_INSUFFICIENT_SOLAR)
        self.assertFalse(d2.desired_charging)

    def test_solar_only_and_manual_modes(self) -> None:
        engine = SmartEvEngine()

        # BOOST mode overrides even evening peak cutoff
        d_boost = engine.evaluate(
            EvSnapshot(now=dt(19, 0), pv_power_kw=0.0),
            EvConfig(charging_mode=ChargingMode.BOOST),
        )
        self.assertEqual(d_boost.strategy, StrategyMode.MANUAL_BOOST)
        self.assertTrue(d_boost.desired_charging)
        self.assertEqual(d_boost.target_current_a, 32)

        # SOLAR_ONLY works at 13:00 (ignores free window 32A grid boost)
        d_solar = engine.evaluate(
            EvSnapshot(
                now=dt(13, 0),
                pv_power_kw=5.0,
                consumed_power_kw=1.0,
                home_battery_soc=60.0,
            ),
            EvConfig(
                charging_mode=ChargingMode.SOLAR_ONLY,
                start_delay_seconds=0,
            ),
        )
        self.assertEqual(d_solar.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_solar.desired_charging)
        self.assertEqual(d_solar.target_current_a, 11)

    def test_works_without_home_battery_sensor(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(start_delay_seconds=0)
        d = engine.evaluate(
            EvSnapshot(
                now=dt(10, 0),
                pv_power_kw=4.5,
                consumed_power_kw=1.0,
                home_battery_soc=None,
            ),
            cfg,
        )
        self.assertEqual(d.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d.desired_charging)

    def test_dry_run_ignores_unplugged_while_live_mode_enforces_plugged_in(self) -> None:
        # Unplugged during sunny morning: Dry-Run still simulates solar charging
        engine_dry = SmartEvEngine()
        d_dry_solar = engine_dry.evaluate(
            EvSnapshot(
                now=dt(10, 0),
                pv_power_kw=5.5,
                consumed_power_kw=1.0,
                home_battery_soc=60.0,
                ev_plugged_in=False,
                charger_is_ready=False,
                charger_is_charging=False,
            ),
            EvConfig(dry_run=True, start_delay_seconds=0),
        )
        self.assertEqual(d_dry_solar.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_dry_solar.desired_charging)
        self.assertTrue(d_dry_solar.diagnostics["dry_run_ignoring_plug_state"])

        # Unplugged during 05:00 emergency window with low EV SOC: Dry-Run still simulates
        d_dry_emerg = engine_dry.evaluate(
            EvSnapshot(
                now=dt(5, 0),
                cached_ev_soc=25.0,
                ev_plugged_in=False,
                charger_is_ready=False,
            ),
            EvConfig(dry_run=True),
        )
        self.assertEqual(d_dry_emerg.strategy, StrategyMode.EMERGENCY_CHARGING)
        self.assertTrue(d_dry_emerg.desired_charging)

        # Live mode (dry_run=False) with ev_plugged_in=False -> UNPLUGGED (does not start)
        engine_live = SmartEvEngine()
        d_live_unplugged = engine_live.evaluate(
            EvSnapshot(
                now=dt(10, 0),
                pv_power_kw=5.5,
                consumed_power_kw=1.0,
                home_battery_soc=60.0,
                ev_plugged_in=False,
                charger_is_ready=False,
            ),
            EvConfig(dry_run=False, start_delay_seconds=0),
        )
        self.assertEqual(d_live_unplugged.strategy, StrategyMode.UNPLUGGED)
        self.assertIsNone(d_live_unplugged.desired_charging)
        self.assertIsNone(d_live_unplugged.target_current_a)

        # Live mode with no EV plug sensor, but charger state is "Available" (not ready) -> UNPLUGGED
        d_live_charger_idle = engine_live.evaluate(
            EvSnapshot(
                now=dt(10, 0),
                pv_power_kw=5.5,
                consumed_power_kw=1.0,
                home_battery_soc=60.0,
                ev_plugged_in=None,
                charger_is_ready=False,
                charger_is_charging=False,
                charger_state_raw="Available",
            ),
            EvConfig(dry_run=False, start_delay_seconds=0),
        )
        self.assertEqual(d_live_charger_idle.strategy, StrategyMode.UNPLUGGED)
        self.assertIsNone(d_live_charger_idle.desired_charging)

        # Live mode once plugged in -> starts charging!
        d_live_plugged = engine_live.evaluate(
            EvSnapshot(
                now=dt(10, 0),
                pv_power_kw=5.5,
                consumed_power_kw=1.0,
                home_battery_soc=60.0,
                ev_plugged_in=True,
                charger_is_ready=True,
            ),
            EvConfig(dry_run=False, start_delay_seconds=0),
        )
        self.assertEqual(d_live_plugged.strategy, StrategyMode.SOLAR_CHARGING)
        self.assertTrue(d_live_plugged.desired_charging)

    def test_no_solar_grid_only_mode(self) -> None:
        engine = SmartEvEngine()
        cfg = EvConfig(has_solar=False, free_window_auto_charge=True, dry_run=False)

        # Morning outside free/emergency windows -> cleanly IDLE
        d_morning = engine.evaluate(
            EvSnapshot(now=dt(9, 30), ev_plugged_in=True), cfg
        )
        self.assertEqual(d_morning.strategy, StrategyMode.IDLE)
        self.assertIsNone(d_morning.desired_charging)

        # Free tariff window (12:30) -> charges at 32A
        d_free = engine.evaluate(
            EvSnapshot(now=dt(12, 30), ev_plugged_in=True, cached_ev_soc=50.0), cfg
        )
        self.assertEqual(d_free.strategy, StrategyMode.FREE_WINDOW_CHARGING)
        self.assertTrue(d_free.desired_charging)
        self.assertEqual(d_free.target_current_a, 32)

        # Peak cutoff (17:00) -> stops charging
        d_peak = engine.evaluate(
            EvSnapshot(now=dt(17, 0), ev_plugged_in=True, charger_is_charging=True), cfg
        )
        self.assertEqual(d_peak.strategy, StrategyMode.PEAK_CUTOFF)
        self.assertFalse(d_peak.desired_charging)


if __name__ == "__main__":
    unittest.main()
