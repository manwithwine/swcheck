import io
import sys
import unittest
from unittest.mock import patch

import swcheck_cli as app


class LaunchTests(unittest.TestCase):
    def run_cli(self, args, standalone, exit_code=None):
        output = io.StringIO()
        with (patch.object(sys, "argv", ["SWCHECK-CLI.exe", *args]),
              patch.object(sys, "frozen", True, create=True),
              patch.object(sys, "executable", "SWCHECK-CLI.exe"),
              patch.object(sys, "stdout", output),
              patch.object(sys, "stderr", output),
              patch.object(app, "_standalone_console", return_value=standalone),
              patch("builtins.input", return_value="") as prompt):
            if exit_code is None:
                app.cli()
            else:
                with self.assertRaises(SystemExit) as exc:
                    app.cli()
                self.assertEqual(exc.exception.code, exit_code)
        return output.getvalue(), prompt

    def test_double_click(self):
        text, prompt = self.run_cli([], True)
        for example in ("object list", "check demo-lab", "retry demo-lab", "history demo-lab"):
            self.assertIn("SWCHECK-CLI.exe " + example, text)
        prompt.assert_called_once()
        self.assertIn("Enter", prompt.call_args.args[0])

    def test_shell_without_arguments(self):
        self.run_cli([], False, 2)[1].assert_not_called()

    def test_explicit_help(self):
        self.run_cli(["--help"], True, 0)[1].assert_not_called()

    def test_redirected_stream(self):
        with (patch.object(sys, "frozen", True, create=True),
              patch.object(sys, "stdin", io.StringIO())):
            self.assertFalse(app._standalone_console())
