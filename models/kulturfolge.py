"""Mehrere Kulturen in einer Zelle der Fruchtfolgetabelle (ohne Oberfläche).

Eine Zelle (ein Beet in einer Saison) enthält eine oder mehrere Kulturen nacheinander.
Sie werden als Text in der Zelle gespeichert, damit Verschieben, Kopieren und Versetzen
die Kulturen samt Monat mitnehmen:

    "Kopfsalat (Mär) + Feldsalat (Aug)"
    "Spinat (Sep Vorjahr) + Bohne (Jun)"      Überwinterer aus der Vorsaison
    "Weißkohl"                                ohne Monat (einfache Tabelle)
    "Tomate & Kopfsalat"                      Hauptfrucht mit Mischfrucht (zur gleichen Zeit auf dem Beet)

Der Monat ist der Beetstart (Pflanzung oder Direktsaat).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from models.kulturdaten import MONATE

TRENNER = " + "
MISCH_TRENNER = " & "  # Hauptfrucht & Mischfrucht
MAX_KULTUREN = 3
VORJAHR = "Vorjahr"

FORTSETZUNG = "weiter"

_MIT_MONAT = re.compile(r"^(?P<name>.*?)\s*\((?P<monat>" + "|".join(MONATE) + r")(?P<vorjahr> " + VORJAHR + r")?"
                        r"(?:, (?P<dauer>\d+) (?P<einheit>Wo|J))?\)$")
_FORTSETZUNG = re.compile(r"^(?P<name>.*?)\s*\(" + FORTSETZUNG + r"\)$")


@dataclass(frozen=True)
class Kultur:
    name: str
    monat: int | None = None   # Beetstart 1-12, None = noch nicht festgelegt
    vorjahr: bool = False      # im Vorjahr gepflanzt (Überwinterer, erstes Glied der Saison)
    misch: str | None = None   # Mischfrucht, teilt sich das Beet mit dieser Kultur
    ernte: int | None = None   # eigene Erntedauer in Wochen, None = Wert der Pflanzenliste
    jahre: int | None = None   # eigene Standdauer in Jahren (mehrjährige Pflanzen), None = Pflanzenliste
    fortsetzung: bool = False  # mehrjährige Pflanze aus einer früheren Saison, steht noch auf dem Beet

    def als_text(self) -> str:
        text = self.name
        if self.fortsetzung:
            return f"{text} ({FORTSETZUNG})"
        if self.monat is not None:
            zusatz = f" {VORJAHR}" if self.vorjahr else ""
            if self.ernte or self.jahre:
                zusatz += f", {self.ernte} Wo" if self.ernte else f", {self.jahre} J"
            text += f" ({MONATE[self.monat - 1]}{zusatz})"
        return text + (MISCH_TRENNER + self.misch if self.misch else "")

    def mit(self, **aenderungen) -> "Kultur":
        return replace(self, **aenderungen)


def zelle_lesen(text: str) -> list[Kultur]:
    """Zerlegt den Zelltext in Kulturen. Leerer Text = keine Kultur."""
    kulturen = []
    for teil in (text or "").split(TRENNER.strip()):
        teil, _, misch = teil.partition(MISCH_TRENNER.strip())
        teil, misch = teil.strip(), misch.strip() or None
        if not teil:
            continue
        treffer = _MIT_MONAT.match(teil)
        if treffer:
            dauer = int(treffer["dauer"]) if treffer["dauer"] else None
            wochen = treffer["einheit"] == "Wo"
            kulturen.append(Kultur(treffer["name"].strip(), MONATE.index(treffer["monat"]) + 1,
                                   bool(treffer["vorjahr"]), misch,
                                   dauer if wochen else None, None if wochen else dauer))
        elif weiter := _FORTSETZUNG.match(teil):
            kulturen.append(Kultur(weiter["name"].strip(), fortsetzung=True))
        else:
            kulturen.append(Kultur(teil, misch=misch))
    return kulturen


def zelle_schreiben(kulturen: list[Kultur]) -> str:
    return TRENNER.join(k.als_text() for k in kulturen)


def erster_name(text: str) -> str:
    """Name der ersten Kultur (das Fruchtfolgeglied der Saison), leer wenn die Zelle leer ist."""
    kulturen = zelle_lesen(text)
    return kulturen[0].name if kulturen else ""


def alle_namen(text: str) -> list[str]:
    """Alle Pflanzen der Zelle, jede Mischfrucht steht hinter ihrer Hauptfrucht."""
    return [name for k in zelle_lesen(text) for name in (k.name, k.misch) if name]


def mischfrucht_setzen(text: str, misch: str | None) -> str:
    """Mischfrucht der ersten Kultur eintragen oder (None) entfernen."""
    kulturen = zelle_lesen(text)
    if not kulturen:
        return text
    kulturen[0] = kulturen[0].mit(misch=misch or None)
    return zelle_schreiben(kulturen)


def erste_kultur_ersetzen(alter_text: str, neuer_name: str) -> str:
    """Neue erste Pflanze eintragen, weitere Kulturen der Zelle bleiben erhalten.

    Monat und Mischfrucht bleiben nur, wenn die Pflanze gleich bleibt.
    """
    kulturen = zelle_lesen(alter_text)
    if not kulturen:
        return neuer_name
    alt = kulturen[0]
    if alt.name.casefold() == neuer_name.casefold():
        kulturen[0] = alt.mit(name=neuer_name)
    else:
        kulturen[0] = Kultur(neuer_name)
    return zelle_schreiben(kulturen)
