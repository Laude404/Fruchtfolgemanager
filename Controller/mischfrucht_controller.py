"""Mischfrucht Vorschläge: Eingaben im Mischfrucht-Editor der einfachen Fruchtfolgetabelle.

Hauptfrucht und Mischfrucht stehen zusammen als Text in der Zelle ("Tomate & Kopfsalat",
models.kulturfolge). Die Vorschläge berechnet models.mischfrucht_regeln.
"""
from __future__ import annotations

from models.kulturfolge import mischfrucht_setzen, zelle_lesen
from models.mischfrucht_regeln import beschreibung
from models.pflanzendaten import GRUENDUENGUNG, Pflanzendaten
from Views.fruchtfolgetabelle_view import START_SPALTE
from Views.mischfrucht_editor import MischfruchtOption, MischfruchtZustand

FUELLUNG = GRUENDUENGUNG  # wie im Tabellen-Controller: aufgefüllte Zelle ohne bestimmte Pflanze


class MischfruchtController:
    def __init__(self, daten: Pflanzendaten, tabellen_controller):
        self.daten = daten
        self.tc = tabellen_controller
        self.tabelle = tabellen_controller.view
        self.regeln = tabellen_controller.mischfrucht_regeln

        self.tabelle.setze_mischfrucht_quelle(self.zustand)
        self.tabelle.misch_hauptfrucht.connect(self.hauptfrucht_gewaehlt)
        self.tabelle.misch_mischfrucht.connect(self.mischfrucht_gewaehlt)

    def zustand(self, zeile: int, spalte: int) -> MischfruchtZustand:
        """Was der Mischfrucht-Editor zeigt: Hauptfrucht mit Auswahl, Mischfrüchte nach Rubriken."""
        if zeile < 0 or spalte < START_SPALTE:
            return MischfruchtZustand()
        s = spalte - START_SPALTE
        zustand = MischfruchtZustand(hauptfrucht_optionen=self.tc.vorschlaege(zeile, spalte),
                                     alle_namen=self.daten.namen)
        text = self.tabelle.text(zeile, spalte)
        kulturen = [] if text == FUELLUNG else zelle_lesen(text)
        if not kulturen:
            return zustand
        kultur = kulturen[0]
        zustand.hauptfrucht, zustand.mischfrucht = kultur.name, kultur.misch
        haupt, misch = self.tc.gruende_der_zeile(zeile)[s]
        zustand.warnung, zustand.misch_warnung = "\n- ".join(haupt), "\n- ".join(misch)
        saisons = self.tc.saisons(zeile)
        ergebnis = self.regeln.vorschlaege(saisons, s)
        zustand.grund = ergebnis.grund
        zustand.gruppen = [(rubrik, [MischfruchtOption(e.mischfrucht, beschreibung(e)) for e in eintraege])
                           for rubrik, eintraege in ergebnis.gruppen]
        if kultur.misch:
            eintrag = self.regeln.eintrag(kultur.name, kultur.misch)
            zustand.info = beschreibung(eintrag) if eintrag else ""
        return zustand

    def hauptfrucht_gewaehlt(self, zeile: int, spalte: int, name: str) -> None:
        if zeile < 0 or spalte < START_SPALTE:
            return
        self.tc.meldung_setzen("")
        self.tc.zelle_eingegeben(zeile, spalte, name)

    def mischfrucht_gewaehlt(self, zeile: int, spalte: int, name: str) -> None:
        """name leer: ohne Mischfrucht."""
        if zeile < 0 or spalte < START_SPALTE:
            return
        text = self.tabelle.text(zeile, spalte)
        if not text or text == FUELLUNG:
            return
        self.tc.meldung_setzen("")
        self.tc.kulturen_setzen(zeile, spalte, zelle_lesen(mischfrucht_setzen(text, name or None)))
