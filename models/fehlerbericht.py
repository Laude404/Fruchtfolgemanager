"""Fehlerprotokoll und Fehlerbericht (ohne Oberfläche).

Die App verschickt nichts von selbst. Fehler landen in einer Datei auf dem Rechner, den Bericht sieht und
sendet der Nutzer (Hilfe → Fehler melden). Benutzername und Projektnamen werden vorher entfernt.

Zwei Arten von Fehlern:
- Fehler im Python-Code: sys.excepthook ruft Protokoll.aufnehmen. Die App läuft weiter.
- Harte Abstürze (z. B. in Qt): faulthandler schreibt in absturz_<Prozess>.txt. Beim normalen Beenden wird
  die Datei gelöscht. Liegt beim nächsten Start noch eine mit Inhalt da, ist die App abgestürzt.
"""
from __future__ import annotations

import faulthandler
import glob
import os
import platform
import re
import traceback
from datetime import datetime
from urllib.parse import urlencode

from models import app_info

PROTOKOLL = "fehler.log"
PROTOKOLL_MAX = 200_000     # Zeichen, danach bleibt nur die neuere Hälfte
ADRESSE_MAX = 1900          # Zeichen: längere Adressen schneidet Windows beim Öffnen des Browsers ab
GEKUERZT = "[gekürzt] …\n"


def ohne_persoenliches(text: str) -> str:
    """Entfernt den Benutzerordner und die Namen von Projektdateien."""
    heim = os.path.expanduser("~")
    if len(heim) > 3:
        for form in {heim, heim.replace("\\", "/"), heim.replace("\\", "\\\\")}:
            text = re.sub(re.escape(form), "~", text, flags=re.IGNORECASE)
    text = re.sub(r"(?i)([\\/](?:users|home|benutzer)[\\/]+)[^\\/\"'\n]+", r"\1<Name>", text)
    return re.sub(r"(?i)[^\\/\"'\n]+\.ffm", "<Projekt>.ffm", text)


def system() -> str:
    return f"{platform.system()} {platform.release()} ({platform.version()})"


def version_und_system() -> str:
    return f"{app_info.NAME} {app_info.VERSION}, {system()}"


class Protokoll:
    def __init__(self, ordner: str):
        self.ordner = ordner
        self.pfad = os.path.join(ordner, PROTOKOLL)
        self.letzter = ""                    # letzter Fehler, ohne persönliche Angaben
        self.absturz_beim_letzten_mal = False
        self._absturz_datei = None
        try:
            os.makedirs(ordner, exist_ok=True)
            self._alte_abstuerze_lesen()
            self._absturz_datei = open(self._absturz_pfad(), "w", encoding="utf-8")
            faulthandler.enable(self._absturz_datei)
        except OSError:
            pass  # ohne Protokoll weiterarbeiten, z. B. bei schreibgeschütztem Ordner

    def _absturz_pfad(self) -> str:
        return os.path.join(self.ordner, f"absturz_{os.getpid()}.txt")

    def _alte_abstuerze_lesen(self) -> None:
        for pfad in glob.glob(os.path.join(glob.escape(self.ordner), "absturz_*.txt")):
            try:
                with open(pfad, encoding="utf-8", errors="replace") as datei:
                    inhalt = datei.read().strip()
                os.remove(pfad)  # scheitert unter Windows, wenn die App noch ein zweites Mal läuft
            except OSError:
                continue
            if inhalt:
                self._merken("Absturz\n" + inhalt)
                self.absturz_beim_letzten_mal = True

    def aufnehmen(self, art, fehler, spur) -> str:
        """Python-Fehler ins Protokoll schreiben, gibt den bereinigten Text zurück."""
        text = "".join(traceback.format_exception(art, fehler, spur)).strip()
        return self._merken(text)

    def _merken(self, text: str) -> str:
        self.letzter = ohne_persoenliches(text)
        eintrag = f"--- {datetime.now():%Y-%m-%d %H:%M:%S}, {version_und_system()}\n{self.letzter}\n\n"
        try:
            bisher = ""
            if os.path.exists(self.pfad):
                with open(self.pfad, encoding="utf-8", errors="replace") as datei:
                    bisher = datei.read()
            if len(bisher) > PROTOKOLL_MAX:
                bisher = GEKUERZT + bisher[-PROTOKOLL_MAX // 2:]
            with open(self.pfad, "w", encoding="utf-8") as datei:
                datei.write(bisher + eintrag)
        except OSError:
            pass
        return self.letzter

    def beenden(self) -> None:
        """Normales Ende der App."""
        if self._absturz_datei is None:
            return
        faulthandler.disable()
        self._absturz_datei.close()
        self._absturz_datei = None
        try:
            os.remove(self._absturz_pfad())
        except OSError:
            pass


def bericht(fehler: str) -> str:
    """Vollständiger Bericht zum Ansehen und Kopieren."""
    return f"{version_und_system()}\n\n{fehler or 'Keine Fehlermeldung aufgezeichnet.'}"


def formular_adresse(fehler: str) -> str:
    """Adresse des Formulars mit ausgefüllten Feldern. Ein langer Fehlertext wird vorn gekürzt: Die
    entscheidenden Zeilen stehen am Ende."""
    def adresse(text: str) -> str:
        felder = {"usp": "pp_url", app_info.FEHLER_FELD_VERSION: app_info.VERSION,
                  app_info.FEHLER_FELD_WINDOWS: system(), app_info.FEHLER_FELD_BERICHT: text}
        return app_info.FEHLER_FORMULAR + "?" + urlencode({feld: wert for feld, wert in felder.items() if wert})

    if len(adresse(fehler)) <= ADRESSE_MAX:
        return adresse(fehler)
    kurz, lang = 0, len(fehler)  # größte Länge suchen, die noch passt
    while kurz < lang:
        mitte = (kurz + lang + 1) // 2
        if len(adresse(GEKUERZT + fehler[-mitte:])) <= ADRESSE_MAX:
            kurz = mitte
        else:
            lang = mitte - 1
    return adresse(GEKUERZT + fehler[len(fehler) - kurz:])
