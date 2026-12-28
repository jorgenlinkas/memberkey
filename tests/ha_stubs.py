"""Minimal Home Assistant stand-ins so unit tests can import the integration."""

from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace
from typing import Any


def install_homeassistant_stubs() -> None:
    """Register import stubs once if Home Assistant is not installed."""
    if "homeassistant" in sys.modules and getattr(
        sys.modules["homeassistant"], "_memberkey_stub", False
    ):
        return
    try:
        import homeassistant  # noqa: F401
        import voluptuous  # noqa: F401
        return
    except ImportError:
        pass

    ha = ModuleType("homeassistant")
    ha._memberkey_stub = True  # type: ignore[attr-defined]
    sys.modules["homeassistant"] = ha

    config_entries = ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        def __init__(
            self,
            *,
            data: dict[str, Any] | None = None,
            options: dict[str, Any] | None = None,
            unique_id: str | None = None,
            entry_id: str = "entry-1",
        ) -> None:
            self.data = data or {}
            self.options = options or {}
            self.unique_id = unique_id
            self.entry_id = entry_id
            self.reauth_started = 0

        def async_start_reauth(self, hass: Any) -> None:
            self.reauth_started += 1

    class ConfigFlow:
        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
            super().__init_subclass__(**kwargs)
            cls._domain = domain

        def __init__(self) -> None:
            self.hass = None
            self.unique_id = None
            self.context: dict[str, Any] = {}
            self._reauth_entry: ConfigEntry | None = None

        def _get_reauth_entry(self) -> ConfigEntry:
            assert self._reauth_entry is not None
            return self._reauth_entry

        async def async_set_unique_id(self, unique_id: str) -> None:
            self.unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            return None

        def _abort_if_unique_id_mismatch(self) -> None:
            entry = self._get_reauth_entry()
            if entry.unique_id and self.unique_id and entry.unique_id != self.unique_id:
                raise AbortFlow("unique_id_mismatch")

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_abort(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "abort", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

        def async_update_reload_and_abort(
            self, entry: ConfigEntry, **kwargs: Any
        ) -> dict[str, Any]:
            return {
                "type": "abort",
                "reason": "reauth_successful",
                "entry": entry,
                **kwargs,
            }

    class OptionsFlow:
        def __init__(self) -> None:
            self.config_entry = None

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

    class AbortFlow(Exception):
        def __init__(self, reason: str) -> None:
            super().__init__(reason)
            self.reason = reason

    config_entries.ConfigEntry = ConfigEntry
    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    sys.modules["homeassistant.config_entries"] = config_entries

    core = ModuleType("homeassistant.core")

    def callback(func: Any) -> Any:
        return func

    core.callback = callback
    core.HomeAssistant = object
    core.Event = object
    sys.modules["homeassistant.core"] = core

    data_entry_flow = ModuleType("homeassistant.data_entry_flow")
    data_entry_flow.FlowResult = dict
    data_entry_flow.AbortFlow = AbortFlow
    sys.modules["homeassistant.data_entry_flow"] = data_entry_flow

    helpers = ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers
    ha.helpers = helpers  # type: ignore[attr-defined]

    config_validation = ModuleType("homeassistant.helpers.config_validation")

    def config_entry_only_config_schema(domain: str) -> Any:
        return {domain: dict}

    config_validation.config_entry_only_config_schema = config_entry_only_config_schema
    sys.modules["homeassistant.helpers.config_validation"] = config_validation
    helpers.config_validation = config_validation  # type: ignore[attr-defined]

    event = ModuleType("homeassistant.helpers.event")

    def async_track_state_change_event(*_args: Any, **_kwargs: Any) -> Any:
        return lambda: None

    event.async_track_state_change_event = async_track_state_change_event
    sys.modules["homeassistant.helpers.event"] = event
    helpers.event = event  # type: ignore[attr-defined]

    selector = ModuleType("homeassistant.helpers.selector")

    class TextSelectorType:
        PASSWORD = "password"

    class TextSelectorConfig:
        def __init__(self, type: str | None = None, **kwargs: Any) -> None:
            self.type = type

    class TextSelector:
        def __init__(self, config: TextSelectorConfig | None = None) -> None:
            self.config = config or TextSelectorConfig()

        def __call__(self, value: Any) -> Any:
            return value

    class EntitySelectorConfig:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    class EntitySelector:
        def __init__(self, config: EntitySelectorConfig | None = None) -> None:
            self.config = config

        def __call__(self, value: Any) -> Any:
            return value

    selector.TextSelectorType = TextSelectorType
    selector.TextSelectorConfig = TextSelectorConfig
    selector.TextSelector = TextSelector
    selector.EntitySelectorConfig = EntitySelectorConfig
    selector.EntitySelector = EntitySelector
    sys.modules["homeassistant.helpers.selector"] = selector

    aiohttp_client = ModuleType("homeassistant.helpers.aiohttp_client")

    def async_get_clientsession(hass: Any) -> Any:
        return SimpleNamespace()

    aiohttp_client.async_get_clientsession = async_get_clientsession
    sys.modules["homeassistant.helpers.aiohttp_client"] = aiohttp_client
