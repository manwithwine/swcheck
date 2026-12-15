# -*- mode: python ; coding: utf-8 -*-
import sys
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

a = Analysis(
    ["swcheck_cli.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=(collect_submodules("classes.vendors") + collect_submodules("classes.integrations") + collect_submodules("classes")),
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name="SWCHECK-CLI", debug=False, bootloader_ignore_signals=False,
    strip=False, upx=True, console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, upx_exclude=[], name="SWCHECK-CLI")
