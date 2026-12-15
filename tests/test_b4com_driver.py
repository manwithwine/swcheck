import unittest
from classes.vendors.b4com import B4COMDriver


class B4COMDriverTests(unittest.TestCase):
    def test_signal_formats_exclude_thresholds_and_los_flags(self):
        combined = """Intf DDM Lane TxPower RxPower
ce1 Inactive 1 -40.000 +0.189
             2 -40.000 -0.285
"""
        detailed = """Intf DDM Temp AlertMax CritMax CritMin AlertMin
ce1 Inactive +0.00 +0.00 +0.00 +0.00 +0.00
Intf DDM Lane RxPwr AlertMax CritMax CritMin AlertMin
ce1 Inactive 1 +0.189 +4.400 +3.400 -10.301 -12.306
             2 -0.285 +4.400 +3.400 -10.301 -12.306
Intf DDM Lane TxPwr AlertMax CritMax CritMin AlertMin
ce1 Inactive 1 -40.000 +4.400 +3.400 -7.602 -10.400
             2 -40.000 +4.400 +3.400 -7.602 -10.400
Intf DDM Lane Tx Rx-LOS Tx-LOS
ce1 Inactive 1 On Off Off
ce2 Inactive 1 On Off Off
"""
        expected = [{"local_host": "sw", "local_port": "ce1",
                     "TX": "-40.000,-40.000", "RX": "+0.189,-0.285"}]
        for output in (combined, detailed):
            with self.subTest(output=output):
                self.assertEqual(B4COMDriver().parse_signal("sw", output), expected)

    def test_timestamp_removed_anywhere(self):
        raw = "host\n! [execution timestamp : x]\nInterface Name : eth0\n! [execution timestamp : y]\nSystem Name : peer"
        out = B4COMDriver().clean_raw("lldp", raw)
        self.assertNotIn("execution timestamp", out)
        self.assertIn("Interface Name : eth0", out)

    def test_lldp_sample(self):
        hostname = "adm2-leaf-pod4-01\n"
        lldp = """Interface Name               : eth0
Port id type                 : Interface name [GigabitEthernet1/0/1]
System Name                  : adm2-mgmt-asw-ld5
"""
        rows = B4COMDriver().parse_lldp(hostname, lldp)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["local_port"], "eth0")
        self.assertEqual(rows[0]["remote_port"], "GigabitEthernet1/0/1")
        self.assertEqual(rows[0]["remote_host"], "adm2-mgmt-asw-ld5")


if __name__ == "__main__":
    unittest.main()
