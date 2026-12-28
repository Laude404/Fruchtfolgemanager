"""Zurücksetzen der Nutzer-Datenbank auf die mitgelieferte Vorlage."""
from __future__ import annotations

import sqlite3

from PyQt6.QtWidgets import QMessageBox

from models.pflanzenabgleich import auf_standard_zuruecksetzen
from models.pflanzendaten import Pflanzendaten


class DatenController:
    def __init__(self, daten: Pflanzendaten, db_pfad: str, nutzermodus: bool,
                 fenster, pflanzenliste_controller, tabellen_controller):
        self.daten = daten
        self.db_pfad = db_pfad
        self.nutzermodus = nutzermodus
        self.fenster = fenster
        self.pflanzenliste_controller = pflanzenliste_controller
        self.tabellen_controller = tabellen_controller

    def zuruecksetzen(self) -> None:
        if not self.nutzermodus:
            return  # Entwicklung: die Vorlage selbst wird bearbeitet, es gibt nichts zurückzusetzen
        antwort = QMessageBox.question(
            self.fenster, "Auf Standard zurücksetzen",
            "Die Pflanzenliste wird auf den mitgelieferten Standard zurückgesetzt.\n"
            "Selbst hinzugefügte Pflanzen und geänderte Werte gehen verloren. Fortfahren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return
        try:
            auf_standard_zuruecksetzen(self.db_pfad)
        except (OSError, sqlite3.Error) as fehler:
            QMessageBox.warning(self.fenster, "Zurücksetzen fehlgeschlagen", str(fehler))
            return
        self.daten.neu_laden()
        self.pflanzenliste_controller.aktualisieren()
        self.tabellen_controller.alle_zeilen_pruefen()
