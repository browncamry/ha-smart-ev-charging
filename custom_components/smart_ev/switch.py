"""Control switches for Smart EV Charger Optimizer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_AUTOMATION_ENABLED,
    CONF_DRY_RUN,
    CONF_ENABLE_EMERGENCY_CHARGING,
    CONF_ENABLE_FREE_WINDOW,
    CONF_ENABLE_HVAC_LOAD_SHEDDING,
    CONF_ENABLE_MORNING_BATTERY_BOOST,
    CONF_FREE_WINDOW_AUTO_CHARGE,
    DEFAULT_AUTOMATION_ENABLED,
    DEFAULT_DRY_RUN,
    DEFAULT_ENABLE_EMERGENCY_CHARGING,
    DEFAULT_ENABLE_FREE_WINDOW,
    DEFAULT_ENABLE_HVAC_LOAD_SHEDDING,
    DEFAULT_ENABLE_MORNING_BATTERY_BOOST,
    DEFAULT_FREE_WINDOW_AUTO_CHARGE,
    DOMAIN,
    NAME,
)
from .coordinator import SmartEvCoordinator


@dataclass(frozen=True, kw_only=True)
class SmartEvSwitchDescription(SwitchEntityDescription):
    """Describes an option-backed Smart EV switch."""

    option_key: str
    default: bool
    requires_hvac: bool = False
    requires_ev_soc: bool = False
    requires_home_battery: bool = False


SWITCHES: tuple[SmartEvSwitchDescription, ...] = (
    SmartEvSwitchDescription(
        key="automation_enabled",
        name="Automation Enabled",
        icon="mdi:auto-mode",
        option_key=CONF_AUTOMATION_ENABLED,
        default=DEFAULT_AUTOMATION_ENABLED,
    ),
    SmartEvSwitchDescription(
        key="dry_run",
        name="Dry-Run Mode (Advise Only)",
        icon="mdi:test-tube",
        option_key=CONF_DRY_RUN,
        default=DEFAULT_DRY_RUN,
    ),
    SmartEvSwitchDescription(
        key="enable_free_window",
        name="Free Tariff Window Enabled",
        icon="mdi:cash-off",
        option_key=CONF_ENABLE_FREE_WINDOW,
        default=DEFAULT_ENABLE_FREE_WINDOW,
    ),
    SmartEvSwitchDescription(
        key="free_window_auto_charge",
        name="Auto-Charge in Free Window",
        icon="mdi:ev-plug-type2",
        option_key=CONF_FREE_WINDOW_AUTO_CHARGE,
        default=DEFAULT_FREE_WINDOW_AUTO_CHARGE,
    ),
    SmartEvSwitchDescription(
        key="enable_emergency_charging",
        name="Overnight Low-SOC Emergency Charging",
        icon="mdi:battery-charging-low",
        option_key=CONF_ENABLE_EMERGENCY_CHARGING,
        default=DEFAULT_ENABLE_EMERGENCY_CHARGING,
        requires_ev_soc=True,
    ),
    SmartEvSwitchDescription(
        key="enable_hvac_load_shedding",
        name="HVAC Load-Shedding",
        icon="mdi:air-conditioner",
        option_key=CONF_ENABLE_HVAC_LOAD_SHEDDING,
        default=DEFAULT_ENABLE_HVAC_LOAD_SHEDDING,
        requires_hvac=True,
    ),
    SmartEvSwitchDescription(
        key="enable_morning_battery_boost",
        name="Morning Battery-Assist Boost",
        icon="mdi:battery-arrow-up",
        option_key=CONF_ENABLE_MORNING_BATTERY_BOOST,
        default=DEFAULT_ENABLE_MORNING_BATTERY_BOOST,
        requires_home_battery=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart EV switch entities."""
    coordinator: SmartEvCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for desc in SWITCHES:
        if desc.requires_hvac and not coordinator.has_hvac:
            continue
        if desc.requires_ev_soc and not coordinator.has_ev_soc:
            continue
        if desc.requires_home_battery and not coordinator.has_home_battery:
            continue
        entities.append(SmartEvSwitch(coordinator, entry, desc))
    async_add_entities(entities)


class SmartEvSwitch(CoordinatorEntity[SmartEvCoordinator], SwitchEntity):
    """Option-backed switch entity for Smart EV Charger Optimizer."""

    entity_description: SmartEvSwitchDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartEvCoordinator,
        entry: ConfigEntry,
        description: SmartEvSwitchDescription,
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
    def is_on(self) -> bool:
        return bool(
            self.coordinator._cfg(
                self.entity_description.option_key, self.entity_description.default
            )
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_option(self.entity_description.option_key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_option(self.entity_description.option_key, False)
