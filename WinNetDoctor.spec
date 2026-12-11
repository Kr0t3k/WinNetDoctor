# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build definition:  pyinstaller --noconfirm --clean WinNetDoctor.spec
# Produces a fast-starting --onedir distribution: dist/WinNetDoctor/WinNetDoctor.exe

import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH)
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
from winnet.version import APP_NAME, AUTHOR, __version__

_ver = tuple(int(p) for p in __version__.split(".")[:3]) + (0,)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_ver, prodvers=_ver),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", AUTHOR),
                        StringStruct("FileDescription", f"{APP_NAME} - Windows PC & network diagnostics"),
                        StringStruct("FileVersion", __version__),
                        StringStruct("InternalName", "WinNetDoctor"),
                        StringStruct("OriginalFilename", "WinNetDoctor.exe"),
                        StringStruct("ProductName", APP_NAME),
                        StringStruct("ProductVersion", __version__),
                        StringStruct("LegalCopyright", f"(c) {AUTHOR} - MIT License"),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

datas = [
    (str(SRC / "winnet" / "assets"), "winnet/assets"),
]
scripts_dir = SRC / "winnet" / "core" / "scripts"
if scripts_dir.is_dir():
    datas.append((str(scripts_dir), "winnet/core/scripts"))

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    datas=datas,
    hiddenimports=["PySide6.QtSvg"],
    excludes=[
        "tkinter",
        "unittest",
        "pydoc",
        "doctest",
        "pdb",
        "PySide6.QtNetwork",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtPdf",
        "PySide6.Qt3DCore",
        "PySide6.QtMultimedia",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtDBus",
        "PySide6.QtPrintSupport",
    ],
    noarchive=False,
)

# Strip unused Qt libraries, software OpenGL fallback, translations, and unneeded plugins
# to reduce bundle size and avoid unnecessary DLL surface while keeping UPX disabled.
_DROP_BINARY_FRAGMENTS = (
    "opengl32sw.dll",
    "qt6network.dll",
    "qt6pdf.dll",
    "qt6qml",
    "qt6quick",
    "qt6opengl",
    "qt6dbus.dll",
    "qt6virtualkeyboard",
    "d3dcompiler_",
    "qminimal.dll",
    "qdirect2d.dll",
    "qgif.dll",
    "qicns.dll",
    "qtga.dll",
    "qtiff.dll",
    "qwbmp.dll",
    "qwebp.dll",
    "qpdf.dll",
    "plugins\\tls\\",
    "plugins/tls/",
    "plugins\\networkinformation\\",
    "plugins/networkinformation/",
    "plugins\\generic\\",
    "plugins/generic/",
)
_DROP_DATA_FRAGMENTS = (
    "pyside6\\translations\\",
    "pyside6/translations/",
)


def _keep_entry(dest_name: str, fragments: tuple[str, ...]) -> bool:
    low = dest_name.lower()
    return not any(frag in low for frag in fragments)


a.binaries = [b for b in a.binaries if _keep_entry(b[0], _DROP_BINARY_FRAGMENTS)]
a.datas = [d for d in a.datas if _keep_entry(d[0], _DROP_DATA_FRAGMENTS)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WinNetDoctor",
    icon=str(SRC / "winnet" / "assets" / "app_icon.ico"),
    version=version_info,
    console=False,
    upx=False,
    debug=False,
    strip=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="WinNetDoctor",
)
