"""Baut das Paket für den Microsoft Store: python installer/store.py, nach installer/bauen.py (unter Windows).

Ergebnis: dist/Fruchtfolgemanager.msix zum Hochladen im Partner Center. Das Paket ist nicht signiert, das
übernimmt der Store. Der Ordner dist/store/ enthält dasselbe ungepackt und dient zum Testen.
"""
from __future__ import annotations

import glob
import os
import re
import shutil

from bauen import DIST, INSTALLER, WURZEL, abbruch, ausfuehren, schritt
from models import app_info

# Aus dem Partner Center, Seite „Produktidentität“. Muss genau so im Paket stehen.
IDENTITAET = "Fruchtfolgemanager.Fruchtfolgemanager"
HERAUSGEBER = "CN=32084CC7-6E6E-4C16-BAD0-33015AA454EB"
HERAUSGEBER_NAME = "Fruchtfolgemanager"

VORLAGE = os.path.join(INSTALLER, "store")
PAKET = os.path.join(DIST, "store")


def paketversion(version: str) -> str:
    """0.1.0 -> 1.1.0.0, 1.0.0 -> 2.0.0.0. Der Store erlaubt vorn keine 0 und verlangt hinten eine 0."""
    haupt, neben, korrektur = (int(teil) for teil in version.split("."))
    return f"{haupt + 1}.{neben}.{korrektur}.0"


def manifest() -> str:
    with open(os.path.join(VORLAGE, "AppxManifest.xml"), encoding="utf-8") as datei:
        text = datei.read()
    text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.DOTALL)
    for feld, wert in {"IDENTITAET": IDENTITAET, "HERAUSGEBER": HERAUSGEBER, "HERAUSGEBER_NAME": HERAUSGEBER_NAME,
                       "NAME": app_info.NAME, "VERSION": paketversion(app_info.VERSION)}.items():
        text = text.replace("{" + feld + "}", wert)
    return text


def sdk(programm: str) -> str:
    """Neueste Fassung eines Werkzeugs aus dem Windows SDK."""
    muster = os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Windows Kits", "10", "bin", "10.*", "x64", programm)
    treffer = sorted(glob.glob(muster))
    if not treffer:
        abbruch(f"{programm} nicht gefunden. Es gehört zum Windows SDK.")
    return treffer[-1]


def main() -> None:
    app = os.path.join(DIST, app_info.NAME)
    if not os.path.isdir(app):
        abbruch("Zuerst installer/bauen.py ausführen.")
    schritt(f"Store-Paket {paketversion(app_info.VERSION)}")
    shutil.rmtree(PAKET, ignore_errors=True)
    shutil.copytree(os.path.join(VORLAGE, "Assets"), os.path.join(PAKET, "Assets"))
    with open(os.path.join(PAKET, "AppxManifest.xml"), "w", encoding="utf-8") as datei:
        datei.write(manifest())

    # Verzeichnis der Logos in allen Größen. Vor dem Kopieren der App, sonst sucht makepri auch dort.
    einstellungen = os.path.join(DIST, "priconfig.xml")
    index = os.path.join(DIST, "resources.pri")
    ausfuehren(sdk("makepri.exe"), "createconfig", "/cf", einstellungen, "/dq", "de-DE", "/o")
    with open(einstellungen, encoding="utf-8-sig") as datei:
        text = datei.read()
    with open(einstellungen, "w", encoding="utf-8") as datei:  # alle Größen in ein Paket statt in mehrere
        datei.write(re.sub(r"<packaging>.*?</packaging>", "", text, flags=re.DOTALL))
    ausfuehren(sdk("makepri.exe"), "new", "/pr", PAKET, "/cf", einstellungen, "/of", index,
               "/mn", os.path.join(PAKET, "AppxManifest.xml"), "/o")
    shutil.move(index, PAKET)

    shutil.copytree(app, PAKET, dirs_exist_ok=True)
    shutil.copy(os.path.join(WURZEL, "LICENSE"), PAKET)
    shutil.copytree(os.path.join(WURZEL, "Lizenzen"), os.path.join(PAKET, "Lizenzen"))
    shutil.copy(os.path.join(DIST, "Quellcode.zip"), PAKET)

    ziel = os.path.join(DIST, f"{app_info.NAME}.msix")
    ausfuehren(sdk("makeappx.exe"), "pack", "/d", PAKET, "/p", ziel, "/o")
    schritt("Fertig")
    print(f"{ziel}\n{os.path.getsize(ziel) / 1024 / 1024:.0f} MB")


if __name__ == "__main__":
    main()
