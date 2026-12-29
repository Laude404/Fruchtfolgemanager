"""Regeln für die Fruchtfolgetabelle (ohne Oberfläche, ohne Datenbankzugriff).

Eine Zeile der Tabelle ist eine Liste von Gliedern: Pflanze oder None (leer / Füllung).
Jede Zeile hat ihre eigene Aufbauart, sie wird den Methoden übergeben.
Immer gelten beide Regeln: Pflanzenfamilie und Zehrertyp.
Die Folgekulturen-Listen aus dem Kontext werden vorerst nicht beachtet.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from models.pflanzendaten import (
    GRUENDUENGUNG,
    KREUZBLUETLER,
    STARKZEHRER,
    MITTELSTARKZEHRER,
    Pflanze,
    Pflanzendaten,
)

GRUNDAUFBAU = "Grundaufbau"
GRUNDAUFBAU_GRUEN = "Grundaufbau plus Gründüngung"
GRUNDAUFBAU_KOHL = "Grundaufbau Kohl"

# Abkürzungen für die Aufbauart-Spalte der Tabelle
KUERZEL = {GRUNDAUFBAU: "G", GRUNDAUFBAU_GRUEN: "GD", GRUNDAUFBAU_KOHL: "K"}


class Grund(str):
    """Text einer Warnung oder eines Hinweises, dazu der Schlüssel der Regel (models.regelwerk)."""
    regel: str

    def __new__(cls, text: str, regel: str = "") -> "Grund":
        grund = super().__new__(cls, text)
        grund.regel = regel
        return grund


@dataclass
class Pruefung:
    empfohlen: bool = True
    gruende: list[Grund] = field(default_factory=list)   # Warnungen: nicht empfohlen
    hinweise: list[Grund] = field(default_factory=list)  # gut zu wissen, spricht nicht gegen die Pflanze


class Fruchtfolgeregeln:
    def __init__(self, daten: Pflanzendaten):
        self.daten = daten

    # --- Aufbauart ---------------------------------------------------------
    def abfolge(self, aufbauart: str) -> list[str]:
        return self.daten.aufbauarten[aufbauart]

    def naechster_zehrertyp(self, aufbauart: str, zehrertyp: str) -> str | None:
        """Zehrertyp, der in dieser Aufbauart auf zehrertyp folgt."""
        abfolge = self.abfolge(aufbauart)
        if zehrertyp not in abfolge:
            return None
        # Bei zwei Starkzehrern (Kohl) ist die Nachfolge in beiden Fällen gleich.
        return abfolge[(abfolge.index(zehrertyp) + 1) % len(abfolge)]

    # --- Prüfung -----------------------------------------------------------
    def bezugsglied(self, aufbauart: str, zeile: list[Pflanze | None], index: int) -> Pflanze | None:
        """Letzte Pflanze vor index. Gründüngung zählt nur, wenn sie zur Aufbauart gehört."""
        mit_gruen = GRUENDUENGUNG in self.abfolge(aufbauart)
        for pflanze in reversed(zeile[:index]):
            if pflanze is None:
                continue
            if pflanze.ist_gruenduengung and not mit_gruen:
                continue
            return pflanze
        return None

    @staticmethod
    def _ist_kohl_starkzehrer(pflanze: Pflanze | None) -> bool:
        return (
            pflanze is not None
            and pflanze.pflanzenfamilie == KREUZBLUETLER
            and pflanze.zehrertyp == STARKZEHRER
        )

    def pruefe(self, aufbauart: str, zeile: list[Pflanze | None], index: int, pflanze: Pflanze) -> Pruefung:
        """Prüft pflanze an Stelle index gegen die ganze Zeile (Vorgänger und Aufbauart)."""
        ergebnis = Pruefung()
        if index == 0:
            return ergebnis  # Startzelle: nur Gemüse erlaubt, das prüft der Controller

        abfolge = self.abfolge(aufbauart)
        bezug = self.bezugsglied(aufbauart, zeile, index)
        if bezug is not None:
            # Pflanzenfamilie-Regel
            erlaubt = self.daten.erlaubte_nachfolger.get(bezug.pflanzenfamilie)
            if erlaubt is not None and pflanze.pflanzenfamilie not in erlaubt:
                ergebnis.gruende.append(Grund(
                    f"Pflanzenfamilie {pflanze.pflanzenfamilie} folgt direkt auf {bezug.pflanzenfamilie} ({bezug.name})",
                    "familie_direkt"))
            # Zehrertyp-Regel
            erwartet = self.naechster_zehrertyp(aufbauart, bezug.zehrertyp)
            if erwartet is not None and pflanze.zehrertyp != erwartet:
                ergebnis.gruende.append(Grund(
                    f"Nach {bezug.name} ({bezug.zehrertyp}) wird {erwartet} erwartet, nicht {pflanze.zehrertyp}",
                    "zehrerfolge"))

        # Gründüngung darf nicht zu den Kreuzblütlern gehören, wenn im Zyklus ein Kreuzblütler
        # als Stark- oder Mittelstarkzehrer angebaut wurde.
        if pflanze.ist_gruenduengung and pflanze.pflanzenfamilie == KREUZBLUETLER:
            anfang = max(0, index - (len(abfolge) - 1))
            if any(
                p is not None
                and p.pflanzenfamilie == KREUZBLUETLER
                and p.zehrertyp in (STARKZEHRER, MITTELSTARKZEHRER)
                for p in zeile[anfang:index]
            ):
                ergebnis.gruende.append(Grund(
                    "Gründüngung aus den Kreuzblütlern nach angebautem Kreuzblütler", "gruen_kreuz"))

        # Kohl-Grundaufbau: nur einer der beiden Starkzehrer darf ein Kreuzblütler sein.
        if aufbauart == GRUNDAUFBAU_KOHL and self._ist_kohl_starkzehrer(pflanze):
            haelfte = len(abfolge) // 2
            for nachbar in (index - haelfte, index + haelfte):
                if 0 <= nachbar < len(zeile) and self._ist_kohl_starkzehrer(zeile[nachbar]):
                    ergebnis.gruende.append(Grund(
                        f"Im Kohl-Grundaufbau darf nur einer der beiden Starkzehrer ein Kreuzblütler sein "
                        f"({zeile[nachbar].name} steht {haelfte} Glieder entfernt)", "kohl_aufbau"))
                    break

        ergebnis.empfohlen = not ergebnis.gruende
        return ergebnis

    def pruefe_zeile(self, aufbauart: str, zeile: list[Pflanze | None]) -> list[Pruefung | None]:
        """Prüft die ganze Zeile. Leere Glieder ergeben None."""
        return [
            None if pflanze is None else self.pruefe(aufbauart, zeile, index, pflanze)
            for index, pflanze in enumerate(zeile)
        ]

    def empfehlungen(self, aufbauart: str, zeile: list[Pflanze | None], index: int) -> list[Pflanze]:
        """Gefilterte Pflanzenliste für das Dropdown an Stelle index."""
        if index == 0:
            return [p for p in self.daten.pflanzen if not p.ist_gruenduengung]
        # Die Zelle selbst nicht mitzählen, ihr bisheriger Inhalt soll nichts verfälschen.
        zeile = list(zeile)
        if index < len(zeile):
            zeile[index] = None
        return [p for p in self.daten.pflanzen if self.pruefe(aufbauart, zeile, index, p).empfohlen]
