"""Verbindet das Pflanzen-ToDo (Seitenpanel) mit der Fruchtfolgetabelle."""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QTimer

from models.pflanzendaten import Pflanzendaten
from models.todo_liste import TodoListe, vorkommen_zaehlen
from Views.todo_view import TodoView


class TodoController:
    def __init__(self, daten: Pflanzendaten, tabellen_controller):
        self.daten = daten
        self.tabelle = tabellen_controller.view
        self.liste = TodoListe()
        self.hervorgehoben: str | None = None  # Pflanze, die in der Tabelle markiert ist
        self.nach_aktualisierung: Callable[[], None] | None = None  # Tutorial: Liste oder Haken geändert
        self.view = TodoView(namen=lambda: daten.namen)

        self.view.hinzufuegen_gewuenscht.connect(self.hinzufuegen)
        self.view.entfernen_gewuenscht.connect(self.entfernen)
        self.view.pflanze_angeklickt.connect(self.umschalten)

        # Die Tabelle meldet viele Änderungen hintereinander, deshalb wird gesammelt aktualisiert.
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.aktualisieren)
        self.tabelle.inhalt_geaendert.connect(self._timer.start)
        self.aktualisieren()

    def hinzufuegen(self, eingabe: str) -> None:
        pflanze = self.daten.finde_pflanze(eingabe)
        if pflanze is None:
            self.view.zeige_meldung(
                "Bitte eine Pflanze aus der Pflanzenliste wählen." if eingabe.strip()
                else "Bitte eine Pflanze wählen oder eintippen.")
            return
        try:
            self.liste.hinzufuegen(pflanze.name)
        except ValueError as fehler:
            self.view.zeige_meldung(str(fehler))
            return
        self.view.zeige_meldung("")
        self.view.eingabe_leeren()
        self.aktualisieren()

    def entfernen(self, name: str) -> None:
        self.liste.entfernen(name)
        if self.hervorgehoben and self.hervorgehoben.casefold() == name.casefold():
            self._hervorheben(None)
        self.aktualisieren()

    def umschalten(self, name: str) -> None:
        """Klick auf eine Pflanze: Markierung in der Tabelle ein, nochmal Klick aus."""
        if self.hervorgehoben and self.hervorgehoben.casefold() == name.casefold():
            self._hervorheben(None)
        else:
            self._hervorheben(name)
        self.aktualisieren()

    def _hervorheben(self, name: str | None) -> None:
        self.hervorgehoben = name
        self.tabelle.hervorhebung_setzen(name)

    def zuruecksetzen(self) -> None:
        """Neues Projekt: die Liste ist leer."""
        self.liste.leeren()
        self._hervorheben(None)
        self.aktualisieren()

    def aktualisieren(self) -> None:
        namen = self.liste.namen
        vorkommen = vorkommen_zaehlen(namen, self.tabelle.alle_zeilen_texte(), self.tabelle.beet_namen())
        anzahl = self.tabelle.saisonanzahl()
        eintraege = [(n, vorkommen[n], vorkommen[n].status(anzahl)) for n in namen]
        self.view.zeige(eintraege, self.tabelle.saison_titel, self.hervorgehoben)
        if self.nach_aktualisierung is not None:
            self.nach_aktualisierung()
