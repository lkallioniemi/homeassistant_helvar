"""Decide which Home Assistant platform a Helvar load device belongs to."""
from __future__ import annotations

# Screens are driven like the button panels: see blinds.py.


def is_blind(device) -> bool:
    """490 Blinds Controller channel."""
    part = getattr(getattr(device, "type", None), "part_number", None)
    return device.protocol == "DIGIDIM" and part == "490"


def is_virtual_switch(device) -> bool:
    """DALI device of unknown type 0xFF: in this installation a virtual on/off status
    (e.g. "V: Status Weerstation"), not a lamp."""
    from aiohelvar.static import UNKNOWN_DALI_TYPE

    return device.protocol == "DALI" and device.type == UNKNOWN_DALI_TYPE


# DIGIDIM relay outputs: on/off loads (e.g. a meeting room's cooling), not lamps.
RELAY_PARTS = {"492", "498", "458/SW8"}


def is_relay(device) -> bool:
    part = getattr(getattr(device, "type", None), "part_number", None)
    return device.protocol == "DIGIDIM" and part in RELAY_PARTS


def is_switch(device) -> bool:
    return is_virtual_switch(device) or is_relay(device)


def is_light(device) -> bool:
    return device.is_load and not is_blind(device) and not is_switch(device)
