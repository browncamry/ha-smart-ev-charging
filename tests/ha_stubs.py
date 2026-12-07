"""Lightweight Home Assistant stubs for running unit tests without HA core installed."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import sys
import types
from typing import Any


@dataclass
class FakeState:
    """Minimal stand-in for homeassistant.core.State."""

    state: str
    attributes: dict[str, Any] = field(default_factory=dict)


class FakeStateMachine:
    """Minimal stand-in for hass.states."""

    def __init__(self) -> None:
        self._states: dict[str, FakeState] = {}

    def set(
        self, entity_id: str, state: str, attributes: dict[str, Any] | None = None
    ) -> None:
        self._states[entity_id] = FakeState(state=state, attributes=attributes or {})

    def get(self, entity_id: str) -> FakeState | None:
        return self._states.get(entity_id)


class FakeServiceRegistry:
    """Minimal stand-in for hass.services that records calls."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self._registered: set[tuple[str, str]] = set()

    async def async_call(
        self,
        domain: str,
        service: str,
        service_data: dict[str, Any],
        blocking: bool = False,
        return_response: bool = False,
    ) -> Any:
        self.calls.append((domain, service, dict(service_data)))
        return None

    def has_service(self, domain: str, service: str) -> bool:
        return (domain, service) in self._registered

    def async_register(
        self, domain: str, service: str, handler: Any, schema: Any = None
    ) -> None:
        self._registered.add((domain, service))


class FakeConfigEntries:
    """Minimal stand-in for hass.config_entries."""

    def async_update_entry(
        self, entry: FakeConfigEntry, *, data: Any = None, options: Any = None
    ) -> None:
        if data is not None:
            entry.data = dict(data)
        if options is not None:
            entry.options = dict(options)


class FakeHass:
    """Minimal stand-in for HomeAssistant."""

    def __init__(self) -> None:
        self.states = FakeStateMachine()
        self.services = FakeServiceRegistry()
        self.config_entries = FakeConfigEntries()
        self.data: dict[str, Any] = {}
        self.storage: dict[str, Any] = {}
        self.tracked_listeners: list[tuple[list[str], Any]] = []

    def async_create_task(self, coro: Any) -> Any:
        try:
            loop = asyncio.get_running_loop()
            return loop.create_task(coro)
        except RuntimeError:
            coro.close()
            return None


@dataclass
class FakeConfigEntry:
    """Minimal stand-in for homeassistant.config_entries.ConfigEntry."""

    entry_id: str = "test_ev_entry_1"
    data: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)


def install_ha_stubs(now_fn: Any | None = None) -> None:
    """Install minimal homeassistant stub modules into sys.modules."""
    if "homeassistant" in sys.modules:
        if now_fn is not None:
            sys.modules["homeassistant.util.dt"].now = now_fn
        return

    ha = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha

    if "voluptuous" not in sys.modules:
        try:
            import voluptuous  # noqa: F401
        except ImportError:
            vol = types.ModuleType("voluptuous")
            vol.Schema = lambda x: x
            vol.Required = lambda key, default=None: key
            vol.Optional = lambda key, default=None, description=None: key
            vol.All = lambda *args: args
            vol.Range = lambda **kwargs: kwargs
            vol.Coerce = lambda t: t
            vol.UNDEFINED = object()
            sys.modules["voluptuous"] = vol

    const = types.ModuleType("homeassistant.const")
    const.STATE_ON = "on"
    const.STATE_OFF = "off"
    const.STATE_UNKNOWN = "unknown"
    const.STATE_UNAVAILABLE = "unavailable"
    sys.modules["homeassistant.const"] = const

    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = FakeHass
    core.ServiceCall = object
    core.Event = object
    core.CALLBACK_TYPE = Any
    core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = core

    config_entries = types.ModuleType("homeassistant.config_entries")
    config_entries.ConfigEntry = FakeConfigEntry
    config_entries.ConfigFlow = type("ConfigFlow", (), {})
    config_entries.OptionsFlow = type("OptionsFlow", (), {})
    sys.modules["homeassistant.config_entries"] = config_entries

    helpers = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers

    event_mod = types.ModuleType("homeassistant.helpers.event")

    def _track_state_change(hass: FakeHass, entity_ids: list[str], action: Any) -> Any:
        entry = (list(entity_ids), action)
        hass.tracked_listeners.append(entry)

        def _unsub() -> None:
            if entry in hass.tracked_listeners:
                hass.tracked_listeners.remove(entry)

        return _unsub

    event_mod.async_track_state_change_event = _track_state_change
    sys.modules["homeassistant.helpers.event"] = event_mod

    storage_mod = types.ModuleType("homeassistant.helpers.storage")

    class FakeStore:
        def __init__(self, hass: FakeHass, version: int, key: str) -> None:
            self._hass = hass
            self._key = key

        async def async_load(self) -> Any:
            return self._hass.storage.get(self._key)

        async def async_save(self, data: Any) -> None:
            self._hass.storage[self._key] = data

    storage_mod.Store = FakeStore
    sys.modules["homeassistant.helpers.storage"] = storage_mod

    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")

    class FakeDataUpdateCoordinator:
        def __class_getitem__(cls, item: Any) -> Any:
            return cls

        def __init__(
            self,
            hass: FakeHass,
            logger: Any,
            *,
            name: str,
            update_interval: Any = None,
        ) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data: Any = None

        async def async_request_refresh(self) -> None:
            self.data = await self._async_update_data()

        async def async_config_entry_first_refresh(self) -> None:
            self.data = await self._async_update_data()

    uc_mod.DataUpdateCoordinator = FakeDataUpdateCoordinator
    sys.modules["homeassistant.helpers.update_coordinator"] = uc_mod

    util_mod = types.ModuleType("homeassistant.util")
    dt_mod = types.ModuleType("homeassistant.util.dt")
    dt_mod.now = now_fn or datetime.now
    dt_mod.parse_datetime = datetime.fromisoformat
    util_mod.dt = dt_mod
    sys.modules["homeassistant.util"] = util_mod
    sys.modules["homeassistant.util.dt"] = dt_mod
