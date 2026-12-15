#!/usr/bin/env bash
set -euo pipefail
# Build GUI + CLI on Linux.
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
python3 -m PyInstaller --noconfirm --clean swcheck.spec
python3 -m PyInstaller --noconfirm --clean swcheck_cli.spec

echo
echo "GUI: dist/SWCHECK/SWCHECK"
echo "CLI: dist/SWCHECK-CLI/SWCHECK-CLI"
