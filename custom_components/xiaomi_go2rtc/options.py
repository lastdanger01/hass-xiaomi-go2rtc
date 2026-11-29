"""Options flow for the xiaomi_go2rtc integration.

The options flow is where the cameras are managed after the setup. It lists
the cameras of the Xiaomi account again and lets the user pick which ones
should be in Home Assistant. A camera that is deselected loses its entity,
and its go2rtc stream is left alone unless this integration created it.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, OptionsFlow
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import Go2RtcClient, Go2RtcError, XiaomiCamera
from .const import (
    CONF_CAMERAS,
    CONF_GO2RTC_URL,
    CONF_REGION,
    CONF_RTSP_URL,
    CONF_STREAM_PREFIX,
    DEFAULT_GO2RTC_URL,
    DEFAULT_REGION,
    DEFAULT_RTSP_URL,
    REGIONS,
)

CONNECTION_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_GO2RTC_URL, default=DEFAULT_GO2RTC_URL): str,
        vol.Required(CONF_REGION, default=DEFAULT_REGION): vol.In(
            {key: key for key in REGIONS}
        ),
        vol.Optional(CONF_RTSP_URL, default=DEFAULT_RTSP_URL): str,
        vol.Optional(CONF_STREAM_PREFIX, default="xiaomi_cam"): str,
    }
)


async def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
    """Return the options flow of one config entry."""
    return XiaomiGo2RtcOptionsFlow(config_entry)


class XiaomiGo2RtcOptionsFlow(OptionsFlow):
    """Handle the options of one go2rtc connection."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialise the options flow."""
        self._entry = config_entry
        self._cameras: list[XiaomiCamera] = []

    def _value(self, key: str, default: Any) -> Any:
        """Return one setting of the entry, the options win."""
        if key in self._entry.options:
            return self._entry.options[key]
        return self._entry.data.get(key, default)

    async def _list_cameras(self) -> list[XiaomiCamera]:
        """Return the cameras of every Xiaomi account go2rtc holds a token for."""
        session = async_get_clientsession(self.hass)
        client = Go2RtcClient.create(
            self._value(CONF_GO2RTC_URL, DEFAULT_GO2RTC_URL), session
        )
        try:
            users = await client.list_xiaomi_users()
        except Go2RtcError:
            return []

        region = self._value(CONF_REGION, DEFAULT_REGION)
        cameras: list[XiaomiCamera] = []
        seen: set[str] = set()
        for user_id in users:
            try:
                found = await client.list_xiaomi_cameras(user_id, region)
            except Go2RtcError:
                continue
            for camera in found:
                key = camera.did or camera.url
                if key in seen:
                    continue
                seen.add(key)
                cameras.append(camera)
        return cameras

    def _current_selection(self) -> list[dict[str, Any]]:
        """Return the cameras that are currently selected."""
        for source in (self._entry.options, self._entry.data):
            selection = source.get(CONF_CAMERAS)
            if isinstance(selection, list):
                return [item for item in selection if isinstance(item, dict)]
        return []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Show the menu of the options."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["connection", "cameras"],
        )

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Manage the go2rtc connection settings."""
        if user_input is not None:
            data = dict(self._entry.options)
            data.update(user_input)
            return self.async_create_entry(title="", data=data)

        current = {
            CONF_GO2RTC_URL: self._value(CONF_GO2RTC_URL, DEFAULT_GO2RTC_URL),
            CONF_REGION: self._value(CONF_REGION, DEFAULT_REGION),
            CONF_RTSP_URL: self._value(CONF_RTSP_URL, DEFAULT_RTSP_URL),
            CONF_STREAM_PREFIX: self._value(CONF_STREAM_PREFIX, "xiaomi_cam"),
        }

        return self.async_show_form(
            step_id="connection",
            data_schema=self.add_suggested_values_to_schema(
                CONNECTION_SCHEMA, current
            ),
        )

    async def async_step_cameras(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Let the user pick the cameras that should be in Home Assistant."""
        errors: dict[str, str] = {}

        try:
            self._cameras = await self._list_cameras()
        except Go2RtcError:
            errors["base"] = "cannot_connect"
            self._cameras = []

        if not self._cameras and not errors:
            errors["base"] = "no_cameras"

        if user_input is not None and self._cameras:
            selected = user_input.get(CONF_CAMERAS) or []
            if not selected:
                errors["base"] = "no_camera_selected"
            else:
                data = dict(self._entry.options)
                data[CONF_CAMERAS] = [
                    {
                        "name": camera.name,
                        "url": camera.url,
                        "info": camera.info,
                        "ip": camera.ip,
                        "mac": camera.mac,
                        "did": camera.did,
                        "model": camera.model,
                    }
                    for camera in self._cameras
                    if camera.url in selected
                ]
                return self.async_create_entry(title="", data=data)

        options = {camera.url: camera.name for camera in self._cameras}
        current = {
            item.get("url")
            for item in self._current_selection()
            if item.get("url")
        }
        default = [url for url in options if url in current] or list(options)

        schema = vol.Schema(
            {
                vol.Required(CONF_CAMERAS, default=default): cv.multi_select(options)
            }
        )

        return self.async_show_form(
            step_id="cameras",
            data_schema=schema,
            errors=errors,
        )


__all__ = ["XiaomiGo2RtcOptionsFlow", "async_get_options_flow"]
