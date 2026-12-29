"""Regeln der komplexen Fruchtfolgetabelle: mehrere Kulturen pro Saison (ohne Oberfläche).

Eine Zeile ist eine Liste von Saisons, jede Saison eine Liste von Kulturen (models.kulturfolge).
Das erste Gemüse einer Saison ist das Fruchtfolgeglied: Für es gelten die bekannten Regeln
(Pflanzenfamilie, Zehrertyp, Kohl, Gründüngung) aus models.fruchtfolge_regeln.
Die Folgesaison bezieht sich auf den Zehrertyp dieses Glieds. Eine Gründüngung davor (zum Beispiel
überwinterter Roggen) ist nur dann selbst ein Glied, wenn die Aufbauart an dieser Stelle eine verlangt.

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
  Gründüngung macht dem Gemüse früher Platz: Sie wird eingearbeitet, sobald es passt (siehe frei_ab).
- Pflanzen ohne Kulturdaten lassen sich in jedem Monat planen, die App weist nur darauf hin.
"""
from __future__ import annotations

from models.fruchtfolge_regeln import Fruchtfolgeregeln, Pruefung
from models.kulturdaten import Zeitraum, monatsname, zeitraum
from models.kulturfolge import MAX_KULTUREN, Kultur
from models.pflanzendaten import (
    GRUENDUENGUNG,
    MITTELSTARKZEHRER,
    SCHWACHZEHRER,
    STARKZEHRER,
    Pflanze,
    Pflanzendaten,
)

ANBAUPAUSE_STANDARD = 3
ANBAUPAUSE_FAMILIE = {"Kreuzblütler": 4, "Korbblütler": 2, "Baldriangewächse": 1}
ANBAUPAUSE_PFLANZE = {"erbse": 6}  # nur Erbse nach Erbse, wegen Selbstunverträglichkeit

