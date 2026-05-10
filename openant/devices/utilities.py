"""
Non specific device helper functions
"""
import json
from typing import Union
from ..devices import device_profiles
from ..devices.common import DeviceType, Node


def auto_create_device(
    node: Node,
    device_id: int,
    device_type: Union[DeviceType, int, str],
    trans_type: int = 0,
    **kwargs,
):
    """
    Auto instantiates ANT+ device object based on supplied parameters

    :param node Node: USB ANT node
    :param device_id int: device ID or 0 for first found
    :param device_type Union[DeviceType, int, str]: device type as a DeviceType, device type int or DeviceType.name
    :param trans_type int: transmission type
    :param kwargs: forwarded to the device profile constructor; only keys
        accepted by that constructor are passed (silently dropped otherwise)
        so callers can supply profile-specific options without knowing the
        target device type ahead of time.
    :raises ValueError: profile object for device does not exist - needs creating
    """
    if isinstance(device_type, int):
        dt = DeviceType(device_type)
    elif isinstance(device_type, str):
        dt = DeviceType[device_type]
    else:
        dt = device_type

    if dt not in device_profiles:
        raise ValueError(f"{dt} not in device profiles {list(device_profiles.keys())}")

    profile = device_profiles[dt]

    # Filter kwargs to only those the target constructor accepts so callers
    # can pass a generic option bag without per-profile knowledge.
    import inspect
    accepted = set(inspect.signature(profile).parameters)
    filtered = {k: v for k, v in kwargs.items() if k in accepted}

    return profile(node, device_id=device_id, trans_type=trans_type, **filtered)


def read_json(json_file):
    try:
        with open(json_file, "r") as f:
            parsed = json.load(f)
        return parsed
    except FileNotFoundError:
        return False
