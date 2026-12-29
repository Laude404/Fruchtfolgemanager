"""Vorschläge und Prüfung für Mischfrüchte in der einfachen Fruchtfolgetabelle (ohne Oberfläche).

Welche Mischfrucht zu einer Hauptfrucht passt, steht in models.mischkultur. Hier kommt die Historie
des Beets dazu (Entscheidungen 2026-12-27):
- Eine Mischfrucht zählt in der Fruchtfolge wie eine Hauptfrucht: nie dieselbe Pflanzenfamilie
  direkt hintereinander, Anbaupausen wie in models.komplexe_regeln (Kreuzblütler 4, Erbse 6, ...).
- Vorschläge, die nicht zu den früheren oder schon eingetragenen späteren Saisons passen, fehlen.
- Der Zehrertyp spielt für Mischfrüchte keine Rolle.
- Hauptfrüchte untereinander prüft weiter models.fruchtfolge_regeln.

Noch nicht enthalten (vorgemerkt): Beete mit Kohlhernie und Abstand Kartoffel zu Tomate zwischen Beeten.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from models.fruchtfolge_regeln import Grund
from models.komplexe_regeln import Saisons, anbaupause
from models.mischkultur import RUBRIKEN, Mischkultur
from models.pflanzendaten import Pflanze, Pflanzendaten

PAUSE_GLEICHE_PFLANZE = {"erbse": 6}  # nur Erbse nach Erbse, wegen Selbstunverträglichkeit


@dataclass
class MischfruchtVorschlaege:
    gruppen: list[tuple[str, list[Mischkultur]]] = field(default_factory=list)  # Rubrik -> Vorschläge
    grund: str = ""  # warum es keinen Vorschlag gibt

    @property
    def anzahl(self) -> int:
        return sum(len(eintraege) for _, eintraege in self.gruppen)


def beschreibung(eintrag: Mischkultur) -> str:
    """Mehrzeilige Erklärung einer Mischkultur für den Nutzer (Rubrik, Anordnung, Zeitpunkt, Hinweis)."""
    zeilen = []
    if eintrag.anordnung:
        zeilen.append(f"Anordnung: {eintrag.anordnung}")
    if eintrag.zeitpunkt:
        zeilen.append(f"Zeitpunkt: {eintrag.zeitpunkt}")
    if eintrag.hinweis:
        zeilen.append(eintrag.hinweis)
    if eintrag.rubrik:
        zeilen.append(f"{eintrag.rubrik.capitalize()}: {RUBRIKEN.get(eintrag.rubrik, '')}")
    return "\n".join(zeilen)


def _saisons_text(anzahl: int) -> str:
    return "der Vorsaison" if anzahl == 1 else f"vor {anzahl} Saisons"


def pausenkonflikt(frueher: Pflanze, spaeter: Pflanze, abstand: int, mischfrucht: bool = False) -> str:
    """Grund, warum spaeter nicht abstand Saisons nach frueher stehen soll, sonst leer.

    mischfrucht: frueher stand als Mischfrucht auf dem Beet (wird im Text genannt).
    """
    name = f"Mischfrucht {frueher.name}" if mischfrucht else frueher.name
    pause = PAUSE_GLEICHE_PFLANZE.get(spaeter.name.casefold(), 0)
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


class MischfruchtRegeln:
    def __init__(self, daten: Pflanzendaten):
        self.daten = daten

    def _pflanzen(self, saison: list) -> list[tuple[Pflanze, bool]]:
        """Alle bekannten Pflanzen einer Saison als (Pflanze, ist Mischfrucht)."""
        ergebnis = []
        for kultur in saison:
            for name, mischfrucht in ((kultur.name, False), (kultur.misch, True)):
                pflanze = self.daten.finde_pflanze(name) if name else None
                if pflanze is not None:
                    ergebnis.append((pflanze, mischfrucht))
        return ergebnis

    def rueckblick(self, saisons: Saisons, s: int, pflanze: Pflanze, nur_mischfruechte: bool = False) -> str:
        """Nächstliegender Konflikt der Pflanze in Saison s mit den Vorsaisons, sonst leer."""
        for abstand in range(1, s + 1):
            for frueher, mischfrucht in self._pflanzen(saisons[s - abstand]):
                if nur_mischfruechte and not mischfrucht:
                    continue
                grund = pausenkonflikt(frueher, pflanze, abstand, mischfrucht)
                if grund:
                    return grund
        return ""

    def _ausblick(self, saisons: Saisons, s: int, pflanze: Pflanze) -> str:
        """Nächstliegender Konflikt mit schon eingetragenen späteren Saisons, sonst leer."""
        for spaeter in range(s + 1, len(saisons)):
            for folge, _ in self._pflanzen(saisons[spaeter]):
                if pausenkonflikt(pflanze, folge, spaeter - s):
                    wann = "in der Folgesaison" if spaeter - s == 1 else f"in {spaeter - s} Saisons"
                    return f"{folge.name} ({folge.pflanzenfamilie}) steht schon {wann} auf dem Beet"
        return ""

    def eintrag(self, hauptfrucht: str, mischfrucht: str) -> Mischkultur | None:
        gesucht = mischfrucht.casefold()
        return next((m for m in self.daten.mischkulturen_von(hauptfrucht)
                     if m.mischfrucht and m.mischfrucht.casefold() == gesucht), None)

    def vorschlaege(self, saisons: Saisons, s: int) -> MischfruchtVorschlaege:
        """Mischfrüchte zur ersten Kultur der Saison s, nach Rubriken gruppiert."""
        if s >= len(saisons) or not saisons[s]:
            return MischfruchtVorschlaege(grund="Erst die Hauptfrucht wählen.")
        hauptfrucht = saisons[s][0].name
        eintraege = self.daten.mischkulturen_von(hauptfrucht)
        if not eintraege:
            return MischfruchtVorschlaege(grund=f"Für {hauptfrucht} sind keine Mischfrüchte hinterlegt.")
        passend, ausgelassen = [], []
        for eintrag in eintraege:
            if eintrag.mischfrucht is None:
                return MischfruchtVorschlaege(grund=f"Keine Mischfrucht empfohlen. {eintrag.hinweis}")
            pflanze = self.daten.finde_pflanze(eintrag.mischfrucht)
            if pflanze is None:
                continue  # vom Nutzer aus der Pflanzenliste gelöscht
            konflikt = self.rueckblick(saisons, s, pflanze) or self._ausblick(saisons, s, pflanze)
            if konflikt:
                ausgelassen.append(f"{pflanze.name}: {konflikt}")
            else:
                passend.append(eintrag)
        if not passend:
            grund = (f"Für {hauptfrucht} sind keine Mischfrüchte hinterlegt." if not ausgelassen else
                     "Keine Mischfrucht passt zur Fruchtfolge auf diesem Beet:\n- " + "\n- ".join(ausgelassen))
            return MischfruchtVorschlaege(grund=grund)
        return MischfruchtVorschlaege([(rubrik, gruppe) for rubrik in RUBRIKEN
                                       if (gruppe := [e for e in passend if e.rubrik == rubrik])])

    def pruefe_zeile(self, saisons: Saisons) -> list[tuple[list[str], list[str]]]:
        """Je Saison (Gründe zur Hauptfrucht wegen früherer Mischfrüchte, Gründe zur Mischfrucht der Zelle)."""
        ergebnis = []
        for s, saison in enumerate(saisons):
            gruende: tuple[list[str], list[str]] = ([], [])
            for pflanze, mischfrucht in self._pflanzen(saison):
                grund = self.rueckblick(saisons, s, pflanze, nur_mischfruechte=not mischfrucht)
                if grund:
                    gruende[mischfrucht].append(Grund(grund, "mischfrucht"))
            ergebnis.append(gruende)
        return ergebnis
