import unittest
import re
from unittest.mock import Mock, patch
from classes.device import Device
from classes.vendors.b4tech import B4TECHDriver
from classes.vendors.huawei import HuaweiDriver
from classes.vendors.cisco import CiscoDriver
from classes.vendors.b4com import B4COMDriver


class FakeDevice:
    def __init__(self, outputs=None):
        self.ip = "192.0.2.10"
        self.outputs = outputs or {}
        self.commands = []

    def send_command(self, command):
        self.commands.append(command)
        return self.outputs.get(command, "")


class VendorSessionTests(unittest.TestCase):
    def test_waits_for_cli_prompt_instead_of_ssh_banner(self):
        connection = Mock()
        connection.base_prompt = "Authorized access only"
        connection.find_prompt.return_value = "leaf-01#"
        device = Device("192.0.2.10", "test", "test")
        with patch("classes.device.ConnectHandler", return_value=connection):
            self.assertTrue(device.connect())
        device.send_command("terminal length 0")
        pattern = connection.send_command.call_args.kwargs["expect_string"]
        self.assertEqual(connection.base_prompt, "leaf-01#")
        self.assertIsNone(re.search(pattern, "Authorized access only"))
        self.assertIsNotNone(re.search(pattern, "terminal length 0\nleaf-01#"))
        prompt_pattern = connection.find_prompt.call_args.kwargs["pattern"]
        for prompt in ("leaf-01#", "<BGW-01>", "[BGW-01]"):
            self.assertIsNotNone(re.search(prompt_pattern, prompt))

    def test_precommands_are_restored(self):
        self.assertEqual(HuaweiDriver.pre_commands, ("screen-length 0 temporary",))
        self.assertEqual(CiscoDriver.pre_commands, ("terminal length 0",))
        self.assertEqual(B4COMDriver.pre_commands, ("terminal length 0",))
        self.assertEqual(B4TECHDriver.pre_commands, ("terminal length 0",))

    def test_huawei_precommand_runs_before_collection(self):
        d = FakeDevice({
            "display sysname": "SW-HUAWEI-01",
            "display lldp neighbor brief": "",
            "display interface transceiver brief": "",
            "display interface brief": "",
        })
        HuaweiDriver().collect(d)
        self.assertEqual(d.commands[0], "screen-length 0 temporary")
        self.assertEqual(d.commands[1:], [
            "display sysname",
            "display lldp neighbor brief",
            "display interface transceiver brief",
            "display interface brief",
        ])

    def test_aq_n3000_is_b4tech_family(self):
        driver = B4TECHDriver()
        self.assertTrue(driver.matches_detection("show version", "Aquarius AQ-N3000 software release"))
        self.assertTrue(driver.matches_detection("show version", "B4TECH Network OS"))

    def test_cisco_transceiver_command_is_present(self):
        self.assertEqual(CiscoDriver.commands["signal"], "show interface transceiver details")


if __name__ == "__main__":
    unittest.main()
