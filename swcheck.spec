# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller-сборка SWCHECK для Windows и Linux.

Важно: PyInstaller собирает приложение под текущую ОС. Поэтому этот же spec
используется и там, и там, но Windows build запускается на Windows, Linux build —
на Linux.
"""

import os
import sys
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

# ICO нужен для Windows. На Linux параметр icon не обязателен и может
# интерпретироваться по-разному разными версиями PyInstaller.
exe_icon = "assets/icon.ico" if sys.platform.startswith("win") else None


a = Analysis(
    ["swcheck.py"],
    pathex=["."],
    binaries=[],
    # assets: шрифты IBM Plex (OFL), значок. Путь внутри сборки — assets/.
    datas=[("assets", "assets")],
    hiddenimports=(
        collect_submodules("classes.vendors")
        + collect_submodules("classes.integrations")
        + collect_submodules("classes")
        + collect_submodules("gui")
    ),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SWCHECK",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=exe_icon,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SWCHECK",
)
