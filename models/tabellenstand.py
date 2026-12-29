"""Stand einer Fruchtfolgetabelle und Namen der Tabellenblätter (ohne Oberfläche).

Ein Tabellenblatt ist eine eigene Fruchtfolgetabelle im selben Projekt, zum Beispiel um eine
zweite Variante auszuprobieren. Angezeigt wird immer nur ein Blatt; die anderen liegen als
Tabellenstand im Speicher. Der Stand ist auch die Grundlage für ein späteres Speichern und Laden.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date

BLATT_PRAEFIX = "Tabelle_"
MAX_NAMENSLAENGE = 40
STANDARD_BREITE = 0.75  # m, Beetgröße neuer Beete (änderbar in den Einstellungen der Fruchtfolgetabelle)
STANDARD_LAENGE = 4.0   # m


@dataclass
class BeetStand:
    name: str
    aufbauart: str
    zellen: list[str]  # Text jeder Saison-Zelle, wie in der Tabelle
    breite: float = STANDARD_BREITE  # m, gilt für alle Saisons des Beets
    laenge: float = STANDARD_LAENGE  # m, die Reihen laufen längs
    kompost: list[float] = field(default_factory=list)  # Liter je m² und Saison (leer: keiner)


@dataclass
class Tabellenstand:
    saisons: int = 6
    jahreszahlen: bool = False  # Kopfzeile "Jahreszahl ab" statt "Saison nummeriert"
    startjahr: int = field(default_factory=lambda: date.today().year)
    komplex: bool = False       # "Mehrere Kulturen pro Saison"
    mischfrucht: bool = False   # "Mischfrucht Vorschläge" (nur einfache Tabelle)
    beete: list[BeetStand] = field(default_factory=list)

    def kopie(self) -> Tabellenstand:
        return copy.deepcopy(self)

    def beete_mit_pflanze(self, name: str, alle_namen) -> list[str]:
        """Beete, in denen die Pflanze steht. alle_namen: Zellentext -> Namen der Kulturen."""
        gesucht = name.casefold()
        return [beet.name for beet in self.beete
                if any(gesucht in (n.casefold() for n in alle_namen(text)) for text in beet.zellen)]


def neuer_blattname(vorhandene: list[str]) -> str:
    """Tabelle_1, Tabelle_2, ... (erste freie Nummer)."""
    belegt = {n.casefold() for n in vorhandene}
    nummer = 1
    while f"{BLATT_PRAEFIX}{nummer}".casefold() in belegt:
        nummer += 1
    return f"{BLATT_PRAEFIX}{nummer}"


def kopiename(name: str, vorhandene: list[str]) -> str:
    """Name für die Kopie eines Blatts: "Name (Kopie)", "Name (Kopie 2)", ..."""
    belegt = {n.casefold() for n in vorhandene}
    kandidat = f"{name} (Kopie)"
    nummer = 2
    while kandidat.casefold() in belegt:
        kandidat = f"{name} (Kopie {nummer})"
        nummer += 1
    return kandidat


def blattname_pruefen(name: str, vorhandene: list[str], bisher: str | None = None) -> str | None:
    """Fehlermeldung oder None. bisher: alter Name beim Umbenennen (darf gleich bleiben)."""
    name = name.strip()
    if not name:
        return "Bitte einen Namen eingeben."
    if len(name) > MAX_NAMENSLAENGE:
        return f"Der Name darf höchstens {MAX_NAMENSLAENGE} Zeichen lang sein."
    andere = [n for n in vorhandene if bisher is None or n != bisher]
    if name.casefold() in (n.casefold() for n in andere):
        return f"Es gibt schon ein Tabellenblatt „{name}“."
    return None
