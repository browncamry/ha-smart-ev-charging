"""Pure-Python EV charging optimization state machine."""

from __future__ import annotations

from datetime import datetime, time

from .const import ChargingMode, CurrentControlMode, StrategyMode
from .models import EngineState, EvConfig, EvDecision, EvSnapshot, in_time_window


class SmartEvEngine:
    """Evaluates solar, load, home battery, EV SOC, HVAC, and schedule windows."""

    def __init__(self) -> None:
        self.state = EngineState()

    def evaluate(self, snapshot: EvSnapshot, config: EvConfig) -> EvDecision:
        """Compute the next EV charging decision from the current snapshot and config."""
        now = snapshot.now
        now_time = now.time()

        estimated_ev_kw = self._estimate_ev_power_kw(snapshot, config)
        house_baseload_kw = self._compute_house_baseload_kw(snapshot, config, estimated_ev_kw)
        excess_solar_kw = self._compute_excess_solar_kw(
            snapshot, house_baseload_kw, estimated_ev_kw
        )
        effective_ev_soc = (
            snapshot.ev_soc_live
            if snapshot.ev_soc_live is not None and snapshot.ev_soc_live > 0
            else snapshot.cached_ev_soc
        )
        active_window = self._classify_window(now_time, config)

        car_plugged_in = self._is_car_plugged_in(snapshot)

        base_diag = {
            "pv_power_kw": snapshot.pv_power_kw,
            "consumed_power_kw": snapshot.consumed_power_kw,
            "grid_power_kw": snapshot.grid_power_kw,
            "house_baseload_kw": house_baseload_kw,
            "estimated_ev_kw": estimated_ev_kw,
            "excess_solar_kw": excess_solar_kw,
            "home_battery_soc": snapshot.home_battery_soc,
            "ev_soc": effective_ev_soc,
            "ev_plugged_in": snapshot.ev_plugged_in,
            "car_plugged_in": car_plugged_in,
            "dry_run_ignoring_plug_state": config.dry_run and not car_plugged_in,
            "charger_is_charging": snapshot.charger_is_charging,
            "charger_is_ready": snapshot.charger_is_ready,
            "charger_state_raw": snapshot.charger_state_raw,
            "hvac_blocking_active": snapshot.hvac_blocking_active,
            "hvac_active_modes": dict(snapshot.hvac_active_modes),
            "active_window": active_window,
            "charging_mode": config.charging_mode.value,
            "current_control_mode": config.current_control_mode.value,
        }

        # ------------------------------------------------------------------
        # 1. Master disable or temporary override
        # ------------------------------------------------------------------
        if not config.automation_enabled:
            self._clear_solar_timers()
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.DISABLED,
                    reason="Automation switch is turned off.",
                    active_window=active_window,
                    desired_charging=None,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        if snapshot.override_until is not None and now < snapshot.override_until:
            self._clear_solar_timers()
            remaining_min = max(
                1, int((snapshot.override_until - now).total_seconds() // 60)
            )
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.OVERRIDE,
                    reason=f"Temporary override active ({remaining_min} min remaining).",
                    active_window=active_window,
                    desired_charging=None,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # ------------------------------------------------------------------
        # 2. Manual mode overrides (OFF / BOOST)
        # ------------------------------------------------------------------
        if config.charging_mode == ChargingMode.OFF:
            self._clear_solar_timers()
            self.state.emergency_session_active = False
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.MANUAL_OFF,
                    reason="Charging mode is set to Off.",
                    active_window=active_window,
                    desired_charging=False,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # ------------------------------------------------------------------
        # 2b. Plug-in check (enforced in live mode; ignored in Dry-Run mode)
        # ------------------------------------------------------------------
        if not config.dry_run and not car_plugged_in:
            self._clear_solar_timers()
            self.state.emergency_session_active = False
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.UNPLUGGED,
                    reason="EV is not plugged in — waiting for vehicle connection.",
                    active_window=active_window,
                    desired_charging=None,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        if config.charging_mode == ChargingMode.BOOST:
            self._clear_solar_timers()
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.MANUAL_BOOST,
                    reason=(
                        f"Manual Boost mode active — charging at maximum "
                        f"{config.max_charging_current} A."
                    ),
                    active_window=active_window,
                    desired_charging=True,
                    target_current_a=config.max_charging_current,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # ------------------------------------------------------------------
        # 3. Overnight Emergency Low-SOC Top-Up (Auto mode only)
        # ------------------------------------------------------------------
        in_emergency_window = config.enable_emergency_charging and in_time_window(
            now_time, config.emergency_start, config.emergency_end
        )

        if config.charging_mode == ChargingMode.AUTO:
            if in_emergency_window:
                plugged_ok = True if config.dry_run else car_plugged_in
                soc_low = (
                    effective_ev_soc is not None
                    and effective_ev_soc < config.emergency_min_ev_soc
                )
                if plugged_ok and (soc_low or self.state.emergency_session_active):
                    # Keep running until emergency_end (e.g. 05:58) once triggered so the
                    # car gets a meaningful top-up before off-peak ends.
                    notify_event = None
                    notify_message = None
                    if not self.state.emergency_session_active:
                        self.state.emergency_session_active = True
                        notify_event = "emergency_start"
                        soc_txt = (
                            f"{effective_ev_soc:.0f}%"
                            if effective_ev_soc is not None
                            else "unknown"
                        )
                        notify_message = (
                            f"Emergency EV Charging turned on (EV SOC {soc_txt} < "
                            f"{config.emergency_min_ev_soc:.0f}%)"
                        )
                    self._clear_solar_timers()
                    return self._finish(
                        EvDecision(
                            strategy=StrategyMode.EMERGENCY_CHARGING,
                            reason=(
                                f"Overnight emergency charging active until "
                                f"{config.emergency_end.strftime('%H:%M')} "
                                f"(EV SOC {effective_ev_soc if effective_ev_soc is not None else '?'}%)."
                            ),
                            active_window=active_window,
                            desired_charging=True,
                            target_current_a=config.max_charging_current,
                            excess_solar_kw=excess_solar_kw,
                            house_baseload_kw=house_baseload_kw,
                            estimated_ev_kw=estimated_ev_kw,
                            effective_ev_soc=effective_ev_soc,
                            notify_event=notify_event,
                            notify_message=notify_message,
                            diagnostics=base_diag,
                        )
                    )
            elif self.state.emergency_session_active:
                # Emergency window just ended (e.g., 05:58) -> turn off & notify!
                self.state.emergency_session_active = False
                self._clear_solar_timers()
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.IDLE,
                        reason=(
                            f"Overnight emergency charging window ended at "
                            f"{config.emergency_end.strftime('%H:%M')} — stopping charger."
                        ),
                        active_window=active_window,
                        desired_charging=False,
                        target_current_a=config.max_charging_current,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        notify_event="emergency_stop",
                        notify_message="Emergency EV Charging turned off",
                        diagnostics=base_diag,
                    )
                )

        # ------------------------------------------------------------------
        # 4. Evening Peak Cutoff (Auto mode)
        # ------------------------------------------------------------------
        if config.charging_mode == ChargingMode.AUTO and in_time_window(
            now_time, config.peak_cutoff_start, time(0, 0)
        ):
            self._clear_solar_timers()
            after_reset = now_time >= config.evening_current_reset_time
            target_amps = config.max_charging_current if after_reset else None
            notify_event = None
            notify_message = None
            # Safety notification if charger was still running past evening reset (18:00)
            if after_reset and snapshot.charger_is_charging:
                notify_event = "emergency_stop"
                notify_message = "Emergency EV Charging turned off"
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.PEAK_CUTOFF,
                    reason=(
                        f"Evening peak cutoff active (from "
                        f"{config.peak_cutoff_start.strftime('%H:%M')}) — charging stopped."
                    ),
                    active_window=active_window,
                    desired_charging=False,
                    target_current_a=target_amps,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    notify_event=notify_event,
                    notify_message=notify_message,
                    diagnostics=base_diag,
                )
            )

        # ------------------------------------------------------------------
        # 5. Free / Super-Off-Peak Tariff Window (Auto mode)
        # ------------------------------------------------------------------
        in_free_window = (
            config.charging_mode == ChargingMode.AUTO
            and config.enable_free_window
            and in_time_window(now_time, config.free_window_start, config.free_window_end)
        )
        if in_free_window:
            self._clear_solar_timers()
            if config.free_window_auto_charge:
                if (
                    effective_ev_soc is not None
                    and effective_ev_soc >= config.free_window_max_ev_soc
                ):
                    return self._finish(
                        EvDecision(
                            strategy=StrategyMode.PAUSED_EV_TARGET,
                            reason=(
                                f"Free tariff window active, but EV SOC "
                                f"({effective_ev_soc:.0f}%) reached target "
                                f"({config.free_window_max_ev_soc:.0f}%)."
                            ),
                            active_window=active_window,
                            desired_charging=False,
                            target_current_a=config.max_charging_current,
                            excess_solar_kw=excess_solar_kw,
                            house_baseload_kw=house_baseload_kw,
                            estimated_ev_kw=estimated_ev_kw,
                            effective_ev_soc=effective_ev_soc,
                            diagnostics=base_diag,
                        )
                    )
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.FREE_WINDOW_CHARGING,
                        reason=(
                            f"Free tariff window ({config.free_window_start.strftime('%H:%M')}-"
                            f"{config.free_window_end.strftime('%H:%M')}) — auto-charging at "
                            f"{config.max_charging_current} A."
                        ),
                        active_window=active_window,
                        desired_charging=True,
                        target_current_a=config.max_charging_current,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        diagnostics=base_diag,
                    )
                )

            return self._finish(
                EvDecision(
                    strategy=StrategyMode.FREE_WINDOW_STANDBY,
                    reason=(
                        f"Free tariff window ({config.free_window_start.strftime('%H:%M')}-"
                        f"{config.free_window_end.strftime('%H:%M')}) — current set to "
                        f"{config.max_charging_current} A (auto-start disabled)."
                    ),
                    active_window=active_window,
                    desired_charging=None,
                    target_current_a=config.max_charging_current,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # ------------------------------------------------------------------
        # 6. HVAC Load-Shedding Guard (immediate stop)
        # ------------------------------------------------------------------
        if config.enable_hvac_load_shedding:
            in_hvac_guard = in_time_window(
                now_time, config.hvac_guard_start, config.hvac_guard_end
            )
            in_afternoon_solar = in_time_window(
                now_time, config.afternoon_solar_start, config.afternoon_solar_end
            )
            if (in_hvac_guard and snapshot.hvac_blocking_active) or (
                in_afternoon_solar and snapshot.hvac_cooling_active
            ):
                self._clear_solar_timers()
                active_summary = ", ".join(
                    f"{k}={v}" for k, v in snapshot.hvac_active_modes.items()
                )
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.PAUSED_HVAC,
                        reason=(
                            f"HVAC load-shedding active ({active_summary or 'running'}) "
                            f"— pausing EV charging."
                        ),
                        active_window=active_window,
                        desired_charging=False,
                        target_current_a=None,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        diagnostics=base_diag,
                    )
                )

        # ------------------------------------------------------------------
        # 7. Solar Charging Evaluation (Morning & Afternoon in Auto, or any time in Solar Only)
        # ------------------------------------------------------------------
        if not config.has_solar:
            self._clear_solar_timers()
            desired_stop_no_solar: bool | None = None
            if (
                config.enable_emergency_charging
                and now_time >= config.emergency_end
                and now_time < config.morning_solar_start
                and snapshot.charger_is_charging
            ):
                desired_stop_no_solar = False
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.IDLE,
                    reason=(
                        "No solar PV sensor configured — waiting for free tariff, "
                        "overnight emergency, or manual boost window."
                    ),
                    active_window=active_window,
                    desired_charging=desired_stop_no_solar,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        in_morning_solar = in_time_window(
            now_time, config.morning_solar_start, config.morning_solar_end
        )
        in_afternoon_solar = in_time_window(
            now_time, config.afternoon_solar_start, config.afternoon_solar_end
        )
        solar_window_open = (
            config.charging_mode == ChargingMode.SOLAR_ONLY
            or in_morning_solar
            or in_afternoon_solar
        )

        if not solar_window_open:
            self._clear_solar_timers()
            # Pre-morning or overnight idle: stop charging if still running past 05:58
            desired_stop: bool | None = None
            if (
                config.enable_emergency_charging
                and now_time >= config.emergency_end
                and now_time < config.morning_solar_start
                and snapshot.charger_is_charging
            ):
                desired_stop = False
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.IDLE,
                    reason="Outside active solar and tariff charging windows.",
                    active_window=active_window,
                    desired_charging=desired_stop,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        return self._evaluate_solar_window(
            snapshot=snapshot,
            config=config,
            now=now,
            now_time=now_time,
            in_morning_solar=in_morning_solar,
            in_afternoon_solar=in_afternoon_solar,
            active_window=active_window,
            excess_solar_kw=excess_solar_kw,
            house_baseload_kw=house_baseload_kw,
            estimated_ev_kw=estimated_ev_kw,
            effective_ev_soc=effective_ev_soc,
            base_diag=base_diag,
        )

    def _evaluate_solar_window(
        self,
        *,
        snapshot: EvSnapshot,
        config: EvConfig,
        now: datetime,
        now_time: time,
        in_morning_solar: bool,
        in_afternoon_solar: bool,
        active_window: str,
        excess_solar_kw: float | None,
        house_baseload_kw: float | None,
        estimated_ev_kw: float,
        effective_ev_soc: float | None,
        base_diag: dict,
    ) -> EvDecision:
        """Evaluate excess solar charging rules with hysteresis and anti-flicker delays."""
        # Afternoon EV SOC cap (e.g., after 15:00 stop once EV > 70% so home battery gets priority)
        if (
            in_afternoon_solar
            and effective_ev_soc is not None
            and effective_ev_soc > config.afternoon_max_ev_soc
        ):
            self._clear_solar_timers()
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.PAUSED_EV_TARGET,
                    reason=(
                        f"Afternoon EV SOC target reached ({effective_ev_soc:.0f}% > "
                        f"{config.afternoon_max_ev_soc:.0f}%) — prioritizing home battery."
                    ),
                    active_window=active_window,
                    desired_charging=False,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # Determine active home battery SOC minimum
        if in_afternoon_solar:
            min_home_soc = config.afternoon_min_home_soc
        else:
            min_home_soc = config.morning_min_home_soc

        # Calculate desired current during solar window regardless of whether we start right now
        target_current_a = self._calculate_solar_current(
            snapshot=snapshot,
            config=config,
            now_time=now_time,
            in_morning_solar=in_morning_solar,
            excess_solar_kw=excess_solar_kw,
            house_baseload_kw=house_baseload_kw,
        )

        # Evaluate sensor readiness
        pv_kw = snapshot.pv_power_kw
        if pv_kw is None:
            self._clear_solar_timers()
            return self._finish(
                EvDecision(
                    strategy=StrategyMode.PAUSED_INSUFFICIENT_SOLAR,
                    reason="PV power sensor is unavailable — holding current state.",
                    active_window=active_window,
                    desired_charging=None,
                    target_current_a=None,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # Check start eligibility conditions
        home_soc = snapshot.home_battery_soc
        soc_ok_to_start = home_soc is None or home_soc >= min_home_soc
        # Hysteresis floor for stopping while already charging
        soc_hard_low = (
            home_soc is not None
            and home_soc < max(0.0, min_home_soc - config.home_soc_hysteresis)
        )
        soc_below_min = home_soc is not None and home_soc < min_home_soc

        # House load checks: use raw consumed power if available (matches Sigenergy YAML),
        # otherwise fall back to computed house baseload.
        consumed_for_gate = (
            snapshot.consumed_power_kw
            if snapshot.consumed_power_kw is not None
            else (house_baseload_kw if house_baseload_kw is not None else 0.0)
        )
        # When already charging and consumed includes EV load, compare baseload against max load
        # and raw consumed against stop_house_load_kw.
        load_ok_to_start = (
            (house_baseload_kw if house_baseload_kw is not None else consumed_for_gate)
            <= config.max_house_load_kw
        )
        load_overload = consumed_for_gate > config.stop_house_load_kw

        pv_ok_to_start = pv_kw >= config.min_solar_power_kw

        # Evaluate START vs KEEP-CHARGING vs STOP
        if not snapshot.charger_is_charging:
            self.state.solar_stop_eligible_since = None

            if not soc_ok_to_start:
                self.state.solar_start_eligible_since = None
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.PAUSED_LOW_HOME_BATTERY,
                        reason=(
                            f"Home battery SOC ({home_soc:.0f}%) below "
                            f"{active_window} minimum ({min_home_soc:.0f}%)."
                        ),
                        active_window=active_window,
                        desired_charging=False if snapshot.charger_is_charging else None,
                        target_current_a=target_current_a,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        diagnostics=base_diag,
                    )
                )

            if not load_ok_to_start:
                self.state.solar_start_eligible_since = None
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.PAUSED_HIGH_HOUSE_LOAD,
                        reason=(
                            f"House load ({house_baseload_kw:.2f} kW) exceeds start limit "
                            f"({config.max_house_load_kw:.1f} kW)."
                        ),
                        active_window=active_window,
                        desired_charging=None,
                        target_current_a=target_current_a,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        diagnostics=base_diag,
                    )
                )

            if not pv_ok_to_start:
                self.state.solar_start_eligible_since = None
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.PAUSED_INSUFFICIENT_SOLAR,
                        reason=(
                            f"Solar PV ({pv_kw:.2f} kW) below start threshold "
                            f"({config.min_solar_power_kw:.1f} kW)."
                        ),
                        active_window=active_window,
                        desired_charging=None,
                        target_current_a=target_current_a,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        diagnostics=base_diag,
                    )
                )

            # All start conditions met! Apply anti-cloud-flicker start delay unless just plugged in.
            if self.state.solar_start_eligible_since is None:
                self.state.solar_start_eligible_since = now

            elapsed = (now - self.state.solar_start_eligible_since).total_seconds()
            if not snapshot.just_plugged_in and elapsed < config.start_delay_seconds:
                remaining = int(config.start_delay_seconds - elapsed)
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.PAUSED_INSUFFICIENT_SOLAR,
                        reason=(
                            f"Solar surplus detected ({pv_kw:.2f} kW PV) — waiting "
                            f"{remaining}s start debounce before starting charger."
                        ),
                        active_window=active_window,
                        desired_charging=None,
                        target_current_a=target_current_a,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        pending_transition="start",
                        diagnostics=base_diag,
                    )
                )

            return self._finish(
                EvDecision(
                    strategy=StrategyMode.SOLAR_CHARGING,
                    reason=(
                        f"Excess solar charging started ({pv_kw:.2f} kW PV, "
                        f"{house_baseload_kw if house_baseload_kw is not None else 0.0:.2f} kW "
                        f"house load, target {target_current_a} A)."
                    ),
                    active_window=active_window,
                    desired_charging=True,
                    target_current_a=target_current_a,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # ------------------------------------------------------------------
        # Currently charging during solar window — check stop conditions
        # ------------------------------------------------------------------
        self.state.solar_start_eligible_since = None

        stop_strategy: StrategyMode | None = None
        stop_reason: str | None = None

        if soc_hard_low or (not pv_ok_to_start and soc_below_min):
            stop_strategy = StrategyMode.PAUSED_LOW_HOME_BATTERY
            stop_reason = (
                f"Home battery SOC ({home_soc:.0f}%) fell below safe threshold "
                f"({min_home_soc:.0f}%)."
            )
        elif load_overload and (not pv_ok_to_start or (excess_solar_kw is not None and excess_solar_kw < 0)):
            stop_strategy = StrategyMode.PAUSED_HIGH_HOUSE_LOAD
            stop_reason = (
                f"Total consumption ({consumed_for_gate:.2f} kW) exceeded stop limit "
                f"({config.stop_house_load_kw:.1f} kW) without enough solar."
            )
        elif not pv_ok_to_start and (
            excess_solar_kw is None or excess_solar_kw < self._min_charge_power_kw(config)
        ):
            stop_strategy = StrategyMode.PAUSED_INSUFFICIENT_SOLAR
            stop_reason = (
                f"Solar PV ({pv_kw:.2f} kW) dropped below {config.min_solar_power_kw:.1f} kW "
                f"with insufficient excess."
            )

        if stop_strategy is not None:
            if self.state.solar_stop_eligible_since is None:
                self.state.solar_stop_eligible_since = now

            elapsed = (now - self.state.solar_stop_eligible_since).total_seconds()
            if elapsed < config.stop_delay_seconds:
                remaining = int(config.stop_delay_seconds - elapsed)
                return self._finish(
                    EvDecision(
                        strategy=StrategyMode.SOLAR_CHARGING,
                        reason=(
                            f"Holding solar charge through brief dip ({stop_reason} "
                            f"Stopping in {remaining}s if sustained)."
                        ),
                        active_window=active_window,
                        desired_charging=True,
                        target_current_a=target_current_a,
                        excess_solar_kw=excess_solar_kw,
                        house_baseload_kw=house_baseload_kw,
                        estimated_ev_kw=estimated_ev_kw,
                        effective_ev_soc=effective_ev_soc,
                        pending_transition="stop",
                        diagnostics=base_diag,
                    )
                )

            self.state.solar_stop_eligible_since = None
            return self._finish(
                EvDecision(
                    strategy=stop_strategy,
                    reason=stop_reason or "Stopping solar charging.",
                    active_window=active_window,
                    desired_charging=False,
                    target_current_a=target_current_a,
                    excess_solar_kw=excess_solar_kw,
                    house_baseload_kw=house_baseload_kw,
                    estimated_ev_kw=estimated_ev_kw,
                    effective_ev_soc=effective_ev_soc,
                    diagnostics=base_diag,
                )
            )

        # Conditions healthy -> continue solar charging
        self.state.solar_stop_eligible_since = None
        return self._finish(
            EvDecision(
                strategy=StrategyMode.SOLAR_CHARGING,
                reason=(
                    f"Solar charging active ({pv_kw:.2f} kW PV, "
                    f"{excess_solar_kw if excess_solar_kw is not None else 0.0:.2f} kW excess, "
                    f"target {target_current_a} A)."
                ),
                active_window=active_window,
                desired_charging=True,
                target_current_a=target_current_a,
                excess_solar_kw=excess_solar_kw,
                house_baseload_kw=house_baseload_kw,
                estimated_ev_kw=estimated_ev_kw,
                effective_ev_soc=effective_ev_soc,
                diagnostics=base_diag,
            )
        )

    def should_apply_current_change(
        self,
        now: datetime,
        target_current_a: int | None,
        current_measured_a: float | None,
        config: EvConfig,
        *,
        force: bool = False,
    ) -> bool:
        """Return True if charger current should be updated, respecting cooldown."""
        if target_current_a is None:
            return False
        if current_measured_a is not None and round(current_measured_a) == target_current_a:
            return False
        if force or self.state.last_current_change_at is None:
            return True
        if self.state.last_commanded_current_a == target_current_a:
            return False
        elapsed = (now - self.state.last_current_change_at).total_seconds()
        return elapsed >= config.current_update_cooldown_seconds

    def record_current_change(self, now: datetime, target_current_a: int) -> None:
        """Record that a current setpoint command was dispatched."""
        self.state.last_current_change_at = now
        self.state.last_commanded_current_a = target_current_a

    def _calculate_solar_current(
        self,
        *,
        snapshot: EvSnapshot,
        config: EvConfig,
        now_time: time,
        in_morning_solar: bool,
        excess_solar_kw: float | None,
        house_baseload_kw: float | None,
    ) -> int:
        """Compute target charging current (Amps) during a solar window."""
        min_a = max(1, int(config.min_charging_current))
        solar_max_a = max(min_a, min(int(config.solar_max_current), int(config.max_charging_current)))

        in_morning_boost = (
            config.enable_morning_battery_boost
            and in_morning_solar
            and in_time_window(now_time, config.morning_boost_start, config.morning_solar_end)
            and (
                snapshot.home_battery_soc is None
                or snapshot.home_battery_soc > config.morning_boost_min_home_soc
            )
        )

        if config.current_control_mode == CurrentControlMode.STEPPED:
            if in_morning_boost:
                return solar_max_a
            consumed_check = (
                house_baseload_kw
                if house_baseload_kw is not None
                else (snapshot.consumed_power_kw if snapshot.consumed_power_kw is not None else 999.0)
            )
            if (
                snapshot.pv_power_kw is not None
                and snapshot.pv_power_kw > config.high_solar_power_kw
                and consumed_check < config.high_solar_max_load_kw
            ):
                return solar_max_a
            return min_a

        # Dynamic Excess Solar Current calculation
        watts_per_amp = max(1.0, float(config.grid_voltage * config.phases))
        if excess_solar_kw is not None and excess_solar_kw > 0:
            dynamic_amps = int((excess_solar_kw * 1000.0) // watts_per_amp)
        else:
            dynamic_amps = min_a

        clamped = max(min_a, min(solar_max_a, dynamic_amps))

        if in_morning_boost:
            # Morning battery-assist floor: at least 11A (or solar_max_a if lower)
            boost_floor = min(11, solar_max_a)
            return max(clamped, boost_floor)

        return clamped

    def _estimate_ev_power_kw(self, snapshot: EvSnapshot, config: EvConfig) -> float:
        """Return measured or estimated active EV charging power in kW."""
        if snapshot.charger_power_kw is not None:
            return round(max(0.0, snapshot.charger_power_kw), 3)
        if snapshot.charger_is_charging and snapshot.charger_current_a is not None:
            kw = (snapshot.charger_current_a * config.grid_voltage * config.phases) / 1000.0
            return round(max(0.0, kw), 3)
        return 0.0

    def _compute_house_baseload_kw(
        self,
        snapshot: EvSnapshot,
        config: EvConfig,
        estimated_ev_kw: float,
    ) -> float | None:
        """Compute non-EV house load in kW."""
        if snapshot.consumed_power_kw is not None:
            if config.consumed_includes_ev_load:
                return round(max(0.0, snapshot.consumed_power_kw - estimated_ev_kw), 3)
            return round(max(0.0, snapshot.consumed_power_kw), 3)
        if snapshot.pv_power_kw is not None and snapshot.grid_power_kw is not None:
            total_load = max(0.0, snapshot.pv_power_kw + snapshot.grid_power_kw)
            return round(max(0.0, total_load - estimated_ev_kw), 3)
        return None

    def _compute_excess_solar_kw(
        self,
        snapshot: EvSnapshot,
        house_baseload_kw: float | None,
        estimated_ev_kw: float,
    ) -> float | None:
        """Compute excess solar available for EV charging in kW."""
        if snapshot.pv_power_kw is not None and house_baseload_kw is not None:
            return round(snapshot.pv_power_kw - house_baseload_kw, 3)
        if snapshot.grid_power_kw is not None:
            # Net export (-grid_power_kw) plus power currently going to EV
            return round((-snapshot.grid_power_kw) + estimated_ev_kw, 3)
        if snapshot.pv_power_kw is not None:
            return round(snapshot.pv_power_kw, 3)
        return None

    def _min_charge_power_kw(self, config: EvConfig) -> float:
        """Minimum power required to charge at min_charging_current."""
        return (config.min_charging_current * config.grid_voltage * config.phases) / 1000.0

    def _classify_window(self, now_time: time, config: EvConfig) -> str:
        """Return human-readable schedule window name."""
        if config.enable_emergency_charging and in_time_window(
            now_time, config.emergency_start, config.emergency_end
        ):
            return "emergency_overnight"
        if config.enable_free_window and in_time_window(
            now_time, config.free_window_start, config.free_window_end
        ):
            return "free_tariff"
        if in_time_window(now_time, config.morning_solar_start, config.morning_solar_end):
            return "morning_solar"
        if in_time_window(now_time, config.afternoon_solar_start, config.afternoon_solar_end):
            return "afternoon_solar"
        if in_time_window(now_time, config.peak_cutoff_start, time(0, 0)):
            return "peak_cutoff"
        return "off_peak_idle"

    @staticmethod
    def _is_car_plugged_in(snapshot: EvSnapshot) -> bool:
        """Determine whether a vehicle is plugged in from charger state or EV plug sensor."""
        if snapshot.charger_is_charging:
            return True
        if snapshot.ev_plugged_in is False:
            return False
        if snapshot.ev_plugged_in is True:
            return True
        return snapshot.charger_is_ready

    def _clear_solar_timers(self) -> None:
        self.state.solar_start_eligible_since = None
        self.state.solar_stop_eligible_since = None

    def _finish(self, decision: EvDecision) -> EvDecision:
        self.state.last_strategy = decision.strategy
        return decision
