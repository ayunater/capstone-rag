# -*- mode: python ; coding: utf-8 -*-

# PyInstaller spec for the desktop app. `pyinstaller capstone-rag.spec` (or
# build-installer.bat) produces dist\pixeloPDF\pixeloPDF.exe plus its
# dependencies. onedir, not onefile: unpacking the corpus and the Python runtime
# on every launch costs seconds, and the installer can carry a folder as easily
# as a single file.

from PyInstaller.utils.hooks import collect_data_files

datas = [
    ("web/dist", "web/dist"),      # the built React app served by src.server
    ("data", "data"),              # corpus manifest, questions, PDFs
    ("index", "index"),            # seed vectors and chunks, copied on first run
]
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
