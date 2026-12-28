"""Arbeitstabelle: Termine aus der Saisonplanung, eigene Aufgaben und Kalender (ohne Oberfläche).

Die Arbeitstabelle gilt für eine Saison der Saisonplanung und ein Produktionsjahr (das Jahr, in dem
der Nutzer diese Saison im Garten umsetzt). Aus der Saisonplanung kommen die Termine als Skelett:
Anzucht, Aussaat bzw. Pflanzung und Erntebeginn. Die Kulturdaten kennen nur Monate, darum gehören
diese Termine zu einem Monat und nicht zu einem Tag.

Eigene Aufgaben trägt der Nutzer auf einen Tag ein (Datum, Text, Beet). Sie sind einmalig und
gehören zum Projekt. Aufgaben vom Vorjahr erscheinen zur Orientierung am selben Tag.

Export als iCalendar (.ics, RFC 5545) für Google oder Apple Kalender: eine Momentaufnahme,
keine Synchronisation.
"""
from __future__ import annotations

import calendar
import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from models import saisonplanung as sp
from models.kulturdaten import SAAT
from models.pflanzendaten import Pflanzendaten
from models.tabellenstand import Tabellenstand

ANZUCHT = "Anzucht"
AUSSAAT = "Aussaat"
PFLANZUNG = "Pflanzung"
BEETSTART = "Beetstart"      # Bezug unbekannt (keine Kulturdaten)
ERNTEBEGINN = "Erntebeginn"
REIHENFOLGE = {ANZUCHT: 0, AUSSAAT: 1, PFLANZUNG: 1, BEETSTART: 1, ERNTEBEGINN: 2}

WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONATSNAMEN = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
               "Oktober", "November", "Dezember"]


# --- Termine aus der Saisonplanung --------------------------------------------------------
@dataclass(frozen=True)
class Termin:
    jahr: int
    monat: int
    art: str        # ANZUCHT, AUSSAAT, PFLANZUNG, BEETSTART oder ERNTEBEGINN
    pflanze: str
    beet: str

    @property
    def text(self) -> str:
        return f"{self.art} {self.pflanze}"


def jahr_und_monat(produktionsjahr: int, monatszahl: int) -> tuple[int, int]:
    """Monatszahl (1 = Januar des Produktionsjahrs, 13 = Januar danach, 0 = Dezember davor) -> (Jahr, Monat)."""
    return produktionsjahr + (monatszahl - 1) // 12, (monatszahl - 1) % 12 + 1


def standard_jahr(stand: Tabellenstand, saison: int, heute: date | None = None) -> int:
    """Kopfzeile mit Jahreszahlen: das Jahr der Saison. Sonst das aktuelle Jahr."""
    if stand.jahreszahlen:
        return stand.startjahr + saison
    return (heute or date.today()).year


def termine(stand: Tabellenstand, saison: int, daten: Pflanzendaten, planung: sp.Planung,
            jahr: int) -> list[Termin]:
    """Alle Termine rund um die Saison. Die Nachbarsaisons zählen mit, weil ihre Kulturen ins Jahr
    reichen können (Ernte im Folgejahr, Aussaat eines Überwinterers im Vorjahr)."""
    ergebnis: dict[Termin, None] = {}
    for versatz in (-1, 0, 1):
        s = saison + versatz
        if not 0 <= s < stand.saisons:
            continue
        for zeile in sp.planen(stand, s, daten, planung):
            if not zeile.ist_kultur or zeile.zeitraum is None:
                continue
            z = zeile.zeitraum
            pj = jahr + versatz

            def neu(monatszahl: int, art: str) -> None:
                j, m = jahr_und_monat(pj, monatszahl)
                ergebnis[Termin(j, m, art, zeile.pflanze, zeile.beet.name)] = None

            if z.anzucht_von is not None:
                for monatszahl in range(z.anzucht_von, z.anzucht_bis + 1):
                    neu(monatszahl, ANZUCHT)
            neu(z.start, AUSSAAT if zeile.bezug == SAAT else PFLANZUNG if zeile.bezug else BEETSTART)
            if z.bekannt:
                for monatszahl in range(z.ernte_von, z.ernte_bis + 1):
                    neu(monatszahl, ERNTEBEGINN)
    return list(ergebnis)


def termine_im_monat(alle: list[Termin], jahr: int, monat: int) -> list[Termin]:
    return sorted((t for t in alle if (t.jahr, t.monat) == (jahr, monat)),
                  key=lambda t: (REIHENFOLGE.get(t.art, 9), t.pflanze.casefold(), t.beet))


# --- Kalender ------------------------------------------------------------------------------
def wochen(jahr: int, monat: int) -> list[tuple[int, list[date]]]:
    """Wochen des Monats (Montag bis Sonntag) mit Kalenderwoche nach ISO 8601. Die Tage am Anfang und
    Ende gehören teils zum Nachbarmonat."""
    return [(woche[0].isocalendar().week, woche)
            for woche in calendar.Calendar(firstweekday=0).monthdatescalendar(jahr, monat)]


def tag_text(tag: date) -> str:
    return f"{WOCHENTAGE[tag.weekday()]} {tag.day:02d}.{tag.month:02d}.{tag.year}"


# --- Eigene Aufgaben ------------------------------------------------------------------------
@dataclass
class Aufgabe:
    datum: date
    text: str
    beet: str = ""   # leer: kein bestimmtes Beet
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def anzeige(self) -> str:
        return f"{self.text} ({self.beet})" if self.beet else self.text


