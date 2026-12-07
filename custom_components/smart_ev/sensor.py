"""Diagnostic and telemetry sensors for Smart EV Charger Optimizer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfElectricCurrent, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import SmartEvCoordinator
from .models import EvDecision


@dataclass(frozen=True, kw_only=True)
class SmartEvSensorDescription(SensorEntityDescription):
    """Describes a Smart EV sensor."""

    value_fn: Callable[[SmartEvCoordinator, EvDecision], Any]
    attrs_fn: Callable[[SmartEvCoordinator, EvDecision], dict[str, Any]] | None = None
    requires_ev_soc: bool = False
    requires_solar: bool = False


def _recommended_action(decision: EvDecision) -> str:
    if decision.desired_charging is True:
        return "start"
    if decision.desired_charging is False:
        return "stop"
    return "hold"


SENSORS: tuple[SmartEvSensorDescription, ...] = (
    SmartEvSensorDescription(
        key="active_strategy",
        name="Active Strategy",
        icon="mdi:ev-station",
        value_fn=lambda coord, dec: dec.strategy.value,
        attrs_fn=lambda coord, dec: {
            "dry_run": coord.dry_run,
            "automation_enabled": coord.automation_enabled,
            "active_window": dec.active_window,
            "recommended_action": _recommended_action(dec),
            "desired_charging": dec.desired_charging,
            "target_current_a": dec.target_current_a,
            "pending_transition": dec.pending_transition,
            "last_action": coord.last_action,
            "last_actions": list(coord.last_actions),
            "last_action_at": (
                coord.last_action_at.isoformat() if coord.last_action_at else None
            ),
            **dec.diagnostics,
        },
    ),
    SmartEvSensorDescription(
        key="recommended_charging_action",
        name="Recommended Charging Action",
        icon="mdi:car-electric",
        value_fn=lambda coord, dec: _recommended_action(dec),
        attrs_fn=lambda coord, dec: {
            "dry_run": coord.dry_run,
            "target_current_a": dec.target_current_a,
            "strategy": dec.strategy.value,
            "pending_transition": dec.pending_transition,
        },
    ),
    SmartEvSensorDescription(
        key="last_action",
        name="Last Action",
        icon="mdi:history",
        value_fn=lambda coord, dec: coord.last_action[:255],
        attrs_fn=lambda coord, dec: {
            "dry_run": coord.dry_run,
            "full_action": coord.last_action,
            "last_actions": list(coord.last_actions),
            "last_action_at": (
                coord.last_action_at.isoformat() if coord.last_action_at else None
            ),
            "action_history": list(coord.action_history),
        },
    ),
    SmartEvSensorDescription(
        key="decision_reason",
        name="Decision Reason",
        icon="mdi:message-text-outline",
        value_fn=lambda coord, dec: dec.reason[:255],
        attrs_fn=lambda coord, dec: {
            "dry_run": coord.dry_run,
            "full_reason": dec.reason,
            "active_window": dec.active_window,
            "last_action": coord.last_action,
        },
    ),
    SmartEvSensorDescription(
        key="active_window",
        name="Active Tariff Window",
        icon="mdi:clock-outline",
        value_fn=lambda coord, dec: dec.active_window,
    ),
    SmartEvSensorDescription(
        key="excess_solar_power",
        name="Excess Solar Power",
        icon="mdi:solar-power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=2,
        value_fn=lambda coord, dec: dec.excess_solar_kw,
        attrs_fn=lambda coord, dec: {
            "house_baseload_kw": dec.house_baseload_kw,
            "estimated_ev_kw": dec.estimated_ev_kw,
        },
        requires_solar=True,
    ),
    SmartEvSensorDescription(
        key="house_baseload_power",
        name="House Baseload Power",
        icon="mdi:home-lightning-bolt",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=2,
        value_fn=lambda coord, dec: dec.house_baseload_kw,
    ),
    SmartEvSensorDescription(
        key="target_current",
        name="Target Charging Current",
        icon="mdi:current-ac",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        value_fn=lambda coord, dec: dec.target_current_a,
    ),
    SmartEvSensorDescription(
        key="cached_ev_soc",
        name="Cached EV Battery SOC",
        icon="mdi:car-electric",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda coord, dec: (
            dec.effective_ev_soc
            if dec.effective_ev_soc is not None
            else coord.cached_ev_soc
        ),
        attrs_fn=lambda coord, dec: {
            "last_updated": (
                coord.cached_ev_soc_updated_at.isoformat()
                if coord.cached_ev_soc_updated_at
                else None
            ),
        },
        requires_ev_soc=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart EV sensor entities."""
    coordinator: SmartEvCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        SmartEvSensor(coordinator, entry, desc)
        for desc in SENSORS
        if (not desc.requires_ev_soc or coordinator.has_ev_soc)
        and (not desc.requires_solar or coordinator.has_solar)
    ]
    async_add_entities(entities)


class SmartEvSensor(CoordinatorEntity[SmartEvCoordinator], SensorEntity):
    """Sensor entity backed by SmartEvCoordinator."""

    entity_description: SmartEvSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartEvCoordinator,
        entry: ConfigEntry,
        description: SmartEvSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer="Smart EV",
            model="Solar & Tariff EV Optimizer",
        )

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator, self.coordinator.data)
