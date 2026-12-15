import io
import sys
import tempfile
import unittest
from unittest.mock import patch

import swcheck_cli
from classes.i18n import get_language, set_language


class CliLanguageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language(), persist=False)

    def test_language_override_applies_before_help(self):
        for lang, expected in (("en", "Manage workspaces"), ("ru", "Управление объектами")):
            with patch.object(sys, "argv", ["cli", "--lang", lang, "--help"]), \
                    patch("sys.stdout", new_callable=io.StringIO) as stream, \
                    self.assertRaises(SystemExit) as exc:
                swcheck_cli.cli()
            self.assertEqual(exc.exception.code, 0)
            self.assertIn(expected, stream.getvalue())
            if lang == "en":
                self.assertNotRegex(stream.getvalue(), "[А-Яа-я]")

    def test_existing_workspace_name_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            for lang, args in (("ru", ["create", "Склад"]), ("en", ["list"])):
                argv = ["cli", "--lang", lang, "--projects-dir", root, "object", *args]
                with patch.object(sys, "argv", argv), patch("sys.stdout", new_callable=io.StringIO) as output:
                    swcheck_cli.cli()
                self.assertIn("Склад", output.getvalue())
