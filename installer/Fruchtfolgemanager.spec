# PyInstaller: baut dist/Fruchtfolgemanager/ (Ordner mit .exe), auf dem Mac dazu Fruchtfolgemanager.app. Aufruf über installer/bauen.py.
import os
import sys

WURZEL = os.path.dirname(SPECPATH)  # SPECPATH setzt PyInstaller: der Ordner dieser Datei
sys.path.insert(0, WURZEL)
from models import app_info


def versionsangaben():
    """Eigenschaften der .exe unter Windows (Rechtsklick → Eigenschaften → Details)."""
    if sys.platform != "win32":
        return None
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)
    zahlen = tuple(int(teil) for teil in app_info.VERSION.split(".")) + (0,)
    texte = {"ProductName": app_info.NAME, "FileDescription": app_info.NAME, "ProductVersion": app_info.VERSION,
             "FileVersion": app_info.VERSION, "LegalCopyright": app_info.COPYRIGHT,
             "OriginalFilename": f"{app_info.NAME}.exe"}
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=zahlen, prodvers=zahlen),
        kids=[StringFileInfo([StringTable("040704B0", [StringStruct(k, v) for k, v in texte.items()])]),
              VarFileInfo([VarStruct("Translation", [0x0407, 0x04B0])])])


def aus_wurzel(*pfad):
    return os.path.join(WURZEL, *pfad)


a = Analysis(
    [aus_wurzel("main.py")],
    pathex=[WURZEL],
    datas=[  # (Quelle, Ordner in der fertigen App), gefunden über utils.resource_path
        (aus_wurzel("daten", "pflanzenliste_vorlage.db"), "daten"),
        (aus_wurzel("daten", "beispielprojekt.ffm"), "daten"),
        (aus_wurzel("style", "style.qss"), "style"),
        (aus_wurzel("style", "themes", "salbei.json"), os.path.join("style", "themes")),
        (aus_wurzel("style", "fonts", "Inter.ttf"), os.path.join("style", "fonts")),
        (aus_wurzel("style", "icons", "Fruchtfolgemanager.ico"), os.path.join("style", "icons")),
    ],
    excludes=["tkinter"],
)
exe = EXE(
    PYZ(a.pure), a.scripts,
    exclude_binaries=True,
    name=app_info.NAME,
    icon=aus_wurzel("style", "icons", "Fruchtfolgemanager.ico"),
    version=versionsangaben(),
    console=False,
    upx=False,  # gepackte Dateien melden Virenscanner häufiger
)
sammlung = COLLECT(exe, a.binaries, a.datas, name=app_info.NAME, upx=False)
if sys.platform == "darwin":
    BUNDLE(
        sammlung,
        name=f"{app_info.NAME}.app",
        icon=aus_wurzel("style", "icons", "Logo_alphakanal_rund.png"),  # Pillow macht daraus ein Mac-Symbol
        bundle_identifier="io.github.laude404.fruchtfolgemanager",
        version=app_info.VERSION,
        info_plist={
            "CFBundleDevelopmentRegion": "de",
            "LSMinimumSystemVersion": "14.0",  # verlangt PyQt6
            "NSHumanReadableCopyright": app_info.COPYRIGHT,
        },
    )
