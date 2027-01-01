"""Zugriff auf die hinterlegten Listen in pflanzenliste.db (lesen, Pflanzen und Kulturdaten ändern).

Tabellen:
- gemuese:                  Pflanze, Pflanzenfamilie, Zehrertyp
- pflanzenfamilien_regeln:  Regelwerk, Familie, erlaubte Nachfolger (JSON-Liste)
- zehrerzyklus:             Name der Aufbauart, Abfolge der Zehrertypen (JSON-Liste)
- kulturdaten, kulturdauer, erntedauer: Kulturdauer, Beetstart-Monate und Erntedauer (siehe models/kulturdaten.py)
- anbaudaten:               Abstände, Saattiefe, Saatmenge (siehe models/anbaudaten.py)
- humus:                    Humuswert je Pflanze (siehe models/humuswerte.py)
- mischkultur:              Mischfrüchte je Hauptfrucht, nur lesen (siehe models/mischkultur.py)
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass

from models import anbaudaten as ad
from models import humuswerte as hw
from models import kulturdaten as kd
from models import mischkultur as mk
from models.datenablage import vorlage_pfad

REGELWERK = "Standard"

STARKZEHRER = "Starkzehrer"
MITTELSTARKZEHRER = "Mittelstarkzehrer"
SCHWACHZEHRER = "Schwachzehrer"
GRUENDUENGUNG = "Gründüngung"
ZEHRERTYPEN = [STARKZEHRER, MITTELSTARKZEHRER, SCHWACHZEHRER, GRUENDUENGUNG]

KREUZBLUETLER = "Kreuzblütler"


@dataclass(frozen=True)
class Pflanze:
    name: str
    pflanzenfamilie: str
    zehrertyp: str

    @property
    def ist_gruenduengung(self) -> bool:
        return self.zehrertyp == GRUENDUENGUNG


class Pflanzendaten:
    """Lädt die drei Listen aus der Datenbank. Ohne Pfad wird die Vorlage verwendet (Entwicklung)."""

    def __init__(self, db_pfad: str | None = None):
        self._pfad = db_pfad or vorlage_pfad()
        self._lade()

    def neu_laden(self) -> None:
        """Liest alle Listen erneut aus der Datenbank (zum Beispiel nach dem Zurücksetzen)."""
        self._lade()

    def _lade(self) -> None:
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            zeilen = verbindung.execute(
                "SELECT Pflanze, Pflanzenfamilie, Zehrertyp FROM gemuese ORDER BY rowid"
            ).fetchall()
            regeln = verbindung.execute(
                "SELECT aktuelle_familie, erlaubte_nachfolger FROM pflanzenfamilien_regeln "
                "WHERE regelwerk_name = ? ORDER BY id",
                (REGELWERK,),
            ).fetchall()
            zyklen = verbindung.execute(
                "SELECT name, zyklus FROM zehrerzyklus ORDER BY id"
            ).fetchall()
            # Pflanze (casefold) -> Kulturdaten; fehlen die Tabellen, bleibt es leer
            self.kulturdaten: dict[str, kd.Kulturdaten] = kd.lade(verbindung)
            self.anbaudaten: dict[str, ad.Anbaudaten] = ad.lade(verbindung)
            self.humus: dict[str, int] = hw.lade(verbindung)
            self.mischkulturen: dict[str, list[mk.Mischkultur]] = mk.lade(verbindung)

        self.pflanzen: list[Pflanze] = [Pflanze(*zeile) for zeile in zeilen]
        # Familie -> Familien, die direkt danach folgen dürfen
        self.erlaubte_nachfolger: dict[str, list[str]] = {
            familie: json.loads(nachfolger) for familie, nachfolger in regeln
        }
        # Aufbauart -> Abfolge der Zehrertypen
        self.aufbauarten: dict[str, list[str]] = {name: json.loads(z) for name, z in zyklen}
        self._nach_name = {p.name.casefold(): p for p in self.pflanzen}

    @property
    def namen(self) -> list[str]:
        return [p.name for p in self.pflanzen]

    @property
    def familien(self) -> list[str]:
        return sorted(self.erlaubte_nachfolger, key=str.casefold)

    def finde_pflanze(self, eingabe: str) -> Pflanze | None:
        """Exakter Treffer, Groß-/Kleinschreibung egal."""
        return self._nach_name.get(eingabe.strip().casefold())

    def kulturdaten_von(self, name: str) -> kd.Kulturdaten | None:
        """Kulturdauer und Beetstart-Monate der Pflanze, None wenn keine Daten hinterlegt sind."""
        return self.kulturdaten.get(name.strip().casefold())

    def speichere_kulturdaten(self, daten: kd.Kulturdaten) -> None:
        """Prüft und speichert die Kulturdaten einer Pflanze (ersetzt die alten). Fehler: ValueError."""
        if self.finde_pflanze(daten.pflanze) is None:
            raise ValueError(f"„{daten.pflanze}“ ist nicht in der Pflanzenliste.")
        fehler = kd.pruefe(daten)
        if fehler:
            raise ValueError(fehler)
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            with verbindung:
                kd.speichere(verbindung, daten)
        self.kulturdaten[daten.pflanze.casefold()] = daten

    def anbaudaten_von(self, name: str) -> ad.Anbaudaten | None:
        """Abstände, Saattiefe und Saatmenge der Pflanze, None wenn keine hinterlegt sind."""
        return self.anbaudaten.get(name.strip().casefold())

    def speichere_anbaudaten(self, daten: ad.Anbaudaten) -> None:
        """Speichert die Anbaudaten einer Pflanze (ersetzt die alten). Fehler: ValueError."""
        if self.finde_pflanze(daten.pflanze) is None:
            raise ValueError(f"„{daten.pflanze}“ ist nicht in der Pflanzenliste.")
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            with verbindung:
                ad.speichere(verbindung, daten)
        self.anbaudaten[daten.pflanze.casefold()] = daten

    @staticmethod
    def humus_vorgabe(zehrertyp: str) -> int:
        return hw.VORGABE.get(zehrertyp, 0)

    def humuswert(self, pflanze: Pflanze) -> int:
        """g Humus-C je m² und Kultur: negativ zehrt, positiv baut auf. Ohne Eintrag nach dem Zehrertyp."""
        return self.humus.get(pflanze.name.casefold(), self.humus_vorgabe(pflanze.zehrertyp))

    def speichere_humuswert(self, name: str, wert: int | None) -> None:
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            with verbindung:
                hw.speichere(verbindung, name, wert)
        self.humus.pop(name.casefold(), None)
        if wert is not None:
            self.humus[name.casefold()] = wert

    def mischkulturen_von(self, name: str) -> list[mk.Mischkultur]:
        """Hinterlegte Mischfrüchte der Hauptfrucht (beste zuerst), leer wenn nichts hinterlegt ist."""
        return self.mischkulturen.get(name.strip().casefold(), [])

    # --- Neue Pflanzen -----------------------------------------------------
    def pruefe_neue_pflanze(self, name: str, familie: str, zehrertyp: str) -> str | None:
        """Gibt eine Fehlermeldung zurück, oder None wenn die Eingabe sauber ist."""
        if not name.strip():
            return "Bitte einen Pflanzennamen eingeben."
        if self.finde_pflanze(name) is not None:
            return f"„{name.strip()}“ ist bereits in der Pflanzenliste."
        if familie not in self.erlaubte_nachfolger:
            return "Bitte eine Pflanzenfamilie aus der Liste wählen."
        if zehrertyp not in ZEHRERTYPEN:
            return "Bitte einen Zehrertyp aus der Liste wählen."
        return None

    def fuege_pflanze_hinzu(self, name: str, familie: str, zehrertyp: str) -> Pflanze:
        """Schreibt die Pflanze in die Datenbank und übernimmt sie in die geladene Liste."""
        fehler = self.pruefe_neue_pflanze(name, familie, zehrertyp)
        if fehler:
            raise ValueError(fehler)
        pflanze = Pflanze(name.strip(), familie, zehrertyp)
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            with verbindung:
                verbindung.execute(
                    "INSERT INTO gemuese (Pflanze, Pflanzenfamilie, Zehrertyp) VALUES (?, ?, ?)",
                    (pflanze.name, pflanze.pflanzenfamilie, pflanze.zehrertyp),
                )
        self.pflanzen.append(pflanze)
        self._nach_name[pflanze.name.casefold()] = pflanze
        return pflanze

    def aendere_familie(self, name: str, familie: str) -> None:
        """Andere Pflanzenfamilie für eine vorhandene Pflanze. Fehler: ValueError."""
        alt = self.finde_pflanze(name)
        if alt is None:
            raise ValueError(f"„{name}“ ist nicht in der Pflanzenliste.")
        if familie not in self.erlaubte_nachfolger:
            raise ValueError("Bitte eine Pflanzenfamilie aus der Liste wählen.")
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            with verbindung:
                verbindung.execute("UPDATE gemuese SET Pflanzenfamilie = ? WHERE Pflanze = ?", (familie, alt.name))
        neu = Pflanze(alt.name, familie, alt.zehrertyp)
        self.pflanzen[self.pflanzen.index(alt)] = neu
        self._nach_name[neu.name.casefold()] = neu

    def loesche_pflanze(self, name: str) -> None:
        """Löscht die Pflanze aus der Datenbank und aus der geladenen Liste."""
        pflanze = self.finde_pflanze(name)
        if pflanze is None:
            raise ValueError(f"„{name}“ ist nicht in der Pflanzenliste.")
        with closing(sqlite3.connect(self._pfad)) as verbindung:
            with verbindung:
                verbindung.execute("DELETE FROM gemuese WHERE Pflanze = ?", (pflanze.name,))
                kd.loesche(verbindung, pflanze.name)
                ad.loesche(verbindung, pflanze.name)
                hw.speichere(verbindung, pflanze.name, None)
        self.pflanzen.remove(pflanze)
        self.kulturdaten.pop(pflanze.name.casefold(), None)
        self.anbaudaten.pop(pflanze.name.casefold(), None)
        self.humus.pop(pflanze.name.casefold(), None)
        del self._nach_name[pflanze.name.casefold()]
