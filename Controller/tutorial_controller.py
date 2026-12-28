"""Führt durch die ersten Schritte (models/tutorial.py) und umrandet den passenden Bereich.

Das Tutorial öffnet sich beim Start von selbst, bis es einmal geschlossen wurde, danach nur noch über
„Hilfe“. Es verändert nichts an Tabelle oder ToDo, der Nutzer arbeitet an seinem eigenen Plan.
"""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtWidgets import QWidget

from models import tutorial as tut
from models.fruchtfolge_regeln import GRUNDAUFBAU_GRUEN, GRUNDAUFBAU_KOHL, KUERZEL
from models.kulturfolge import alle_namen, erster_name
from models.pflanzendaten import KREUZBLUETLER, STARKZEHRER, Pflanzendaten
from models.todo_liste import JEDE_SAISON, NICHT_GEPLANT, vorkommen_zaehlen
from models.zyklus_operationen import ausgefuellte_laenge
from Views.tutorial_view import TutorialView, stil_auffrischen

EINSTELLUNG = "tutorial/gesehen"


class TutorialController:
    def __init__(self, daten: Pflanzendaten, tabellen_controller, todo_controller,
                 bereiche: dict[str, QWidget], bereich_zeigen: Callable[[str], None]):
        """bereiche: Rahmen, die umrandet werden. bereich_zeigen: Tab bzw. Seitenpanel nach vorn holen."""
        self.daten = daten
        self.tc = tabellen_controller
        self.todo = todo_controller
        self._bereiche = bereiche
        self._bereich_zeigen = bereich_zeigen
        self._einstellungen = QSettings("FruchtfolgeManager", "FruchtfolgeManager")
        self._nummer = 0
        self.view = TutorialView()
        self.view.hide()
        self.view.zurueck.connect(lambda: self._gehe_zu(self._nummer - 1))
        self.view.weiter.connect(self._weiter)
        self.view.beenden.connect(self.schliessen)

        # Viele Änderungen hintereinander (z. B. versetzt anlegen) zählen als eine.
        self._timer = QTimer(self.view)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.aktualisieren)
        self.tc.view.inhalt_geaendert.connect(self._timer.start)
        self.tc.view.aufbauart_geaendert.connect(lambda *_: self._timer.start())
        self.todo.nach_aktualisierung = self._timer.start

    # --- Öffnen und Schließen ---------------------------------------------------
    def beim_ersten_start(self) -> None:
        if not self._einstellungen.value(EINSTELLUNG, False, type=bool):
            self.starten()

    def starten(self) -> None:
        self.view.show()
        self._gehe_zu(0)

    def schliessen(self) -> None:
        self._einstellungen.setValue(EINSTELLUNG, True)
        self.view.hide()
        self._umranden(None)

    def ausblenden(self) -> None:
        """Beispielprojekt geöffnet: Leiste weg, beim nächsten Start kommt sie wieder (nicht „gesehen“)."""
        self.view.hide()
        self._umranden(None)

    def _weiter(self) -> None:
        if self._nummer + 1 < len(tut.SCHRITTE):
            self._gehe_zu(self._nummer + 1)
        else:
            self.schliessen()

    def _gehe_zu(self, nummer: int) -> None:
        self._nummer = min(max(0, nummer), len(tut.SCHRITTE) - 1)
        bereich = tut.SCHRITTE[self._nummer].bereich
        self._bereich_zeigen(bereich)
        self._umranden(bereich)
        self.aktualisieren()

    def _umranden(self, bereich: str | None) -> None:
        for name, rahmen in self._bereiche.items():
            an = name == bereich
            if bool(rahmen.property("tutorial")) != an:
                rahmen.setProperty("tutorial", an)
                stil_auffrischen(rahmen)

    # --- Stand ------------------------------------------------------------------
    def aktualisieren(self) -> None:
        if self.view.isHidden():
            return
        schritt = tut.SCHRITTE[self._nummer]
        stand = schritt.pruefen(self.situation())
        self.view.zeige(self._nummer + 1, len(tut.SCHRITTE), schritt.titel, schritt.text,
                        stand.hinweis, stand.erledigt)

    def situation(self) -> tut.Situation:
        tabelle = self.tc.view
        saisons = tabelle.saisonanzahl()
        zeilen = tabelle.alle_zeilen_texte()
        beetnamen = tabelle.beet_namen()
        namen = self.todo.liste.namen
        in_tabelle = list(dict.fromkeys(n for zeile in zeilen for text in zeile for n in alle_namen(text)))
        status = {n.casefold(): v.status(saisons)
                  for n, v in vorkommen_zaehlen(list(dict.fromkeys(namen + in_tabelle)), zeilen, beetnamen).items()}

        wuensche = []
        for name in namen:
            pflanze = self.daten.finde_pflanze(name)
            if pflanze is None:  # inzwischen aus der Pflanzenliste gelöscht
                continue
            wuensche.append(tut.Wunsch(
                pflanze.name, pflanze.zehrertyp,
                kohl=pflanze.zehrertyp == STARKZEHRER and pflanze.pflanzenfamilie == KREUZBLUETLER,
                gruenduengung=pflanze.ist_gruenduengung,
                geplant=status[name.casefold()] != NICHT_GEPLANT,
                jede_saison=status[name.casefold()] == JEDE_SAISON))
        offen = [w for w in wuensche if not w.geplant]

        beete = []
        for zeile, texte in enumerate(zeilen):
            aufbauart = tabelle.aufbauart_der_zeile(zeile)
            abfolge = self.daten.aufbauarten[aufbauart]
            laenge = ausgefuellte_laenge(texte)
            pflanzen = [n for text in texte for n in alle_namen(text) if self.daten.finde_pflanze(n)]
            beete.append(tut.Beet(
                beetnamen[zeile], KUERZEL[aufbauart], abfolge, laenge,
                self._passend(aufbauart, abfolge, texte, laenge, offen) if laenge < len(abfolge) else [],
                all(status[n.casefold()] == JEDE_SAISON for n in pflanzen)))
        return tut.Situation(wuensche, beete, saisons)

    def _passend(self, aufbauart: str, abfolge: list[str], texte: list[str], index: int,
                 offen: list[tut.Wunsch]) -> list[str]:
        """Offene Pflanzen des ToDo, die nach den Regeln der Tabelle in die nächste Saison passen."""
        kandidaten = [w for w in offen if w.zehrertyp == abfolge[index]]
        kohl = aufbauart == GRUNDAUFBAU_KOHL
        if index == 0 and aufbauart == GRUNDAUFBAU_GRUEN:  # Anbaupause von Kohl passt, alle Starkzehrer gehen
            return [w.name for w in kandidaten]
        if index == 0:  # die Startzelle erlaubt alles: Kohl gehört nicht in G, bei K kommt er zuerst
            kandidaten = [w for w in kandidaten if w.kohl == kohl] or ([] if not kohl else kandidaten)
            return [w.name for w in kandidaten]
        zeile = [self.daten.finde_pflanze(erster_name(text)) for text in texte]
        erlaubt = {p.name for p in self.tc.regeln.empfehlungen(aufbauart, zeile, index)}
        return [w.name for w in kandidaten if w.name in erlaubt]
