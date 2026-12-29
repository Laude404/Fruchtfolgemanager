"""Projektdatei: das ganze Projekt speichern und laden (ohne Oberfläche).

Zum Projekt gehören alle Tabellenblätter der Fruchtfolgetabelle mit ihren Einstellungen und Beeten,
je Blatt die Auswahl der Saisonplanung (Monate, Werte, Beetgrößen, Produktionsjahre) und die gewählte
Saison, das Pflanzen-ToDo und die eigenen Aufgaben der Arbeitstabelle.
Nicht dazu gehören die Pflanzendaten: Sie liegen in der Datenbank (Pflanzenliste).

Format: JSON (UTF-8, lesbar), Endung .ffm. Die Datei nennt ihr Format und ihre Version, damit spätere
Versionen der App ältere Dateien umwandeln können. Gespeichert wird erst in eine Hilfsdatei, die dann
die alte Datei ersetzt: Bricht das Speichern ab, bleibt die alte Datei heil.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime

from models import saisonplanung as sp
from models.tabellenstand import BeetStand, Tabellenstand

FORMAT = "fruchtfolgemanager-projekt"
VERSION = 1
ENDUNG = ".ffm"


class ProjektFehler(Exception):
    """Die Datei ist kein Projekt oder lässt sich nicht lesen."""


@dataclass
class Blatt:
    name: str
    stand: Tabellenstand
    planung: sp.Planung = field(default_factory=sp.Planung)
    saison: int | None = None   # in der Saisonplanung gewählte Saison (None: Standard)


@dataclass
class Projekt:
    blaetter: list[Blatt]
    aktiv: int = 0
    todo: list[str] = field(default_factory=list)
    aufgaben: list[dict] = field(default_factory=list)   # Aufgaben.als_liste()


# --- in JSON umwandeln ------------------------------------------------------------------------
def _stand_als_dict(stand: Tabellenstand) -> dict:
    return {
        "saisons": stand.saisons, "jahreszahlen": stand.jahreszahlen, "startjahr": stand.startjahr,
        "komplex": stand.komplex,
        "mischfrucht": stand.mischfrucht,
        "beete": [{"name": b.name, "aufbauart": b.aufbauart, "zellen": list(b.zellen),
                   "breite": b.breite, "laenge": b.laenge,
                   **({"kompost": list(b.kompost)} if any(b.kompost) else {})} for b in stand.beete],
    }


def _planung_als_dict(planung: sp.Planung) -> dict:
    return {
        "auswahl": [{"beet": beet, "saison": saison, "kultur": k, "pflanze": pflanze,
                     "monat": a.monat, "monat_basis": a.monat_basis, "werte": dict(a.werte)}
                    for (beet, saison, k, pflanze), a in planung.auswahl.items()
                    if a.monat is not None or a.werte],
        "groessen": [{"beet": beet, "breite": b, "laenge": l} for beet, (b, l) in planung.groessen.items()],
        "jahre": {str(saison): jahr for saison, jahr in planung.jahre.items()},
    }


def als_dict(projekt: Projekt) -> dict:
    return {
        "format": FORMAT,
        "version": VERSION,
        "blaetter": [{"name": b.name, "tabelle": _stand_als_dict(b.stand), "saisonplanung": _planung_als_dict(b.planung),
                      "saison": b.saison} for b in projekt.blaetter],
        "aktives_blatt": projekt.aktiv,
        "pflanzen_todo": list(projekt.todo),
        "aufgaben": list(projekt.aufgaben),
    }


def inhalt_text(projekt: Projekt) -> str:
    """Vergleichbarer Text des Inhalts (für "ungespeicherte Änderungen"). Die gewählte Saison der
    Saisonplanung ist nur Ansicht und zählt nicht als Änderung."""
    daten = als_dict(projekt)
    for blatt in daten["blaetter"]:
        blatt.pop("saison", None)
    return json.dumps(daten, ensure_ascii=False, sort_keys=True)


# --- aus JSON lesen --------------------------------------------------------------------------
def _stand_aus_dict(d: dict) -> Tabellenstand:
    stand = Tabellenstand(saisons=int(d["saisons"]), jahreszahlen=bool(d["jahreszahlen"]),
                          startjahr=int(d["startjahr"]), komplex=bool(d["komplex"]),
                          mischfrucht=bool(d.get("mischfrucht", False)))  # fehlt in älteren Projekten
    for b in d["beete"]:
        zellen = [str(z) for z in b["zellen"]]
        stand.beete.append(BeetStand(str(b["name"]), str(b["aufbauart"]),
                                     (zellen + [""] * stand.saisons)[:stand.saisons],
                                     float(b["breite"]), float(b["laenge"]),
                                     [max(0.0, float(x)) for x in b.get("kompost", [])][:stand.saisons]))
    return stand


def _planung_aus_dict(d: dict) -> sp.Planung:
    planung = sp.Planung()
    for a in d.get("auswahl", []):
        schluessel = sp.schluessel(str(a["beet"]), int(a["saison"]), int(a["kultur"]), str(a["pflanze"]))
        planung.auswahl[schluessel] = sp.Auswahl(a.get("monat"), a.get("monat_basis"),
                                                 {str(k): float(v) for k, v in a.get("werte", {}).items()})
    for g in d.get("groessen", []):
        planung.groessen[str(g["beet"])] = (float(g["breite"]), float(g["laenge"]))
    planung.jahre = {int(s): int(j) for s, j in d.get("jahre", {}).items()}
    return planung


def aus_dict(d: dict) -> Projekt:
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise ProjektFehler("Die Datei ist kein Projekt des FruchtfolgeManagers.")
    version = d.get("version")
    if not isinstance(version, int) or version > VERSION:
        raise ProjektFehler(f"Die Datei stammt aus einer neueren Version der App (Format {version}). "
                            "Bitte die App aktualisieren.")
    try:
        blaetter = [Blatt(str(b["name"]), _stand_aus_dict(b["tabelle"]), _planung_aus_dict(b.get("saisonplanung", {})),
                          b.get("saison")) for b in d["blaetter"]]
        if not blaetter:
            raise ProjektFehler("Das Projekt enthält kein Tabellenblatt.")
        aktiv = int(d.get("aktives_blatt", 0))
        return Projekt(blaetter, min(max(0, aktiv), len(blaetter) - 1),
                       [str(n) for n in d.get("pflanzen_todo", [])], list(d.get("aufgaben", [])))
    except (KeyError, TypeError, ValueError) as fehler:
        raise ProjektFehler(f"Die Projektdatei ist beschädigt ({fehler.__class__.__name__}: {fehler}).") from fehler


# --- Datei ------------------------------------------------------------------------------------
def speichern(pfad: str, projekt: Projekt) -> None:
    daten = als_dict(projekt)
    daten["gespeichert"] = datetime.now().isoformat(timespec="seconds")
    ordner = os.path.dirname(os.path.abspath(pfad))
    griff, hilfsdatei = tempfile.mkstemp(prefix=".speichern_", suffix=ENDUNG, dir=ordner)
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as datei:
            json.dump(daten, datei, ensure_ascii=False, indent=2)
            datei.flush()
            os.fsync(datei.fileno())
        os.replace(hilfsdatei, pfad)
    except BaseException:
        if os.path.exists(hilfsdatei):
            os.remove(hilfsdatei)
        raise


def laden(pfad: str) -> Projekt:
    try:
        with open(pfad, encoding="utf-8") as datei:
            daten = json.load(datei)
    except json.JSONDecodeError as fehler:
        raise ProjektFehler(f"Die Datei ist kein gültiges Projekt (Zeile {fehler.lineno}).") from fehler
    except UnicodeDecodeError as fehler:
        raise ProjektFehler("Die Datei ist kein Projekt des FruchtfolgeManagers.") from fehler
    return aus_dict(daten)
