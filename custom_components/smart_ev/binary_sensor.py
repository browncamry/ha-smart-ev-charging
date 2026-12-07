"""Binary sensors for Smart EV Charger Optimizer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, StrategyMode
from .coordinator import SmartEvCoordinator
from .models import EvDecision


@dataclass(frozen=True, kw_only=True)
class SmartEvBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Smart EV binary sensor."""

    is_on_fn: Callable[[SmartEvCoordinator, EvDecision], bool]
    requires_hvac: bool = False
    requires_solar: bool = False


BINARY_SENSORS: tuple[SmartEvBinarySensorDescription, ...] = (
    SmartEvBinarySensorDescription(
        key="charging_recommended",
        name="Charging Recommended",
        icon="mdi:lightning-bolt",
        is_on_fn=lambda coord, dec: dec.desired_charging is True,
    ),
    SmartEvBinarySensorDescription(
        key="solar_surplus_charging",
        name="Solar Surplus Charging",
        icon="mdi:white-balance-sunny",
        is_on_fn=lambda coord, dec: dec.strategy == StrategyMode.SOLAR_CHARGING,
        requires_solar=True,
    ),
    SmartEvBinarySensorDescription(
        key="hvac_load_shedding_active",
        name="HVAC Load-Shedding Active",
        icon="mdi:air-conditioner",
        is_on_fn=lambda coord, dec: dec.strategy == StrategyMode.PAUSED_HVAC,
        requires_hvac=True,
    ),
    SmartEvBinarySensorDescription(
        key="emergency_charging_active",
        name="Emergency Charging Active",
        icon="mdi:battery-alert",
        is_on_fn=lambda coord, dec: dec.strategy == StrategyMode.EMERGENCY_CHARGING,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart EV binary sensor entities."""
    coordinator: SmartEvCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        SmartEvBinarySensor(coordinator, entry, desc)
        for desc in BINARY_SENSORS
        if (not desc.requires_hvac or coordinator.has_hvac)
        and (not desc.requires_solar or coordinator.has_solar)
    ]
    async_add_entities(entities)


class SmartEvBinarySensor(CoordinatorEntity[SmartEvCoordinator], BinarySensorEntity):
    """Binary sensor backed by SmartEvCoordinator."""

    entity_description: SmartEvBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartEvCoordinator,
        entry: ConfigEntry,
        description: SmartEvBinarySensorDescription,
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
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.entity_description.is_on_fn(self.coordinator, self.coordinator.data)
