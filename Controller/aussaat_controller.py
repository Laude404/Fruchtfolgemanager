"""Zeigt die Kulturen der markierten Zelle der Fruchtfolgetabelle in der Aussaattabelle.

Die Kulturen stehen als Text in der Zelle (models.kulturfolge). Bearbeitet werden sie im
Zellen-Editor der Fruchtfolgetabelle (Controller.kulturen_controller). Hier wird nur die Erntedauer
(bzw. Standdauer) für dieses Beet eingestellt.
"""
from __future__ import annotations

from PyQt6.QtCore import QTimer

from models.kulturdaten import IM_BEET, MAX_JAHRE, MONATE, PFLANZUNG, Kulturdaten, monatsfarben, monatsname
from models.kulturfolge import Kultur, zelle_lesen
from models.pflanzendaten import GRUENDUENGUNG, Pflanzendaten
from Views.aussaattabelle_view import AussaattabelleView, KulturZeile
from Views.fruchtfolgetabelle_view import SPALTE_BEET, START_SPALTE

FUELLUNG = GRUENDUENGUNG  # wie im Tabellen-Controller: aufgefüllte Zelle ohne bestimmte Pflanze


class AussaatController:
    def __init__(self, daten: Pflanzendaten, tabellen_controller, kulturen_controller):
        self.daten = daten
        self.tc = tabellen_controller
        self.tabelle = tabellen_controller.view
        self.regeln = tabellen_controller.komplexe_regeln
        self.view = AussaattabelleView()
        self.view.setVisible(self.tabelle.ist_komplex())

        self._zelle = (-1, -1)  # angezeigte Zelle, dahin gehen Eingaben der Erntedauer
        self.view.dauer_geaendert.connect(
            lambda k, wert: kulturen_controller.dauer_gewaehlt(*self._zelle, k, wert))
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.aktualisieren)
        self.tabelle.inhalt_geaendert.connect(self._timer.start)
        self.tabelle.zelle_gewaehlt.connect(lambda _z, _s: self._timer.start())
        self.tabelle.komplex_umgeschaltet.connect(self._umschalten)

    def _umschalten(self, an: bool) -> None:
        self.view.setVisible(an)
        self.aktualisieren()

    def aktualisieren(self) -> None:
        if not self.tabelle.ist_komplex():
            return
        zeile, spalte = self._zelle = self.tabelle.arbeitszelle()
        if zeile < 0 or spalte < START_SPALTE:
            self.view.zeige_leer("Bitte eine Saison-Zelle in der Fruchtfolgetabelle markieren.")
            return
        s = spalte - START_SPALTE
        titel = f"– {self.tabelle.text(zeile, SPALTE_BEET)}, {self.tabelle.saison_titel(s)}"
        text = self.tabelle.text(zeile, spalte)
        if text == FUELLUNG:
            self.view.zeige_leer(f"{titel}: aufgefüllt mit Gründüngung, keine bestimmte Pflanze.")
            return
        kulturen = zelle_lesen(text)
        if not kulturen:
            self.view.zeige_leer(f"{titel}: noch leer. Doppelklick auf die Zelle, um die Pflanze zu wählen.")
            return
        pruefungen = self.regeln.pruefe_zeile(self.tc.saisons(zeile))[s]
        self.view.zeige(titel, [self._kultur_zeile(kultur, pruefungen[k] if k < len(pruefungen) else None,
                                                   kulturen[k + 1] if k + 1 < len(kulturen) else None)
                                for k, kultur in enumerate(kulturen)])

    def _kultur_zeile(self, kultur: Kultur, pruefung, naechste: Kultur | None = None) -> KulturZeile:
        if kultur.fortsetzung:
            return KulturZeile(kultur.name, "Vorjahr", {monat: IM_BEET for monat in range(1, 13)},
                               "Mehrjährig, steht noch aus einer früheren Saison. Die Standdauer stellst du dort ein")
        warnung = "\n- ".join(pruefung.gruende) if pruefung is not None and pruefung.gruende else ""
        if kultur.monat is None:
            beetstart = "–"
        else:
            beetstart = MONATE[kultur.monat - 1] + (" (Vorjahr)" if kultur.vorjahr else "")
        pflanze = self.daten.finde_pflanze(kultur.name)
        if pflanze is None:
            return KulturZeile(kultur.name, beetstart, hinweis="Nicht in der Pflanzenliste")
        daten = self.daten.kulturdaten_von(pflanze.name)

        hinweise = []
        if daten is None or not daten.dauer:
            hinweise.append("Keine Kulturdaten hinterlegt (Pflanzenliste, Spalten „Kulturdaten“)")
        elif daten.bezug == PFLANZUNG:
            anzucht = f", Anzucht {daten.anzucht[0]}–{daten.anzucht[1]} Tage vorher" if daten.anzucht else ""
            hinweise.append(f"Pflanzung{anzucht}")
        else:
            hinweise.append("Direktsaat")
        farben = {}
        z = self.regeln.zeitraum_von(kultur)
        if z is not None:
            farben = monatsfarben(z)
            if (pflanze.ist_gruenduengung and z.bekannt and naechste is not None and naechste.monat
                    and naechste.monat <= z.ernte_bis):
                # Die Gründüngung macht der nächsten Kultur Platz und wird vorher eingearbeitet.
                farben = {monat: stufe for monat, stufe in farben.items() if monat < naechste.monat}
                hinweise.append(f"vor {naechste.name} ({monatsname(naechste.monat)}) einarbeiten")
            elif z.bekannt:
                ernte = monatsname(z.ernte_von)
                spaetestens = z.ernte_bis if pflanze.ist_gruenduengung else min(z.ernte_bis, z.ende)
                if spaetestens != z.ernte_von:
                    ernte += f" bis {monatsname(spaetestens)}"
                hinweise.append(f"{'Blühbeginn' if pflanze.ist_gruenduengung else 'Erntebeginn'} {ernte}")
                if not pflanze.ist_gruenduengung and daten.ernte is not None and not daten.mehrjaehrig:
                    hinweise.append(f"Beet frei ab {monatsname(z.frei)}")
        elif daten is not None and daten.dauer:
            hinweise.append("Beetstart-Monat in der Zelle wählen")
        if kultur.vorjahr:
            hinweise.append("überwintert aus der Vorsaison")
        elif daten is not None and kultur.monat in daten.ueberwinterung:
            hinweise.append("reicht ins Folgejahr")
        if pruefung is not None:
            hinweise += pruefung.hinweise
        return KulturZeile(
            name=pflanze.name, beetstart=beetstart, farben=farben, hinweis=", ".join(hinweise),
            quelle=f"Quelle: {daten.hinweis}" if daten and daten.hinweis else "", warnung=warnung,
            **self._dauer(kultur, daten))

    @staticmethod
    def _dauer(kultur: Kultur, daten: Kulturdaten | None) -> dict:
        """Angaben für das Feld „Ernte“, leer wenn es für die Kultur nichts einzustellen gibt."""
        if daten is None or daten.ernte is None or kultur.monat not in daten.dauer:
            return {}
        if daten.mehrjaehrig:
            return {"dauer": kultur.jahre or daten.ernte.jahre, "dauer_max": MAX_JAHRE, "dauer_jahre": True,
                    "dauer_vorgabe": daten.ernte.jahre}
        vorgabe = daten.erntewochen(kultur.monat)
        return {"dauer": kultur.ernte or vorgabe, "dauer_max": daten.max_erntewochen(kultur.monat),
                "dauer_vorgabe": vorgabe}
