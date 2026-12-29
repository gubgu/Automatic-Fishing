# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

project_dir = Path(SPECPATH)
source_dir = project_dir / "src"
package_resources = source_dir / "automatic_fishing" / "resources"

maa_datas, maa_binaries, maa_hiddenimports = collect_all("maa")
agent_datas, agent_binaries, agent_hiddenimports = collect_all("MaaAgentBinary")

datas = [
    *maa_datas,
    *agent_datas,
    (str(package_resources), "automatic_fishing/resources"),
]
binaries = [*maa_binaries, *agent_binaries]
hiddenimports = [*maa_hiddenimports, *agent_hiddenimports]

a = Analysis(
    [str(project_dir / "packaging_entry.py")],
    pathex=[str(source_dir)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AutomaticFishing",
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
    name="AutomaticFishing",
)
