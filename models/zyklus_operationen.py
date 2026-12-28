"""Rechenlogik für Zeilen der Fruchtfolgetabelle (ohne Oberfläche, ohne Datenbank).

Eine Zeile ist eine Liste von Texten (ein Text pro Saison, leer = nicht ausgefüllt).
Ausgefüllt ist immer nur ein zusammenhängender Block ab der ersten Saison, denn eine
Saison lässt sich erst eingeben, wenn die vorherige ausgefüllt ist.

- ausgefuellte_laenge: wie viele Saisons am Stück ausgefüllt sind
- verschieben:         zyklisches Verschieben der ausgefüllten Glieder
- versetzte_zeilen:    "Fruchtfolgeglieder versetzt anlegen" (je um eine Stelle versetzt)
- zyklus_anhaengen:    Zyklus hinter die Zeile kopieren
- neue_beetnamen:      Namen für neu erzeugte Beete ohne Namenskonflikt
"""
from __future__ import annotations

import re

# Standardname eines Beets: "Beet 1", nach dem Versetzen auch "Beet 1.1", "Beet 1.2.1" ...
_STANDARDNAME = re.compile(r"Beet \d+(\.\d+)*")


def ausgefuellte_laenge(zeile: list[str]) -> int:
    """Anzahl der Saisons am Stück, die ab der ersten Saison ausgefüllt sind."""
    anzahl = 0
    for text in zeile:
        if not text.strip():
            break
        anzahl += 1
    return anzahl


def verschieben(zeile: list[str], schritte: int) -> list[str]:
    """Verschiebt die ausgefüllten Glieder zyklisch um schritte Spalten.

    schritte > 0: nach links (das erste Glied wandert ans Ende des ausgefüllten Blocks),
    schritte < 0: nach rechts. Die Abfolge der Glieder bleibt gleich, nur ihre Position ändert sich.
    Die Länge der Zeile und leere Zellen am Ende bleiben unverändert.
    """
    laenge = ausgefuellte_laenge(zeile)
    if laenge < 2:
        return list(zeile)
    schritte %= laenge
    block = zeile[:laenge]
    return block[schritte:] + block[:schritte] + list(zeile[laenge:])


def versetzte_zeilen(zeile: list[str], zyklus_laenge: int) -> list[list[str]]:
    """Die zyklus_laenge - 1 neuen Zeilen für "Fruchtfolgeglieder versetzt anlegen".

    Die Originalzeile ist Zeile 1. Zeile k + 1 beginnt k Glieder später im Zyklus.
    Beispiel (Zyklus Tomate, Spinat, Erbse):
        Spinat, Erbse, Tomate, ...
        Erbse, Tomate, Spinat, ...
    Die neuen Zeilen sind so lang wie der ausgefüllte Block der Originalzeile.
    Gibt eine leere Liste zurück, wenn der Zyklus nicht vollständig ausgefüllt ist.
    """
    laenge = ausgefuellte_laenge(zeile)
    if zyklus_laenge < 2 or laenge < zyklus_laenge:
        return []
    zyklus = zeile[:zyklus_laenge]
    ergebnis = []
    for versatz in range(1, zyklus_laenge):
        neue = [zyklus[(i + versatz) % zyklus_laenge] for i in range(laenge)]
        ergebnis.append(neue + [""] * (len(zeile) - laenge))
    return ergebnis


def zyklus_anhaengen(zeile: list[str], zyklus_laenge: int) -> tuple[list[str], bool]:
    """Kopiert den Zyklus einmal hinter den ausgefüllten Block.

    Gibt die neue, verlängerte Zeile zurück und ob der Zyklus vollständig war.
    Es werden die letzten zyklus_laenge Glieder wiederholt, so setzt sich die Abfolge
    auch bei einer versetzten Zeile richtig fort. Ist weniger als ein ganzer Zyklus
    ausgefüllt, wird das Vorhandene wiederholt und als unvollständig gemeldet.
    Die Zeile wird bei Bedarf länger, sie wächst mit.
    """
    laenge = ausgefuellte_laenge(zeile)
    if laenge == 0:
        return list(zeile), False
    vollstaendig = laenge >= zyklus_laenge
    kopie = zeile[max(0, laenge - zyklus_laenge):laenge]
    neu = list(zeile[:laenge]) + kopie
    return neu + [""] * max(0, len(zeile) - len(neu)), vollstaendig


def neue_beetnamen(name: str, vorhandene: list[str], anzahl: int) -> list[str]:
    """Namen für anzahl neue Beete, abgeleitet vom Beet mit dem Namen name.

    Standardname "Beet 1" -> "Beet 1.1", "Beet 1.2" ...
    Eigener Name "Gemüsebeet" -> "Gemüsebeet_1", "Gemüsebeet_2" ...
    Bereits vergebene Namen werden übersprungen (Groß-/Kleinschreibung egal).
    """
    trenner = "." if _STANDARDNAME.fullmatch(name.strip()) else "_"
    belegt = {n.strip().casefold() for n in vorhandene}
    ergebnis: list[str] = []
    nummer = 0
    while len(ergebnis) < anzahl:
        nummer += 1
        kandidat = f"{name.strip()}{trenner}{nummer}"
        if kandidat.casefold() not in belegt:
            belegt.add(kandidat.casefold())
            ergebnis.append(kandidat)
    return ergebnis
