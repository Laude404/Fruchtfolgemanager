"""Verbindet den Arbeitskalender (früher „Arbeitstabelle“) mit Saisonplanung, Tabellenblättern und den
eigenen Aufgaben.

Der Arbeitskalender folgt dem Blatt und der Saison, die in der Saisonplanung gewählt sind. Das
Produktionsjahr gehört zur Saison des Blatts (Planung.jahre). Die eigenen Aufgaben gehören zum Projekt.
"""
from __future__ import annotations

import os
from datetime import date

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QDialog, QFileDialog, QMessageBox

from models import arbeitsplan as ap
from models.pflanzendaten import Pflanzendaten
from Views.arbeitstabelle_view import ArbeitstabelleView, AufgabeDialog, IcsDialog
from Views.pdf_export import arbeitstabelle_html, html_als_pdf


class ArbeitstabelleController:
    def __init__(self, daten: Pflanzendaten, blaetter_controller, saisonplanung_controller, fenster):
        self.daten = daten
        self.bc = blaetter_controller
        self.spc = saisonplanung_controller
        self.fenster = fenster
        self.aufgaben = ap.Aufgaben()
        self.view = ArbeitstabelleView()
        self._monat = date.today().month
        self._tag: date | None = None
        self._termine: list[ap.Termin] = []
        self._jahr = date.today().year

        self.view.monat_gewaehlt.connect(self._monat_gewaehlt)
        self.view.jahr_geaendert.connect(self._jahr_geaendert)
        self.view.tag_gewaehlt.connect(self._tag_gewaehlt)
        self.view.neu_gewuenscht.connect(self.neu)
        self.view.termin_gewaehlt.connect(self.termin_uebernehmen)
        self.view.bearbeiten_gewuenscht.connect(self.bearbeiten)
        self.view.pdf_gewuenscht.connect(self.pdf_speichern)
        self.view.ics_gewuenscht.connect(self.ics_exportieren)
        self.spc.nach_aktualisieren.append(self.aktualisieren)

    # --- Auswahl -----------------------------------------------------------------------
    def _auswahl(self):
        blatt, saison = self.spc.aktuelle_auswahl()
        stand = self.bc.stand_von(blatt, bearbeitung_beenden=False)
        planung = self.bc.planung(blatt)
        jahr = planung.jahre.get(saison, ap.standard_jahr(stand, saison))
        return blatt, saison, stand, planung, jahr

    def _monat_gewaehlt(self, _jahr: int, monat: int) -> None:
        """Die Monate gehören zum Produktionsjahr der Saison (Januar bis Dezember)."""
        self._monat = min(max(1, monat), 12)
        self._tag = None
        self.aktualisieren()

    def _jahr_geaendert(self, jahr: int) -> None:
        blatt, saison, stand, planung, _ = self._auswahl()
        if jahr == ap.standard_jahr(stand, saison):
            planung.jahre.pop(saison, None)
        else:
            planung.jahre[saison] = jahr
        self._tag = None
        self.aktualisieren()

    def _tag_gewaehlt(self, tag: date) -> None:
        self._tag = tag
        self._tag_zeigen()

    # --- Anzeige -------------------------------------------------------------------------
    def aktualisieren(self) -> None:
        blatt, saison, stand, planung, jahr = self._auswahl()
        self._jahr = jahr
        self._termine = ap.termine(stand, saison, self.daten, planung, jahr) if stand.beete else []
        if self._tag is not None and (self._tag.year, self._tag.month) != (jahr, self._monat):
            self._tag = None
        self.view.zeige_kopf(jahr, self._monat,
                             f"{self.bc.namen[blatt]} · {self.spc.saison_titel(stand, saison)}")
        self.view.zeige_termine(ap.termine_im_monat(self._termine, jahr, self._monat),
                                "Keine Anzucht, Aussaat, Pflanzung oder Ernte in diesem Monat.")
        self._kalender_zeigen()

    def _kalender_zeigen(self) -> None:
        wochen = ap.wochen(self._jahr, self._monat)
        tage = [t for _kw, woche in wochen for t in woche]
        eigene = {t: [a.anzeige for a in self.aufgaben.am_tag(t)] for t in tage}
        vorjahr = {t: [a.anzeige for a in self.aufgaben.vorjahr_am_tag(t)] for t in tage}
        self.view.zeige_kalender(wochen, eigene, vorjahr, self._tag)
        self._tag_zeigen()

    def _tag_zeigen(self) -> None:
        if self._tag is None:
            self.view.zeige_tag(None, [], [])
            return
        self.view.zeige_tag(self._tag, [(a.id, a.anzeige) for a in self.aufgaben.am_tag(self._tag)],
                            [a.anzeige for a in self.aufgaben.vorjahr_am_tag(self._tag)])

    # --- Aufgaben -------------------------------------------------------------------------
    def _beete(self) -> list[str]:
        blatt, *_ = self._auswahl()
        return [b.name for b in self.bc.stand_von(blatt, bearbeitung_beenden=False).beete]

    def neu(self, tag: date, text: str = "", beet: str = "") -> None:
        dialog = AufgabeDialog("Neue Aufgabe", tag, text, beet, self._beete(), self.fenster)
        if text:
            dialog.nur_tag_offen()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        datum, text, beet = dialog.eingabe()
        try:
            self.aufgaben.hinzufuegen(datum, text, beet)
        except ValueError as fehler:
            QMessageBox.warning(self.fenster, "Aufgabe nicht angelegt", str(fehler))
            return
        self._zu_tag(datum)

    def termin_uebernehmen(self, termin: ap.Termin) -> None:
        """Termin aus der Saisonplanung (Anzucht, Aussaat, Pflanzung) als Aufgabe: Text und Beet sind
        vorbelegt, der Nutzer wählt nur noch den Tag. Vorbelegt ist der gewählte Tag, wenn er im Monat
        des Termins liegt, sonst der Monatserste."""
        tag = self._tag
        if tag is None or (tag.year, tag.month) != (termin.jahr, termin.monat):
            tag = date(termin.jahr, termin.monat, 1)
        self.neu(tag, termin.text, termin.beet)

    def bearbeiten(self, aufgabe_id: str) -> None:
        aufgabe = self.aufgaben.finde(aufgabe_id)
        if aufgabe is None:
            return
        dialog = AufgabeDialog("Aufgabe bearbeiten", aufgabe.datum, aufgabe.text, aufgabe.beet, self._beete(),
                               self.fenster, loeschbar=True)
        ergebnis = dialog.exec()
        if ergebnis == AufgabeDialog.LOESCHEN:
            self.loeschen(aufgabe_id)
            return
        if ergebnis != QDialog.DialogCode.Accepted:
            return
        datum, text, beet = dialog.eingabe()
        try:
            self.aufgaben.aendern(aufgabe_id, datum, text, beet)
        except ValueError as fehler:
            QMessageBox.warning(self.fenster, "Aufgabe nicht geändert", str(fehler))
            return
        self._zu_tag(datum)

    def loeschen(self, aufgabe_id: str) -> None:
        aufgabe = self.aufgaben.finde(aufgabe_id)
        if aufgabe is None:
            return
        antwort = QMessageBox.question(self.fenster, "Aufgabe löschen",
                                       f"Aufgabe „{aufgabe.anzeige}“ am {ap.tag_text(aufgabe.datum)} löschen?")
        if antwort == QMessageBox.StandardButton.Yes:
            self.aufgaben.loeschen(aufgabe_id)
            self._kalender_zeigen()

    def _zu_tag(self, tag: date) -> None:
        """Nach dem Speichern den Tag der Aufgabe zeigen (im selben Produktionsjahr auch einen anderen Monat)."""
        self._tag = tag
        if tag.year == self._jahr and tag.month != self._monat:
            self._monat = tag.month
            self.aktualisieren()
        elif tag.year != self._jahr:
            self._tag = None
            self._kalender_zeigen()
            self.fenster.statusBar().showMessage(
                f"Aufgabe am {ap.tag_text(tag)} gespeichert (anderes Jahr als die gewählte Saison).", 8000)
        else:
            self._kalender_zeigen()

    def zuruecksetzen(self) -> None:
        """Neues oder geladenes Projekt: Auswahl zurücksetzen."""
        self._tag = None
        self._monat = date.today().month

    # --- Export ---------------------------------------------------------------------------
    def _speicherpfad(self, titel: str, vorschlag: str, filter_text: str, endung: str) -> str | None:
        einstellungen = QSettings("FruchtfolgeManager", "FruchtfolgeManager")
        ordner = einstellungen.value("pdf/ordner", os.path.expanduser("~"))
        pfad, _ = QFileDialog.getSaveFileName(self.fenster, titel, os.path.join(ordner, vorschlag), filter_text)
        if not pfad:
            return None
        if not pfad.lower().endswith(endung):
            pfad += endung
        einstellungen.setValue("pdf/ordner", os.path.dirname(pfad))
        return pfad

    def pdf_speichern(self) -> None:
        blatt, saison, stand, _planung, jahr = self._auswahl()
        monat = self._monat
        pfad = self._speicherpfad("Arbeitskalender als PDF speichern",
                                  f"Arbeitskalender {jahr}-{monat:02d} {ap.MONATSNAMEN[monat - 1]}.pdf",
                                  "PDF (*.pdf)", ".pdf")
        if not pfad:
            return
        html = arbeitstabelle_html(
            "Arbeitskalender",f"Tabellenblatt {self.bc.namen[blatt]} · {self.spc.saison_titel(stand, saison)}",
            jahr, monat, ap.termine_im_monat(self._termine, jahr, monat), ap.wochen(jahr, monat),
            self.aufgaben.am_tag, self.aufgaben.vorjahr_am_tag)
        try:
            html_als_pdf(html, pfad)
        except OSError as fehler:
            QMessageBox.warning(self.fenster, "PDF nicht gespeichert", str(fehler))
            return
        self.fenster.statusBar().showMessage(f"PDF gespeichert: {pfad}", 8000)

    def ics_exportieren(self) -> None:
        dialog = IcsDialog(self._jahr, self.fenster)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        jahr, mit_terminen = dialog.jahr.value(), dialog.termine.isChecked()
        blatt, saison, stand, planung, produktionsjahr = self._auswahl()
        termine = []
        if mit_terminen and stand.beete:
            # Termine der Saison, deren Produktionsjahr das gewählte Jahr ist (sonst passen sie nicht ins Jahr)
            termine = ap.termine(stand, saison, self.daten, planung, jahr) if jahr == produktionsjahr else []
        eintraege = ap.eintraege_fuer_export(self.aufgaben.alle(), termine, jahr, mit_terminen)
        if not eintraege:
            QMessageBox.information(self.fenster, "Nichts zu exportieren",
                                    f"Für {jahr} gibt es keine Aufgaben"
                                    + (" und keine Termine der gewählten Saison." if mit_terminen else "."))
            return
        pfad = self._speicherpfad("Kalender exportieren", f"Garten {jahr}.ics", "iCalendar (*.ics)", ".ics")
        if not pfad:
            return
        try:
            with open(pfad, "w", encoding="utf-8", newline="") as datei:
                datei.write(ap.ics_text(eintraege, f"Garten {jahr}"))
        except OSError as fehler:
            QMessageBox.warning(self.fenster, "Kalender nicht exportiert", str(fehler))
            return
        hinweis = "" if not mit_terminen or jahr == produktionsjahr else \
            " Termine der Saisonplanung waren nicht dabei: Die gewählte Saison gehört zu einem anderen Jahr."
        self.fenster.statusBar().showMessage(f"{len(eintraege)} Einträge exportiert: {pfad}.{hinweis}", 10000)
