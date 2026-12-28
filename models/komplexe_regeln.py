"""Regeln der komplexen Fruchtfolgetabelle: mehrere Kulturen pro Saison (ohne Oberfläche).

Eine Zeile ist eine Liste von Saisons, jede Saison eine Liste von Kulturen (models.kulturfolge).
Die erste Kultur einer Saison ist das Fruchtfolgeglied: Für sie gelten die bekannten Regeln
(Pflanzenfamilie, Zehrertyp, Kohl, Gründüngung) aus models.fruchtfolge_regeln.
Die Folgesaison bezieht sich auf den Zehrertyp der ersten Kultur.

Zusätzlich (Kontext "Komplexe Fruchtfolgetabelle", Entscheidungen 2026-11-26/27):
- Weitere Kulturen der Saison: gleicher oder niedrigerer Zehrertyp als die erste Kultur,
  nie zwei Starkzehrer, andere Pflanzenfamilie als die übrigen Kulturen der Saison.
  Gründüngung ist immer erlaubt (andere Familie).
- Anbaupausen zwischen den Saisons, für alle Kulturen (auch Gründüngung):
  Kreuzblütler 4, Korbblütler 2, Baldriangewächse 1, alle anderen 3 Jahre, Erbse nach Erbse 6.
  "X Jahre" heißt: frühestens X Saisons später wieder (3 Jahre = frühestens im 4. Jahr).
  Unabhängig davon folgt nie dieselbe Familie direkt auf die Vorsaison.
  Mischfrüchte (aus der einfachen Tabelle übernommen) zählen dabei wie eigene Kulturen.
- Zeit: Eine weitere Kultur beginnt erst nach dem Erntebeginn der vorherigen (Monatsgenau).
"""
from __future__ import annotations

from models.fruchtfolge_regeln import Fruchtfolgeregeln, Pruefung
from models.kulturdaten import Zeitraum, monatsname, zeitraum
from models.kulturfolge import MAX_KULTUREN, Kultur
from models.pflanzendaten import (
    MITTELSTARKZEHRER,
    SCHWACHZEHRER,
    STARKZEHRER,
    Pflanze,
    Pflanzendaten,
)

ANBAUPAUSE_STANDARD = 3
ANBAUPAUSE_FAMILIE = {"Kreuzblütler": 4, "Korbblütler": 2, "Baldriangewächse": 1}
ANBAUPAUSE_PFLANZE = {"erbse": 6}  # nur Erbse nach Erbse, wegen Selbstunverträglichkeit

_RANG = {STARKZEHRER: 3, MITTELSTARKZEHRER: 2, SCHWACHZEHRER: 1}

Saisons = list[list[Kultur]]


def anbaupause(pflanzenfamilie: str) -> int:
    return ANBAUPAUSE_FAMILIE.get(pflanzenfamilie, ANBAUPAUSE_STANDARD)


def _saisons_text(anzahl: int) -> str:
    return "der Vorsaison" if anzahl == 1 else f"vor {anzahl} Saisons"


def pausenkonflikt(frueher: Pflanze, spaeter: Pflanze, abstand: int, mischfrucht: bool = False) -> str:
    """Grund, warum spaeter nicht abstand Saisons nach frueher stehen soll, sonst leer.

    mischfrucht: frueher stand als Mischfrucht auf dem Beet (wird im Text genannt).
    """
    name = f"Mischfrucht {frueher.name}" if mischfrucht else frueher.name
    pause = ANBAUPAUSE_PFLANZE.get(spaeter.name.casefold(), 0)
    if frueher.name.casefold() == spaeter.name.casefold() and abstand < pause:
        return f"Anbaupause {spaeter.name} {pause} Jahre: {name} stand {_saisons_text(abstand)} auf dem Beet"
    familie = spaeter.pflanzenfamilie
    if frueher.pflanzenfamilie != familie:
        return ""
    if abstand == 1:
        return f"Pflanzenfamilie {familie} folgt direkt auf {name} ({_saisons_text(1)})"
    pause = anbaupause(familie)
    if abstand < pause:
        return f"Anbaupause {familie} {pause} Jahre: {name} stand {_saisons_text(abstand)} auf dem Beet"
    return ""


