# -*- mode: python ; coding: utf-8 -*-

# PyInstaller spec for the desktop app. `pyinstaller capstone-rag.spec` (or
# build-installer.bat) produces dist\pixeloPDF\pixeloPDF.exe plus its
# dependencies. onedir, not onefile: unpacking the corpus and the Python runtime
# on every launch costs seconds, and the installer can carry a folder as easily
# as a single file.

import os
import sys

from PyInstaller.utils.hooks import collect_data_files

SPEC_ROOT = os.path.abspath(SPECPATH)
if SPEC_ROOT not in sys.path:
    sys.path.insert(0, SPEC_ROOT)

from src.packaging import bundled_datas

# web/dist, VERSION, data files, the redistributable PDFs, and only their seed
# chunks and vectors. Non-redistributable PDFs (OSTEP, marked "bundle": false
# in data/sources.json), uploads and the page cache stay out of the installer.
datas = bundled_datas(SPEC_ROOT)
datas += collect_data_files("webview")

a = Analysis(
    ["desktop.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "clr",
        "webview.platforms.edgechromium",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PySide6", "shiboken6"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="pixeloPDF",
    icon="assets/pixelopdf.ico",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="pixeloPDF",
)
