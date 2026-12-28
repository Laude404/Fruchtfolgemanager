"""Projekt speichern und laden (Menü „Datei“), wie in üblichen Desktop-Programmen.

- Neu, Öffnen …, Zuletzt geöffnet, Speichern (Strg+S), Speichern unter … (Strg+Umschalt+S).
- Der Fenstertitel zeigt den Projektnamen; ein * steht für ungespeicherte Änderungen.
- Vor Neu, Öffnen und Beenden fragt die App bei ungespeicherten Änderungen nach (Speichern, Verwerfen, Abbrechen).
- Ob sich etwas geändert hat, wird durch Vergleich mit dem zuletzt gespeicherten Inhalt geprüft
  (regelmäßig und ohne einen offenen Editor zu schließen).
- „Beispielprojekt öffnen“ zeigt den mitgelieferten Plan als neues, unbenanntes Projekt.
Das Dateiformat steht in models/projekt.py.
"""
from __future__ import annotations

import os

from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import QFileDialog, QMenu, QMessageBox

from models import projekt as pj
from models.datenablage import beispielprojekt_pfad

MAX_ZULETZT = 6
FILTER = f"FruchtfolgeManager-Projekt (*{pj.ENDUNG})"


class ProjektController:
    def __init__(self, fenster, blaetter_controller, saisonplanung_controller, todo_controller,
                 arbeitstabelle_controller, titel_zusatz: str):
        self.fenster = fenster
        self.bc = blaetter_controller
        self.spc = saisonplanung_controller
        self.todo = todo_controller
        self.atc = arbeitstabelle_controller
        self._titel_zusatz = titel_zusatz
        self._einstellungen = QSettings("FruchtfolgeManager", "FruchtfolgeManager")
        self.pfad: str | None = None
        self._gespeichert = ""
        self.nach_beispiel = lambda: None  # setzt das Hauptfenster: Tutorial ausblenden

        self.aktion_neu = self._aktion("Neues Projekt", QKeySequence.StandardKey.New, self.neu)
        self.aktion_oeffnen = self._aktion("Projekt öffnen …", QKeySequence.StandardKey.Open, self.oeffnen)
        self.aktion_beispiel = self._aktion("Beispielprojekt öffnen", None, self.beispiel_oeffnen)
        self.aktion_speichern = self._aktion("Speichern", QKeySequence.StandardKey.Save, self.speichern)
        self.aktion_speichern_unter = self._aktion("Speichern unter …", QKeySequence.StandardKey.SaveAs,
                                                   self.speichern_unter)
        self.menue_zuletzt = QMenu("Zuletzt geöffnet", fenster)
        self.menue_zuletzt.aboutToShow.connect(self._zuletzt_fuellen)

        self._gespeichert = self._inhalt()
        self._titel_setzen()
        self._timer = QTimer(fenster)
        self._timer.setInterval(800)
        self._timer.timeout.connect(self._aenderung_pruefen)
        self._timer.start()

    def _aktion(self, text: str, taste, ziel) -> QAction:
        aktion = QAction(text, self.fenster)
        if taste is not None:
            aktion.setShortcut(QKeySequence(taste))
        aktion.triggered.connect(lambda _=False: ziel())
        return aktion

    # --- Inhalt ---------------------------------------------------------------------------
    def projekt(self, bearbeitung_beenden: bool = True) -> pj.Projekt:
        blaetter = self.bc.blaetter(bearbeitung_beenden)
        saisons = self.spc.gewaehlte_saisons()
        for blatt in blaetter:
            blatt.saison = saisons.get(blatt.name)
        return pj.Projekt(blaetter, self.bc.aktiv, self.todo.liste.als_liste(), self.atc.aufgaben.als_liste())

    def _inhalt(self) -> str:
        return pj.inhalt_text(self.projekt(bearbeitung_beenden=False))

    def geaendert(self) -> bool:
        return self._inhalt() != self._gespeichert

    def _aenderung_pruefen(self) -> None:
        self.fenster.setWindowModified(self.geaendert())

    def _titel_setzen(self) -> None:
        name = os.path.splitext(os.path.basename(self.pfad))[0] if self.pfad else "Unbenannt"
        self.fenster.setWindowTitle(f"{name}[*] – Fruchtfolgemanager{self._titel_zusatz}")
        self._aenderung_pruefen()

    def _als_gespeichert_merken(self) -> None:
        self._gespeichert = self._inhalt()
        self._titel_setzen()

    # --- Nachfrage ------------------------------------------------------------------------
    def schliessen_erlaubt(self) -> bool:
        """Vor Neu, Öffnen und Beenden: bei ungespeicherten Änderungen nachfragen. False = abbrechen."""
        self.projekt(bearbeitung_beenden=True)  # offene Eingaben übernehmen
        if not self.geaendert():
            return True
        name = os.path.basename(self.pfad) if self.pfad else "Das neue Projekt"
        box = QMessageBox(QMessageBox.Icon.Question, "Ungespeicherte Änderungen",
                          f"{name} wurde geändert.\nSollen die Änderungen gespeichert werden?",
                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                          | QMessageBox.StandardButton.Cancel, self.fenster)
        box.button(QMessageBox.StandardButton.Save).setText("Speichern")
        box.button(QMessageBox.StandardButton.Discard).setText("Nicht speichern")
        box.button(QMessageBox.StandardButton.Cancel).setText("Abbrechen")
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        antwort = box.exec()
        if antwort == QMessageBox.StandardButton.Save:
            return self.speichern()
        return antwort == QMessageBox.StandardButton.Discard

    # --- Aktionen -------------------------------------------------------------------------
    def neu(self) -> None:
        if not self.schliessen_erlaubt():
            return
        self.bc.neues_projekt()
        self.spc.gewaehlte_saisons_setzen({})
        self.todo.zuruecksetzen()
        self.atc.aufgaben.leeren()
        self.atc.zuruecksetzen()
        self._nach_wechsel()
        self.pfad = None
        self._als_gespeichert_merken()

    def oeffnen(self, pfad: str | None = None) -> None:
        if not self.schliessen_erlaubt():
            return
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self.fenster, "Projekt öffnen", self._ordner(), FILTER)
            if not pfad:
                return
        try:
            projekt = pj.laden(pfad)
        except (OSError, pj.ProjektFehler) as fehler:
            QMessageBox.warning(self.fenster, "Projekt nicht geöffnet", f"{os.path.basename(pfad)}:\n{fehler}")
            if isinstance(fehler, FileNotFoundError):
                self._zuletzt_entfernen(pfad)
            return
        self._uebernehmen(projekt)
        self.pfad = pfad
        self._zuletzt_merken(pfad)
        self._als_gespeichert_merken()
        self.fenster.statusBar().showMessage(f"Projekt geöffnet: {pfad}", 8000)

    def beispiel_oeffnen(self) -> None:
        """Mitgeliefertes Beispiel als neues Projekt: Speichern fragt nach einem Namen, die Vorlage bleibt."""
        if not self.schliessen_erlaubt():
            return
        try:
            projekt = pj.laden(beispielprojekt_pfad())
        except (OSError, pj.ProjektFehler) as fehler:
            QMessageBox.warning(self.fenster, "Beispielprojekt nicht geöffnet", str(fehler))
            return
        self._uebernehmen(projekt)
        self.pfad = None
        self._als_gespeichert_merken()
        self.nach_beispiel()
        self.fenster.statusBar().showMessage(
            "Beispielprojekt geöffnet. Deinen eigenen Plan beginnst du mit „Datei → Neues Projekt“.", 15000)

    def _uebernehmen(self, projekt: pj.Projekt) -> None:
        """Ersetzt den ganzen Inhalt der App durch das geladene Projekt."""
        self.bc.blaetter_setzen(projekt.blaetter, projekt.aktiv)
        self.spc.gewaehlte_saisons_setzen({b.name: b.saison for b in projekt.blaetter if b.saison is not None})
        self.todo.liste.aus_liste(projekt.todo)
        self.todo.aktualisieren()
        try:
            self.atc.aufgaben.aus_liste(projekt.aufgaben)
        except (KeyError, TypeError, ValueError):
            self.atc.aufgaben.leeren()
            QMessageBox.warning(self.fenster, "Aufgaben nicht gelesen",
                                "Die Aufgaben des Arbeitskalenders in der Datei sind beschädigt und wurden übersprungen.")
        self.atc.zuruecksetzen()
        self._nach_wechsel()

    def speichern(self) -> bool:
        if self.pfad is None:
            return self.speichern_unter()
        return self._schreiben(self.pfad)

    def speichern_unter(self) -> bool:
        vorschlag = self.pfad or os.path.join(self._ordner(), f"Mein Garten{pj.ENDUNG}")
        pfad, _ = QFileDialog.getSaveFileName(self.fenster, "Projekt speichern unter", vorschlag, FILTER)
        if not pfad:
            return False
        if not pfad.lower().endswith(pj.ENDUNG):
            pfad += pj.ENDUNG
        return self._schreiben(pfad)

    def _schreiben(self, pfad: str) -> bool:
        try:
            pj.speichern(pfad, self.projekt(bearbeitung_beenden=True))
        except OSError as fehler:
            QMessageBox.warning(self.fenster, "Projekt nicht gespeichert", f"{pfad}:\n{fehler}")
            return False
        self.pfad = pfad
        self._zuletzt_merken(pfad)
        self._als_gespeichert_merken()
        self.fenster.statusBar().showMessage(f"Projekt gespeichert: {pfad}", 8000)
        return True

    def _nach_wechsel(self) -> None:
        """Ansichten, die nicht von selbst neu zeichnen (Saisonplanung und Arbeitstabelle)."""
        self.spc.aktualisieren()

    # --- Ordner und zuletzt geöffnete Dateien ---------------------------------------------
    def _ordner(self) -> str:
        if self.pfad:
            return os.path.dirname(self.pfad)
        zuletzt = self._zuletzt()
        return os.path.dirname(zuletzt[0]) if zuletzt else os.path.expanduser("~")

    def _zuletzt(self) -> list[str]:
        werte = self._einstellungen.value("projekt/zuletzt", [])
        if isinstance(werte, str):
            werte = [werte]
        return [str(w) for w in werte or []]

    def _zuletzt_merken(self, pfad: str) -> None:
        pfad = os.path.abspath(pfad)
        liste = [pfad] + [p for p in self._zuletzt() if os.path.normcase(p) != os.path.normcase(pfad)]
        self._einstellungen.setValue("projekt/zuletzt", liste[:MAX_ZULETZT])

    def _zuletzt_entfernen(self, pfad: str) -> None:
        self._einstellungen.setValue("projekt/zuletzt", [p for p in self._zuletzt()
                                                         if os.path.normcase(p) != os.path.normcase(pfad)])

    def _zuletzt_fuellen(self) -> None:
        self.menue_zuletzt.clear()
        liste = self._zuletzt()
        if not liste:
            leer = self.menue_zuletzt.addAction("(keine)")
            leer.setEnabled(False)
            return
        for nr, pfad in enumerate(liste, start=1):
            aktion = self.menue_zuletzt.addAction(f"&{nr}  {os.path.basename(pfad)}")
            aktion.setToolTip(pfad)
            aktion.triggered.connect(lambda _=False, p=pfad: self.oeffnen(p))
        self.menue_zuletzt.setToolTipsVisible(True)
        self.menue_zuletzt.addSeparator()
        self.menue_zuletzt.addAction("Liste leeren", lambda: self._einstellungen.setValue("projekt/zuletzt", []))
