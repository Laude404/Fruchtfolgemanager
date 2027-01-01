"""Verbindet die Pflanzenliste (View) mit dem Datenmodell: Pflanzen, Kulturdaten und Anbaudaten."""
from __future__ import annotations

import sqlite3
from dataclasses import replace
from typing import Callable

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QDialog, QMessageBox

from models import anbaudaten as ad
from models import humuswerte as hw
from models import kulturdaten as kd
from models.pflanzendaten import ZEHRERTYPEN, Pflanzendaten
from Views.listen_view import (
    SP_ABSTAND,
    SP_ANBAU_HINWEIS,
    SP_REIHE,
    SP_SAATMENGE,
    SP_TIEFE,
    PflanzeHinzufuegenDialog,
    PflanzenlisteView,
    PflanzenZeile,
)

FELD_BEZUG = "bezug"
FELD_ANZUCHT = "anzucht"
FELD_UEBERWINTERUNG = "ueberwinterung"
FELD_ERNTE = "ernte"
FELD_ERNTE_BIS = "ernte_bis"
FELD_HINWEIS = "hinweis"
MAX_MELDUNGEN = 8  # so viele Fehler nennt die Meldung nach dem Einfügen


def neue_kulturdaten(alt: kd.Kulturdaten, feld: str, text: str) -> kd.Kulturdaten:
    """Kulturdaten nach einer Eingabe in ein Feld. Fehlerhafte Eingabe: ValueError (ohne Qt testbar)."""
    text = text.strip()
    if feld == FELD_BEZUG:
        if text not in (kd.PFLANZUNG, kd.SAAT):
            raise ValueError(f"Bezug muss „{kd.PFLANZUNG}“ oder „{kd.SAAT}“ sein.")
        # Direktsaat hat keine Anzucht
        return replace(alt, bezug=text, anzucht=alt.anzucht if text == kd.PFLANZUNG else None)
    if feld == FELD_ANZUCHT:
        return replace(alt, anzucht=kd.spanne_lesen(text))
    if feld == FELD_UEBERWINTERUNG:
        return replace(alt, ueberwinterung=kd.monate_lesen(text))
    if feld == FELD_ERNTE:
        return replace(alt, ernte=kd.ernte_lesen(text, alt.ernte))
    if feld == FELD_ERNTE_BIS:
        ernte = replace(alt.ernte or kd.Ernte(), bis_monat=kd.monat_lesen(text))
        return replace(alt, ernte=None if ernte == kd.Ernte() else ernte)
    if feld == FELD_HINWEIS:
        return replace(alt, hinweis=text.replace(";", ","))
    if feld.startswith("monat:"):
        monat = int(feld.split(":")[1])
        dauer = dict(alt.dauer)
        tage = kd.spanne_lesen(text)
        if tage is None:
            dauer.pop(monat, None)
        else:
            dauer[monat] = tage
        ueberwinterung = alt.ueberwinterung
        if ueberwinterung == kd.ueberwinterung_vorschlag(alt.dauer):
            ueberwinterung = kd.ueberwinterung_vorschlag(dauer)  # nicht von Hand geändert: mitführen
        else:
            ueberwinterung = ueberwinterung & set(dauer)  # Monat ohne Kulturdauer kann nicht überwintern
        return replace(alt, dauer=dauer, ueberwinterung=frozenset(ueberwinterung))
    raise ValueError(f"Unbekanntes Feld {feld}")


