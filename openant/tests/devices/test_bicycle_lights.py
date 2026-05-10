import unittest
from unittest.mock import MagicMock

from openant.devices.bicycle_lights import (
    BicycleLights,
    BicycleLightsData,
    BicycleLightsCapabilities,
    LightBeam,
    LightMode,
    LightType,
    BatteryWarning,
)


def _make_lights(auto_request_pages=None):
    """Build a BicycleLights without opening an ANT channel."""
    node = MagicMock()
    inst = BicycleLights.__new__(BicycleLights)
    inst.node = node
    inst.name = "bicycle_lights"
    inst.device_id = 0
    inst.auto_request_pages = auto_request_pages
    inst._received_pages = set()
    inst.data = {
        "lights": BicycleLightsData(),
        "lights_capabilities": BicycleLightsCapabilities(),
        "sub_lights": {},
    }
    inst.channel = MagicMock()
    inst.send_acknowledged_data = MagicMock()
    return inst


class BicycleLightsAutoRequest(unittest.TestCase):
    def _requested_page_numbers(self, send_mock):
        # Page 70 (0x46) request format places the requested page in byte 6
        return [call.args[0][6] for call in send_mock.call_args_list]

    def test_disabled_when_auto_request_pages_is_none(self):
        inst = _make_lights(auto_request_pages=None)
        BicycleLights.on_data(inst, [0x50, 0, 0, 0, 0, 0, 0, 0])
        BicycleLights.on_data(inst, [0x51, 0, 0, 0, 0, 0, 0, 0])
        inst.send_acknowledged_data.assert_not_called()

    def test_fires_on_common_pages_80_and_81(self):
        inst = _make_lights(auto_request_pages=[0x02])
        BicycleLights.on_data(inst, [0x50, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(self._requested_page_numbers(inst.send_acknowledged_data), [0x02])

        inst.send_acknowledged_data.reset_mock()
        BicycleLights.on_data(inst, [0x51, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(self._requested_page_numbers(inst.send_acknowledged_data), [0x02])

    def test_does_not_fire_on_unrelated_pages(self):
        inst = _make_lights(auto_request_pages=[0x02])
        BicycleLights.on_data(inst, [0x01, 0, 0, 0, 0, 0, 0, 0])
        BicycleLights.on_data(inst, [0x52, 0, 0, 0, 0, 0, 0, 0])
        BicycleLights.on_data(inst, [0x53, 0, 0, 0, 0, 0, 0, 0])
        inst.send_acknowledged_data.assert_not_called()

    def test_drops_pages_already_received(self):
        inst = _make_lights(auto_request_pages=[0x02, 0x04, 0x06])

        # First 0x50 — none of the targets seen yet, request all three
        BicycleLights.on_data(inst, [0x50, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(
            self._requested_page_numbers(inst.send_acknowledged_data),
            [0x02, 0x04, 0x06],
        )

        # Page 2 arrives -> drop it from future requests
        BicycleLights.on_data(inst, [0x02, 0, 0, 0, 0, 0, 0, 0])
        inst.send_acknowledged_data.reset_mock()
        BicycleLights.on_data(inst, [0x51, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(
            self._requested_page_numbers(inst.send_acknowledged_data),
            [0x04, 0x06],
        )

        # Pages 4 and 6 arrive -> nothing left to request
        BicycleLights.on_data(inst, [0x04, 0, 0, 0, 0, 0, 0, 0])
        BicycleLights.on_data(inst, [0x06, 0, 0, 0, 0, 0, 0, 0])
        inst.send_acknowledged_data.reset_mock()
        BicycleLights.on_data(inst, [0x50, 0, 0, 0, 0, 0, 0, 0])
        inst.send_acknowledged_data.assert_not_called()

    def test_request_uses_known_light_index(self):
        inst = _make_lights(auto_request_pages=[0x02])
        # Simulate having received page 1 first, learning light_index = 5
        page_1 = [0x01, 0x05, 0x00, 0x00, 0xFF, 0xFF, 0x00, 0xFF]
        BicycleLights.on_data(inst, page_1)
        self.assertEqual(inst.data["lights"].light_index, 5)

        BicycleLights.on_data(inst, [0x50, 0, 0, 0, 0, 0, 0, 0])
        sent = inst.send_acknowledged_data.call_args_list[0].args[0]
        # Byte 1 of common page 70 is the Light Index in this profile
        self.assertEqual(sent[1], 0x05)
        self.assertEqual(sent[6], 0x02)
        self.assertEqual(sent[0], 0x46)


class BicycleLightsPage1Decode(unittest.TestCase):
    def test_decodes_taillight_slow_flash_low_battery(self):
        inst = _make_lights()
        # battery=Low (4) << 5 | type=Taillight (2) << 2 | radar (0) << 1 = 0x88
        # mode=SlowFlash (6) << 2 | beam=Low (0) << 1 = 0x18
        BicycleLights.on_data(inst, [0x01, 0x01, 0x88, 0x00, 0xFF, 0xFF, 0x18, 50])
        d = inst.data["lights"]
        self.assertEqual(d.light_index, 1)
        self.assertEqual(d.light_type, LightType.Taillight)
        self.assertEqual(d.battery_status, BatteryWarning.Low)
        self.assertEqual(d.beam, LightBeam.Low)
        self.assertEqual(d.mode, LightMode.SlowFlash)
        self.assertEqual(d.intensity, 50)
        self.assertFalse(d.bike_radar_support)

    def test_custom_mode_falls_into_custom_bucket(self):
        inst = _make_lights()
        # mode=50 (custom range 48-63), beam=High
        b6 = (50 << 2) | (1 << 1)
        BicycleLights.on_data(inst, [0x01, 0, 0, 0, 0xFF, 0xFF, b6, 100])
        self.assertEqual(inst.data["lights"].mode, LightMode.Custom)
        self.assertEqual(inst.data["lights"].mode_raw, 50)
        self.assertEqual(inst.data["lights"].beam, LightBeam.High)


if __name__ == "__main__":
    unittest.main()
