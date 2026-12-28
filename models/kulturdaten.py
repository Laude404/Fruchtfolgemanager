"""Kulturdaten für die komplexe Fruchtfolgetabelle (ohne Oberfläche).

Tabellen in pflanzenliste.db (eigene Tabellen, keine Spalten in `gemuese`):
- kulturdaten:  pflanze, bezug ('Pflanzung' oder 'Saat'), anzucht_min, anzucht_max,
                ueberwinterung (Monate durch Komma getrennt, z. B. '6,7,8'), hinweis
- kulturdauer:  pflanze, monat (1-12), tage_min, tage_max
                Der Monat ist der mögliche Beetstart (Pflanzung oder Direktsaat),
                die Tage sind die Kulturdauer bis Erntebeginn.

Alle Werte sind Richtwerte. Der Nutzer passt sie mit eigenen Gartendaten an.
Fehlen die Tabellen (zum Beispiel in einer älteren Nutzerkopie), gibt es einfach keine Kulturdaten.

Monate werden als "Monatszahl ab Januar des Beetstart-Jahres" gerechnet:
1 = Januar, 12 = Dezember, 13 = Januar des Folgejahres usw.

Einzige Quelle ist die Datenbank (Vorlage daten/pflanzenliste_vorlage.db). Geändert wird in der App
(Pflanzenliste) oder per SQL; danach PRAGMA user_version der Vorlage erhöhen (models/datenablage.py).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]

PFLANZUNG = "Pflanzung"
SAAT = "Saat"

_BEZUGSJAHR = 2001  # kein Schaltjahr, nur zum Rechnen


@dataclass(frozen=True)
class Kulturdaten:
    pflanze: str
    bezug: str = SAAT
    anzucht: tuple[int, int] | None = None              # Tage (min, max), nur bei Pflanzung
    dauer: dict[int, tuple[int, int]] = field(default_factory=dict)  # Monat -> Tage bis Erntebeginn
    ueberwinterung: frozenset[int] = frozenset()       # Beetstart-Monate, deren Kultur ins Folgejahr reicht
    hinweis: str = ""

    @property
    def monate(self) -> list[int]:
        """Mögliche Beetstart-Monate (sortiert)."""
        return sorted(self.dauer)


@dataclass(frozen=True)
class Zeitraum:
    """Belegung des Beets durch eine Kultur, in Monatszahlen (siehe Moduldoku)."""
    start: int                       # Beetstart
    ernte_von: int | None = None     # Erntebeginn frühestens (None = keine Kulturdaten)
    ernte_bis: int | None = None     # Erntebeginn spätestens
    anzucht_von: int | None = None   # Anzucht (nur bei Pflanzung)
    anzucht_bis: int | None = None

    @property
    def bekannt(self) -> bool:
        return self.ernte_von is not None


def _monatszahl(tag: date) -> int:
    return (tag.year - _BEZUGSJAHR) * 12 + tag.month


def zeitraum(daten: Kulturdaten | None, monat: int, vorjahr: bool = False) -> Zeitraum:
    """Berechnet Anzucht und Erntebeginn für einen Beetstart im Monat monat (Monatsmitte).

    vorjahr: die Kultur wurde im Vorjahr gepflanzt/gesät (Überwinterer, erstes Glied der Saison).
    Dann liegen alle Monatszahlen um 12 niedriger, der Beetstart also vor Januar.
    """
    versatz = -12 if vorjahr else 0
    if daten is None or monat not in daten.dauer:
        return Zeitraum(start=monat + versatz)
    beginn = date(_BEZUGSJAHR, monat, 15)
    tage_min, tage_max = daten.dauer[monat]
    ergebnis = {
        "start": monat + versatz,
        "ernte_von": _monatszahl(beginn + timedelta(days=tage_min)) + versatz,
        "ernte_bis": _monatszahl(beginn + timedelta(days=tage_max)) + versatz,
    }
    if daten.bezug == PFLANZUNG and daten.anzucht:
        ergebnis["anzucht_von"] = _monatszahl(beginn - timedelta(days=daten.anzucht[1])) + versatz
        ergebnis["anzucht_bis"] = _monatszahl(beginn - timedelta(days=daten.anzucht[0])) + versatz
    return Zeitraum(**ergebnis)


ANZUCHT = "anzucht"
BEETSTART = "beetstart"
IM_BEET = "im_beet"
ERNTEBEGINN = "erntebeginn"


def monatsfarben(z: Zeitraum) -> dict[int, str]:
    """Markierung der Monate 1-12 für die Aussaattabelle.

    Beetstart grün, Erntebeginn orange (bei Spanne mehrere Monate), dazwischen "im Beet",
    davor die Anzucht. Monate außerhalb des Jahres werden weggelassen.
    """
    farben: dict[int, str] = {}

    def setze(von: int, bis: int, stufe: str) -> None:
        for monat in range(max(1, von), min(12, bis) + 1):
            farben[monat] = stufe

    if z.anzucht_von is not None:
        setze(z.anzucht_von, z.anzucht_bis, ANZUCHT)
    if z.bekannt:
        setze(z.start, z.ernte_von - 1, IM_BEET)
        setze(z.ernte_von, z.ernte_bis, ERNTEBEGINN)
    setze(z.start, z.start, BEETSTART)
    return farben


def monatsname(monatszahl: int) -> str:
    """Name des Monats, bei Monaten außerhalb des Jahres mit Zusatz (Vorjahr / Folgejahr)."""
    name = MONATE[(monatszahl - 1) % 12]
    if monatszahl > 12:
        return f"{name} (Folgejahr)"
    if monatszahl < 1:
        return f"{name} (Vorjahr)"
    return name


# --- Datenbank ------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS kulturdaten (
    pflanze TEXT PRIMARY KEY,
    bezug TEXT NOT NULL,
    anzucht_min INTEGER,
    anzucht_max INTEGER,
    ueberwinterung TEXT NOT NULL DEFAULT '',
    hinweis TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS kulturdauer (
    pflanze TEXT NOT NULL,
    monat INTEGER NOT NULL CHECK (monat BETWEEN 1 AND 12),
    tage_min INTEGER NOT NULL,
    tage_max INTEGER NOT NULL,
    PRIMARY KEY (pflanze, monat)
);
"""


