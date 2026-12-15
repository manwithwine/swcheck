import unittest
from unittest.mock import patch

from classes.vendors.registry import detect_driver, LEGACY_DETECTION_COMMANDS


class FakeDevice:
    def __init__(self, outputs):
        self.ip = "172.16.6.28"
        self.outputs = outputs
        self.calls = []

    def send_detection_command(self, command):
        self.calls.append(command)
        return self.outputs.get(command, "")


class VendorDetectionLegacyTests(unittest.TestCase):
    def test_probe_order_is_original_order(self):
        self.assertEqual(
            LEGACY_DETECTION_COMMANDS,
            ("show version", "show ver | i BCOM", "dis version | i HUAWEI"),
        )

    def test_huawei_detected_from_show_version(self):
        dev = FakeDevice({"show version": "Huawei Versatile Routing Platform Software"})
        driver = detect_driver(dev)
        self.assertEqual(driver.vendor_id, "huawei")
        self.assertEqual(dev.calls, ["show version"])

    def test_b4com_detected_on_second_probe(self):
        dev = FakeDevice({"show version": "generic output", "show ver | i BCOM": "BCOM NOS 7.0"})
        driver = detect_driver(dev)
        self.assertEqual(driver.vendor_id, "b4com")
        self.assertEqual(dev.calls[:2], ["show version", "show ver | i BCOM"])

    def test_aquarius_uses_b4tech_driver(self):
        dev = FakeDevice({"show version": "Aquarius AQ-N3000 software"})
        driver = detect_driver(dev)
        self.assertEqual(driver.vendor_id, "b4tech")

    def test_command_echo_does_not_false_match_b4com(self):
        dev = FakeDevice({
            "show version": "generic output",
            "show ver | i BCOM": "<CE6866>show ver | i BCOM\n^\nError: Unrecognized command found at '^' position.",
            "dis version | i HUAWEI": "HUAWEI Versatile Routing Platform Software",
        })
        driver = detect_driver(dev)
        self.assertEqual(driver.vendor_id, "huawei")
        self.assertEqual(dev.calls, list(LEGACY_DETECTION_COMMANDS))


if __name__ == "__main__":
    unittest.main()
