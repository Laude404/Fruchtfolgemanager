"""Reiter „Auswertung“: Humus-Bilanz der Beete des sichtbaren Tabellenblatts, Kompost und Rat."""
from __future__ import annotations

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMessageBox

from models.anbaudaten import zahl_text
from models.humus import (
    AUSGEGLICHEN,
    GRAMM_JE_LITER,
    MAX_LITER_MITTEL,
    MAX_LITER_SCHNITT,
    MAX_LITER_STARK,
    MIN_SAISONS,
    STUFEN,
    Bilanz,
    Jahr,
)
from models.pflanzendaten import MITTELSTARKZEHRER, SCHWACHZEHRER, STARKZEHRER
from Views.auswertung_view import AuswertungView, BeetZeile, JahrSaeule
from Views.fruchtfolgetabelle_view import SPALTE_BEET


def gramm_text(gramm: float) -> str:
    wert = round(gramm)
    return f"{'+' if wert > 0 else '−' if wert < 0 else ''}{abs(wert)}"


def liter_text(liter: float) -> str:
    return f"{zahl_text(liter)} Liter"


class AuswertungController:
    def __init__(self, tabellen_controller, blaetter_controller):
        self.tc = tabellen_controller
        self.bc = blaetter_controller
        self.tabelle = tabellen_controller.view
        self.view = AuswertungView()
        self._beet = 0
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.aktualisieren)
        self.tabelle.inhalt_geaendert.connect(lambda: self._timer.start() if self.view.isVisible() else None)
        self.view.beet_gewaehlt.connect(self.beet_zeigen)
        self.view.liter_geaendert.connect(self._liter_geaendert)
        self.view.plan_eintragen.connect(self._plan_eintragen)
        self.view.alle_ausgleichen.connect(self.alle_ausgleichen)
        self.view.regel_gewuenscht.connect(self.tabelle.regel_gewuenscht)

    def beet_zeigen(self, zeile: int) -> None:
        self._beet = zeile
        self.aktualisieren()

    # --- Eingaben ------------------------------------------------------------------
    def _liter_geaendert(self, saison: int, liter: float) -> None:
        if self._beet >= self.tabelle.zeilenanzahl():
            return
        self.view.zeige_ergebnis("")
        alle = self.tabelle.kompost(self._beet)
        alle[saison] = round(liter, 1)
        self.tc.kompost_setzen(self._beet, alle)

    def _plan_eintragen(self) -> None:
        if self._beet >= self.tabelle.zeilenanzahl():
            return
        self.view.zeige_ergebnis("")
        self._kompost_setzen(self._beet, self.tc.humus.kompostplan(self.tc.humusbilanz(self._beet)).liter)

    def _kompost_setzen(self, zeile: int, plan: list[float]) -> None:
        self.tc.kompost_setzen(zeile, plan + [0.0] * (self.tabelle.saisonanzahl() - len(plan)))

    def alle_ausgleichen(self) -> None:
        """Kompost-Vorschlag für alle Beete, die Humus verlieren oder zu viel Kompost bekommen. Ausgeglichene
        Beete bleiben, wie sie sind."""
        plaene, eigene, zu_wenig, zu_kurz = {}, [], [], []
        for z in range(self.tabelle.zeilenanzahl()):
            b, name = self.tc.humusbilanz(z), self.tabelle.text(z, SPALTE_BEET)
            if not b.aussagekraeftig:
                zu_kurz.append(name)
                continue
            liter = [j.liter for j in b.jahre]
            if b.je_jahr >= 0 and not (b.stufe is STUFEN[-1] and any(liter)):
                continue
            plan = self.tc.humus.kompostplan(b)
            if not plan.reicht:
                zu_wenig.append(name)
            if plan.liter != liter:
                plaene[z] = plan.liter
                if any(liter):
                    eigene.append(name)
        if eigene and QMessageBox.question(
                self.view.window(), "Kompost ersetzen",
                f"Für {', '.join(eigene)} ist schon Kompost eingetragen. Soll er durch den Vorschlag ersetzt werden?"
        ) != QMessageBox.StandardButton.Yes:
            plaene = {z: plan for z, plan in plaene.items() if self.tabelle.text(z, SPALTE_BEET) not in eigene}
        for z, plan in plaene.items():
            self._kompost_setzen(z, plan)
        teile = [f"Kompost eingetragen bei {len(plaene)} {'Beet' if len(plaene) == 1 else 'Beeten'}." if plaene
                 else "Kein Beet geändert."]
        if zu_wenig:
            teile.append(f"Kompost allein reicht nicht bei: {', '.join(zu_wenig)}. Plane dort mehr Gründüngung oder "
                         "weniger Starkzehrer ein.")
        if zu_kurz:
            teile.append(f"Noch ohne Bewertung (weniger als {MIN_SAISONS} Saisons): {', '.join(zu_kurz)}.")
        self.aktualisieren()
        self.view.zeige_ergebnis(" ".join(teile))

    # --- Anzeige ---------------------------------------------------------------------
    def aktualisieren(self) -> None:
        bilanzen = [self.tc.humusbilanz(z) for z in range(self.tabelle.zeilenanzahl())]
        self.view.btn_alle.setEnabled(any(b.aussagekraeftig for b in bilanzen))
        self._beet = min(max(0, self._beet), max(0, len(bilanzen) - 1))
        self.view.zeige_beete([self._zeile(z, b) for z, b in enumerate(bilanzen)], self._beet,
                              self.bc.namen[self.bc.aktiv])
        if not bilanzen:
            self.view.zeige_beet("Noch kein Beet", [], "Lege in der Fruchtfolgetabelle ein Beet an.", False)
            return
        b = bilanzen[self._beet]
        name = self.tabelle.text(self._beet, SPALTE_BEET)
        if b.aussagekraeftig:
            titel = f"{name}: {b.stufe.name} ({gramm_text(b.je_jahr)} g je m² und Jahr)"
        else:
            titel = name
        rat, plan = self._rat(b)
        self.view.zeige_beet(titel, [self._saeule(s, j) for s, j in enumerate(b.jahre)], rat, plan)

    def _zeile(self, z: int, b: Bilanz) -> BeetZeile:
        name = self.tabelle.text(z, SPALTE_BEET)
        if not b.jahre:
            return BeetZeile(name, hinweis="noch leer")
        if not b.aussagekraeftig:
            return BeetZeile(name, hinweis=f"Ab {MIN_SAISONS} ausgefüllten Saisons gibt es eine Bewertung")
        fehlend = b.saisons - len(b.jahre)
        return BeetZeile(name, b.stufe.name, b.stufe.farbe, gramm_text(b.je_jahr),
                         zahl_text(round(b.liter_je_jahr, 1)) if b.liter_je_jahr else "–",
                         f"vorläufig, {len(b.jahre)} von {b.saisons} Saisons ausgefüllt" if fehlend else "")

    def _saeule(self, s: int, jahr: Jahr) -> JahrSaeule:
        titel = self.tabelle.saison_titel(s)
        zeilen = [titel]
        for beitrag in jahr.kulturen:
            zeilen.append(f"{beitrag.name}: {gramm_text(beitrag.gramm)} g"
                          + (" (weitere Kultur, zählt halb)" if beitrag.anteil != 1 else ""))
        zeilen += [f"{beitrag.name}: {gramm_text(beitrag.gramm)} g" for beitrag in jahr.gruenduengung]
        if jahr.liter:
            zeilen.append(f"{liter_text(jahr.liter)} Kompost: {gramm_text(jahr.kompost)} g")
        zeilen.append(f"Zusammen: {gramm_text(jahr.summe)} g je m²")

        warnung = False
        if jahr.zehrertyp == STARKZEHRER:
            tipp, warnung = f"Starkzehrer: bis {liter_text(MAX_LITER_STARK)} je m²", jahr.liter > MAX_LITER_STARK
        elif jahr.zehrertyp == MITTELSTARKZEHRER:
            tipp = (f"Mittelstarkzehrer: bis {liter_text(MAX_LITER_MITTEL)} je m², "
                    "wenn der Kompost bei den Starkzehrern nicht reicht")
            warnung = jahr.liter > MAX_LITER_MITTEL
        else:
            tipp = ("Schwachzehrer brauchen keinen Kompost" if jahr.zehrertyp == SCHWACHZEHRER
                    else "Gründüngung braucht keinen Kompost")
            warnung = jahr.liter > 0
        namen = ", ".join(b.name for b in jahr.kulturen + jahr.gruenduengung)
        return JahrSaeule(titel, namen, [b.gramm for b in jahr.kulturen], jahr.gruen, jahr.kompost, jahr.liter,
                          "\n".join(zeilen), tipp, warnung)

    def _rat(self, b: Bilanz) -> tuple[str, bool]:
        """(Text, gibt es einen Kompost-Vorschlag zum Eintragen?)"""
        if not b.jahre:
            return "In diesem Beet ist noch nichts geplant.", False
        if not b.aussagekraeftig:
            return (f"Die Humus-Bilanz bewertet immer die ganze Fruchtfolge. Fülle mindestens {MIN_SAISONS} Saisons "
                    "aus, dann steht hier ein Rat.", False)
        jahre = len(b.jahre)
        gruen, kompost = sum(j.gruen for j in b.jahre), sum(j.kompost for j in b.jahre)
        teile = [f"In {jahre} Jahren verbrauchen die Kulturen {round(-sum(j.verbrauch for j in b.jahre))} g Humus je m². "
                 f"Gründüngung gleicht {round(gruen)} g aus, Kompost {round(kompost)} g."]
        teile += [f"<b>{self.tabelle.saison_titel(s)}:</b> "
                  + ("Schwachzehrer brauchen" if j.zehrertyp == SCHWACHZEHRER else "Gründüngung braucht")
                  + " keinen Kompost. Gib ihn besser zu den Starkzehrern."
                  for s, j in enumerate(b.jahre) if j.liter and j.zehrertyp not in (STARKZEHRER, MITTELSTARKZEHRER)]
        if b.liter_je_jahr > MAX_LITER_SCHNITT:
            teile.append(f"<b>Zu viel Kompost:</b> Im Schnitt sind höchstens {liter_text(MAX_LITER_SCHNITT)} je m² und Jahr "
                         "sinnvoll, sonst sammelt sich Phosphat im Boden.")
        if b.stufe is STUFEN[-1]:
            if kompost:
                zuviel = (b.je_jahr - AUSGEGLICHEN.bis) * jahre / GRAMM_JE_LITER
                teile.append(f"<b>Das hilft:</b> rund {liter_text(min(sum(j.liter for j in b.jahre), round(zuviel + 0.5)))} "
                             f"Kompost je m² weniger in {jahre} Jahren.")
            return "<br>".join(teile), False
        if b.je_jahr >= 0:
            teile.append("Das Beet ist gut versorgt." if b.stufe is AUSGEGLICHEN
                         else "Das Beet gewinnt Humus. Auf humusarmem Boden ist das gut.")
            return "<br>".join(teile), False

        plan = self.tc.humus.kompostplan(b)
        teile.append(f"Es fehlen {round(-b.summe)} g.")
        if any(plan.liter):
            gaben = ", ".join(f"{liter_text(l)} in {self.tabelle.saison_titel(s)} ({b.jahre[s].kulturen[0].name})"
                              for s, l in enumerate(plan.liter) if l)
            teile.append(f"<b>Das hilft:</b> insgesamt {liter_text(sum(plan.liter))} Kompost je m²: {gaben}.")
        if not plan.reicht:
            teile.append("Kompost allein reicht hier nicht. Plane mehr Gründüngung oder weniger Starkzehrer ein." if any(plan.liter)
                         else "Ohne Stark- und Mittelstarkzehrer kommt kein Kompost infrage. Plane mehr Gründüngung ein.")
        if self.tabelle.ist_komplex():
            platz = self.tc.humus.platz_fuer_gruenduengung(self.tc.saisons(self._beet))
            if platz:
                teile.append("<b>Platz für Gründüngung:</b> " + ", ".join(
                    f"{name} in {self.tabelle.saison_titel(s)} ({gramm_text(g)} g)" for s, name, g in platz) + ".")
        eingetragen = [j.liter for j in b.jahre]
        return "<br>".join(teile), any(plan.liter) and plan.liter != eingetragen
