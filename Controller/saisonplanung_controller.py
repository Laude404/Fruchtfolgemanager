"""Verbindet den Tab "Saisonplanung" mit den Tabellenblättern und den Pflanzendaten.

Neu berechnet wird beim Öffnen des Tabs und nach jeder Auswahl. Die Fruchtfolgetabelle wird nur
gelesen, nie geändert (sie ist das Grundgerüst).
"""
from __future__ import annotations

from datetime import date

import os

from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtWidgets import QDialog, QFileDialog, QMessageBox

from models import anbaudaten as ad
from models import saisonplanung as sp
from models.kulturdaten import MONATE, PFLANZUNG, monatsfarben, monatsname
from models.pflanzendaten import Pflanzendaten
from Views.pdf_export import SaisonplanungPdfDialog, html_als_pdf, saisonplanung_html
from Views.saisonplanung_view import (
    BEET_SPALTEN,
    FARBE_BEET,
    FARBE_FEHLT,
    FARBE_GEWAEHLT,
    FARBE_LEER,
    FARBE_WAEHLBAR,
    SP_ABSTAND,
    SP_BEET,
    SP_BREITE,
    SP_BEZUG,
    SP_HINWEIS,
    SP_JAN,
    SP_KOMPOST,
    SP_LAENGE,
    SP_MENGE,
    SP_PFLANZE,
    SP_REIHE,
    SP_SAATMENGE,
    SP_START,
    SP_TIEFE,
    KOPF,
    MONATSSPALTEN,
    ROHDATEN,
    SaisonplanungView,
    Zeile,
    Zelle,
)

SPALTE_FELD = {SP_REIHE: "reihenabstand", SP_ABSTAND: "abstand", SP_SAATMENGE: "saatmenge"}
FELD_NAME = {"reihenabstand": "Reihenabstand", "abstand": "Abstand in der Reihe", "saatmenge": "Saatmenge"}


def monat_text(monat: int | None, vorjahr: bool) -> str:
    if monat is None:
        return "–"
    return MONATE[monat - 1] + (" (Vorjahr)" if vorjahr else "")