class Aufgaben:
    """Eigene, einmalige Aufgaben des Nutzers. Sie gehören zum Projekt, nicht zu einem Tabellenblatt."""

    def __init__(self) -> None:
        self._liste: list[Aufgabe] = []

    def alle(self) -> list[Aufgabe]:
        return sorted(self._liste, key=lambda a: (a.datum, a.text.casefold()))

    def am_tag(self, tag: date) -> list[Aufgabe]:
        return [a for a in self.alle() if a.datum == tag]

    def vorjahr_am_tag(self, tag: date) -> list[Aufgabe]:
        """Aufgaben am selben Tag des Vorjahrs (zur Orientierung)."""
        return [a for a in self.alle() if (a.datum.year, a.datum.month, a.datum.day) == (tag.year - 1, tag.month, tag.day)]

    def finde(self, aufgabe_id: str) -> Aufgabe | None:
        return next((a for a in self._liste if a.id == aufgabe_id), None)

    @staticmethod
    def _pruefen(text: str) -> str:
        text = " ".join(text.split())
        if not text:
            raise ValueError("Bitte einen Text für die Aufgabe eingeben.")
        return text

    def hinzufuegen(self, datum: date, text: str, beet: str = "") -> Aufgabe:
        aufgabe = Aufgabe(datum, self._pruefen(text), beet.strip())
        self._liste.append(aufgabe)
        return aufgabe

    def aendern(self, aufgabe_id: str, datum: date, text: str, beet: str = "") -> None:
        aufgabe = self.finde(aufgabe_id)
        if aufgabe is None:
            raise ValueError("Die Aufgabe gibt es nicht mehr.")
        aufgabe.datum, aufgabe.text, aufgabe.beet = datum, self._pruefen(text), beet.strip()

    def loeschen(self, aufgabe_id: str) -> None:
        self._liste = [a for a in self._liste if a.id != aufgabe_id]

    def leeren(self) -> None:
        self._liste.clear()

    # --- Projektdatei ------------------------------------------------------------------
    def als_liste(self) -> list[dict]:
        return [{"id": a.id, "datum": a.datum.isoformat(), "text": a.text, "beet": a.beet} for a in self.alle()]

    def aus_liste(self, eintraege: list[dict]) -> None:
        self._liste = []
        for e in eintraege:
            self._liste.append(Aufgabe(date.fromisoformat(e["datum"]), self._pruefen(str(e["text"])),
                                       str(e.get("beet", "")), str(e.get("id") or uuid.uuid4().hex)))


# --- iCalendar-Export -----------------------------------------------------------------------
@dataclass(frozen=True)
class KalenderEintrag:
    uid: str
    beginn: date
    ende: date          # erster Tag NACH dem Eintrag (iCalendar, ganztägig)
    titel: str
    beschreibung: str = ""


def eintraege_fuer_export(aufgaben: list[Aufgabe], termine_liste: list[Termin], jahr: int,
                          mit_terminen: bool) -> list[KalenderEintrag]:
    """Eigene Aufgaben des Jahres als ganztägige Einträge. Termine aus der Saisonplanung (nur Monat bekannt)
    auf Wunsch als ganztägiger Eintrag am Monatsersten."""
    ergebnis = [KalenderEintrag(f"{a.id}@fruchtfolgemanager", a.datum, a.datum + timedelta(days=1), a.anzeige,
                                f"Beet: {a.beet}" if a.beet else "")
                for a in aufgaben if a.datum.year == jahr]
    if mit_terminen:
        for t in termine_liste:
            if t.jahr != jahr:
                continue
            schluessel = f"{t.jahr}-{t.monat}-{t.art}-{t.pflanze}-{t.beet}".encode("utf-8")
            erster = date(t.jahr, t.monat, 1)
            ergebnis.append(KalenderEintrag(
                f"{hashlib.sha1(schluessel).hexdigest()}@fruchtfolgemanager", erster, erster + timedelta(days=1),
                f"{t.text} ({t.beet})",
                f"{t.art} im {MONATSNAMEN[t.monat - 1]} (aus der Saisonplanung, nur der Monat ist bekannt)"))
    return sorted(ergebnis, key=lambda e: (e.beginn, e.titel))


def _ics_text(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _falten(zeile: str) -> list[str]:
    """Zeilen länger als 75 Byte werden umbrochen, Folgezeilen beginnen mit einem Leerzeichen (RFC 5545)."""
    teile, aktuell, laenge = [], "", 0
    for zeichen in zeile:
        groesse = len(zeichen.encode("utf-8"))
        grenze = 75 if not teile else 74
        if laenge + groesse > grenze:
            teile.append(aktuell)
            aktuell, laenge = "", 0
        aktuell += zeichen
        laenge += groesse
    teile.append(aktuell)
    return [teile[0]] + [" " + t for t in teile[1:]]


def ics_text(eintraege: list[KalenderEintrag], kalendername: str = "Garten",
             jetzt: datetime | None = None) -> str:
    stempel = (jetzt or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//FruchtfolgeManager//DE", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", f"X-WR-CALNAME:{_ics_text(kalendername)}"]
    for e in eintraege:
        zeilen += ["BEGIN:VEVENT", f"UID:{e.uid}", f"DTSTAMP:{stempel}",
                   f"DTSTART;VALUE=DATE:{e.beginn.strftime('%Y%m%d')}",
                   f"DTEND;VALUE=DATE:{e.ende.strftime('%Y%m%d')}",
                   f"SUMMARY:{_ics_text(e.titel)}"]
        if e.beschreibung:
            zeilen.append(f"DESCRIPTION:{_ics_text(e.beschreibung)}")
        zeilen += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    zeilen.append("END:VCALENDAR")
    return "".join(teil + "\r\n" for zeile in zeilen for teil in _falten(zeile))