def tabellen_anlegen(verbindung: sqlite3.Connection) -> None:
    """Legt die Tabellen an, falls sie fehlen (ohne executescript, das würde die Transaktion beenden)."""
    for anweisung in _SCHEMA.split(";"):
        if anweisung.strip():
            verbindung.execute(anweisung)


def _tabellen_vorhanden(verbindung: sqlite3.Connection) -> bool:
    namen = {r[0] for r in verbindung.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    return {"kulturdaten", "kulturdauer"} <= namen


def lade(verbindung: sqlite3.Connection) -> dict[str, Kulturdaten]:
    """Liest alle Kulturdaten. Schlüssel ist der Pflanzenname in Kleinschreibung (casefold)."""
    if not _tabellen_vorhanden(verbindung):
        return {}
    dauer: dict[str, dict[int, tuple[int, int]]] = {}
    for pflanze, monat, tage_min, tage_max in verbindung.execute(
            "SELECT pflanze, monat, tage_min, tage_max FROM kulturdauer"):
        dauer.setdefault(pflanze, {})[monat] = (tage_min, tage_max)
    ergebnis = {}
    for pflanze, bezug, a_min, a_max, ueberw, hinweis in verbindung.execute(
            "SELECT pflanze, bezug, anzucht_min, anzucht_max, ueberwinterung, hinweis FROM kulturdaten"):
        ergebnis[pflanze.casefold()] = Kulturdaten(
            pflanze=pflanze,
            bezug=bezug,
            anzucht=(a_min, a_max) if a_min is not None else None,
            dauer=dauer.get(pflanze, {}),
            ueberwinterung=frozenset(int(m) for m in (ueberw or "").split(",") if m.strip()),
            hinweis=hinweis or "",
        )
    return ergebnis


def loesche(verbindung: sqlite3.Connection, pflanze: str) -> None:
    """Entfernt die Kulturdaten einer Pflanze (wenn die Pflanze gelöscht wird)."""
    if _tabellen_vorhanden(verbindung):
        verbindung.execute("DELETE FROM kulturdaten WHERE pflanze = ?", (pflanze,))
        verbindung.execute("DELETE FROM kulturdauer WHERE pflanze = ?", (pflanze,))


def spanne_lesen(text: str) -> tuple[int, int] | None:
    """'60-70' -> (60, 70), '56' -> (56, 56), '' oder '–' -> None. Fehlerhafte Eingabe: ValueError."""
    text = (text or "").strip().replace("–", "-").replace(" ", "")
    if not text or text == "-":
        return None
    teile = text.split("-")
    if len(teile) > 2 or not all(t.isdigit() for t in teile):
        raise ValueError(f"„{text}“ ist keine Tageszahl. Erlaubt sind z. B. 56 oder 60-70.")
    von, bis = int(teile[0]), int(teile[-1])
    if von <= 0 or bis < von:
        raise ValueError(f"„{text}“: Die Tage müssen größer als 0 sein, der erste Wert nicht größer als der zweite.")
    return von, bis


def spanne_text(spanne: tuple[int, int] | None) -> str:
    if spanne is None:
        return ""
    return str(spanne[0]) if spanne[0] == spanne[1] else f"{spanne[0]}-{spanne[1]}"


def monate_lesen(text: str) -> frozenset[int]:
    """'6,7,8' -> {6, 7, 8}. Fehlerhafte Eingabe: ValueError."""
    monate = set()
    for teil in (text or "").replace(";", ",").replace(" ", "").split(","):
        if not teil:
            continue
        if not teil.isdigit() or not 1 <= int(teil) <= 12:
            raise ValueError(f"„{teil}“ ist kein Monat. Bitte Monatszahlen 1–12 mit Komma, z. B. 6,7,8.")
        monate.add(int(teil))
    return frozenset(monate)


def monate_text(monate) -> str:
    return ",".join(str(m) for m in sorted(monate))


def ueberwinterung_vorschlag(dauer: dict[int, tuple[int, int]]) -> frozenset[int]:
    """Beetstart-Monate, bei denen der späteste Erntebeginn im Folgejahr liegt (Kultur steht über den Winter)."""
    return frozenset(m for m, (_von, bis) in dauer.items()
                     if (date(_BEZUGSJAHR, m, 15) + timedelta(days=bis)).year > _BEZUGSJAHR)


def pruefe(daten: Kulturdaten) -> str | None:
    """Fehlermeldung für widersprüchliche Kulturdaten, None wenn alles passt."""
    if daten.bezug not in (PFLANZUNG, SAAT):
        return f"Bezug muss „{PFLANZUNG}“ oder „{SAAT}“ sein."
    if daten.anzucht and daten.bezug != PFLANZUNG:
        return "Anzuchttage gibt es nur bei Pflanzung. Bei Direktsaat bitte leer lassen (Hinweis nutzen)."
    ohne_monat = sorted(daten.ueberwinterung - set(daten.dauer))
    if ohne_monat:
        namen = ", ".join(MONATE[m - 1] for m in ohne_monat)
        return f"Überwinterung im {namen}, aber dort ist keine Kulturdauer eingetragen."
    return None


def speichere(verbindung: sqlite3.Connection, daten: Kulturdaten) -> None:
    """Ersetzt die Kulturdaten einer Pflanze. Legt die Tabellen an, falls sie fehlen (ältere Nutzerkopie)."""
    tabellen_anlegen(verbindung)
    loesche(verbindung, daten.pflanze)
    verbindung.execute(
        "INSERT INTO kulturdaten VALUES (?, ?, ?, ?, ?, ?)",
        (daten.pflanze, daten.bezug,
         daten.anzucht[0] if daten.anzucht else None, daten.anzucht[1] if daten.anzucht else None,
         monate_text(daten.ueberwinterung), daten.hinweis))
    verbindung.executemany("INSERT INTO kulturdauer VALUES (?, ?, ?, ?)",
                           [(daten.pflanze, m, von, bis) for m, (von, bis) in sorted(daten.dauer.items())])
