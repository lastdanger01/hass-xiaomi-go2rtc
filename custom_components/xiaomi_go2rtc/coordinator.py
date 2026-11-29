"""Data coordinator for the xiaomi_go2rtc integration.

The coordinator owns the go2rtc client and the list of cameras. It refreshes
the camera list from the Xiaomi cloud (through go2rtc) and keeps the go2rtc
streams in sync with it.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
import logging
from typing import Any

from aiohttp import ClientSession
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Go2RtcClient, Go2RtcError, XiaomiCamera
from .const import (
    ATTR_CAMERA_IP,
    ATTR_DID,
    ATTR_MAC,
    ATTR_MODEL,
    ATTR_STREAM_NAME,
    ATTR_XIAOMI_NAME,
    CONF_CAMERAS,
    CONF_GO2RTC_URL,
    CONF_REGION,
    CONF_RTSP_URL,
    CONF_STREAM_PREFIX,
    DEFAULT_REGION,
    DEFAULT_RTSP_URL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

# How often the camera list is refreshed. The Xiaomi cloud is not polled for
# anything else, so this is deliberately slow.
SCAN_INTERVAL_SECONDS = 300


class XiaomiGo2RtcCoordinator(DataUpdateCoordinator[list[dict[str, Any]]]):
    """Keep the go2rtc streams and the camera list in sync."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        session: ClientSession,
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=_timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.entry = entry
        self.session = session
        self.go2rtc_url: str = entry.data[CONF_GO2RTC_URL]
        self.region: str = entry.data.get(CONF_REGION) or DEFAULT_REGION
        self.rtsp_base_url: str = entry.data.get(CONF_RTSP_URL) or DEFAULT_RTSP_URL
        self.stream_prefix: str = entry.data.get(CONF_STREAM_PREFIX) or "xiaomi_cam"
        self.client = Go2RtcClient.create(self.go2rtc_url, session)
        self.cameras: list[dict[str, Any]] = []
        self.ws_tasks: set[asyncio.Task] = set()

    def webrtc_ws_url(self, stream_name: str) -> str:
        """Return the go2rtc WebSocket URL for one stream."""
        base = self.go2rtc_url.rstrip("/")
        if base.startswith("https://"):
            base = "wss://" + base[len("https://") :]
        elif base.startswith("http://"):
            base = "ws://" + base[len("http://") :]
        return f"{base}/api/ws?src={stream_name}"

    async def get_frame(self, stream_name: str) -> bytes | None:
        """Return a JPEG snapshot of a stream."""
        return await self.client.get_frame(stream_name)

    async def _async_update_data(self) -> list[dict[str, Any]]:
        """Refresh the camera list and the go2rtc streams."""
        try:
            users = await self.client.list_xiaomi_users()
        except Go2RtcError as err:
            raise UpdateFailed(f"cannot reach go2rtc: {err}") from err

        if not users:
            _LOGGER.debug("go2rtc holds no Xiaomi token, keeping the current cameras")
            return self.cameras

        user_id = users[0]

        try:
            cloud_cameras = await self.client.list_xiaomi_cameras(user_id, self.region)
        except Go2RtcError as err:
            raise UpdateFailed(f"cannot list the Xiaomi cameras: {err}") from err

        cameras = await self._sync_streams(cloud_cameras)
        self.cameras = cameras
        return cameras

    async def _sync_streams(
        self, cloud_cameras: list[XiaomiCamera]
    ) -> list[dict[str, Any]]:
        """Make the go2rtc streams match the cameras of the account.

        A stream is only written when it is missing. Existing streams are left
        alone: they may carry a resolved P2P signature that the refresher
        maintains, and rewriting them would throw that signature away.
        """
        try:
            config = await self.client.get_config()
        except Go2RtcError as err:
            raise UpdateFailed(f"cannot read the go2rtc config: {err}") from err

        existing = config.get("streams") or {}

        cameras: list[dict[str, Any]] = []
        for camera in cloud_cameras:
            stream_name = self._stream_name(camera)
            if stream_name not in existing:
                try:
                    await self.client.set_stream_sources(stream_name, [camera.url])
                except Go2RtcError as err:
                    _LOGGER.error(
                        "Cannot create the go2rtc stream %s: %s", stream_name, err
                    )
                    continue

            cameras.append(
                {
                    ATTR_STREAM_NAME: stream_name,
                    ATTR_XIAOMI_NAME: camera.name,
                    ATTR_CAMERA_IP: camera.ip,
                    ATTR_DID: camera.did,
                    ATTR_MODEL: camera.model,
                    ATTR_MAC: camera.mac,
                }
            )

        return cameras

    def _stream_name(self, camera: XiaomiCamera) -> str:
        """Return the go2rtc stream name of one camera.

        The IP is only used to make the name readable. The identity of a
        camera is its did, because a camera changes its IP over time.
        """
        if camera.ip:
            suffix = camera.ip.rsplit(".", 1)[-1]
            if suffix.isdigit():
                return f"{self.stream_prefix}{suffix}"
        if camera.did:
            return f"{self.stream_prefix}{camera.did}"
        return f"{self.stream_prefix}_camera"

    async def add_camera(self, camera: XiaomiCamera) -> str:
        """Add one camera to go2rtc and return its stream name."""
        stream_name = self._stream_name(camera)
        await self.client.set_stream_sources(stream_name, [camera.url])
        return stream_name

    async def remove_camera(self, stream_name: str) -> None:
        """Remove one camera's stream from go2rtc."""
        with suppress(Go2RtcError):
            await self.client.delete_stream(stream_name)

    async def close(self) -> None:
        """Release everything the coordinator holds."""
        for task in list(self.ws_tasks):
            task.cancel()
        self.ws_tasks.clear()


def _timedelta(seconds: int) -> Any:
    """Return a timedelta, kept separate to avoid a top-level import."""
    from datetime import timedelta

    return timedelta(seconds=seconds)


__all__ = ["XiaomiGo2RtcCoordinator"]
