"""Anbaudaten der Pflanzen und Menge pro Beet (ohne Oberfläche).

Tabelle in pflanzenliste.db (eigene Tabelle, keine Spalten in `gemuese`):
- anbaudaten: pflanze, reihe_min/max (Reihenabstand cm), abstand_min/max (Abstand in der Reihe cm),
              tiefe_min/max (Saattiefe cm), menge_min/max (Saatmenge g/m²), hinweis

Alle Werte sind Richtwerte (siehe Hinweis der Pflanze). Der Nutzer passt sie in der Pflanzenliste an.
Spannen werden als (min, max) gespeichert, ein einzelner Wert als (wert, wert).
Fehlt die Tabelle (ältere Nutzerkopie), gibt es einfach keine Anbaudaten.

Einzige Quelle ist die Datenbank (Vorlage daten/pflanzenliste_vorlage.db), wie bei den Kulturdaten.

Menge pro Beet: Die Reihen laufen immer längs des Beets.
- Reihen = Beetbreite / Reihenabstand (abgerundet, mindestens 1), am Rand bleibt je ein halber Abstand.
- Pflanzen pro Reihe = Beetlänge / Abstand in der Reihe (abgerundet, mindestens 1).
- Pflanzung: Anzahl Pflanzen = Reihen × Pflanzen pro Reihe.
- Saat: Saatgut in Gramm = Saatmenge (g/m²) × Beetfläche. Ohne Saatmenge: Pflanzen nach dem Vereinzeln.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

from models.kulturdaten import PFLANZUNG

Spanne = tuple[float, float]


@dataclass(frozen=True)
class Anbaudaten:
    pflanze: str
    reihenabstand: Spanne | None = None  # cm
    abstand: Spanne | None = None        # cm, Abstand in der Reihe
    saattiefe: Spanne | None = None      # cm
    saatmenge: Spanne | None = None      # g/m²
    hinweis: str = ""


FELDER = ("reihenabstand", "abstand", "saattiefe", "saatmenge")
FELD_HINWEIS = "hinweis"
EINHEIT = {"reihenabstand": "cm", "abstand": "cm", "saattiefe": "cm", "saatmenge": "g/m²"}


# --- Zahlen und Spannen -------------------------------------------------------------
def zahl_text(wert: float) -> str:
    """1.5 -> '1,5', 2.0 -> '2'."""
    text = f"{wert:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def spanne_text(spanne: Spanne | None) -> str:
    if spanne is None:
        return ""
    von, bis = spanne
    return zahl_text(von) if von == bis else f"{zahl_text(von)}–{zahl_text(bis)}"


def _zahl_lesen(teil: str, ganzer_text: str) -> float:
    try:
        wert = float(teil.replace(",", "."))
    except ValueError:
        raise ValueError(f"„{ganzer_text}“ ist keine Zahl. Erlaubt sind z. B. 30, 1,5 oder 25-30.") from None
    if wert < 0 or math.isnan(wert) or math.isinf(wert):
        raise ValueError(f"„{ganzer_text}“: Die Werte dürfen nicht negativ sein.")
    return wert


def spanne_lesen(text: str) -> Spanne | None:
    """'25-30' -> (25, 30), '1,5' -> (1.5, 1.5), '' -> None. Fehlerhafte Eingabe: ValueError."""
    roh = (text or "").strip()
    sauber = roh.replace("–", "-").replace(" ", "")
    if not sauber or sauber == "-":
        return None
    teile = sauber.split("-")
    if len(teile) > 2 or not all(teile):
        raise ValueError(f"„{roh}“ ist keine Zahl. Erlaubt sind z. B. 30, 1,5 oder 25-30.")
    von, bis = _zahl_lesen(teile[0], roh), _zahl_lesen(teile[-1], roh)
    if bis < von:
        raise ValueError(f"„{roh}“: Der erste Wert darf nicht größer als der zweite sein.")
    return von, bis


def neue_anbaudaten(alt: Anbaudaten, feld: str, text: str) -> Anbaudaten:
    """Anbaudaten nach einer Eingabe in ein Feld. Fehlerhafte Eingabe: ValueError."""
    if feld == FELD_HINWEIS:
        return Anbaudaten(**{**alt.__dict__, "hinweis": text.strip()})
    if feld not in FELDER:
        raise ValueError(f"Unbekanntes Feld {feld}")
    spanne = spanne_lesen(text)
    if feld in ("reihenabstand", "abstand", "saatmenge") and spanne is not None and spanne[0] <= 0:
        raise ValueError(f"„{text.strip()}“: Der Wert muss größer als 0 sein.")
    return Anbaudaten(**{**alt.__dict__, feld: spanne})


# --- Menge pro Beet -------------------------------------------------------------------
@dataclass(frozen=True)
class Menge:
    text: str             # Anzeige, z. B. "80 Pflanzen" oder "12 g Saatgut"
    erklaerung: str = ""  # Tooltip mit Rechenweg
    fehlt: bool = False   # Angaben fehlen (Beetgröße oder Anbaudaten)
    gramm: float = 0.0    # Saatgut, zum Zusammenzählen
    pflanzen: int = 0     # Anzahl Pflanzen, zum Zusammenzählen


def gramm_text(gramm: float) -> str:
    if gramm >= 1000:
        return f"{zahl_text(round(gramm / 1000, 2))} kg"
    if gramm >= 10:
        return f"{round(gramm)} g"
    return f"{zahl_text(round(gramm, 1))} g"


def reihen_auf(breite_m: float, reihenabstand: float) -> int:
    """So viele Reihen (längs) passen auf die Breite, mindestens eine."""
    return max(1, math.floor(breite_m * 100 / reihenabstand + 1e-9))


def reihen_text(anzahl: int) -> str:
    return "1 Reihe" if anzahl == 1 else f"{anzahl} Reihen"


@dataclass(frozen=True)
class Anteil:
    """Was eine Kultur vom Beet bekommt, wenn sie es sich mit einer anderen teilt (Mischfrucht)."""
    reihen: int | None = None  # Anzahl ihrer Reihen, None: so viele wie auf das ganze Beet passen
    flaeche: float = 1.0       # Anteil der Beetfläche für die Saatmenge, wenn reihen None ist
    text: str = ""             # Erklärung der Aufteilung


def menge_pro_beet(bezug: str, breite_m: float | None, laenge_m: float | None,
                   reihenabstand: float | None, abstand: float | None, saatmenge: float | None,
                   anteil: Anteil = Anteil()) -> Menge:
    """Anzahl Pflanzen (Pflanzung) bzw. Saatgut in Gramm (Saat) für ein Beet. Abstände in cm.
    anteil: Aufteilung des Beets mit einer Mischfrucht (Vorgabe: das ganze Beet)."""
    if not breite_m or not laenge_m:
        return Menge("Beetgröße fehlt", "Beetbreite und Beetlänge in der Fruchtfolgetabelle eintragen "
                                        "(Beet markieren, oben in der Leiste).", fehlt=True)
    beet = f"Beet {zahl_text(breite_m)} × {zahl_text(laenge_m)} m"
    reihen = pro_reihe = None
    if reihenabstand:
        reihen = anteil.reihen or reihen_auf(breite_m, reihenabstand)
    if abstand:
        pro_reihe = max(1, math.floor(laenge_m * 100 / abstand + 1e-9))

    zusatz = [anteil.text] if anteil.text else []
    if bezug != PFLANZUNG and saatmenge:
        flaeche = breite_m * laenge_m
        if anteil.reihen and reihenabstand:  # nur der Streifen, den die eigenen Reihen einnehmen
            flaeche = min(flaeche, anteil.reihen * reihenabstand / 100 * laenge_m)
        else:
            flaeche *= anteil.flaeche
        teile = [f"{zahl_text(saatmenge)} g/m² × {zahl_text(round(flaeche, 2))} m² ({beet})"]
        if reihen:
            teile.append(f"{reihen_text(reihen)} längs (Reihenabstand {zahl_text(reihenabstand)} cm)")
        return Menge(f"{gramm_text(saatmenge * flaeche)} Saatgut", "\n".join(teile + zusatz),
                     gramm=saatmenge * flaeche)

    if reihen and pro_reihe:
        anzahl = reihen * pro_reihe
        nach = " (nach dem Vereinzeln)" if bezug != PFLANZUNG else ""
        erklaerung = (f"{reihen_text(reihen)} längs × {pro_reihe} Pflanzen pro Reihe{nach}\n"
                      f"Reihenabstand {zahl_text(reihenabstand)} cm, Abstand in der Reihe {zahl_text(abstand)} cm, "
                      f"{beet}")
        return Menge(f"{anzahl} Pflanzen", "\n".join([erklaerung] + zusatz), pflanzen=anzahl)
    if bezug != PFLANZUNG:
        return Menge("Anbaudaten fehlen", "Saatmenge (g/m²) oder Abstände in der Pflanzenliste eintragen.",
                     fehlt=True)
    return Menge("Anbaudaten fehlen", "Reihenabstand und Abstand in der Reihe in der Pflanzenliste eintragen.",
                 fehlt=True)


# --- Datenbank ------------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS anbaudaten (
    pflanze TEXT PRIMARY KEY,
    reihe_min REAL, reihe_max REAL,
    abstand_min REAL, abstand_max REAL,
    tiefe_min REAL, tiefe_max REAL,
    menge_min REAL, menge_max REAL,
    hinweis TEXT NOT NULL DEFAULT ''
)
"""


