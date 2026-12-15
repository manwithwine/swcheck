#!/usr/bin/env bash
# Сборка только CLI (SWCHECK-CLI) для Linux, без Qt.
# Бинарник работает на системах с glibc не старее, чем на машине сборки:
# собирайте на самом старом дистрибутиве из целевых.
set -euo pipefail
PYTHON="${PYTHON:-python3}"
"$PYTHON" -m venv .venv-build
. .venv-build/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-cli.txt pyinstaller==6.5.0 pyinstaller-hooks-contrib==2025.1
python -m PyInstaller --noconfirm --clean swcheck_cli.spec
echo
echo "CLI: dist/SWCHECK-CLI/SWCHECK-CLI"
