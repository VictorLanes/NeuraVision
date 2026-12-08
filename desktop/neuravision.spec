# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller --noconfirm neuravision.spec
from PyInstaller.utils.hooks import collect_dynamic_libs

block_cipher = None

a = Analysis(
    ["run.py"],
    pathex=["."],
    binaries=collect_dynamic_libs("av"),
    datas=[("assets/neuravision.ico", "assets"), ("assets/neuravision.png", "assets")],
    hiddenimports=["PySide6.QtSvg"],
    excludes=["tkinter", "cv2", "matplotlib", "pandas", "scipy", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtMultimedia"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NeuraVision",
    icon="assets/neuravision.ico",
    version="version_info.txt",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="NeuraVision")
