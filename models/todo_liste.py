"""Pflanzen-ToDo: Wunschliste des Nutzers (ohne Oberfläche, ohne Datenbank).

Der Nutzer sammelt hier die Pflanzen, die er anbauen möchte, bevor er Fruchtfolgen plant.
Die Liste gehört zum Projekt. Gespeichert wird sie später zusammen mit dem Projekt:
dafür gibt es `als_liste` und `aus_liste`. Ein neues Projekt beginnt mit einer leeren Liste.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from models.kulturfolge import alle_namen

NICHT_GEPLANT = 0   # kommt in der Fruchtfolgetabelle nicht vor
GEPLANT = 1         # kommt mindestens einmal vor (1 Haken)
JEDE_SAISON = 2     # kommt in jeder Saison mindestens einmal vor (2 Haken)


@dataclass
class Vorkommen:
    """Wo eine Pflanze in der Fruchtfolgetabelle steht."""
    anzahl: int = 0
    # Saison (0-basiert) -> Namen der Beete, in denen die Pflanze in dieser Saison steht
    saisons: dict[int, list[str]] = field(default_factory=dict)

    def status(self, saisonanzahl: int) -> int:
        if self.anzahl == 0:
            return NICHT_GEPLANT
        if saisonanzahl > 0 and all(s in self.saisons for s in range(saisonanzahl)):
            return JEDE_SAISON
        return GEPLANT


class TodoListe:
    """Geordnete Liste von Pflanzennamen, jede Pflanze höchstens einmal (Groß-/Kleinschreibung egal)."""

    def __init__(self) -> None:
        self._namen: list[str] = []

    @property
    def namen(self) -> list[str]:
        return list(self._namen)

    def enthaelt(self, name: str) -> bool:
        return name.strip().casefold() in {n.casefold() for n in self._namen}

    def hinzufuegen(self, name: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Bitte eine Pflanze eingeben.")
        if self.enthaelt(name):
            raise ValueError(f"„{name}“ steht schon in der Liste.")
        self._namen.append(name)

    def entfernen(self, name: str) -> None:
        gesucht = name.strip().casefold()
        self._namen = [n for n in self._namen if n.casefold() != gesucht]

    def leeren(self) -> None:
        self._namen.clear()

    # --- für späteres Speichern des Projekts ----------------------------------
    def als_liste(self) -> list[str]:
        return list(self._namen)

    def aus_liste(self, namen: list[str]) -> None:
        self._namen = []
        for name in namen:
            if name.strip() and not self.enthaelt(name):
                self._namen.append(name.strip())


def pflanzen_der_tabelle(zeilen: list[list[str]]) -> list[str]:
    """Alle Pflanzen der Fruchtfolgetabelle (auch weitere Kulturen und Mischfrüchte), jede einmal."""
    return list({name.casefold(): name for texte in zeilen for text in texte for name in alle_namen(text)}.values())


def vorkommen_zaehlen(namen: list[str], zeilen: list[list[str]], beetnamen: list[str]) -> dict[str, Vorkommen]:
    """Zählt, wo die Pflanzen in der Fruchtfolgetabelle stehen.

    zeilen: pro Beet die Texte der Saisons, beetnamen: Name des jeweiligen Beets.
    Eine Zelle kann mehrere Kulturen enthalten ("Kopfsalat (Mär) + Feldsalat (Aug)"), jede zählt.
    Der Schlüssel des Ergebnisses ist der Name aus namen.
    """
    ergebnis = {name: Vorkommen() for name in namen}
    gesucht = {name.casefold(): name for name in namen}
    for beet, texte in zip(beetnamen, zeilen):
        for saison, text in enumerate(texte):
            for kultur in dict.fromkeys(n.casefold() for n in alle_namen(text)):
                name = gesucht.get(kultur)
                if name is None:
                    continue
                vorkommen = ergebnis[name]
                vorkommen.anzahl += 1
                beete = vorkommen.saisons.setdefault(saison, [])
                if beet not in beete:
                    beete.append(beet)
    return ergebnis
