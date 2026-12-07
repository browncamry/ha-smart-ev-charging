"""Select entities for Smart EV Charger Optimizer (Charging Mode & Current Regulation)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_CHARGING_MODE,
    CONF_CURRENT_CONTROL_MODE,
    ChargingMode,
    CurrentControlMode,
    DEFAULT_CHARGING_MODE,
    DEFAULT_CURRENT_CONTROL_MODE,
    DOMAIN,
    NAME,
)
from .coordinator import SmartEvCoordinator


@dataclass(frozen=True, kw_only=True)
class SmartEvSelectDescription(SelectEntityDescription):
    """Describes an option-backed select entity."""

    option_key: str
    default: str
    requires_solar: bool = False
    requires_charger_current: bool = False


SELECTS: tuple[SmartEvSelectDescription, ...] = (
    SmartEvSelectDescription(
        key="charging_mode",
        name="Charging Mode",
        icon="mdi:ev-station",
        option_key=CONF_CHARGING_MODE,
        default=DEFAULT_CHARGING_MODE.value,
        options=[m.value for m in ChargingMode],
    ),
    SmartEvSelectDescription(
        key="current_control_mode",
        name="Solar Current Control Mode",
        icon="mdi:tune",
        option_key=CONF_CURRENT_CONTROL_MODE,
        default=DEFAULT_CURRENT_CONTROL_MODE.value,
        options=[m.value for m in CurrentControlMode],
        requires_solar=True,
        requires_charger_current=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart EV select entities."""
    coordinator: SmartEvCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        SmartEvSelect(coordinator, entry, desc)
        for desc in SELECTS
        if (not desc.requires_charger_current or coordinator.has_charger_current)
        and (not desc.requires_solar or coordinator.has_solar)
    ]
    async_add_entities(entities)


class SmartEvSelect(CoordinatorEntity[SmartEvCoordinator], SelectEntity):
    """Option-backed select entity for Smart EV Charger Optimizer."""

    entity_description: SmartEvSelectDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartEvCoordinator,
        entry: ConfigEntry,
        description: SmartEvSelectDescription,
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
    def current_option(self) -> str:
        val = str(
            self.coordinator._cfg(
                self.entity_description.option_key, self.entity_description.default
            )
        )
        if self.options and val not in self.options:
            return self.entity_description.default
        return val

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_option(
            self.entity_description.option_key, option
        )
