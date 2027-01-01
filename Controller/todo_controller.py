"""Verbindet das Pflanzen-ToDo (Seitenpanel) mit der Fruchtfolgetabelle und der Saisonplanung."""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QTimer

from models.pflanzendaten import Pflanzendaten
from models.todo_liste import TodoListe, pflanzen_der_tabelle, vorkommen_zaehlen
from Views.todo_view import TodoView


class TodoController:
    def __init__(self, daten: Pflanzendaten, tabellen_controller, saisonplanung_controller):
        self.daten = daten
        self.tabelle = tabellen_controller.view
        self.planung = saisonplanung_controller
        self.saisonmodus = False  # Saisonplanung ist offen: ihre Pflanzen statt der Wunschliste zeigen
        self.liste = TodoListe()
        self.hervorgehoben: str | None = None  # Pflanze, die in der Tabelle markiert ist
        self.nach_aktualisierung: Callable[[], None] | None = None  # Tutorial: Liste oder Haken geändert
        self.view = TodoView(namen=lambda: daten.namen)

        self.view.hinzufuegen_gewuenscht.connect(self.hinzufuegen)
        self.view.entfernen_gewuenscht.connect(self.entfernen)
        self.view.pflanze_angeklickt.connect(self.umschalten)
        self.view.uebernehmen_gewuenscht.connect(self.aus_tabelle_uebernehmen)
        self.planung.nach_aktualisieren.append(self._saison_geaendert)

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

    def aus_tabelle_uebernehmen(self) -> None:
        """Alle Pflanzen des sichtbaren Tabellenblatts eintragen, die noch nicht in der Liste stehen."""
        pflanzen = [self.daten.finde_pflanze(name) for name in pflanzen_der_tabelle(self.tabelle.alle_zeilen_texte())]
        neue = [p.name for p in pflanzen if p is not None and not self.liste.enthaelt(p.name)]
        for name in neue:
            self.liste.hinzufuegen(name)
        self.view.zeige_meldung("" if neue else "In der Tabelle steht noch keine Pflanze." if not any(pflanzen)
                                else "Alle Pflanzen der Tabelle stehen schon in der Liste.")
        self.aktualisieren()

    def entfernen(self, name: str) -> None:
        self.liste.entfernen(name)
        if self.hervorgehoben and self.hervorgehoben.casefold() == name.casefold():
            self._hervorheben(None)
        self.aktualisieren()

    def umschalten(self, name: str) -> None:
        """Klick auf eine Pflanze: Markierung in der Tabelle ein, nochmal Klick aus."""
        if self.saisonmodus:
            alt = (self.planung.view.hervorgehoben or "").casefold()
            self.planung.view.hervorhebung_setzen(None if alt == name.casefold() else name)
            self.aktualisieren()
            return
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
        self.planung.view.hervorhebung_setzen(None)
        self.aktualisieren()

    # --- Saisonplanung ---------------------------------------------------------
    def setze_saisonmodus(self, an: bool) -> None:
        self.saisonmodus = an
        self.view.setze_saisonmodus(an)
        self.aktualisieren()

    def _saison_geaendert(self) -> None:
        if self.saisonmodus:
            self.aktualisieren()

    def _saison_zeigen(self) -> None:
        titel, summen = self.planung.pflanzen_der_saison()
        markiert = self.planung.view.hervorgehoben
        if markiert and markiert.casefold() not in (s.name.casefold() for s in summen):
            self.planung.view.hervorhebung_setzen(None)  # steht in dieser Saison nicht
            markiert = None
        self.view.zeige_saison(titel, summen, markiert)

    def aktualisieren(self) -> None:
        if self.saisonmodus:
            self._saison_zeigen()
            return
        namen = self.liste.namen
        vorkommen = vorkommen_zaehlen(namen, self.tabelle.alle_zeilen_texte(), self.tabelle.beet_namen())
        anzahl = self.tabelle.saisonanzahl()
        eintraege = [(n, vorkommen[n], vorkommen[n].status(anzahl)) for n in namen]
        self.view.zeige(eintraege, self.tabelle.saison_titel, self.hervorgehoben)
        if self.nach_aktualisierung is not None:
            self.nach_aktualisierung()
