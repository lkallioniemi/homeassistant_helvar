"""Binary sensors: occupancy from PIRs, and rain from the Helvar 942 analogue input."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .helvar_inputs import AnalogueInput, async_get_coordinators, convert
from .occupancy import HelvarOccupancyCoordinator, OccupancyPoint, async_discover
from .sensor import weather_device_info


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the rain sensor."""
    router = hass.data[DOMAIN][entry.entry_id]

    async def _add():
        coordinators = await async_get_coordinators(hass, entry, {"rain"})
        async_add_entities(
            HelvarRainSensor(coordinator, entry, item)
            for coordinator in coordinators
            for item in coordinator.inputs
        )

        points = await async_discover(router.api)
        if points:
            occupancy = HelvarOccupancyCoordinator(hass, entry, points)
            await occupancy.async_refresh()
            async_add_entities(HelvarOccupancySensor(occupancy, point) for point in points)

    router.async_when_ready(_add)


class HelvarRainSensor(CoordinatorEntity, BinarySensorEntity):
    """Rain yes/no."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.MOISTURE

    def __init__(self, coordinator, entry, item: AnalogueInput) -> None:
        super().__init__(coordinator)
        self._item = item
        self._attr_name = item.name
        self._attr_unique_id = f"{item.address}-input-{item.key}"
        self._attr_device_info = weather_device_info(entry)

    @property
    def _raw(self):
        return (self.coordinator.data or {}).get(self._item.address)

    @property
    def available(self) -> bool:
        raw = self._raw
        return super().available and raw is not None and raw >= 0

    @property
    def is_on(self):
        return convert(self._item.kind, self._raw)

    @property
    def extra_state_attributes(self):
        return {"helvar_address": f"@{self._item.address}", "raw_level": self._raw}


class HelvarOccupancySensor(CoordinatorEntity, BinarySensorEntity):
    """Motion / presence from a Helvar PIR subdevice (C:151: 0 = clear, 1 = detected)."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    def __init__(self, coordinator, point: OccupancyPoint) -> None:
        super().__init__(coordinator)
        self._point = point
        self._attr_name = f"{point.name} occupancy"
        self._attr_unique_id = f"{point.address}-occupancy"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"sensor-{point.device_address}")},
            name=point.device_name,
            manufacturer="Helvar",
        )

    @property
    def _raw(self):
        return (self.coordinator.data or {}).get(self._point.address)

    @property
    def available(self) -> bool:
        return super().available and self._raw is not None

    @property
    def is_on(self):
        raw = self._raw
        return None if raw is None else raw > 0

    @property
    def extra_state_attributes(self):
        return {"helvar_address": f"@{self._point.address}", "raw_value": self._raw}
