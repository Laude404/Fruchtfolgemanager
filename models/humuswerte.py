"""Humuswert je Pflanze in der Datenbank (ohne Oberfläche).

Tabelle humus: pflanze, wert in Gramm Humus-Kohlenstoff je m² und Kultur. Negativ zehrt, positiv baut auf.
Werte der LfL Bayern (VDLUFA 2014, ökologischer Anbau). Ohne Eintrag gilt die VORGABE des Zehrertyps.
Gerechnet wird in models.humus.
"""
from __future__ import annotations

import sqlite3

# Für eigene Pflanzen ohne Humuswert
VORGABE = {"Starkzehrer": -124, "Mittelstarkzehrer": -104, "Schwachzehrer": -52, "Gründüngung": 25}
GRENZE = 200  # größere Werte sind sicher ein Tippfehler


def wert_lesen(text: str) -> int | None:
    """'-52' oder '25' -> Zahl, leer -> None (Vorgabe des Zehrertyps). Fehlerhafte Eingabe: ValueError."""
    text = text.strip().replace("−", "-").replace("–", "-").replace("+", "")
    if not text:
        return None
    try:
        wert = int(text)
    except ValueError:
        wert = GRENZE + 1
    if abs(wert) > GRENZE:
        raise ValueError(f"Der Humuswert ist eine ganze Zahl zwischen -{GRENZE} und {GRENZE}, z. B. -52 oder 25.")
    return wert


def tabelle_anlegen(verbindung: sqlite3.Connection) -> None:
    verbindung.execute("CREATE TABLE IF NOT EXISTS humus (pflanze TEXT PRIMARY KEY, wert INTEGER NOT NULL)")


def lade(verbindung: sqlite3.Connection) -> dict[str, int]:
    """Pflanze (casefold) -> g Humus-C je m². Leer in Nutzerkopien vor 0.1.4."""
    if verbindung.execute("SELECT 1 FROM sqlite_master WHERE name = 'humus'").fetchone() is None:
        return {}
    return {name.casefold(): wert for name, wert in verbindung.execute("SELECT pflanze, wert FROM humus")}


def speichere(verbindung: sqlite3.Connection, pflanze: str, wert: int | None) -> None:
    """None entfernt den Wert, dann gilt wieder die Vorgabe des Zehrertyps."""
    tabelle_anlegen(verbindung)
    verbindung.execute("DELETE FROM humus WHERE pflanze = ?", (pflanze,))
    if wert is not None:
        verbindung.execute("INSERT INTO humus VALUES (?, ?)", (pflanze, wert))