# Frühester Beetstart nach überwinterter Gründüngung. Eingearbeitet wird meist ab Ende April, solange sie
# krautig ist, danach 2 bis 3 Wochen warten. Leguminosen bilden erst im April ihre Masse.
FREI_NACH_WINTERGRUEN = 4
FREI_NACH_WINTERLEGUMINOSE = 5
EMPFOHLEN_NACH_WINTERGRUEN = 5
LEGUMINOSEN = "Schmetterlingsblütler"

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

    def _glieder(self, aufbauart: str, saisons: Saisons) -> tuple[list[Pflanze | None], dict[tuple[int, int], int]]:
        """Fruchtfolgeglieder der Zeile und wo sie stehen: (Saison, Kultur) -> Stelle in der Liste.

        Pro Saison ein Glied. Nur im Gründüngungsjahr der Aufbauart können es zwei sein: die Gründüngung
        und ein Starkzehrer dahinter, der dann schon zum nächsten Zyklus gehört.
        """
        glieder: list[Pflanze | None] = []
        stellen: dict[tuple[int, int], int] = {}
        letztes = None

        def glied(s: int, k: int, pflanze: Pflanze) -> None:
            nonlocal letztes
            stellen[(s, k)] = len(glieder)
            glieder.append(pflanze)
            letztes = pflanze

        for s, saison in enumerate(saisons):
            pflanzen = [self._pflanze(kultur) for kultur in saison]
            if not pflanzen or pflanzen[0] is None:
                glieder.append(None)
                continue
            if not pflanzen[0].ist_gruenduengung:
                glied(s, 0, pflanzen[0])
                continue
            gemuese = next((k for k, p in enumerate(pflanzen) if p is not None and not p.ist_gruenduengung), None)
            verlangt = (letztes is not None
                        and self.basis.naechster_zehrertyp(aufbauart, letztes.zehrertyp) == GRUENDUENGUNG)
            if verlangt:
                glied(s, 0, pflanzen[0])
                if gemuese is not None and pflanzen[gemuese].zehrertyp == STARKZEHRER:
                    glied(s, gemuese, pflanzen[gemuese])
            elif gemuese is not None:
                glied(s, gemuese, pflanzen[gemuese])
            elif saison[0].vorjahr:
                glieder.append(None)  # überwinterte Gründüngung, das Gemüse der Saison fehlt noch
            else:
                glied(s, 0, pflanzen[0])
        return glieder, stellen

    def zeitraum_von(self, kultur: Kultur) -> Zeitraum | None:
        """Belegung des Beets durch die Kultur, None solange kein Monat gewählt ist."""
        if kultur.monat is None:
            return None
        return zeitraum(self.daten.kulturdaten_von(kultur.name), kultur.monat, kultur.vorjahr)

    def frei_ab(self, kultur: Kultur) -> int | None:
        """Erster Monat (Monatszahl), in dem nach der Kultur die nächste beginnen kann. None ohne Beetstart."""
        z = self.zeitraum_von(kultur)
        if z is None:
            return None
        pflanze = self._pflanze(kultur)
        gruen = pflanze is not None and pflanze.ist_gruenduengung
        if gruen and kultur.vorjahr:
            return (FREI_NACH_WINTERLEGUMINOSE if pflanze.pflanzenfamilie == LEGUMINOSEN
                    else FREI_NACH_WINTERGRUEN)
        if not z.bekannt:
            return max(1, z.start + 1)  # keine Kulturdaten: der Nutzer weiß es besser
        return (z.ernte_von if gruen else z.ernte_bis) + 1

    # --- Prüfung einer Kultur ------------------------------------------------
    def pruefe(self, aufbauart: str, saisons: Saisons, s: int, k: int, pflanze: Pflanze,
               kultur: Kultur | None = None) -> Pruefung:
        """Prüft pflanze als Kultur k der Saison s. kultur liefert den Monat (für die Zeitprüfung)."""
        gruende: list[str] = []
        saisons = [list(saison) for saison in saisons]
        while len(saisons) <= s:
            saisons.append([])
        saison = saisons[s]
        if k < len(saison):
            saison[k] = saison[k].mit(name=pflanze.name)
        else:
            saison.append(Kultur(pflanze.name))
            k = len(saison) - 1

        glieder, stellen = self._glieder(aufbauart, saisons)
        bezug = None
        if (s, k) in stellen:
            stelle = stellen[(s, k)]
            gruende += self.basis.pruefe(aufbauart, glieder, stelle, pflanze).gruende
            bezug = self.basis.bezugsglied(aufbauart, glieder, stelle)
        hinweise: list[str] = []
        if k > 0:
            gruende += self._innerhalb_saison(saison, k, pflanze)
        if kultur is not None:
            gruende += self._zeit(saison, k, kultur)
            hinweise = self._hinweise(saison, k, kultur, pflanze)

        gruende += self._anbaupausen(saisons, s, pflanze, bezug)
        return Pruefung(empfohlen=not gruende, gruende=gruende, hinweise=hinweise)

    def _innerhalb_saison(self, saison: list[Kultur], k: int, pflanze: Pflanze) -> list[str]:
        gruende = []
        davor = [p for p in map(self._pflanze, saison[:k]) if p is not None and not p.ist_gruenduengung]
        if davor and not pflanze.ist_gruenduengung:
            erste = davor[0]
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
        vorher = saison[k - 1]
        ab = self.frei_ab(vorher)
        if ab is None or kultur.monat >= ab:
            return []
        return [f"Beetstart {monatsname(kultur.monat)} ist zu früh: Nach {vorher.name} ist das Beet "
                f"ab {monatsname(ab)} frei"]

    def _hinweise(self, saison: list[Kultur], k: int, kultur: Kultur, pflanze: Pflanze) -> list[str]:
        """Gut zu wissen, spricht aber nicht gegen die Pflanze."""
        if kultur.monat is None:
            return []
        hinweise = []
        if not pflanze.ist_gruenduengung and not self.zeitraum_von(kultur).bekannt:
            daten = self.daten.kulturdaten_von(pflanze.name)
            hinweise.append(("Für diesen Monat gibt es keine Kulturdaten." if daten is not None and daten.dauer
                             else "Es gibt keine Kulturdaten.")
                            + " Bitte prüfe selbst, wann das Beet frei wird")
        vorher = saison[k - 1] if k > 0 else None
        p = self._pflanze(vorher)
        if p is not None and p.ist_gruenduengung and vorher.vorjahr and not pflanze.ist_gruenduengung:
            if self.frei_ab(vorher) <= kultur.monat < EMPFOHLEN_NACH_WINTERGRUEN:
                hinweise.append(f"{p.name} 2 bis 3 Wochen vorher einarbeiten (bringt wenig Humus). "
                                f"Für frühe Kulturen passt Phacelia besser")
            elif kultur.monat == EMPFOHLEN_NACH_WINTERGRUEN:
                hinweise.append(f"{p.name} Ende April einarbeiten, dann 2 bis 3 Wochen warten: "
                                f"Beetstart ab Mitte Mai")
        return hinweise

    def _anbaupausen(self, saisons: Saisons, s: int, pflanze: Pflanze, bezug: Pflanze | None = None) -> list[str]:
        """Rückblick über die Vorsaisons. Gemeldet wird nur der nächstliegende Konflikt.

        bezug: Glied, das die Grundregel schon mit pflanze verglichen hat (nicht doppelt melden).
        """
        for abstand in range(1, s + 1):
            for kultur in saisons[s - abstand]:
                for name, mischfrucht in ((kultur.name, False), (kultur.misch, True)):
                    p = self.daten.finde_pflanze(name) if name else None
                    if p is None:
                        continue
                    pflanzenpause = (p.name.casefold() == pflanze.name.casefold()
                                     and p.name.casefold() in ANBAUPAUSE_PFLANZE)
                    if abstand == 1 and p == bezug and not mischfrucht and not pflanzenpause:
                        continue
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
                                                    in self._anbaupausen(saisons, s, misch)]
                if gruende:
                    pruefung = Pruefung(False, pruefung.gruende + gruende, pruefung.hinweise)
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
        ab = self.frei_ab(vorher)
        if ab > 12:
            z = self.zeitraum_von(vorher)
            if not z.bekannt:
                return None, f"Nach {vorher.name} im {monatsname(vorher.monat)} reicht die Saison nicht mehr."
            return None, (f"{vorher.name} beginnt erst {monatsname(z.ernte_bis)} mit der Ernte, "
                          f"für eine weitere Kultur reicht die Saison nicht.")
        return ab, ""

    def monate(self, pflanze: Pflanze, ab: int = 1) -> list[int]:
        """Mögliche Beetstart-Monate ab Monat ab. Ohne Kulturdaten kommt jeder Monat infrage."""
        daten = self.daten.kulturdaten_von(pflanze.name)
        moegliche = daten.monate if daten and daten.monate else range(1, 13)
        return [m for m in moegliche if m >= ab]

    def kandidaten(self, aufbauart: str, saisons: Saisons, s: int, k: int) -> list[Pflanze]:
        """Pflanzen, die als Kultur k der Saison s empfohlen sind (Regeln und Zeit)."""
        saisons = [list(x) for x in saisons]
        while len(saisons) <= s:
            saisons.append([])
        saisons[s] = saisons[s][:k]  # diese und spätere Kulturen der Saison nicht mitzählen
        if k == 0:
            return [p for p in self.daten.pflanzen
                    if not (s == 0 and p.ist_gruenduengung)
                    and self.pruefe(aufbauart, saisons, s, 0, p).empfohlen]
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
            return False, f"Ab {monatsname(ab)} passt nach den Fruchtfolgeregeln keine Pflanze mehr in diese Saison."
        return True, ""