def tabelle_anlegen(verbindung: sqlite3.Connection) -> None:
    verbindung.execute(_SCHEMA)


def _vorhanden(verbindung: sqlite3.Connection) -> bool:
    return verbindung.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'anbaudaten'").fetchone() is not None


def _spanne(von, bis) -> Spanne | None:
    return None if von is None else (float(von), float(bis if bis is not None else von))


def lade(verbindung: sqlite3.Connection) -> dict[str, Anbaudaten]:
    """Alle Anbaudaten. Schlüssel ist der Pflanzenname in Kleinschreibung (casefold)."""
    if not _vorhanden(verbindung):
        return {}
    ergebnis = {}
    for (pflanze, r1, r2, a1, a2, t1, t2, m1, m2, hinweis) in verbindung.execute(
            "SELECT pflanze, reihe_min, reihe_max, abstand_min, abstand_max, tiefe_min, tiefe_max, "
            "menge_min, menge_max, hinweis FROM anbaudaten"):
        ergebnis[pflanze.casefold()] = Anbaudaten(pflanze, _spanne(r1, r2), _spanne(a1, a2),
                                                  _spanne(t1, t2), _spanne(m1, m2), hinweis or "")
    return ergebnis


def loesche(verbindung: sqlite3.Connection, pflanze: str) -> None:
    if _vorhanden(verbindung):
        verbindung.execute("DELETE FROM anbaudaten WHERE pflanze = ?", (pflanze,))


def speichere(verbindung: sqlite3.Connection, daten: Anbaudaten) -> None:
    """Ersetzt die Anbaudaten einer Pflanze. Legt die Tabelle an, falls sie fehlt."""
    tabelle_anlegen(verbindung)
    werte = []
    for feld in FELDER:
        spanne = getattr(daten, feld)
        werte += [spanne[0], spanne[1]] if spanne else [None, None]
    verbindung.execute("INSERT OR REPLACE INTO anbaudaten VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (daten.pflanze, *werte, daten.hinweis))