class PflanzenlisteController:
    def __init__(self, daten: Pflanzendaten, fenster,
                 verwendet_in: Callable[[str], list[str]] | None = None,
                 nach_aenderung: Callable[[], None] | None = None):
        self.daten = daten
        self.fenster = fenster
        self.verwendet_in = verwendet_in or (lambda _name: [])  # Beete, in denen eine Pflanze steht
        self.nach_aenderung = nach_aenderung or (lambda: None)  # Fruchtfolge- und Aussaattabelle neu prüfen
        self.view = PflanzenlisteView(familien=lambda: daten.familien)
        self.view.neue_pflanze_gewuenscht.connect(self.neue_pflanze)
        self.view.loeschen_gewuenscht.connect(self.pflanze_loeschen)
        self.view.wert_geaendert.connect(self.wert_geaendert)
        self.view.werte_eingefuegt.connect(self.werte_eingefuegt)
        self.aktualisieren()

    def aktualisieren(self) -> None:
        self.view.zeige([self._zeile(p) for p in self.daten.pflanzen])

    def _zeile(self, pflanze) -> PflanzenZeile:
        zeile = PflanzenZeile(pflanze.name, pflanze.pflanzenfamilie, pflanze.zehrertyp)
        zeile.humus = str(self.daten.humuswert(pflanze))
        zeile.humus_vorgabe = pflanze.name.casefold() not in self.daten.humus
        daten = self.daten.kulturdaten_von(pflanze.name)
        if daten is not None:
            zeile.bezug = daten.bezug
            zeile.anzucht = kd.spanne_text(daten.anzucht)
            zeile.monate = {m: kd.spanne_text(t) for m, t in daten.dauer.items()}
            zeile.ueberwinterung = kd.monate_text(daten.ueberwinterung)
            zeile.ernte = kd.ernte_text(daten.ernte)
            zeile.ernte_tipp = self._ernte_tipp(daten, pflanze)
            zeile.ernte_bis = kd.MONATE[daten.ernte.bis_monat - 1] if daten.ernte and daten.ernte.bis_monat else ""
            zeile.quelle = daten.hinweis
            zeile.hat_kulturdaten = bool(daten.dauer)
        anbau = self.daten.anbaudaten_von(pflanze.name)
        if anbau is not None:
            zeile.anbau = {SP_REIHE: ad.spanne_text(anbau.reihenabstand), SP_ABSTAND: ad.spanne_text(anbau.abstand),
                           SP_TIEFE: ad.spanne_text(anbau.saattiefe), SP_SAATMENGE: ad.spanne_text(anbau.saatmenge),
                           SP_ANBAU_HINWEIS: anbau.hinweis}
            zeile.hat_anbaudaten = anbau.reihenabstand is not None or anbau.saatmenge is not None
        return zeile

    @staticmethod
    def _ernte_tipp(daten: kd.Kulturdaten, pflanze) -> str:
        if pflanze.ist_gruenduengung:
            return "Gründüngung wird eingearbeitet, sie hat keine Erntedauer"
        if daten.ernte is None:
            return ("Wochen vom Erntebeginn, bis das Beet frei ist, z. B. 3.\n"
                    "Mehrjährige Pflanzen: Standdauer in Jahren, z. B. 2 J")
        if daten.mehrjaehrig:
            return "Mehrjährig: So viele Jahre steht die Pflanze auf dem Beet"
        if daten.ernte.wochen is None:
            return "Leer: Die Tage bis Erntebeginn reichen hier schon bis zum Ende der Ernte"
        ueblich = f" Üblich sind höchstens {daten.ernte.max_wochen}." if daten.ernte.max_wochen else ""
        ende = (f"\nSpätestens Ende {kd.MONATE[daten.ernte.bis_monat - 1]} ist Schluss (Spalte „Ernte bis“)."
                if daten.ernte.bis_monat else "")
        return (f"Wochen vom Erntebeginn, bis das Beet frei ist. Frei einstellbar.{ueblich}{ende}\n"
                "Je Beet änderbar in der Aussaattabelle.")

    def wert_geaendert(self, pflanze: str, feld: str, text: str) -> None:
        """Eingabe in eine Zelle: prüfen und speichern, bei Fehler Hinweis und alter Wert."""
        self._eintragen([(pflanze, feld, text)])

    def werte_eingefuegt(self, werte: list[tuple[str, str, str]]) -> None:
        """Mehrere Zellen auf einmal (Strg+V): Was nicht passt, bleibt wie es war, eine Meldung nennt es."""
        self._eintragen(werte)

    def _eintragen(self, werte: list[tuple[str, str, str]]) -> None:
        fehler_texte = []
        for pflanze, feld, text in werte:
            try:
                self._speichern(pflanze, feld, text)
            except (ValueError, sqlite3.Error) as fehler:
                fehler_texte.append(f"{pflanze}: {fehler}")
        if fehler_texte:
            rest = len(fehler_texte) - MAX_MELDUNGEN
            meldung = "\n".join(fehler_texte[:MAX_MELDUNGEN]) + (f"\nund {rest} weitere" if rest > 0 else "")
            titel = "Wert nicht gespeichert" if len(fehler_texte) == 1 else "Werte nicht gespeichert"
            QTimer.singleShot(0, lambda: QMessageBox.warning(self.fenster, titel, meldung))
        # Später neu zeichnen: Das Signal kommt aus der Tabellenzelle, die dabei ersetzt wird.
        QTimer.singleShot(0, self.aktualisieren)
        QTimer.singleShot(0, self.nach_aenderung)

    def _speichern(self, pflanze: str, feld: str, text: str) -> None:
        """Prüft und speichert einen Wert. Fehlerhafte Eingabe: ValueError."""
        gruppe, _, feld = feld.partition(":")
        if gruppe == "stamm":
            self.daten.aendere_familie(pflanze, text.strip())
        elif gruppe == "humus":
            self.daten.speichere_humuswert(pflanze, hw.wert_lesen(text))
        elif gruppe == "kultur":
            alt = self.daten.kulturdaten_von(pflanze) or kd.Kulturdaten(pflanze=pflanze)
            self.daten.speichere_kulturdaten(neue_kulturdaten(alt, feld, text))
        else:
            alt = self.daten.anbaudaten_von(pflanze) or ad.Anbaudaten(pflanze=pflanze)
            self.daten.speichere_anbaudaten(ad.neue_anbaudaten(alt, feld, text))

    def neue_pflanze(self) -> None:
        dialog = PflanzeHinzufuegenDialog(
            familien=self.daten.familien,
            zehrertypen=ZEHRERTYPEN,
            pruefer=self.daten.pruefe_neue_pflanze,
            parent=self.fenster,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.daten.fuege_pflanze_hinzu(*dialog.eingabe())
        except (ValueError, sqlite3.Error) as fehler:  # sqlite3.Error: Datenbank nicht beschreibbar
            QMessageBox.warning(self.fenster, "Pflanze nicht gespeichert", str(fehler))
            return
        self.aktualisieren()

    def pflanze_loeschen(self, name: str) -> None:
        beete = self.verwendet_in(name)
        if beete:
            QMessageBox.warning(
                self.fenster, "Pflanze wird verwendet",
                f"„{name}“ steht in der Fruchtfolgetabelle ({', '.join(beete)}).\n"
                "Bitte zuerst dort entfernen, dann kann sie gelöscht werden.",
            )
            return
        antwort = QMessageBox.question(
            self.fenster, "Pflanze löschen",
            f"„{name}“ aus der Pflanzenliste löschen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return
        try:
            self.daten.loesche_pflanze(name)
        except (ValueError, sqlite3.Error) as fehler:
            QMessageBox.warning(self.fenster, "Pflanze nicht gelöscht", str(fehler))
            return
        self.aktualisieren()
