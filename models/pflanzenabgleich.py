"""Pflanzendaten der Nutzerkopie bei einem Update aktualisieren (ohne Oberfläche).

Verglichen werden für jeden Wert drei Stände:
- zuletzt mitgeliefert (Tabelle vorlage_werte in der Nutzerkopie),
- beim Nutzer,
- neu mitgeliefert (Vorlage).
Hat der Nutzer noch den zuletzt mitgelieferten Wert, bekommt er den neuen. Weicht seiner ab, hat er ihn
selbst geändert, und er bleibt. Selbst angelegte Pflanzen bleiben unverändert, gelöschte bleiben gelöscht.
Familienregeln und Mischkulturen kann der Nutzer nicht ändern, sie kommen immer aus der Vorlage.

Was zusammengehört, zählt als ein Wert, damit nach dem Abgleich nichts widersprüchlich ist:
Bezug und Anzucht; Kulturdauer und Überwinterung eines Monats; alle Angaben zur Erntedauer.

Vor jeder Änderung an den Pflanzen entsteht eine Sicherung im Ordner „Sicherungen“.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime

from models import anbaudaten as ad
from models import humuswerte as hw
from models import kulturdaten as kd
from models import mischkultur as mk
from models.datenablage import vorlage_pfad

SICHERUNGEN = "Sicherungen"
MAX_SICHERUNGEN = 5
MAX_NAMEN = 12  # so viele Pflanzen nennt die Meldung

Werte = dict[str, object]  # Feld -> Wert (nur Zahlen, Texte, Listen, None: lässt sich als JSON speichern)


@dataclass
class Abgleich:
    neu: list[str] = field(default_factory=list)           # Pflanzen, die dazugekommen sind
    aktualisiert: list[str] = field(default_factory=list)  # Pflanzen mit korrigierten Werten
    behalten: list[str] = field(default_factory=list)      # Korrektur nicht übernommen: eigener Wert des Nutzers
    sicherung: str = ""                                    # Pfad der Sicherung

    @property
    def geaendert(self) -> bool:
        return bool(self.neu or self.aktualisiert)

    def meldung(self) -> str:
        """Text für den Nutzer, leer wenn sich an den Pflanzen nichts geändert hat."""
        if not self.geaendert:
            return ""
        teile = ["Mit dieser Version kommen neue Pflanzendaten."]
        if self.neu:
            teile.append(f"Neu: {_aufzaehlung(self.neu)}")
        if self.aktualisiert:
            teile.append(f"Aktualisiert: {_aufzaehlung(self.aktualisiert)}")
        if self.behalten:
            teile.append(f"Deine eigenen Werte sind geblieben bei: {_aufzaehlung(self.behalten)}")
        else:
            teile.append("Werte, die du selbst geändert hast, sind geblieben.")
        return "\n\n".join(teile)


def _aufzaehlung(namen: list[str]) -> str:
    rest = len(namen) - MAX_NAMEN
    return ", ".join(namen[:MAX_NAMEN]) + (f" und {rest} weitere" if rest > 0 else "")


# --- Pflanze <-> Werte ----------------------------------------------------------------------
def _werte_lesen(verbindung: sqlite3.Connection) -> dict[str, tuple[str, Werte]]:
    """Pflanze (casefold) -> Name und alle Werte. Kultur- und Anbaudaten fehlen, wenn keine hinterlegt sind."""
    kultur, anbau, humus = kd.lade(verbindung), ad.lade(verbindung), hw.lade(verbindung)
    ergebnis = {}
    for name, familie, zehrertyp in verbindung.execute(
            "SELECT Pflanze, Pflanzenfamilie, Zehrertyp FROM gemuese ORDER BY rowid"):
        werte: Werte = {"familie": familie, "zehrertyp": zehrertyp}
        if k := kultur.get(name.casefold()):
            werte["kultur.bezug"] = [k.bezug, list(k.anzucht) if k.anzucht else None]
            werte["kultur.hinweis"] = k.hinweis
            if k.ernte:
                werte["kultur.ernte"] = [k.ernte.wochen, k.ernte.max_wochen, k.ernte.bis_monat, k.ernte.jahre]
            for monat, tage in k.dauer.items():
                werte[f"kultur.monat.{monat}"] = [*tage, monat in k.ueberwinterung]
        if a := anbau.get(name.casefold()):
            for feld in ad.FELDER:
                spanne = getattr(a, feld)
                werte[f"anbau.{feld}"] = list(spanne) if spanne else None
            werte["anbau.hinweis"] = a.hinweis
        if name.casefold() in humus:
            werte["humus"] = humus[name.casefold()]
        ergebnis[name.casefold()] = (name, werte)
    return ergebnis


def _werte_schreiben(verbindung: sqlite3.Connection, name: str, werte: Werte, neu: bool) -> None:
    if neu:
        verbindung.execute("INSERT INTO gemuese (Pflanze, Pflanzenfamilie, Zehrertyp) VALUES (?, ?, ?)",
                           (name, werte["familie"], werte["zehrertyp"]))
    else:
        verbindung.execute("UPDATE gemuese SET Pflanzenfamilie = ?, Zehrertyp = ? WHERE Pflanze = ?",
                           (werte["familie"], werte["zehrertyp"], name))
    if "kultur.bezug" in werte:
        bezug, anzucht = werte["kultur.bezug"]
        monate = {int(f.rsplit(".", 1)[1]): w for f, w in werte.items() if f.startswith("kultur.monat.")}
        kd.speichere(verbindung, kd.Kulturdaten(
            name, bezug, tuple(anzucht) if anzucht else None,
            {m: (von, bis) for m, (von, bis, _winter) in monate.items()},
            frozenset(m for m, (_von, _bis, winter) in monate.items() if winter),
            werte.get("kultur.hinweis", ""),
            kd.Ernte(*werte["kultur.ernte"]) if werte.get("kultur.ernte") else None))
    hw.speichere(verbindung, name, werte.get("humus"))
    if "anbau.hinweis" in werte:
        spannen = {feld: werte.get(f"anbau.{feld}") for feld in ad.FELDER}
        ad.speichere(verbindung, ad.Anbaudaten(
            name, **{f: tuple(s) if s else None for f, s in spannen.items()}, hinweis=werte["anbau.hinweis"]))


# --- Vergleich -------------------------------------------------------------------------------
def _zusammenfuehren(basis: Werte, nutzer: Werte, vorlage: Werte) -> tuple[Werte, bool]:
    """Neue Werte des Nutzers und ob eine Korrektur wegen eines eigenen Werts nicht übernommen wurde."""
    ergebnis, behalten = {}, False
    for feld in [*vorlage, *(f for f in [*nutzer, *basis] if f not in vorlage)]:
        alt, eigen, neu = basis.get(feld), nutzer.get(feld), vorlage.get(feld)
        if eigen == alt:
            wert, quelle = neu, vorlage
        else:
            wert, quelle = eigen, nutzer
            behalten = behalten or (neu != alt and neu != eigen)
        if feld in quelle:
            ergebnis[feld] = wert
    # Hat der Nutzer zu der Pflanze gar keine Kultur- bzw. Anbaudaten, kommen auch keine einzelnen dazu.
    for gruppe, pflicht in (("kultur.", "kultur.bezug"), ("anbau.", "anbau.hinweis")):
        if pflicht not in ergebnis:
            ergebnis = {f: w for f, w in ergebnis.items() if not f.startswith(gruppe)}
    return ergebnis, behalten


def _ohne_basis(nutzer: Werte, vorlage: Werte) -> Werte:
    """Ältere Nutzerkopie ohne gemerkte Werte: nur ganz fehlende Kultur- oder Anbaudaten ergänzen."""
    ergebnis = dict(nutzer)
    for gruppe in ("kultur.", "anbau."):
        if not any(f.startswith(gruppe) for f in nutzer):
            ergebnis.update({f: w for f, w in vorlage.items() if f.startswith(gruppe)})
    for feld in ("kultur.ernte", "humus"):  # gibt es erst seit 0.1.2 bzw. 0.1.4
        if feld in vorlage:
            ergebnis.setdefault(feld, vorlage[feld])
    return ergebnis


# --- Gemerkter Stand ---------------------------------------------------------------------------
def _basis_lesen(verbindung: sqlite3.Connection) -> tuple[str, dict[str, Werte]] | None:
    """Kennung der zuletzt abgeglichenen Vorlage und ihre Werte, None bei einer älteren Nutzerkopie."""
    if verbindung.execute("SELECT 1 FROM sqlite_master WHERE name = 'vorlage_werte'").fetchone() is None:
        return None
    zeilen = dict(verbindung.execute("SELECT pflanze, werte FROM vorlage_werte"))
    if "" not in zeilen:
        return None
    kennung = zeilen.pop("")
    return kennung, {pflanze: json.loads(werte) for pflanze, werte in zeilen.items()}


def _basis_schreiben(verbindung: sqlite3.Connection, kennung: str, werte: dict[str, Werte]) -> None:
    """Die Zeile mit leerem Namen enthält die Kennung."""
    verbindung.execute("CREATE TABLE IF NOT EXISTS vorlage_werte (pflanze TEXT PRIMARY KEY, werte TEXT NOT NULL)")
    verbindung.execute("DELETE FROM vorlage_werte")
    verbindung.executemany("INSERT INTO vorlage_werte VALUES (?, ?)",
                           [("", kennung), *((p, json.dumps(w, ensure_ascii=False)) for p, w in werte.items())])


def _kennung(pfad: str) -> str:
    """Prüfsumme der Vorlage. So kommt eine Korrektur auch an, wenn user_version nicht erhöht wurde."""
    with open(pfad, "rb") as datei:
        return hashlib.sha256(datei.read()).hexdigest()


def _sichern(pfad: str) -> str:
    """Kopie der Nutzerdatenbank mit Datum im Namen. Die ältesten Sicherungen werden gelöscht."""
    ordner = os.path.join(os.path.dirname(os.path.abspath(pfad)), SICHERUNGEN)
    os.makedirs(ordner, exist_ok=True)
    ziel = os.path.join(ordner, f"pflanzenliste_{datetime.now():%Y-%m-%d_%H-%M-%S}.db")
    shutil.copyfile(pfad, ziel)
    alle = sorted(n for n in os.listdir(ordner) if n.startswith("pflanzenliste_") and n.endswith(".db"))
    for name in alle[:-MAX_SICHERUNGEN]:
        try:
            os.remove(os.path.join(ordner, name))
        except OSError:
            pass  # noch geöffnet: beim nächsten Mal
    return ziel


# --- Abgleich -----------------------------------------------------------------------------------
def vorlage_abgleichen(ziel: str) -> Abgleich:
    """Bringt die Nutzerkopie ziel auf den Stand der Vorlage. Ganz oder gar nicht (eine Transaktion).

    Ohne neue Vorlage passiert nichts, ebenso wenn die Kopie von einer neueren Version der App stammt.
    Fehler (OSError, sqlite3.Error): Die Nutzerkopie ist dann unverändert.
    """
    ergebnis = Abgleich()
    kennung = _kennung(vorlage_pfad())
    with closing(sqlite3.connect(vorlage_pfad())) as vorlage, closing(sqlite3.connect(ziel)) as nutzer:
        stand = vorlage.execute("PRAGMA user_version").fetchone()[0]
        if nutzer.execute("PRAGMA user_version").fetchone()[0] > stand:
            return ergebnis
        gemerkt = _basis_lesen(nutzer)
        if gemerkt and gemerkt[0] == kennung:
            return ergebnis
        basis = gemerkt[1] if gemerkt else {}
        geliefert, eigene = _werte_lesen(vorlage), _werte_lesen(nutzer)

        schreiben: list[tuple[str, Werte, bool]] = []
        for schluessel, (name, neu) in geliefert.items():
            if schluessel not in eigene:
                if schluessel not in basis:  # sonst hat der Nutzer die Pflanze gelöscht
                    schreiben.append((name, neu, True))
                    ergebnis.neu.append(name)
                continue
            name, werte = eigene[schluessel]
            if gemerkt is None:
                zusammen, behalten = _ohne_basis(werte, neu), False
            elif schluessel in basis:
                zusammen, behalten = _zusammenfuehren(basis[schluessel], werte, neu)
            else:  # selbst angelegt, bevor es die Pflanze in der Vorlage gab
                continue
            if zusammen != werte:
                schreiben.append((name, zusammen, False))
                ergebnis.aktualisiert.append(name)
            if behalten:
                ergebnis.behalten.append(name)

        if schreiben:
            ergebnis.sicherung = _sichern(ziel)
        with nutzer:
            nutzer.execute("BEGIN IMMEDIATE")
            for name, werte, ist_neu in schreiben:
                _werte_schreiben(nutzer, name, werte, ist_neu)
            nutzer.execute("DELETE FROM pflanzenfamilien_regeln")
            nutzer.executemany(
                "INSERT INTO pflanzenfamilien_regeln (id, regelwerk_name, aktuelle_familie, erlaubte_nachfolger) "
                "VALUES (?, ?, ?, ?)",
                vorlage.execute("SELECT id, regelwerk_name, aktuelle_familie, erlaubte_nachfolger "
                                "FROM pflanzenfamilien_regeln ORDER BY id").fetchall())
            mk.ersetze_alle(nutzer, mk.lade(vorlage))
            _basis_schreiben(nutzer, kennung, {s: w for s, (_name, w) in geliefert.items()})
            nutzer.execute(f"PRAGMA user_version = {int(stand)}")
    return ergebnis


def auf_standard_zuruecksetzen(ziel: str) -> None:
    """Ersetzt die Nutzerkopie durch die Vorlage. Eigene Pflanzen und Werte gehen verloren."""
    shutil.copyfile(vorlage_pfad(), ziel)
    vorlage_abgleichen(ziel)  # merkt sich die gelieferten Werte für das nächste Update