class KomplexeRegeln:
    def __init__(self, daten: Pflanzendaten, basis: Fruchtfolgeregeln):
        self.daten = daten
        self.basis = basis

    # --- Hilfen --------------------------------------------------------------
    def _pflanze(self, kultur: Kultur | None) -> Pflanze | None:
        return None if kultur is None else self.daten.finde_pflanze(kultur.name)

    def _erste_glieder(self, saisons: Saisons) -> list[Pflanze | None]:
        return [self._pflanze(s[0]) if s else None for s in saisons]

    def zeitraum_von(self, kultur: Kultur) -> Zeitraum | None:
        """Belegung des Beets durch die Kultur, None solange kein Monat gewählt ist."""
        if kultur.monat is None:
            return None
        return zeitraum(self.daten.kulturdaten_von(kultur.name), kultur.monat, kultur.vorjahr)

    # --- Prüfung einer Kultur ------------------------------------------------
    def pruefe(self, aufbauart: str, saisons: Saisons, s: int, k: int, pflanze: Pflanze,
               kultur: Kultur | None = None) -> Pruefung:
        """Prüft pflanze als Kultur k der Saison s. kultur liefert den Monat (für die Zeitprüfung)."""
        gruende: list[str] = []
        saison = saisons[s] if s < len(saisons) else []

        if k == 0:
            gruende += self.basis.pruefe(aufbauart, self._erste_glieder(saisons), s, pflanze).gruende
        else:
            gruende += self._innerhalb_saison(saison, k, pflanze)
            if kultur is not None:
                gruende += self._zeit(saison, k, kultur)

        gruende += self._anbaupausen(saisons, s, k, pflanze)
        return Pruefung(empfohlen=not gruende, gruende=gruende)

    def _innerhalb_saison(self, saison: list[Kultur], k: int, pflanze: Pflanze) -> list[str]:
        gruende = []
        erste = self._pflanze(saison[0]) if saison else None
        if erste is not None and not pflanze.ist_gruenduengung and not erste.ist_gruenduengung:
            if pflanze.zehrertyp == STARKZEHRER and erste.zehrertyp == STARKZEHRER:
                gruende.append(f"Pro Saison nicht zwei Starkzehrer ({erste.name} ist schon Starkzehrer)")
            elif _RANG.get(pflanze.zehrertyp, 0) > _RANG.get(erste.zehrertyp, 0):
                gruende.append(f"Weitere Kultur braucht den gleichen oder einen niedrigeren Zehrertyp "
                               f"als {erste.name} ({erste.zehrertyp}), nicht {pflanze.zehrertyp}")
        for j, andere in enumerate(saison):
            if j == k:
                continue
            p = self._pflanze(andere)
            if p is not None and p.pflanzenfamilie == pflanze.pflanzenfamilie:
                gruende.append(f"Gleiche Pflanzenfamilie ({p.pflanzenfamilie}) wie {p.name} in derselben Saison")
                break
        return gruende

    def _zeit(self, saison: list[Kultur], k: int, kultur: Kultur) -> list[str]:
        if kultur.monat is None or k == 0 or k > len(saison):
            return []
        vorher = self.zeitraum_von(saison[k - 1])
        if vorher is None or not vorher.bekannt:
            return []
        if kultur.monat <= vorher.ernte_bis:
            return [f"Beetstart {monatsname(kultur.monat)} liegt nicht hinter dem Erntebeginn von "
                    f"{saison[k - 1].name} ({monatsname(vorher.ernte_bis)})"]
        return []

    def _anbaupausen(self, saisons: Saisons, s: int, k: int, pflanze: Pflanze) -> list[str]:
        """Rückblick über die Vorsaisons. Gemeldet wird nur der nächstliegende Konflikt."""
        for abstand in range(1, s + 1):
            for j, kultur in enumerate(saisons[s - abstand]):
                for name, mischfrucht in ((kultur.name, False), (kultur.misch, True)):
                    p = self.daten.finde_pflanze(name) if name else None
                    if p is None:
                        continue
                    pflanzenpause = (p.name.casefold() == pflanze.name.casefold()
                                     and p.name.casefold() in ANBAUPAUSE_PFLANZE)
                    if k == 0 and j == 0 and abstand == 1 and not mischfrucht and not pflanzenpause:
                        continue  # das direkte Fruchtfolgeglied meldet schon die Grundregel
                    grund = pausenkonflikt(p, pflanze, abstand, mischfrucht)
                    if grund:
                        return [grund]
        return []

    def pruefe_zeile(self, aufbauart: str, saisons: Saisons) -> list[list[Pruefung | None]]:
        """Prüfung jeder Kultur jeder Saison (None für unbekannte Einträge, z. B. Füllung)."""
        ergebnis = []
        for s, saison in enumerate(saisons):
            zeile = []
            for k, kultur in enumerate(saison):
                pflanze = self._pflanze(kultur)
                if pflanze is None:
                    zeile.append(None)
                    continue
                pruefung = self.pruefe(aufbauart, saisons, s, k, pflanze, kultur)
                misch = self.daten.finde_pflanze(kultur.misch) if kultur.misch else None
                gruende = [] if misch is None else [f"Mischfrucht {misch.name}: {grund}" for grund
                                                    in self._anbaupausen(saisons, s, MAX_KULTUREN, misch)]
                if gruende:
                    pruefung = Pruefung(empfohlen=False, gruende=pruefung.gruende + gruende)
                zeile.append(pruefung)
            ergebnis.append(zeile)
        return ergebnis

    # --- Auswahl für Dropdowns -----------------------------------------------
    def fruehester_start(self, saison: list[Kultur], k: int) -> tuple[int | None, str]:
        """Frühester Beetstart-Monat für Kultur k. (None, Grund) wenn keine Kultur k möglich ist."""
        if k == 0:
            return 1, ""
        if k >= MAX_KULTUREN:
            return None, f"Höchstens {MAX_KULTUREN} Kulturen pro Saison."
        vorher = saison[k - 1]
        if vorher.monat is None:
            return None, f"Erst den Beetstart von {vorher.name} wählen."
        z = self.zeitraum_von(vorher)
        if z is None or not z.bekannt:
            return None, f"Für {vorher.name} sind keine Kulturdaten hinterlegt, der Erntebeginn ist unbekannt."
        if z.ernte_bis >= 12:
            return None, (f"{vorher.name} beginnt erst {monatsname(z.ernte_bis)} mit der Ernte, "
                          f"für eine weitere Kultur reicht die Saison nicht.")
        return z.ernte_bis + 1, ""

    def monate(self, pflanze: Pflanze, ab: int = 1) -> list[int]:
        """Mögliche Beetstart-Monate ab Monat ab (nur Monate mit Kulturdaten).

        Gründüngung ohne Kulturdaten darf in jedem Monat dazwischen, andere Pflanzen ohne Daten nicht.
        """
        daten = self.daten.kulturdaten_von(pflanze.name)
        if daten and daten.monate:
            moegliche = daten.monate
        elif pflanze.ist_gruenduengung:
            moegliche = list(range(1, 13))
        else:
            moegliche = []
        return [m for m in moegliche if m >= ab]

    def kandidaten(self, aufbauart: str, saisons: Saisons, s: int, k: int) -> list[Pflanze]:
        """Pflanzen, die als Kultur k der Saison s empfohlen sind (Regeln und Zeit)."""
        saisons = [list(x) for x in saisons]
        while len(saisons) <= s:
            saisons.append([])
        saisons[s] = saisons[s][:k]  # diese und spätere Kulturen der Saison nicht mitzählen
        if k == 0:
            erlaubt = [p for p in self.basis.empfehlungen(aufbauart, self._erste_glieder(saisons), s)]
            return [p for p in erlaubt if not self._anbaupausen(saisons, s, 0, p)]
        ab, _ = self.fruehester_start(saisons[s], k)
        if ab is None:
            return []
        return [p for p in self.daten.pflanzen
                if self.monate(p, ab) and self.pruefe(aufbauart, saisons, s, k, p).empfohlen]

    def weitere_kultur(self, aufbauart: str, saisons: Saisons, s: int) -> tuple[bool, str]:
        """Kann in Saison s noch eine Kultur dazukommen? Sonst mit Grund für den Nutzer."""
        saison = saisons[s] if s < len(saisons) else []
        if not saison:
            return False, "Erst die erste Pflanze der Saison in der Fruchtfolgetabelle eintragen."
        ab, grund = self.fruehester_start(saison, len(saison))
        if ab is None:
            return False, grund
        if not self.kandidaten(aufbauart, saisons, s, len(saison)):
            return False, (f"Ab {monatsname(ab)} passt nach den Fruchtfolgeregeln keine Pflanze mit "
                           f"Kulturdaten mehr in diese Saison.")
        return True, ""
