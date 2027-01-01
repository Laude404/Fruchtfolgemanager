"""Mehrere Kulturen pro Saison: Eingaben im Zellen-Editor der Fruchtfolgetabelle.

Die Kulturen stehen als Text in der Zelle (models.kulturfolge). Der Controller berechnet, was der
Editor anbietet (ZellenZustand), und schreibt Auswahl, Beetstart-Monat und Überwinterer zurück.
"""
from __future__ import annotations

from models.kulturfolge import MAX_KULTUREN, Kultur, zelle_lesen
from models.kulturdaten import monatsname
from models.pflanzendaten import GRUENDUENGUNG, Pflanzendaten
from Views.fruchtfolgetabelle_view import SPALTE_BEET, START_SPALTE
from Views.kulturen_editor import KEIN_MONAT, EditorKultur, Meldung, ZellenZustand

FUELLUNG = GRUENDUENGUNG  # wie im Tabellen-Controller: aufgefüllte Zelle ohne bestimmte Pflanze


class KulturenController:
    def __init__(self, daten: Pflanzendaten, tabellen_controller):
        self.daten = daten
        self.tc = tabellen_controller
        self.tabelle = tabellen_controller.view
        self.regeln = tabellen_controller.komplexe_regeln

        self.tabelle.setze_kulturen_quelle(self.zustand)
        self.tabelle.kultur_pflanze.connect(self.pflanze_gewaehlt)
        self.tabelle.kultur_monat.connect(self.monat_gewaehlt)
        self.tabelle.kultur_entfernen.connect(self.kultur_entfernen)

    # --- Lesen ---------------------------------------------------------------
    def _kulturen(self, zeile: int, spalte: int) -> list[Kultur]:
        text = self.tabelle.text(zeile, spalte)
        return [] if text == FUELLUNG else zelle_lesen(text)

    def _schreiben(self, zeile: int, spalte: int, kulturen: list[Kultur]) -> None:
        self.tc.kulturen_setzen(zeile, spalte, kulturen)

    def zustand(self, zeile: int, spalte: int) -> ZellenZustand:
        """Was der Zellen-Editor zeigt: Kulturen mit Auswahl, Prüfung und ob eine weitere Kultur passt."""
        if zeile < 0 or spalte < START_SPALTE:
            return ZellenZustand([EditorKultur(None)])
        s = spalte - START_SPALTE
        vorschlaege = self.tc.vorschlaege(zeile, spalte)
        kulturen = self._kulturen(zeile, spalte)
        saisons = self.tc.saisons(zeile)
        ueberhang = self.regeln.ueberhaenge(saisons)[s]
        if not kulturen:
            return ZellenZustand([EditorKultur(None, vorschlaege)], alle_namen=self.daten.namen,
                                 oben=ueberhang.oben, unten=ueberhang.unten,
                                 grund="Erst die erste Pflanze (Fruchtfolgeglied) wählen.")

        pruefungen = self.regeln.pruefe_zeile(saisons)[s]
        eintraege = []
        for k, kultur in enumerate(kulturen):
            if kultur.fortsetzung:
                eintraege.append(EditorKultur(kultur.name, monat_fest=True,
                                              meldungen=[Meldung("Mehrjährig, steht noch. Die Standdauer lässt sich "
                                                                 "in der Aussaattabelle ändern", "mehrjaehrig")]))
                continue
            pflanze = self.daten.finde_pflanze(kultur.name)
            pruefung = pruefungen[k] if k < len(pruefungen) else None
            warnung = "\n- ".join(pruefung.gruende) if pruefung is not None and pruefung.gruende else ""
            if k == 0:
                optionen = vorschlaege
                monate = [] if kultur.vorjahr or pflanze is None else self.regeln.monate(pflanze)
            else:
                optionen = [p.name for p in self.regeln.kandidaten(saisons, s, k)]
                ab, _ = self.regeln.fruehester_start(saisons, s, k)
                monate = self.regeln.monate(pflanze, ab) if pflanze is not None and ab else []
            if pflanze is None:
                warnung = warnung or "Nicht in der Pflanzenliste"
            # Nur Hinweise, die Warnungen öffnet das rote Ausrufezeichen
            meldungen = [Meldung(h, h.regel) for h in pruefung.hinweise] if pruefung is not None else []
            eintraege.append(EditorKultur(kultur.name, optionen, kultur.monat, monate, kultur.vorjahr, warnung,
                                          meldungen))

        moeglich, grund = self.regeln.weitere_kultur(saisons, s)
        neue = [p.name for p in self.regeln.kandidaten(saisons, s, len(kulturen))] if moeglich else []
        ab, _ = self.regeln.fruehester_start(saisons, s, len(kulturen))
        return ZellenZustand(eintraege, neue_optionen=neue,
                             neue_hinweis=f"Beetstart ab {monatsname(ab)}." if moeglich and ab else "",
                             hinzufuegen=moeglich, grund=grund, alle_namen=self.daten.namen,
                             oben=ueberhang.oben, unten=ueberhang.unten)

    # --- Eingaben ------------------------------------------------------------
    def pflanze_gewaehlt(self, zeile: int, spalte: int, k: int, name: str) -> None:
        if zeile < 0 or spalte < START_SPALTE:
            return
        self.tc.meldung_setzen("")
        if k == 0:
            self.tc.zelle_eingegeben(zeile, spalte, name)  # wie die einfache Eingabe, weitere Kulturen bleiben
            return
        kulturen = self._kulturen(zeile, spalte)
        if k < len(kulturen):
            if kulturen[k].name == name:
                return
            kulturen[k] = Kultur(name)  # andere Pflanze: Monat neu wählen
        elif k == len(kulturen) and 0 < len(kulturen) < MAX_KULTUREN:
            kulturen.append(Kultur(name))
        else:
            return
        # Gibt es für die Pflanze genau einen passenden Monat, wird er gleich eingetragen.
        pflanze = self.daten.finde_pflanze(name)
        ab, _ = self.regeln.fruehester_start(self.tc.saisons(zeile), spalte - START_SPALTE, k)
        monate = self.regeln.monate(pflanze, ab) if pflanze and ab else []
        if len(monate) == 1:
            kulturen[k] = kulturen[k].mit(monat=monate[0])
        self._schreiben(zeile, spalte, kulturen)
        if len(monate) == 1:
            self._ueberwinterung_pruefen(zeile, spalte, k)

    def monat_gewaehlt(self, zeile: int, spalte: int, k: int, monat: int) -> None:
        kulturen = self._kulturen(zeile, spalte) if zeile >= 0 and spalte >= START_SPALTE else []
        if k >= len(kulturen):
            return
        self.tc.meldung_setzen("")
        kulturen[k] = kulturen[k].mit(monat=None if monat == KEIN_MONAT else monat, vorjahr=False)
        self._schreiben(zeile, spalte, kulturen)
        self._ueberwinterung_pruefen(zeile, spalte, k)

    def dauer_gewaehlt(self, zeile: int, spalte: int, k: int, wert: int) -> None:
        """Eigene Erntedauer (Wochen) bzw. Standdauer (Jahre) für dieses Beet. Der Wert der Pflanzenliste
        wird nicht gemerkt, dann gilt auch eine spätere Änderung dort."""
        kulturen = self._kulturen(zeile, spalte) if zeile >= 0 and spalte >= START_SPALTE else []
        daten = self.daten.kulturdaten_von(kulturen[k].name) if k < len(kulturen) else None
        if daten is None or kulturen[k].monat is None:
            return
        self.tc.meldung_setzen("")
        if daten.mehrjaehrig:
            kulturen[k] = kulturen[k].mit(ernte=None, jahre=wert if wert != daten.ernte.jahre else None)
        else:
            vorgabe = daten.erntewochen(kulturen[k].monat)
            kulturen[k] = kulturen[k].mit(ernte=wert if wert != vorgabe else None, jahre=None)
        self._schreiben(zeile, spalte, kulturen)

    def kultur_entfernen(self, zeile: int, spalte: int) -> None:
        kulturen = self._kulturen(zeile, spalte) if zeile >= 0 and spalte >= START_SPALTE else []
        if len(kulturen) > 1:
            self.tc.meldung_setzen("")
            self._schreiben(zeile, spalte, kulturen[:-1])

    def _ueberwinterung_pruefen(self, zeile: int, spalte: int, k: int) -> None:
        """Reicht eine weitere Kultur (nicht die erste) ins Folgejahr, wird sie das erste Glied der
        nächsten Saison (Entscheidung 2026-11-26). Die erste Kultur bleibt in ihrer Saison, ebenso eine
        mehrjährige Pflanze: Sie steht in der Saison ihrer Pflanzung und als Fortsetzung in den folgenden."""
        if k == 0:
            return
        kulturen = self._kulturen(zeile, spalte)
        kultur = kulturen[k]
        daten = self.daten.kulturdaten_von(kultur.name)
        if daten is None or daten.mehrjaehrig or kultur.monat not in daten.ueberwinterung:
            return
        naechste_spalte = spalte + 1
        if naechste_spalte >= START_SPALTE + self.tabelle.saisonanzahl():
            if self.tabelle.saisonanzahl() >= self.tabelle.saison_anzahl.maximum():
                self.tc.meldung_setzen(f"{kultur.name} überwintert, aber die Tabelle hat keine weitere Saison.")
                return
            self.tabelle.setze_saisonanzahl(self.tabelle.saisonanzahl() + 1)
        naechste = self._kulturen(zeile, naechste_spalte)
        if len(naechste) >= MAX_KULTUREN:
            self.tc.meldung_setzen(f"{kultur.name} überwintert, aber die nächste Saison hat schon "
                                   f"{MAX_KULTUREN} Kulturen. Bitte dort erst eine entfernen.")
            return
        entfallen = [x.name for x in kulturen[k + 1:]]
        del kulturen[k:]  # spätere Kulturen dieser Saison hätten nach dem Überwinterer keinen Platz
        self._schreiben(zeile, spalte, kulturen)
        self._schreiben(zeile, naechste_spalte, [kultur.mit(vorjahr=True)] + naechste)
        self.tc.meldung_setzen(
            f"{kultur.name} ({monatsname(kultur.monat)}) überwintert und ist jetzt das erste Glied von "
            f"{self.tabelle.saison_titel(naechste_spalte - START_SPALTE)} "
            f"({self.tabelle.text(zeile, SPALTE_BEET)})."
            + (f" Entfernt, weil danach kein Platz mehr ist: {', '.join(entfallen)}." if entfallen else ""))
