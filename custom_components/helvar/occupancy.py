"""Occupancy from Helvar PIR / multisensors, polled over the main HelvarNet session.

A PIR is a DIGIDIM device with subdevices (cluster.router.subnet.device.sub).
C:151 (Query Inputs) on the PIR subdevice answers 0 (no motion) or 1 (motion);
other subdevices answer error 11 (does not exist). Which subdevice is the PIR
differs per model (subdevice 2 on a 311), so they are found by probing 1-4
once discovery has finished. Each subdevice that answers gets an occupancy
binary sensor, polled every POLL_INTERVAL.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .aiohelvar_patches import query_input
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

OCCUPANCY_PARTS = {"311", "312", "320", "321"}  # PIR, multisensors, occupancy sensors
SUBDEVICES = range(1, 5)
POLL_INTERVAL = timedelta(seconds=2)
PROBE_TIMEOUT = 3.0
NS_MISSING = 0x00000004


@dataclass(frozen=True)
class OccupancyPoint:
    address: str  # subdevice address without "@", e.g. "1.4.1.57.2"
    device_address: str  # e.g. "1.4.1.57"
    device_name: str
    name: str  # entity name


def _is_occupancy_device(device) -> bool:
    part = getattr(getattr(device, "type", None), "part_number", None)
    return device.protocol == "DIGIDIM" and part in OCCUPANCY_PARTS


def _is_missing(device) -> bool:
    try:
        return bool(int(device.state or 0) & NS_MISSING)
    except (TypeError, ValueError):
        return False


async def async_discover(api) -> list[OccupancyPoint]:
    """Probe the subdevices of every PIR/multisensor the router can reach."""
    points: list[OccupancyPoint] = []
    for address, device in list(api.devices.devices.items()):
        if not _is_occupancy_device(device):
            continue
        base = str(address).lstrip("@")
        name = (device.name or base).strip()
        if _is_missing(device):
            _LOGGER.info("Not adding occupancy for %s (%s): router reports it missing", base, name)
            continue
        found = []
        for sub in SUBDEVICES:
            try:
                value = await query_input(api, f"{base}.{sub}", PROBE_TIMEOUT)
            except (asyncio.TimeoutError, ConnectionError):
                continue
            if value is not None:
                found.append(f"{base}.{sub}")
        for sub_address in found:
            label = name if len(found) == 1 else f"{name} {sub_address.rsplit('.', 1)[1]}"
            points.append(OccupancyPoint(sub_address, base, name, label))
        _LOGGER.info("Occupancy inputs on %s (%s): %s", base, name, found or "none")
    return points


class HelvarOccupancyCoordinator(DataUpdateCoordinator[dict[str, int | None]]):
    """Poll the PIR inputs."""

    def __init__(self, hass, entry, points: list[OccupancyPoint]) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="Helvar occupancy",
            update_interval=POLL_INTERVAL,
        )
        self.points = points

    async def _async_update_data(self) -> dict[str, int | None]:
        router = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        api = getattr(router, "api", None)
        if api is None or not api.connected:
            raise UpdateFailed("Helvar router not connected")
        result: dict[str, int | None] = {}
        for point in self.points:
            try:
                result[point.address] = await query_input(api, point.address, PROBE_TIMEOUT)
            except asyncio.TimeoutError:
                result[point.address] = None
            except ConnectionError as err:
                raise UpdateFailed(f"Helvar router not connected: {err}") from err
        return result
