import tempfile
import unittest
from pathlib import Path
from classes.diagnostics import DebugRecorder


class DiagnosticsTests(unittest.TestCase):
    def test_raw_output_is_written_per_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = DebugRecorder(Path(tmp) / "run")
            recorder.record("10.0.0.1", "lldp", "show lldp neighbors", "RAW-LINE")
            files = list((Path(tmp) / "run" / "10.0.0.1").glob("lldp__*.txt"))
            self.assertEqual(len(files), 1)
            self.assertIn("RAW-LINE", files[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
