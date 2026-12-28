"""Tabellenblätter der Fruchtfolgetabelle: wechseln, neu, kopieren, umbenennen, löschen.

Angezeigt wird immer ein Blatt in der einen Fruchtfolgetabelle. Beim Wechsel wird ihr Stand
(models.tabellenstand) gemerkt und der Stand des anderen Blatts geladen. So arbeiten
Aussaattabelle, ToDo und Zellen-Editor unverändert mit dem gerade sichtbaren Blatt.
Zu jedem Blatt gehört die Auswahl der Saisonplanung (models.saisonplanung.Planung): gewählte Monate,
Abstände und Beetgrößen. Sie wird beim Kopieren mitkopiert und beim Löschen mitgelöscht.
Gespeichert werden die Blätter mit dem Projekt (models.projekt, Controller/projekt_controller.py).
"""
from __future__ import annotations

import copy

from PyQt6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

from models.kulturfolge import alle_namen
from models.projekt import Blatt
from models.saisonplanung import Planung
from models.tabellenstand import Tabellenstand, blattname_pruefen, kopiename, neuer_blattname
from Views.tabellenblaetter_view import TabellenblaetterView


class BlaetterController:
    def __init__(self, tabellen_controller, fenster):
        self.tc = tabellen_controller
        self.fenster = fenster
        self.view = TabellenblaetterView()
        self._namen = [neuer_blattname([])]
        self._staende: list[Tabellenstand | None] = [None]  # None: das sichtbare Blatt, Stand steckt in der Tabelle
        self._aktiv = 0
        self._planungen: list[Planung] = [Planung()]  # Auswahl der Saisonplanung je Blatt

        self.view.gewechselt.connect(self.wechseln)
        self.view.neu_gewuenscht.connect(self.neu)
        self.view.umbenennen_gewuenscht.connect(self.umbenennen)
        self.view.kopieren_gewuenscht.connect(self.kopieren)
        self.view.loeschen_gewuenscht.connect(self.loeschen)
        self._zeigen()

    @property
    def namen(self) -> list[str]:
        return list(self._namen)

    @property
    def aktiv(self) -> int:
        return self._aktiv

    def _zeigen(self) -> None:
        self.view.zeige(self._namen, self._aktiv)

    def _aktiv_setzen(self, index: int, stand: Tabellenstand | None) -> None:
        """Sichtbares Blatt merken und Blatt index mit stand anzeigen (None: neue leere Tabelle)."""
        if 0 <= self._aktiv < len(self._staende) and self._staende[self._aktiv] is None:
            self._staende[self._aktiv] = self.tc.stand()
        self._aktiv = index
        self._staende[index] = None
        if stand is None:
            self.tc.neue_tabelle()
        else:
            self.tc.stand_laden(stand)
        self._zeigen()

    # --- Eingaben ------------------------------------------------------------
    def wechseln(self, index: int) -> None:
        if index == self._aktiv or not 0 <= index < len(self._namen):
            return
        self._aktiv_setzen(index, self._staende[index])

    def neu(self) -> None:
        self._namen.append(neuer_blattname(self._namen))
        self._staende.append(None)
        self._planungen.append(Planung())
        self._aktiv_setzen(len(self._namen) - 1, None)

    def kopieren(self, index: int) -> None:
        if not 0 <= index < len(self._namen):
            return
        quelle = self.tc.stand() if index == self._aktiv else self._staende[index]
        neu = index + 1
        self._namen.insert(neu, kopiename(self._namen[index], self._namen))
        self._staende.insert(neu, Tabellenstand())  # Platzhalter, wird gleich ersetzt
        self._planungen.insert(neu, copy.deepcopy(self._planungen[index]))
        if self._aktiv >= neu:
            self._aktiv += 1
        self._aktiv_setzen(neu, quelle.kopie())

    def umbenennen(self, index: int) -> None:
        if not 0 <= index < len(self._namen):
            return
        bisher = self._namen[index]
        name, ok = QInputDialog.getText(self.fenster, "Tabellenblatt umbenennen", "Neuer Name:",
                                        QLineEdit.EchoMode.Normal, bisher)
        if not ok:
            return
        fehler = blattname_pruefen(name, self._namen, bisher)
        if fehler:
            QMessageBox.warning(self.fenster, "Name nicht möglich", fehler)
            return
        self._namen[index] = name.strip()
        self._zeigen()

    def loeschen(self, index: int) -> None:
        if not 0 <= index < len(self._namen):
            return
        if len(self._namen) == 1:
            QMessageBox.information(self.fenster, "Letztes Tabellenblatt",
                                    "Das letzte Tabellenblatt kann nicht gelöscht werden.")
            return
        antwort = QMessageBox.question(
            self.fenster, "Tabellenblatt löschen",
            f"Soll das Tabellenblatt „{self._namen[index]}“ mit allen Beeten wirklich gelöscht werden?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if antwort != QMessageBox.StandardButton.Yes:
            return
        del self._namen[index]
        del self._staende[index]
        del self._planungen[index]
        if index == self._aktiv:
            self._aktiv = -1  # das gelöschte Blatt wird nicht mehr gemerkt
            neu = min(index, len(self._namen) - 1)
            self._aktiv_setzen(neu, self._staende[neu])
            return
        if index < self._aktiv:
            self._aktiv -= 1
        self._zeigen()

    # --- Abfragen ------------------------------------------------------------
    def stand_von(self, index: int, bearbeitung_beenden: bool = True) -> Tabellenstand:
        """Stand eines Blatts (beim sichtbaren Blatt aus der Tabelle gelesen)."""
        if index == self._aktiv:
            return self.tc.stand(bearbeitung_beenden)
        return self._staende[index]

    # --- Projekt ----------------------------------------------------------------
    def blaetter(self, bearbeitung_beenden: bool = True) -> list[Blatt]:
        """Alle Blätter für die Projektdatei (Kopien, die Tabelle bleibt unverändert)."""
        return [Blatt(name, self.stand_von(i, bearbeitung_beenden).kopie(), copy.deepcopy(self._planungen[i]))
                for i, name in enumerate(self._namen)]

    def blaetter_setzen(self, blaetter: list[Blatt], aktiv: int) -> None:
        """Ersetzt alle Blätter (Projekt geöffnet oder neues Projekt) und zeigt Blatt aktiv."""
        self._namen = [b.name for b in blaetter]
        self._staende = [b.stand.kopie() for b in blaetter]
        self._planungen = [copy.deepcopy(b.planung) for b in blaetter]
        self._aktiv = -1  # nichts aus der Tabelle übernehmen, sie wird ersetzt
        aktiv = min(max(0, aktiv), len(blaetter) - 1)
        self._aktiv_setzen(aktiv, self._staende[aktiv])

    def neues_projekt(self) -> None:
        """Ein leeres Blatt mit drei Beeten, wie beim Start der App."""
        self._namen = [neuer_blattname([])]
        self._staende = [None]
        self._planungen = [Planung()]
        self._aktiv = 0
        self.tc.neue_tabelle()
        self._zeigen()

    def planung(self, index: int) -> Planung:
        """Auswahl der Saisonplanung des Blatts (wird direkt geändert)."""
        return self._planungen[index]

    def beete_mit_pflanze(self, name: str) -> list[str]:
        """Beete aller Blätter, in denen die Pflanze steht (bei mehreren Blättern mit Blattnamen)."""
        ergebnis = []
        for index, blatt in enumerate(self._namen):
            if index == self._aktiv:
                beete = self.tc.beete_mit_pflanze(name)
            else:
                beete = self._staende[index].beete_mit_pflanze(name, alle_namen)
            ergebnis += [f"{blatt}: {b}" if len(self._namen) > 1 else b for b in beete]
        return ergebnis
