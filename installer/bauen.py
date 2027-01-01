"""Baut den Installer: python installer/bauen.py (Anleitung in installer/README.md).

Ergebnis in dist/: unter Windows Fruchtfolgemanager-Setup.exe und die Prüfsumme dazu,
auf dem Mac eine ZIP mit Fruchtfolgemanager.app.
"""
from __future__ import annotations

import glob
import hashlib
import os
import platform
import shutil
import subprocess
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)
from models import app_info

INSTALLER = os.path.join(WURZEL, "installer")
DIST = os.path.join(WURZEL, "dist")


def abbruch(text: str) -> None:
    sys.exit(f"\nABBRUCH: {text}")


def schritt(text: str) -> None:
    print(f"\n=== {text}", flush=True)


def ausfuehren(*befehl: str) -> None:
    if subprocess.run(befehl, cwd=WURZEL).returncode:
        abbruch(f"{os.path.basename(befehl[0])} hat einen Fehler gemeldet (siehe oben).")


def git_pruefen() -> None:
    """Gebaut wird nur ein committeter Stand: Der mitgelieferte Quellcode muss zur App passen, und eine beim
    Testen veränderte Pflanzenliste darf nicht zu den Nutzern kommen."""
    ergebnis = subprocess.run(["git", "status", "--porcelain"], cwd=WURZEL, capture_output=True, text=True)
    if ergebnis.returncode:
        abbruch(f"git: {ergebnis.stderr.strip()}")
    if ergebnis.stdout.strip():
        abbruch("Es gibt Änderungen, die nicht committet sind:\n" + ergebnis.stdout
                + "Bitte committen oder verwerfen, zum Beispiel: git restore daten/pflanzenliste_vorlage.db")


def inno_setup() -> str:
    """Pfad von ISCC.exe (Inno Setup 7 oder 6)."""
    if gefunden := shutil.which("ISCC"):
        return gefunden
    for ordner in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                   os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        treffer = sorted(glob.glob(os.path.join(ordner, "Inno Setup *", "ISCC.exe")), reverse=True) if ordner else []
        if treffer:
            return treffer[0]
    abbruch("Inno Setup wurde nicht gefunden. Download: https://jrsoftware.org/isdl.php")


def mac_zip() -> str:
    """Packt App, Anleitung, Lizenzen und Quellcode in eine ZIP. Sie läuft nur auf der Chip-Art, auf der gebaut wurde."""
    chip = "Apple-Chip" if platform.machine() == "arm64" else "Intel"
    ordner = os.path.join(DIST, "mac", app_info.NAME)
    os.makedirs(ordner)
    # ditto statt shutil: behält Verknüpfungen, Rechte und Signatur der App
    ausfuehren("ditto", os.path.join(DIST, f"{app_info.NAME}.app"), os.path.join(ordner, f"{app_info.NAME}.app"))
    for datei in (os.path.join(INSTALLER, "mac", "Zuerst lesen.txt"), os.path.join(WURZEL, "LICENSE"),
                  os.path.join(DIST, "Quellcode.zip")):
        shutil.copy(datei, ordner)
    shutil.copytree(os.path.join(WURZEL, "Lizenzen"), os.path.join(ordner, "Lizenzen"))
    ziel = os.path.join(DIST, f"{app_info.NAME}-Mac-{chip}.zip")
    ausfuehren("ditto", "-c", "-k", "--keepParent", ordner, ziel)
    return ziel


def main() -> None:
    schritt(f"{app_info.NAME} {app_info.VERSION}")
    git_pruefen()
    iscc = inno_setup() if sys.platform == "win32" else ""
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST, exist_ok=True)

    schritt("App bauen (PyInstaller)")
    ausfuehren(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
               "--distpath", DIST, "--workpath", os.path.join(WURZEL, "build"),
               os.path.join(INSTALLER, "Fruchtfolgemanager.spec"))

    schritt("Quellcode beilegen (verlangt die GPL)")
    ausfuehren("git", "archive", "--format=zip", f"--prefix={app_info.NAME}-{app_info.VERSION}/",
               "-o", os.path.join(DIST, "Quellcode.zip"), "HEAD")

    if sys.platform == "darwin":
        schritt("ZIP für den Mac packen")
        ziel = mac_zip()
        schritt("Fertig")
        print(f"{ziel}\n{os.path.getsize(ziel) / 1024 / 1024:.0f} MB")
        return
    if not iscc:
        abbruch("Der Installer lässt sich nur unter Windows und auf dem Mac bauen. Die App selbst liegt in dist/.")
    schritt("Installer bauen (Inno Setup)")
    ausfuehren(iscc, "/Qp", f"/DAppName={app_info.NAME}", f"/DAppVersion={app_info.VERSION}",
               f"/DAppWebseite={app_info.WEBSEITE}", os.path.join(INSTALLER, "Fruchtfolgemanager.iss"))

    setup = os.path.join(DIST, f"{app_info.NAME}-Setup.exe")
    with open(setup, "rb") as datei:
        summe = hashlib.sha256(datei.read()).hexdigest()
    with open(setup + ".sha256", "w", encoding="ascii", newline="\n") as datei:
        datei.write(f"{summe}  {os.path.basename(setup)}\n")
    schritt("Fertig")
    print(f"{setup}\n{os.path.getsize(setup) / 1024 / 1024:.0f} MB, SHA-256: {summe}")


if __name__ == "__main__":
    main()
