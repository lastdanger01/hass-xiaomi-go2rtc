"""Options flow for the xiaomi_go2rtc integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow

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

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_GO2RTC_URL, default=DEFAULT_GO2RTC_URL): str,
        vol.Required(CONF_REGION, default=DEFAULT_REGION): vol.In(
            {key: key for key in REGIONS}
        ),
        vol.Optional(CONF_RTSP_URL, default=DEFAULT_RTSP_URL): str,
        vol.Optional(CONF_STREAM_PREFIX, default="xiaomi_cam"): str,
    }
)


class XiaomiGo2RtcOptionsFlow(OptionsFlow):
    """Handle the options of one go2rtc connection."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialise the options flow."""
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Manage the options."""
        if user_input is not None:
            data = dict(self._entry.data)
            data.update(user_input)
            # Keep the camera selection: it is part of the entry, not of the
            # options, and a reconfigure must not drop it.
            data[CONF_CAMERAS] = self._entry.data.get(CONF_CAMERAS, [])
            return self.async_create_entry(title="", data=data)

        current = {
            CONF_GO2RTC_URL: self._entry.data.get(CONF_GO2RTC_URL, DEFAULT_GO2RTC_URL),
            CONF_REGION: self._entry.data.get(CONF_REGION, DEFAULT_REGION),
            CONF_RTSP_URL: self._entry.data.get(CONF_RTSP_URL, DEFAULT_RTSP_URL),
            CONF_STREAM_PREFIX: self._entry.data.get(CONF_STREAM_PREFIX, "xiaomi_cam"),
        }

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, current
            ),
        )


__all__ = ["XiaomiGo2RtcOptionsFlow"]
