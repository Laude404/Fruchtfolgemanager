"""Mischkulturen: welche Mischfrucht passt zu welcher Hauptfrucht (ohne Oberfläche).

Tabelle in pflanzenliste.db:
- mischkultur: hauptfrucht, mischfrucht, rubrik, anordnung, zeitpunkt, hinweis, reihenfolge

Der Nutzer sieht und ändert diese Tabelle nicht, sie kommt immer aus der Vorlage. Soll eine
Hauptfrucht bewusst keine Mischfrucht bekommen, ist mischfrucht NULL und hinweis nennt den Grund.
Fehlt die Tabelle (ältere Nutzerkopie), gibt es einfach keine Vorschläge.
Ändern: per SQL in der Vorlage; danach PRAGMA user_version erhöhen (models/datenablage.py).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from models.anbaudaten import Anteil, reihen_auf, reihen_text

GEPRUEFT = "geprüft"
EMPFOHLEN = "empfohlen"
ABGELEITET = "abgeleitet"
# Rubriken in der Reihenfolge der Anzeige mit der Erklärung für den Nutzer
RUBRIKEN = {
    GEPRUEFT: "In Feldversuchen untersucht, der Nutzen ist belegt.",
    EMPFOHLEN: "Von Fachstellen empfohlen oder von einer geprüften, sehr ähnlichen Kombination übernommen.",
    ABGELEITET: "Passt nach Pflanzenfamilie, Wuchs und Standzeit zusammen, aber nicht eigens im Versuch untersucht.",
}

# Anordnungen (Spalte anordnung)
ZWISCHENREIHE = "Zwischenreihe"
WECHSEL = "Reihen im Wechsel"
UNTERSAAT = "Untersaat"
MARKIERSAAT = "Markiersaat in derselben Reihe"
RANDREIHE = "Randreihe"
GEMENGE = "Gemenge"
# Eine Zwischenreihe braucht Platz: Reihenabstand der Hauptfrucht mindestens so viel Mal der der Mischfrucht
ZWISCHENREIHE_AB = 1.5

_SCHEMA = """CREATE TABLE IF NOT EXISTS mischkultur (
    hauptfrucht TEXT NOT NULL,
    mischfrucht TEXT,
    rubrik TEXT NOT NULL DEFAULT '',
    anordnung TEXT NOT NULL DEFAULT '',
    zeitpunkt TEXT NOT NULL DEFAULT '',
    hinweis TEXT NOT NULL DEFAULT '',
    reihenfolge INTEGER NOT NULL DEFAULT 0,
    UNIQUE (hauptfrucht, mischfrucht)
)"""
_SPALTEN = "hauptfrucht, mischfrucht, rubrik, anordnung, zeitpunkt, hinweis"


@dataclass(frozen=True)
class Mischkultur:
    hauptfrucht: str
    mischfrucht: str | None  # None = bewusst keine Mischfrucht, hinweis nennt den Grund
    rubrik: str = ""
    anordnung: str = ""
    zeitpunkt: str = ""
    hinweis: str = ""


def aufteilung(anordnung: str, breite_m: float, haupt_abstand: float | None,
               misch_abstand: float | None) -> tuple[str, Anteil, Anteil]:
    """Wie sich Haupt- und Mischfrucht das Beet teilen: (Anordnung, Anteil Hauptfrucht, Anteil Mischfrucht).
    Reihenabstände in cm. Ohne bekannte Anordnung stehen die Reihen im Wechsel; ebenso, wenn zwischen den
    Reihen der Hauptfrucht kein Platz für eine Zwischenreihe ist."""
    if anordnung == UNTERSAAT:
        text = "Untersaat: Hauptfrucht in normaler Dichte, die Untersaat wird dazwischen auf der ganzen Fläche gesät"
        return anordnung, Anteil(text=text), Anteil(text=text)
    if anordnung == GEMENGE:
        text = "Gemenge: beide zusammen gesät, je die halbe Saatmenge"
        return anordnung, Anteil(flaeche=0.5, text=text), Anteil(flaeche=0.5, text=text)
    if not breite_m or not haupt_abstand or not misch_abstand:
        text = "Beet je zur Hälfte (für die Aufteilung nach Reihen fehlt ein Reihenabstand)"
        return anordnung or WECHSEL, _haelfte(breite_m, haupt_abstand, text), _haelfte(breite_m, misch_abstand, text)

    voll = reihen_auf(breite_m, haupt_abstand)
    if anordnung == MARKIERSAAT:
        text = "Markiersaat: die Mischfrucht wird in die Reihen der Hauptfrucht gesät"
        return anordnung, Anteil(voll, text=text), Anteil(voll, text=text)
    if anordnung == RANDREIHE:  # am Rand steht die Kultur mit dem kleineren Reihenabstand
        weit, schmal = max(haupt_abstand, misch_abstand), min(haupt_abstand, misch_abstand)
        innen = reihen_auf(max(breite_m - schmal / 100, 0), weit)
        text = f"Randreihe: 1 Reihe am Beetrand, {reihen_text(innen)} der anderen Kultur auf dem übrigen Beet"
        rand, rest = Anteil(1, text=text), Anteil(innen, text=text)
        return (anordnung, rand, rest) if haupt_abstand < misch_abstand else (anordnung, rest, rand)
    if anordnung == ZWISCHENREIHE and haupt_abstand >= ZWISCHENREIHE_AB * misch_abstand:
        zwischen = max(1, voll - 1)
        text = (f"Zwischenreihe: {reihen_text(voll)} Hauptfrucht im normalen Abstand, "
                f"{'dazwischen' if voll > 1 else 'daneben'} {reihen_text(zwischen)} Mischfrucht")
        return anordnung, Anteil(voll, text=text), Anteil(zwischen, text=text)

    # Reihen im Wechsel: jede Reihe behält den Platz, den sie braucht
    paar = (haupt_abstand + misch_abstand) / 100
    paare = int(breite_m / paar + 1e-9)
    haupt = misch = max(1, paare)
    if paare and breite_m - paare * paar >= haupt_abstand / 100 - 1e-9:
        haupt += 1  # Platz für eine weitere Reihe der Hauptfrucht am Rand
    text = f"Reihen im Wechsel: {reihen_text(haupt)} Hauptfrucht, {reihen_text(misch)} Mischfrucht"
    if not paare:
        text += f"\nDas Beet ist dafür schmal: eine Reihe von beiden braucht {round(paar * 100)} cm Breite"
    return WECHSEL, Anteil(haupt, text=text), Anteil(misch, text=text)


def _haelfte(breite_m: float, abstand: float | None, text: str) -> Anteil:
    return Anteil(reihen_auf(breite_m / 2, abstand) if breite_m and abstand else None, 0.5, text)


def tabelle_anlegen(verbindung: sqlite3.Connection) -> None:
    verbindung.execute(_SCHEMA)


def lade(verbindung: sqlite3.Connection) -> dict[str, list[Mischkultur]]:
    """Hauptfrucht (casefold) -> Mischkulturen, beste zuerst. Ohne Tabelle leer."""
    if verbindung.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'mischkultur'"
                          ).fetchone() is None:
        return {}
    ergebnis: dict[str, list[Mischkultur]] = {}
    for zeile in verbindung.execute(f"SELECT {_SPALTEN} FROM mischkultur ORDER BY hauptfrucht, reihenfolge"):
        eintrag = Mischkultur(*zeile)
        ergebnis.setdefault(eintrag.hauptfrucht.casefold(), []).append(eintrag)
    return ergebnis


def ersetze_alle(verbindung: sqlite3.Connection, mischkulturen: dict[str, list[Mischkultur]]) -> None:
    """Schreibt die ganze Tabelle neu (Abgleich der Nutzerkopie mit der Vorlage)."""
    tabelle_anlegen(verbindung)
    verbindung.execute("DELETE FROM mischkultur")
    for eintraege in mischkulturen.values():
        verbindung.executemany(
            f"INSERT INTO mischkultur ({_SPALTEN}, reihenfolge) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(m.hauptfrucht, m.mischfrucht, m.rubrik, m.anordnung, m.zeitpunkt, m.hinweis, nr)
             for nr, m in enumerate(eintraege, start=1)])
