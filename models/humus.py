"""Humus-Auswertung je Beet: Wie viel Humus verbrauchen die Kulturen, was gleicht ihn aus? (ohne Oberfläche)

Alle Werte in Gramm Humus-Kohlenstoff je m² (10 kg je Hektar = 1 g je m²). Grundlage sind die Werte der
Bayerischen Landesanstalt für Landwirtschaft für ökologischen Anbau. Sie stammen aus dem Feldanbau und sind
für den Garten eine Orientierung, keine Messung.

Rechnung je Saison (Kulturen zählen in ihrem Zähljahr, siehe models.komplexe_regeln):
- die stärkste zehrende Kultur voll, jede weitere zu 50 %; eine Mischfrucht teilt sich das Beet mit ihrer
  Hauptfrucht und zählt mit ihr zusammen als eine Kultur
- Gründüngung voll, Kompost nach Litern je m²
Bewertet wird die Summe aller ausgefüllten Saisons, geteilt durch ihre Anzahl.

Kompost (Entscheidung des Nutzers, 2026-12-29): immer in der Saison der Starkzehrer, erst wenn das nicht reicht
auch bei den Mittelstarkzehrern, nie bei Schwachzehrern.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from models.kulturfolge import MAX_KULTUREN, Kultur
from models.pflanzendaten import (
    GRUENDUENGUNG,
    KREUZBLUETLER,
    MITTELSTARKZEHRER,
    SCHWACHZEHRER,
    STARKZEHRER,
    Pflanzendaten,
)

GRAMM_JE_LITER = 38          # Fertigkompost: 0,65 kg je Liter, 58 g Humus-C je kg
WEITERE_KULTUR = 0.5
MAX_LITER_STARK = 6.0        # je m² in einer Saison
MAX_LITER_MITTEL = 3.0
MAX_LITER_SCHNITT = 3.0      # je m² und Jahr im Schnitt, sonst reichert sich Phosphat an
SCHRITT_LITER = 0.5
MIN_SAISONS = 3              # so viele Saisons müssen ausgefüllt sein, vorher sagt die Bilanz nichts

_RANG = {STARKZEHRER: 3, MITTELSTARKZEHRER: 2, SCHWACHZEHRER: 1}


@dataclass(frozen=True)
class Stufe:
    name: str
    bedeutung: str
    farbe: str        # Farbname im Theme
    bis: float        # bis unter diesen Wert (g je m² und Jahr)


STUFEN = (
    Stufe("stark zehrend", "Boden und Ertrag leiden auf Dauer", "fehler_flaeche", -20),
    Stufe("zehrend", "nur kurzfristig in Ordnung", "warn_flaeche", 0),
    Stufe("ausgeglichen", "das Ziel", "primaer_flaeche", 30.5),
    Stufe("aufbauend", "gut auf humusarmen Böden", "im_beet", 50.5),
    Stufe("zu viel", "Stickstoff kann ausgewaschen werden", "zweit_flaeche", math.inf),
)
AUSGEGLICHEN = STUFEN[2]


def stufe(je_jahr: float) -> Stufe:
    return next(s for s in STUFEN if je_jahr < s.bis)


@dataclass
class Beitrag:
    name: str
    gramm: float
    anteil: float = 1.0


@dataclass
class Jahr:
    """Bilanz einer Saison."""
    kulturen: list[Beitrag] = field(default_factory=list)       # zehren (negativ), stärkste zuerst
    gruenduengung: list[Beitrag] = field(default_factory=list)  # bauen auf (positiv)
    zehrertyp: str = ""      # stärkster Zehrertyp der Saison, leer ohne Gemüse
    liter: float = 0.0       # Kompost je m²

    @property
    def verbrauch(self) -> float:
        return sum(b.gramm for b in self.kulturen)

    @property
    def gruen(self) -> float:
        return sum(b.gramm for b in self.gruenduengung)

    @property
    def kompost(self) -> float:
        return self.liter * GRAMM_JE_LITER

    @property
    def summe(self) -> float:
        return self.verbrauch + self.gruen + self.kompost


@dataclass
class Bilanz:
    jahre: list[Jahr]        # die ausgefüllten Saisons ab der ersten
    saisons: int             # Saisons der Tabelle

    @property
    def aussagekraeftig(self) -> bool:
        return len(self.jahre) >= MIN_SAISONS

    @property
    def summe(self) -> float:
        return sum(j.summe for j in self.jahre)

    @property
    def je_jahr(self) -> float:
        return self.summe / len(self.jahre) if self.jahre else 0.0

    @property
    def liter_je_jahr(self) -> float:
        return sum(j.liter for j in self.jahre) / len(self.jahre) if self.jahre else 0.0

    @property
    def stufe(self) -> Stufe:
        return stufe(self.je_jahr)


@dataclass
class Kompostplan:
    liter: list[float]       # je Saison
    reicht: bool             # gleicht den Verlust ganz aus


class Humusrechner:
    def __init__(self, daten: Pflanzendaten, regeln):
        """regeln: KomplexeRegeln, für das Zähljahr der Kulturen."""
        self.daten = daten
        self.regeln = regeln

    def bilanz(self, saisons: list[list[Kultur]], liter: list[float]) -> Bilanz:
        laenge = max((s + 1 for s, saison in enumerate(saisons) if saison), default=0)
        jahre = [Jahr(liter=liter[s] if s < len(liter) else 0.0) for s in range(laenge)]
        zehrend: list[dict[tuple[int, int], Beitrag]] = [{} for _ in jahre]  # (Zelle, Kultur-Nr.) -> Beitrag
        for p in self.regeln.posten(saisons):
            wert = self.daten.humuswert(p.pflanze)
            jahre_im_beet = range(p.von, p.bis + 1)
            if p.bis > p.von or p.s < 0:  # mehrjährig: Jahre vor und nach der Tabelle zählen nicht
                jahre_im_beet = [s for s in jahre_im_beet if 0 <= s < laenge]
            for s in jahre_im_beet:
                s = min(max(0, s), laenge - 1)  # Überwinterer am Rand der Tabelle
                if p.pflanze.ist_gruenduengung:
                    jahre[s].gruenduengung.append(Beitrag(p.pflanze.name, wert))
                    continue
                if _RANG.get(p.pflanze.zehrertyp, 0) > _RANG.get(jahre[s].zehrertyp, 0):
                    jahre[s].zehrertyp = p.pflanze.zehrertyp
                vorhanden = zehrend[s].get((p.s, p.k))
                if vorhanden is None:
                    zehrend[s][(p.s, p.k)] = Beitrag(p.pflanze.name, wert)
                else:  # Mischfrucht: beide zusammen sind eine Kultur, die stärkere zählt
                    vorhanden.name += f" mit {p.pflanze.name}"
                    vorhanden.gramm = min(vorhanden.gramm, wert)
        for s, saison in enumerate(saisons[:laenge]):
            for kultur in saison:  # „Leere Zellen füllen“: Gründüngung ohne bestimmte Pflanze
                if kultur.name == GRUENDUENGUNG:
                    jahre[s].gruenduengung.append(Beitrag(GRUENDUENGUNG, self.daten.humus_vorgabe(GRUENDUENGUNG)))
        for jahr, beitraege in zip(jahre, zehrend):
            jahr.kulturen = sorted(beitraege.values(), key=lambda b: b.gramm)
            for weitere in jahr.kulturen[1:]:
                weitere.anteil = WEITERE_KULTUR
                weitere.gramm *= WEITERE_KULTUR
        return Bilanz(jahre, len(saisons))

    @staticmethod
    def kompostplan(bilanz: Bilanz) -> Kompostplan:
        """Kompost, der den Verlust ausgleicht: erst bei den Starkzehrern, dann bei den Mittelstarkzehrern."""
        liter = [0.0] * len(bilanz.jahre)
        fehlt = -sum(j.verbrauch + j.gruen for j in bilanz.jahre)
        noetig = max(0, math.ceil(round(fehlt / GRAMM_JE_LITER / SCHRITT_LITER, 6)))
        erlaubt = int(MAX_LITER_SCHNITT * len(liter) / SCHRITT_LITER)
        schritte = min(noetig, erlaubt)
        for typ, grenze in ((STARKZEHRER, MAX_LITER_STARK), (MITTELSTARKZEHRER, MAX_LITER_MITTEL)):
            while schritte > 0:  # gleichmäßig verteilen, das früheste Jahr zuerst
                offen = [s for s, j in enumerate(bilanz.jahre) if j.zehrertyp == typ and liter[s] < grenze]
                if not offen:
                    break
                liter[min(offen, key=lambda s: liter[s])] += SCHRITT_LITER
                schritte -= 1
        return Kompostplan(liter, round(sum(liter) / SCHRITT_LITER) >= noetig)

    def platz_fuer_gruenduengung(self, saisons: list[list[Kultur]], anzahl: int = 2) -> list[tuple[int, str, float]]:
        """Wo passt noch eine Gründüngung, ohne neue Warnungen? (Saison, Pflanze mit Monat, Gramm)"""
        def warnungen(zeile) -> int:
            return sum(len(p.gruende) for saison in self.regeln.pruefe_zeile(zeile) for p in saison if p is not None)

        vorher = warnungen(saisons)
        ergebnis = []
        for s, saison in enumerate(saisons):
            if not saison or len(saison) >= MAX_KULTUREN:
                continue
            folgende = saisons[s + 1] if s + 1 < len(saisons) else None
            pflanzen = [self.daten.finde_pflanze(k.name) for k in saison]
            if any(p is not None and p.ist_gruenduengung for p in pflanzen) or (folgende and folgende[0].vorjahr):
                continue
            ab, _ = self.regeln.fruehester_start(saisons, s, len(saison))
            if ab is None:
                continue
            for pflanze in sorted((p for p in self.regeln.kandidaten(saisons, s, len(saison)) if p.ist_gruenduengung
                                   and p.pflanzenfamilie != KREUZBLUETLER),  # Senf und Raps nicht ins Gemüsebeet
                                  key=lambda p: -self.daten.humuswert(p)):
                kultur = Kultur(pflanze.name, self.regeln.monate(pflanze, ab)[0])
                versuch = [list(x) for x in saisons]
                daten = self.daten.kulturdaten_von(pflanze.name)
                if daten is not None and kultur.monat in daten.ueberwinterung:
                    if not folgende or len(folgende) >= MAX_KULTUREN:
                        continue
                    versuch[s + 1].insert(0, kultur.mit(vorjahr=True))
                else:
                    versuch[s].append(kultur)
                if warnungen(versuch) <= vorher:
                    ergebnis.append((s, kultur.als_text(), self.daten.humuswert(pflanze)))
                    break
        return sorted(ergebnis, key=lambda e: -e[2])[:anzahl]
