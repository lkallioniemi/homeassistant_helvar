"""Support for Helvar light devices."""
import logging

import aiohelvar

# Import the device class from the component that you want to support
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    LightEntity,
    ColorMode,
)

from .const import (  # DEFAULT_OFF_GROUP_BLOCK,; DEFAULT_OFF_GROUP_SCENE,; DEFAULT_ON_GROUP_BLOCK,; DEFAULT_ON_GROUP_SCENE,; VALID_OFF_GROUP_SCENES,
    DOMAIN as HELVAR_DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(hass, config, add_entities, discovery_info=None):
    """Not currently used."""


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up Helvar lights from a config entry."""
    router = hass.data[HELVAR_DOMAIN][config_entry.entry_id]

    async def _add():

        router = hass.data[HELVAR_DOMAIN][config_entry.entry_id]

        # Add devices
        # async_add_entities(
        #     # Add groups
        #     HelvarLight(group, None, router)
        #     for group in router.api.groups.groups.values()
        # )

        from homeassistant.helpers import entity_registry as er

        from .device_kinds import is_light, is_relay

        # Relay units used to be added as lights; they are switches now.
        ent_reg = er.async_get(hass)
        for device in router.api.devices.devices.values():
            if is_relay(device):
                stale = ent_reg.async_get_entity_id(
                    "light", HELVAR_DOMAIN, f"{device.address}-light"
                )
                if stale:
                    _LOGGER.info("Removing %s: relay units are switches now", stale)
                    ent_reg.async_remove(stale)

        devices = [
            HelvarLight(device, router)
            for device in router.api.devices.devices.values()
            if is_light(device)
        ]

        _LOGGER.info("Adding %s helvar devices", len(devices))

        async_add_entities(devices)

    router.async_when_ready(_add)


NS_MISSING = 0x00000004  # HelvarNet device state flag: device not present


class HelvarLight(LightEntity):
    """Representation of a Helvar Light."""

    def __init__(self, device: aiohelvar.devices.Device, router):
        """Initialize an HelvarLight."""
        self.router = router
        self.device = device

        self.register_subscription()

    def register_subscription(self):
        """Register subscription."""

        async def async_router_callback_device(device):

            _LOGGER.debug("Received status update for %s", device)

            # PATCH: ignore updates before the entity is added to HA.
            if self.hass is None:
                return
            self.async_write_ha_state()

        self.router.api.devices.register_subscription(
            self.device.address, async_router_callback_device
        )

    @property
    def unique_id(self):
        """
        Return the unique ID of this Helvar light.

        This isn't truly unique as we do not get a serial number or MAC address from the Helvar APIs.

        We use the device's bus network address which is at least guaranteed to be unique at any point in time.

        """
        return f"{self.device.address}-light"

    @property
    def name(self):
        """Return the display name of this light."""
        return self.device.name

    @property
    def available(self):
        """Unavailable while the router reports the device as missing.

        A device that is still configured in Designer but no longer answers on
        the DALI bus (e.g. a replaced fitting) keeps state flag NSMissing
        (0x04); commands to it are silently dropped. The state is re-read every
        few minutes (helvar_events.poll_states), so a device that comes back
        becomes available again on its own.
        """
        try:
            return not int(self.device.state or 0) & NS_MISSING
        except (TypeError, ValueError):
            return True

    @property
    def brightness(self):
        """Return the brightness of the light.

        This method is optional. Removing it indicates to Home Assistant
        that brightness is not supported for this light.
        """

        return self.device.brightness

    @property
    def is_on(self):
        """Return true if light is on."""

        return (self.brightness or 0) > 0

    @property
    def supported_color_modes(self):
        """Colour modes."""

        return [ColorMode.BRIGHTNESS]

    @property
    def color_mode(self):
        """Return the color mode of the light."""

        # We only support brightness for now.
        return ColorMode.BRIGHTNESS

    async def async_turn_on(self, **kwargs):
        """We'll just select scene 1 for a group, for now."""

        brightness = kwargs.get(ATTR_BRIGHTNESS, 255)

        # if self.is_group:
        #     await self._router.api.groups.set_scene(
        #         aiohelvar.parser.address.SceneAddress(
        #             self._group.group_id, DEFAULT_ON_GROUP_BLOCK, DEFAULT_ON_GROUP_SCENE
        #         )
        #     )
        # else:
        # For now, set the device level directly. But we may want to set the device scene as we do with
        # groups.

        await self.router.api.devices.set_device_brightness(
            self.device.address, brightness
        )

    async def async_turn_off(self, **kwargs):
        """Instruct the light to turn off."""

        # if self.is_group:
        #     await self._router.api.groups.set_scene(
        #         aiohelvar.parser.address.SceneAddress(
        #             self._group.group_id,
        #             DEFAULT_OFF_GROUP_BLOCK,
        #             DEFAULT_OFF_GROUP_SCENE,
        #         )
        #     )
        # else:
        # For now, set the device level directly. But we may want to set the device scene as we do with
        # groups.
        await self.router.api.devices.set_device_brightness(self.device.address, 0)

    # async def async_update(self):
    #     """Fetch new state data for this light.

    #     This is the only method that should fetch new data for Home Assistant.
    #     """
    #     # the underlying objects are automatically updated, and all properties read directly from
    #     # those objects.
    #     return True