class SaisonplanungController:
    def __init__(self, daten: Pflanzendaten, blaetter_controller, fenster):
        self.daten = daten
        self.bc = blaetter_controller
        self.fenster = fenster
        self.view = SaisonplanungView()
        self._blatt_name: str | None = None   # gewähltes Blatt (über den Namen, Blätter können sich verschieben)
        self._saison: dict[str, int] = {}     # Blattname -> gewählte Saison
        self._zeilen: list[sp.PlanZeile] = []
        self._stand = None
        self.nach_aktualisieren: list = []    # Rückrufe (z. B. Arbeitstabelle): Blatt oder Saison neu

        self.view.blatt_gewaehlt.connect(self._blatt_gewaehlt)
        self.view.btn_pdf.clicked.connect(self.pdf_speichern)
        self.view.saison_gewaehlt.connect(self._saison_gewaehlt)
        self.view.wert_gewaehlt.connect(self._wert_gewaehlt)

    # --- Auswahl der Kopfleiste ----------------------------------------------------
    def _blatt_index(self) -> int:
        namen = self.bc.namen
        if self._blatt_name in namen:
            return namen.index(self._blatt_name)
        return self.bc.aktiv  # Standard: das Blatt, das in der Fruchtfolgetabelle offen ist

    def _standard_saison(self, stand) -> int:
        """Bei Jahreszahlen die Saison des aktuellen Jahres, sonst die erste."""
        if stand.jahreszahlen and 0 <= date.today().year - stand.startjahr < stand.saisons:
            return date.today().year - stand.startjahr
        return 0

    def aktuelle_auswahl(self) -> tuple[int, int]:
        """(Blatt, Saison), die in der Saisonplanung gewählt sind."""
        index = self._blatt_index()
        stand = self.bc.stand_von(index, bearbeitung_beenden=False)
        saison = self._saison.get(self.bc.namen[index], self._standard_saison(stand))
        return index, min(max(0, saison), max(stand.saisons - 1, 0))

    def saison_titel(self, stand, saison: int) -> str:
        return str(stand.startjahr + saison) if stand.jahreszahlen else f"Saison {saison + 1}"

    def pflanzen_der_saison(self) -> tuple[str, list[sp.PflanzenSumme]]:
        """Überschrift und alle Pflanzen der angezeigten Saison mit Mengen (Pflanzen-ToDo)."""
        if self._stand is None:
            return "", []
        name = self.bc.namen[self._blatt_index()]
        return (f"Angebaut in {self.saison_titel(self._stand, self._saison.get(name, 0))}"
                + (f" ({name})" if len(self.bc.namen) > 1 else ""), sp.pflanzen_summen(self._zeilen))

    # --- Projekt ----------------------------------------------------------------------
    def gewaehlte_saisons(self) -> dict[str, int]:
        """Blattname -> gewählte Saison (für die Projektdatei)."""
        return {name: saison for name, saison in self._saison.items() if name in self.bc.namen}

    def gewaehlte_saisons_setzen(self, saisons: dict[str, int]) -> None:
        self._saison = dict(saisons)
        self._blatt_name = None

    def _blatt_gewaehlt(self, index: int) -> None:
        self._blatt_name = self.bc.namen[index]
        self.aktualisieren()

    def _saison_gewaehlt(self, index: int) -> None:
        self._saison[self.bc.namen[self._blatt_index()]] = index
        self.aktualisieren()

    # --- Anzeige ------------------------------------------------------------------
    def aktualisieren(self) -> None:
        index = self._blatt_index()
        name = self.bc.namen[index]
        stand = self.bc.stand_von(index)
        self._stand = stand
        titel = [self.saison_titel(stand, i) for i in range(stand.saisons)]
        saison = self._saison.get(name, self._standard_saison(stand))
        saison = min(max(0, saison), stand.saisons - 1)
        self._saison[name] = saison
        self.view.zeige_auswahl(self.bc.namen, index, titel, saison)

        self._zeilen = sp.planen(stand, saison, self.daten, self.bc.planung(index))
        hinweis = "" if stand.beete else "Im Tabellenblatt gibt es noch keine Beete."
        if stand.komplex is False and any(z.ist_kultur for z in self._zeilen):
            hinweis = ("Einfache Fruchtfolgetabelle: Als Beetstart ist der früheste mögliche Monat vorbelegt. "
                       "Doppelklick auf den Beetstart wählt einen anderen Monat.")
        self.view.zeige([self._anzeige(z) for z in self._zeilen], hinweis)
        for rueckruf in self.nach_aktualisieren:
            rueckruf()

    def _anzeige(self, z: sp.PlanZeile) -> Zeile:
        b = z.beet
        beet = Zelle(z.beet.name, f"{b.name}: {ad.zahl_text(z.breite)} × {ad.zahl_text(z.laenge)} m "
                                  "(Breite × Länge, Reihen längs).",
                     FARBE_BEET, fett=True)
        groesse = {}
        for spalte, wert, ff_wert, name in ((SP_BREITE, z.breite, b.breite, "Beetbreite"),
                                            (SP_LAENGE, z.laenge, b.laenge, "Beetlänge")):
            herkunft = (f"In der Saisonplanung geändert (Fruchtfolgetabelle: {ad.zahl_text(b.breite)} × "
                        f"{ad.zahl_text(b.laenge)} m)." if z.groesse_eigen
                        else "Vorbelegt aus der Fruchtfolgetabelle.")
            groesse[spalte] = Zelle(ad.zahl_text(wert),
                                    f"{name} in m (Doppelklick: eingeben). {herkunft}\n"
                                    "Gilt für das Beet in allen Saisons der Saisonplanung, die Fruchtfolgetabelle "
                                    "bleibt unverändert.\nGleicher Wert wie in der Fruchtfolgetabelle: Vorbelegung gilt wieder.",
                                    FARBE_GEWAEHLT if z.groesse_eigen else FARBE_WAEHLBAR,
                                    editor=("zahl", 0.1, 100.0, wert, 2, 0.1))
        if z.kompost:
            groesse[SP_KOMPOST] = Zelle(ad.zahl_text(round(z.kompost, 1)),
                                        f"{ad.zahl_text(z.kompost_je_m2)} Liter je m² × {ad.zahl_text(z.breite)} × "
                                        f"{ad.zahl_text(z.laenge)} m.\nVor der Pflanzung flach einarbeiten.\n"
                                        "Eintragen im Reiter „Auswertung“.")
        else:
            groesse[SP_KOMPOST] = Zelle("–", "Kein Kompost geplant (Reiter „Auswertung“)")
        if not z.ist_kultur:
            return Zeile({SP_BEET: beet, **groesse, SP_PFLANZE: Zelle(z.steht_noch or "–", farbe=FARBE_LEER),
                          SP_HINWEIS: Zelle(z.leer_text, farbe=FARBE_LEER)}, beet=z.beet_index, pflanze=z.steht_noch)
        zellen = {SP_BEET: beet, **groesse, SP_PFLANZE: Zelle(z.pflanze)}
        zellen[SP_BEZUG] = Zelle(z.bezug or "–", "Pflanzung: vorgezogene Pflanzen setzen. Saat: direkt ins Beet säen."
                                 if z.bezug else "Keine Kulturdaten hinterlegt",
                                 None if z.bezug else FARBE_FEHLT)
        start = Zelle(monat_text(z.monat, z.vorjahr),
                      "Beetstart (Saat bzw. Pflanzung). Doppelklick: anderen Monat wählen.\n"
                      "Gilt nur für die Saisonplanung, die Fruchtfolgetabelle bleibt unverändert.",
                      FARBE_GEWAEHLT if z.monat_gewaehlt else FARBE_WAEHLBAR)
        if z.monate:
            start.editor = ("monat", [(monat_text(m, z.vorjahr), m) for m in z.monate], z.monat)
        else:
            start.farbe = FARBE_FEHLT
        zellen[SP_START] = start
        for spalte, feld in SPALTE_FELD.items():
            zellen[spalte] = self._wert_zelle(z, feld)
        tiefe = ad.spanne_text(z.saattiefe)
        zellen[SP_TIEFE] = Zelle(tiefe or "–", "Bei Pflanzung: Saattiefe der Anzucht" if z.bezug == PFLANZUNG else "")
        menge = z.menge or ad.Menge("–", fehlt=True)
        zellen[SP_MENGE] = Zelle(menge.text, menge.erklaerung, FARBE_FEHLT if menge.fehlt else None,
                                 fett=not menge.fehlt)
        hinweise = list(z.hinweise)
        if z.zeitraum is not None and z.zeitraum.bekannt:
            ernte = monatsname(z.zeitraum.ernte_von)
            pflanze = self.daten.finde_pflanze(z.pflanze)
            gruen = pflanze is not None and pflanze.ist_gruenduengung
            spaetestens = z.zeitraum.ernte_bis if gruen else min(z.zeitraum.ernte_bis, z.zeitraum.ende)
            if spaetestens != z.zeitraum.ernte_von:
                ernte += f" bis {monatsname(spaetestens)}"
            hinweise.insert(0, f"{'Blühbeginn' if gruen else 'Erntebeginn'} {ernte}")
        if z.anbau_hinweis:
            hinweise.append(z.anbau_hinweis)
        zellen[SP_HINWEIS] = Zelle(", ".join(hinweise), "\n".join(hinweise))
        farben = monatsfarben(z.zeitraum) if z.zeitraum is not None else {}
        return Zeile(zellen, farben, beet=z.beet_index, pflanze=z.pflanze)

    def _wert_zelle(self, z: sp.PlanZeile, feld: str) -> Zelle:
        spanne = z.spannen.get(feld)
        wert = z.werte.get(feld)
        if feld == "saatmenge" and z.bezug == PFLANZUNG:
            return Zelle("–", "Wird gepflanzt, keine Saatmenge nötig")
        if spanne is None or wert is None:
            return Zelle("–", f"{FELD_NAME[feld]} fehlt in der Pflanzenliste (Anbaudaten)", FARBE_FEHLT)
        zelle = Zelle(ad.zahl_text(wert))
        if spanne[0] == spanne[1]:
            zelle.tooltip = f"{FELD_NAME[feld]} laut Pflanzenliste"
            return zelle
        zelle.tooltip = (f"Spanne {ad.spanne_text(spanne)} {ad.EINHEIT[feld]}. Standard ist der kleinere Wert.\n"
                         "Doppelklick: einen Wert in der Spanne wählen.")
        zelle.farbe = FARBE_GEWAEHLT if feld in z.gewaehlt else FARBE_WAEHLBAR
        zelle.editor = ("zahl", spanne[0], spanne[1], wert)
        return zelle

    # --- PDF --------------------------------------------------------------------------
    def _pdf_spalten_vorbelegt(self, einstellungen: QSettings) -> set[int]:
        """Zuletzt im PDF gewählte Spalten. Beim ersten Mal die Spalten, die in der App sichtbar sind."""
        gemerkt = einstellungen.value("pdf/saisonplanung_spalten_2", "", type=str)
        if gemerkt:
            try:
                return {int(s) for s in gemerkt.split(",")}
            except ValueError:
                pass
        v = self.view
        ausgeblendet = {SP_HINWEIS}
        if not v.rohdaten_box.isChecked():
            ausgeblendet |= set(ROHDATEN)
        if not v.monate_box.isChecked():
            ausgeblendet |= set(MONATSSPALTEN)
        return {s for s in range(len(KOPF)) if s not in ausgeblendet}

    def _pdf_html(self, blatt: int, saison: int, spalten: list[int]) -> str:
        stand = self.bc.stand_von(blatt, bearbeitung_beenden=False)
        saison = min(saison, max(stand.saisons - 1, 0))
        zeilen = [self._anzeige(z) for z in sp.planen(stand, saison, self.daten, self.bc.planung(blatt))]
        return saisonplanung_html("Saisonplanung", f"Tabellenblatt {self.bc.namen[blatt]} · "
                                  f"{self.saison_titel(stand, saison)}", KOPF, spalten, zeilen,
                                  BEET_SPALTEN, MONATSSPALTEN, SP_JAN,
                                  "" if stand.beete else "Im Tabellenblatt gibt es noch keine Beete.")

    def pdf_speichern(self) -> None:
        """Eine Saison als PDF: Umfang wählen (mit Vorschau), Datei wählen, speichern."""
        blatt, saison = self.aktuelle_auswahl()
        self.bc.stand_von(blatt)  # offenen Editor der Fruchtfolgetabelle übernehmen
        einstellungen = QSettings("FruchtfolgeManager", "FruchtfolgeManager")
        dialog = SaisonplanungPdfDialog(
            self.bc.namen, blatt,
            lambda i: [self.saison_titel(st, s) for st in [self.bc.stand_von(i, bearbeitung_beenden=False)]
                       for s in range(st.saisons)],
            saison, self._pdf_spalten_vorbelegt(einstellungen), self._pdf_html, self.fenster)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        spalten = dialog.spalten()
        einstellungen.setValue("pdf/saisonplanung_spalten_2", ",".join(str(s) for s in spalten))
        blatt, saison = dialog.blatt_box.currentIndex(), max(0, dialog.saison_box.currentIndex())
        stand = self.bc.stand_von(blatt, bearbeitung_beenden=False)
        name, saison_text = self.bc.namen[blatt], self.saison_titel(stand, saison)
        ordner = einstellungen.value("pdf/ordner", os.path.expanduser("~"))
        pfad, _ = QFileDialog.getSaveFileName(self.fenster, "Saisonplanung als PDF speichern",
                                              os.path.join(ordner, f"Saisonplanung {name} {saison_text}.pdf"),
                                              "PDF (*.pdf)")
        if not pfad:
            return
        if not pfad.lower().endswith(".pdf"):
            pfad += ".pdf"
        einstellungen.setValue("pdf/ordner", os.path.dirname(pfad))
        try:
            html_als_pdf(self._pdf_html(blatt, saison, spalten), pfad)
        except OSError as fehler:
            QMessageBox.warning(self.fenster, "PDF nicht gespeichert", str(fehler))
            return
        self.fenster.statusBar().showMessage(f"PDF gespeichert: {pfad}", 8000)

    # --- Eingabe -------------------------------------------------------------------
    def _wert_gewaehlt(self, zeile: int, spalte: int, wert) -> None:
        if not 0 <= zeile < len(self._zeilen) or wert is None:
            return
        z = self._zeilen[zeile]
        planung = self.bc.planung(self._blatt_index())
        auswahl = planung.auswahl
        saison = self._saison.get(self.bc.namen[self._blatt_index()], 0)
        try:
            if spalte in (SP_BREITE, SP_LAENGE):
                breite, laenge = z.breite, z.laenge
                if spalte == SP_BREITE:
                    breite = round(float(wert), 2)
                else:
                    laenge = round(float(wert), 2)
                sp.beetgroesse_waehlen(planung, z.beet, breite, laenge)
            elif spalte == SP_START:
                sp.monat_waehlen(auswahl, z, int(wert), sp.zellmonat(self._stand, z, saison))
            elif spalte in SPALTE_FELD:
                sp.wert_waehlen(auswahl, z, SPALTE_FELD[spalte], float(wert))
        except ValueError as fehler:
            meldung = str(fehler)
            QTimer.singleShot(0, lambda: QMessageBox.warning(self.fenster, "Wert nicht übernommen", meldung))
        # Später neu zeichnen: Das Signal kommt aus dem Editor der Zelle, die dabei ersetzt wird.
        QTimer.singleShot(0, self.aktualisieren)

