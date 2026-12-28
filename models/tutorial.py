"""Tutorial „Erste Schritte“: Texte und Prüfung der Schritte (ohne Oberfläche, ohne Datenbank).

Der Controller beschreibt den Stand der Tabelle und des Pflanzen-ToDo als Situation. Jeder Schritt sagt
dazu, was zu tun ist, was gerade noch fehlt und ob er erledigt ist. Derselbe Ablauf steht in der
Online-Dokumentation unter „Erste Schritte“.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import lcm
from typing import Callable

STARK, MITTEL, SCHWACH = "Starkzehrer", "Mittelstarkzehrer", "Schwachzehrer"

# Bereich der Oberfläche, in dem der Schritt stattfindet (wird umrandet)
TODO, TABELLE, EINSTELLUNGEN = "todo", "tabelle", "einstellungen"


@dataclass
class Wunsch:
    """Eine Pflanze aus dem Pflanzen-ToDo."""
    name: str
    zehrertyp: str
    kohl: bool = False           # Starkzehrer aus der Familie der Kreuzblütler: Aufbauart K oder GD, nicht G
    gruenduengung: bool = False
    geplant: bool = False        # steht in der Tabelle
    jede_saison: bool = False


@dataclass
class Beet:
    name: str
    kuerzel: str                 # Aufbauart: G, GD oder K
    abfolge: list[str]           # Zehrertypen der Aufbauart
    ausgefuellt: int = 0         # Saisons am Stück
    passend: list[str] = field(default_factory=list)  # noch nicht geplante Pflanzen des ToDo für die nächste Saison
    ueberall: bool = False       # alle Pflanzen des Beets stehen in jeder Saison

    @property
    def zyklus(self) -> int:
        return len(self.abfolge)

    @property
    def fertig(self) -> bool:
        return self.ausgefuellt >= self.zyklus


@dataclass
class Situation:
    wuensche: list[Wunsch]
    beete: list[Beet]
    saisons: int

    @property
    def fehlende(self) -> list[Wunsch]:
        return [w for w in self.wuensche if not w.geplant]

    @property
    def angefangene(self) -> list[Beet]:
        return [b for b in self.beete if b.ausgefuellt]

    @property
    def gruenduengung(self) -> list[Wunsch]:
        return [w for w in self.wuensche if w.gruenduengung]

    @property
    def ganze_zyklen(self) -> int:
        """Kleinste Saisonzahl, bei der alle fertigen Fruchtfolgen mit einem ganzen Zyklus enden."""
        return lcm(*(b.zyklus for b in self.beete if b.fertig))

    @property
    def freies_beet(self) -> Beet | None:
        return next((b for b in self.beete if not b.ausgefuellt), None)


@dataclass
class Stand:
    """Was der Schritt gerade meldet. hinweis: nächster Handgriff oder Bestätigung."""
    erledigt: bool
    hinweis: str


@dataclass
class Schritt:
    titel: str
    text: str
    bereich: str
    pruefen: Callable[[Situation], Stand]


def aufzaehlung(namen: list[str], hoechstens: int = 5) -> str:
    """„A, B und C“, bei mehr als hoechstens Namen mit der Zahl der übrigen."""
    if len(namen) > hoechstens:
        return ", ".join(namen[:hoechstens]) + f" und {len(namen) - hoechstens} weitere"
    if len(namen) < 2:
        return "".join(namen)
    return ", ".join(namen[:-1]) + " und " + namen[-1]


# --- Schritt 1: Pflanzen sammeln ----------------------------------------------------------
def _sammeln(s: Situation) -> Stand:
    if not s.wuensche:
        return Stand(False, "Trage links deine erste Pflanze ein.")
    fehlt = [typ for typ in (STARK, MITTEL, SCHWACH) if not any(w.zehrertyp == typ for w in s.wuensche)]
    if fehlt:
        beispiele = {STARK: "Tomate", MITTEL: "Karotte", SCHWACH: "Erbse"}
        return Stand(False, "Für eine Fruchtfolge fehlt noch: "
                     + aufzaehlung([f"ein {typ} (z. B. {beispiele[typ]})" for typ in fehlt]) + ".")
    anzahl = len(s.wuensche)
    return Stand(True, f"{anzahl} Pflanzen in der Liste. Ergänze, was dir noch fehlt, oder geh weiter.")


# --- Schritt 2: Aufbauart -------------------------------------------------------------------
def _aufbauart(s: Situation) -> Stand:
    """Mit Gründüngung reicht GD, auch für Kohl: 4 Glieder halten seine Anbaupause ein. Ohne braucht Kohl K."""
    kohl = [w.name for w in s.wuensche if w.kohl]
    gruen = [w.name for w in s.gruenduengung]
    if not kohl and not gruen:
        return Stand(True, "In deiner Liste steht weder Kohl noch Gründüngung. G passt, du musst nichts ändern.")
    kuerzel, namen = ("GD", gruen) if gruen else ("K", kohl)
    passende = [b for b in s.beete if b.kuerzel == kuerzel]
    if not passende:
        wo = (f"stelle bei {s.freies_beet.name} die Aufbauart {kuerzel} ein" if s.freies_beet
              else f"lege mit „+ Beet“ ein Beet mit {kuerzel} an")
        zusatz = " Der Kohl passt dort auch hinein." if gruen and kohl else ""
        return Stand(False, f"Für {aufzaehlung(namen, 3)}: {wo}.{zusatz}")
    laenge = passende[0].zyklus
    if s.saisons < laenge:
        return Stand(False, f"Diese Fruchtfolge ist {laenge} Saisons lang. Stelle rechts die Saisons auf {laenge}.")
    return Stand(True, "Die Aufbauart passt zu deiner Liste.")


# --- Schritte 3 und 4: Fruchtfolgen anlegen ---------------------------------------------------
def _naechste_pflanze(beet: Beet, s: Situation) -> str:
    typ = beet.abfolge[beet.ausgefuellt]
    wo = f"{beet.name}, Saison {beet.ausgefuellt + 1}: Hier kommt {'die' if typ not in (STARK, MITTEL, SCHWACH) else 'ein'} {typ} hin."
    if beet.passend:
        return f"{wo} Aus deiner Liste passt: {aufzaehlung(beet.passend)}."
    if typ not in (STARK, MITTEL, SCHWACH) and s.gruenduengung:  # eine Gründüngung reicht für mehrere Fruchtfolgen
        return f"{wo} Du kannst {s.gruenduengung[0].name} noch einmal nehmen."
    return f"{wo} Aus deiner Liste passt nichts mehr. Nimm eine andere Pflanze aus dem Dropdown."


def _neue_fruchtfolge(s: Situation) -> str:
    """Hinweis für das nächste freie Beet. Mit Gründüngung in der Liste bleibt es bei GD, sonst braucht Kohl K."""
    beet = s.freies_beet
    kohl = [w.name for w in s.fehlende if w.kohl]
    if s.gruenduengung:
        kuerzel, namen = "GD", [w.name for w in s.fehlende]
    else:
        kuerzel, namen = ("K", kohl) if kohl else ("", [])
    if beet is None:
        return "Lege mit „+ Beet“ ein neues Beet an" + (f", mit der Aufbauart {kuerzel} für {namen[0]}." if namen else ".")
    if namen and not any(b.kuerzel == kuerzel and not b.ausgefuellt for b in s.beete):
        return f"Für {namen[0]} stelle bei {beet.name} die Aufbauart {kuerzel} ein."
    if namen:
        beet = next(b for b in s.beete if b.kuerzel == kuerzel and not b.ausgefuellt)
    return _naechste_pflanze(beet, s)


def _zu_wenige_saisons(s: Situation) -> str:
    for beet in s.angefangene:
        if not beet.fertig and beet.zyklus > s.saisons:
            return (f"Die Fruchtfolge in {beet.name} ist {beet.zyklus} Saisons lang. "
                    f"Stelle rechts die Saisons auf {beet.zyklus}.")
    return ""


def _erste_fruchtfolge(s: Situation) -> Stand:
    fertige = [b for b in s.beete if b.fertig]
    if fertige:
        return Stand(True, f"Die erste Fruchtfolge in {fertige[0].name} ist vollständig.")
    if zu_wenige := _zu_wenige_saisons(s):
        return Stand(False, zu_wenige)
    if s.angefangene:
        return Stand(False, _naechste_pflanze(s.angefangene[0], s))
    return Stand(False, _neue_fruchtfolge(s))


def _alle_pflanzen(s: Situation) -> Stand:
    if zu_wenige := _zu_wenige_saisons(s):
        return Stand(False, zu_wenige)
    unfertig = [b for b in s.angefangene if not b.fertig]
    fehlende = [w.name for w in s.fehlende]
    vorweg = f"Es {'fehlt' if len(fehlende) == 1 else 'fehlen'} noch: {aufzaehlung(fehlende)}. " if fehlende else ""
    if unfertig:
        return Stand(False, vorweg + _naechste_pflanze(unfertig[0], s))
    if fehlende:
        return Stand(False, vorweg + _neue_fruchtfolge(s))
    if not s.angefangene:
        return Stand(False, "Die Tabelle ist noch leer.")
    return Stand(True, "Alle Pflanzen deiner Liste stehen in der Tabelle.")


# --- Schritt 5: nur ganze Zyklen --------------------------------------------------
def _verlaengern(s: Situation) -> Stand:
    fertige = [b for b in s.beete if b.fertig]
    if not fertige:
        return Stand(False, "Es gibt noch keine vollständige Fruchtfolge.")
    if s.saisons % s.ganze_zyklen:
        laengen = sorted({b.zyklus for b in fertige})
        grund = (f"Deine Fruchtfolgen sind {aufzaehlung([str(n) for n in laengen])} Saisons lang. " if len(laengen) > 1
                 else f"Deine Fruchtfolge ist {laengen[0]} Saisons lang. ")
        return Stand(False, grund + f"Stelle rechts die Saisons auf {s.ganze_zyklen}, dann wird keine abgeschnitten.")
    kurze = [b.name for b in fertige if b.ausgefuellt < s.saisons]
    if not kurze:
        return Stand(True, "Alle Fruchtfolgen laufen vollständig durch.")
    return Stand(False, f"Leere Saisons am Ende: {aufzaehlung(kurze)}. Wähle dort „Zyklus kopieren“, "
                        "bis alle Saisons gefüllt sind.")


# --- Schritt 6: versetzt anlegen ----------------------------------------------------------------
def _versetzen(s: Situation) -> Stand:
    fertige = [b for b in s.beete if b.fertig]
    if not fertige:
        return Stand(False, "Es gibt noch keine vollständige Fruchtfolge.")
    if s.saisons % s.ganze_zyklen:
        return Stand(False, "Die Zahl der Saisons schneidet eine Fruchtfolge ab. Geh einen Schritt zurück "
                            f"und stelle sie auf {s.ganze_zyklen}.")
    offen = [b for b in fertige if not b.ueberall]
    if not offen:
        leer = [b.name for b in s.beete if not b.ausgefuellt]
        rest = f" Leer geblieben: {aufzaehlung(leer)}. Leere Beete kannst du löschen." if leer else ""
        return Stand(True, "Jede Pflanze wächst jetzt in jeder Saison." + rest)
    if any(b.ausgefuellt < s.saisons for b in offen):
        return Stand(False, "Einige Beete haben am Ende noch leere Saisons. Geh einen Schritt zurück "
                            "und verlängere sie zuerst.")
    neu = sum(b.zyklus - 1 for b in offen)
    return Stand(False, f"Noch nicht verteilt: {aufzaehlung([b.name for b in offen])}. Es kommen {neu} Beete dazu.")


def _mengen(_s: Situation) -> Stand:
    return Stand(True, "Das war’s. Du findest das Tutorial jederzeit unter „Hilfe“.")


SCHRITTE = [
    Schritt("Pflanzen sammeln",
            "Trage links im Pflanzen-ToDo alles ein, was du anbauen möchtest. "
            "So behältst du den Überblick, was in den Plan soll.", TODO, _sammeln),
    Schritt("Aufbauart wählen",
            "Jede Zeile ist ein Beet. Die Aufbauart legt fest, wie lang seine Fruchtfolge ist: "
            "Mit Gründüngung nimm GD (4 Saisons), auch für Kohl. Ohne Gründüngung nimm K für Kohl (6) "
            "und G für den Rest (3). "
            "Zum Ändern doppelklicke in die Spalte „Aufbau“.", TABELLE, _aufbauart),
    Schritt("Erste Fruchtfolge anlegen",
            "Beginne in Saison 1 mit einem Starkzehrer. Danach öffnet sich die nächste Saison, "
            "das Dropdown zeigt nur passende Pflanzen.", TABELLE, _erste_fruchtfolge),
    Schritt("Weitere Fruchtfolgen anlegen",
            "Pflanzen mit ✓ stehen schon in der Tabelle. Lege so lange Fruchtfolgen in neuen Beeten an, "
            "bis jede Pflanze ein ✓ hat.", TABELLE, _alle_pflanzen),
    Schritt("Fruchtfolgen ganz durchlaufen lassen",
            "Jede Fruchtfolge soll mit einem ganzen Zyklus enden: G und K zusammen brauchen 6 Saisons, GD allein 4, "
            "G und GD zusammen 12. Leere Saisons füllst du per Rechtsklick auf das Beet mit „Zyklus kopieren“.",
            TABELLE, _verlaengern),
    Schritt("Auf alle Beete verteilen",
            "Klicke mit der rechten Maustaste auf ein Beet und wähle „Fruchtfolgeglieder versetzt anlegen“. "
            "So wächst jede Pflanze in jeder Saison (✓✓). Hast du weniger Beete, lass welche weg.",
            TABELLE, _versetzen),
    Schritt("Mengen ansehen und speichern",
            "Markiere ein Beet und trage rechts Breite und Länge ein. Im Tab „Saisonplanung“ siehst du dann, wann du säst "
            "und wie viel du brauchst. Mit Strg + S speicherst du dein Projekt.", EINSTELLUNGEN, _mengen),
]
