"""Tunable numeric threshold entities for Smart EV Charger Optimizer."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfElectricCurrent, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_AFTERNOON_MAX_EV_SOC,
    CONF_AFTERNOON_MIN_HOME_SOC,
    CONF_EMERGENCY_MIN_EV_SOC,
    CONF_MAX_CHARGING_CURRENT,
    CONF_MAX_HOUSE_LOAD_KW,
    CONF_MIN_CHARGING_CURRENT,
    CONF_MIN_SOLAR_POWER_KW,
    CONF_MORNING_MIN_HOME_SOC,
    CONF_SOLAR_MAX_CURRENT,
    DEFAULT_AFTERNOON_MAX_EV_SOC,
    DEFAULT_AFTERNOON_MIN_HOME_SOC,
    DEFAULT_EMERGENCY_MIN_EV_SOC,
    DEFAULT_MAX_CHARGING_CURRENT,
    DEFAULT_MAX_HOUSE_LOAD_KW,
    DEFAULT_MIN_CHARGING_CURRENT,
    DEFAULT_MIN_SOLAR_POWER_KW,
    DEFAULT_MORNING_MIN_HOME_SOC,
    DEFAULT_SOLAR_MAX_CURRENT,
    DOMAIN,
    NAME,
)
from .coordinator import SmartEvCoordinator


@dataclass(frozen=True, kw_only=True)
class SmartEvNumberDescription(NumberEntityDescription):
    """Describes an option-backed numeric control."""

    option_key: str
    default: float
    as_int: bool = False
    requires_solar: bool = False
    requires_home_battery: bool = False
    requires_ev_soc: bool = False
    requires_charger_current: bool = False


NUMBERS: tuple[SmartEvNumberDescription, ...] = (
    SmartEvNumberDescription(
        key="min_solar_power_kw",
        name="Min Solar PV to Start",
        icon="mdi:solar-power",
        option_key=CONF_MIN_SOLAR_POWER_KW,
        default=DEFAULT_MIN_SOLAR_POWER_KW,
        native_min_value=0.5,
        native_max_value=20.0,
        native_step=0.5,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        mode=NumberMode.BOX,
        requires_solar=True,
    ),
    SmartEvNumberDescription(
        key="max_house_load_kw",
        name="Max House Load to Start",
        icon="mdi:home-lightning-bolt-outline",
        option_key=CONF_MAX_HOUSE_LOAD_KW,
        default=DEFAULT_MAX_HOUSE_LOAD_KW,
        native_min_value=0.5,
        native_max_value=15.0,
        native_step=0.5,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        mode=NumberMode.BOX,
        requires_solar=True,
    ),
    SmartEvNumberDescription(
        key="morning_min_home_soc",
        name="Morning Min Home Battery SOC",
        icon="mdi:battery-50",
        option_key=CONF_MORNING_MIN_HOME_SOC,
        default=DEFAULT_MORNING_MIN_HOME_SOC,
        native_min_value=0,
        native_max_value=100,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        requires_home_battery=True,
    ),
    SmartEvNumberDescription(
        key="afternoon_min_home_soc",
        name="Afternoon Min Home Battery SOC",
        icon="mdi:battery-80",
        option_key=CONF_AFTERNOON_MIN_HOME_SOC,
        default=DEFAULT_AFTERNOON_MIN_HOME_SOC,
        native_min_value=0,
        native_max_value=100,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        requires_home_battery=True,
    ),
    SmartEvNumberDescription(
        key="afternoon_max_ev_soc",
        name="Afternoon Max EV SOC Target",
        icon="mdi:car-electric-outline",
        option_key=CONF_AFTERNOON_MAX_EV_SOC,
        default=DEFAULT_AFTERNOON_MAX_EV_SOC,
        native_min_value=20,
        native_max_value=100,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        requires_ev_soc=True,
    ),
    SmartEvNumberDescription(
        key="emergency_min_ev_soc",
        name="Overnight Emergency EV SOC Threshold",
        icon="mdi:battery-alert-variant-outline",
        option_key=CONF_EMERGENCY_MIN_EV_SOC,
        default=DEFAULT_EMERGENCY_MIN_EV_SOC,
        native_min_value=5,
        native_max_value=80,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        requires_ev_soc=True,
    ),
    SmartEvNumberDescription(
        key="min_charging_current",
        name="Min Charging Current",
        icon="mdi:current-ac",
        option_key=CONF_MIN_CHARGING_CURRENT,
        default=float(DEFAULT_MIN_CHARGING_CURRENT),
        as_int=True,
        native_min_value=6,
        native_max_value=32,
        native_step=1,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        mode=NumberMode.BOX,
        requires_charger_current=True,
    ),
    SmartEvNumberDescription(
        key="solar_max_current",
        name="Max Solar Charging Current",
        icon="mdi:solar-power-variant",
        option_key=CONF_SOLAR_MAX_CURRENT,
        default=float(DEFAULT_SOLAR_MAX_CURRENT),
        as_int=True,
        native_min_value=6,
        native_max_value=32,
        native_step=1,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        mode=NumberMode.SLIDER,
        requires_solar=True,
        requires_charger_current=True,
    ),
    SmartEvNumberDescription(
        key="max_charging_current",
        name="Max Boost / Free Window Current",
        icon="mdi:flash",
        option_key=CONF_MAX_CHARGING_CURRENT,
        default=float(DEFAULT_MAX_CHARGING_CURRENT),
        as_int=True,
        native_min_value=6,
        native_max_value=32,
        native_step=1,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        mode=NumberMode.BOX,
        requires_charger_current=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Smart EV number entities."""
    coordinator: SmartEvCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for desc in NUMBERS:
        if desc.requires_solar and not coordinator.has_solar:
            continue
        if desc.requires_home_battery and not coordinator.has_home_battery:
            continue
        if desc.requires_ev_soc and not coordinator.has_ev_soc:
            continue
        if desc.requires_charger_current and not coordinator.has_charger_current:
            continue
        entities.append(SmartEvNumber(coordinator, entry, desc))
    async_add_entities(entities)


class SmartEvNumber(CoordinatorEntity[SmartEvCoordinator], NumberEntity):
    """Option-backed number entity for Smart EV Charger Optimizer."""

    entity_description: SmartEvNumberDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SmartEvCoordinator,
        entry: ConfigEntry,
        description: SmartEvNumberDescription,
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
    def native_value(self) -> float:
        raw = self.coordinator._cfg(
            self.entity_description.option_key, self.entity_description.default
        )
        return float(raw)

    async def async_set_native_value(self, value: float) -> None:
        stored = int(round(value)) if self.entity_description.as_int else float(value)
        await self.coordinator.async_set_option(
            self.entity_description.option_key, stored
        )
