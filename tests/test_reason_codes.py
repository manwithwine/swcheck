import unittest
import pandas as pd
from classes.excel_handler import ExcelHandler


class ReasonCodeTests(unittest.TestCase):
    def handler(self):
        return ExcelHandler("dummy.xlsx")

    def base_df(self):
        df = pd.DataFrame([{
            "local_host": "leaf01", "local_port": "port20",
            "remote_host": "leaf02", "remote_port": "xe20",
            "current_remote_host": "leaf02", "current_remote_port": "xe20",
            "status": "OK", "current_TX": None, "current_RX": None,
            "status_TX": None, "status_RX": None, "port_status": "up",
            "reason_code": None,
        }])
        return df

    def test_ok(self):
        df = self.handler()._assign_reason_codes(self.base_df())
        self.assertEqual(df.loc[0, "reason_code"], "OK")

    def test_wrong_port_and_signal(self):
        df = self.base_df()
        df.loc[0, "current_remote_port"] = "xe21"
        df.loc[0, "status_RX"] = "BAD"
        df = self.handler()._assign_reason_codes(df)
        self.assertEqual(df.loc[0, "reason_code"], "WRONG_REMOTE_PORT;SIGNAL_CRITICAL")

    def test_missing_lldp(self):
        df = self.base_df()
        df.loc[0, "current_remote_host"] = None
        df.loc[0, "current_remote_port"] = None
        df = self.handler()._assign_reason_codes(df)
        self.assertEqual(df.loc[0, "reason_code"], "LLDP_MISSING")

    def test_device_parser_error_propagates_when_hostname_known(self):
        df = self.handler()._assign_reason_codes(
            self.base_df(),
            [{"local_host": "leaf01", "reason_code": "PARSER_FAILED"}],
        )
        self.assertEqual(df.loc[0, "reason_code"], "PARSER_FAILED")


if __name__ == "__main__":
    unittest.main()
