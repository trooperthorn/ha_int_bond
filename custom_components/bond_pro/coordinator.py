"""Coordinators for the Bond Pro integration.

Two coordinators replace the upstream integration's per-entity timers:

- BondFallbackCoordinator sweeps device state as a single hub-level fallback
  when BPUP push is down (and slowly as a drift check while push is alive).
  Upstream scheduled one timer per entity, so a hub with 8 devices ran ~20
  timers and issued redundant HTTP requests.
- BondTelemetryCoordinator polls bridge telemetry (Wi-Fi RSSI, uptime,
  blue light) that has no push channel at all.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from aiohttp import ClientConnectionError, ClientError, ClientResponseError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)
from homeassistant.util.async_ import gather_with_limited_concurrency

from .bond_async_pro import Bond, BPUPSubscriptions
from .const import (
    DOMAIN,
    FALLBACK_INTERVAL_BPUP_ALIVE,
    FALLBACK_INTERVAL_BPUP_DEAD,
    TELEMETRY_INTERVAL,
)
from .utils import MAX_REQUESTS, BondHub

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)

# The bridge did not answer. An HTTP error status means it did, so those
# failures stay UpdateFailed.
_UNREACHABLE_ERRORS = (ClientConnectionError, TimeoutError, OSError)


class BondFallbackCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Fetch state for every hub device in one sweep.

    The data payload maps device_id -> state dict.  A device missing from the
    payload failed its last fetch and should be considered unavailable.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        hub: BondHub,
        bpup_subs: BPUPSubscriptions,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {hub.bond_id} state",
            update_interval=FALLBACK_INTERVAL_BPUP_DEAD,
        )
        self.hub = hub
        self.bpup_subs = bpup_subs

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch state for all devices with limited concurrency."""
        devices = self.hub.entity_sources
        results = await gather_with_limited_concurrency(
            MAX_REQUESTS,
            *(
                device.api(self.hub.bond).device_state(device.device_id)
                for device in devices
            ),
            return_exceptions=True,
        )
        data: dict[str, dict[str, Any]] = {}
        failures: list[Exception] = []
        for device, result in zip(devices, results, strict=True):
            if isinstance(result, Exception):
                if not isinstance(result, (ClientError, TimeoutError, OSError)):
                    raise result
                failures.append(result)
                _LOGGER.debug(
                    "Fetching state for %s failed: %s", device.device_id, result
                )
                continue
            device.state = result
            data[device.device_id] = result

        if devices and len(failures) == len(devices):
            if all(isinstance(err, _UNREACHABLE_ERRORS) for err in failures):
                raise UpdateFailedUnreachable("Unable to reach the Bond bridge")
            raise UpdateFailed("Every device state request to the Bond bridge failed")

        self._adjust_interval()
        return data

    def _adjust_interval(self) -> None:
        """Poll slowly while BPUP push is alive, quickly when it is not."""
        interval = (
            FALLBACK_INTERVAL_BPUP_ALIVE
            if self.bpup_subs.alive
            else FALLBACK_INTERVAL_BPUP_DEAD
        )
        if self.update_interval != interval:
            _LOGGER.debug("Fallback poll interval set to %s", interval)
            self.update_interval = interval


class BondTelemetryCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll bridge telemetry that is never pushed.

    Payload keys: "wifi" (sys/wifi/sta), "version" (sys/version),
    "bridge" (bridge info, including bluelight), "faults" (sys/faults),
    "power" (sys/power), "indicate" (sys/indicate) and "bpup" (api/bpup).
    Missing keys mean the bridge does not support that endpoint (e.g. Smart
    by Bond devices have no /v2/bridge; products without fault reporting
    return 404 for /v2/sys/faults).
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        bond: Bond,
        hub: BondHub,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {hub.bond_id} telemetry",
            update_interval=TELEMETRY_INTERVAL,
        )
        self.bond = bond
        self.hub = hub
        # Optional endpoints, keyed by payload key.  A key is dropped on its
        # first 404 so products without that endpoint are not re-asked.
        self._optional: dict[str, Callable[[], Awaitable[dict]]] = {
            "faults": bond.faults,
            "power": bond.power,
            "indicate": bond.indicate,
            "bpup": bond.bpup_config,
        }

    def supports(self, key: str) -> bool:
        """Return True while the bridge answers the optional endpoint."""
        return key in self._optional

    @property
    def supports_faults(self) -> bool:
        """Return True if the bridge reports controller faults."""
        return self.supports("faults")

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch bridge telemetry; the endpoints are independent, so in parallel."""
        fetches: dict[str, Callable[[], Awaitable[dict]]] = {
            "version": self.bond.version,
            "wifi": self.bond.wifi_sta,
        }
        if self.hub.is_bridge:
            fetches["bridge"] = self.bond.bridge
        fetches.update(self._optional)
        results = await asyncio.gather(
            *(fetch() for fetch in fetches.values()), return_exceptions=True
        )
        data: dict[str, Any] = {}
        for key, result in zip(fetches, results, strict=True):
            if not isinstance(result, BaseException):
                data[key] = result
            elif (
                key in self._optional
                and isinstance(result, ClientResponseError)
                and result.status == HTTPStatus.NOT_FOUND
            ):
                del self._optional[key]
            elif isinstance(result, _UNREACHABLE_ERRORS):
                raise UpdateFailedUnreachable(
                    f"Unable to fetch bridge telemetry: {result}"
                ) from result
            elif isinstance(result, ClientError):
                raise UpdateFailed(
                    f"Unable to fetch bridge telemetry: {result}"
                ) from result
            else:
                raise result
        return data
