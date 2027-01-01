"""Saisonplanung: alle Kulturen einer Saison mit Anbaudaten und Menge pro Beet (ohne Oberfläche).

Grundlage ist ein Tabellenblatt der Fruchtfolgetabelle (models.tabellenstand). Jede Kultur einer
Zelle bekommt eine eigene Zeile, eine Mischfrucht direkt unter ihrer Hauptfrucht.
Die Fruchtfolgetabelle ist das Grundgerüst: Änderungen dort kommen in die Saisonplanung, aber nichts aus der Saisonplanung geht zurück.

In der Saisonplanung wählt der Nutzer
- den Beetstart-Monat (Saat oder Pflanzung), vorbelegt aus der Zelle, sonst der früheste mögliche
  Beetstart aus den Kulturdaten;
- Reihenabstand, Abstand in der Reihe und Saatmenge innerhalb der Spanne der Anbaudaten,
  vorbelegt mit dem kleineren Wert;
- die Beetgröße, vorbelegt mit der Größe aus der Fruchtfolgetabelle. Sie gilt nur für die
  Saisonplanung (alle Saisons des Beets), die Fruchtfolgetabelle bleibt unverändert.

Die Auswahl hängt an Beet, Saison, Kultur-Nr. und Pflanze. Ändert sich die Pflanze oder der
Monat in der Fruchtfolgetabelle, gilt wieder der Wert der Fruchtfolgetabelle.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from models import anbaudaten as ad
from models.kulturdaten import PFLANZUNG, Kulturdaten, Zeitraum, zeitraum
from models.kulturfolge import Kultur, zelle_lesen
from models.mischkultur import aufteilung
from models.pflanzendaten import GRUENDUENGUNG, Pflanzendaten
from models.tabellenstand import BeetStand, Tabellenstand

FUELLUNG = GRUENDUENGUNG  # Text einer aufgefüllten Zelle (keine bestimmte Pflanze)
STEHT_NOCH = "steht noch"  # mehrjährige Pflanze in den Jahren nach der Pflanzung
MISCHFRUCHT_AB = 100  # Kultur-Nr. einer Mischfrucht = 100 + Nr. ihrer Hauptfrucht

# Felder, die der Nutzer in der Saisonplanung wählen kann
MONAT = "monat"
WAEHLBAR = ("reihenabstand", "abstand", "saatmenge")

Schluessel = tuple[str, int, int, str]  # Beet, Saison, Kultur-Nr., Pflanze (casefold)


@dataclass
class Auswahl:
    """Was der Nutzer in der Saisonplanung für eine Kultur gewählt hat."""
    monat: int | None = None
    monat_basis: int | None = None   # Monat der Fruchtfolgetabelle, als der Monat gewählt wurde
    werte: dict[str, float] = field(default_factory=dict)  # Feld -> gewählter Wert


@dataclass
class Planung:
    """Alles, was der Nutzer in der Saisonplanung eines Tabellenblatts gewählt hat."""
    auswahl: dict[Schluessel, Auswahl] = field(default_factory=dict)
    groessen: dict[str, tuple[float, float]] = field(default_factory=dict)  # Beetname -> (Breite, Länge) in m
    jahre: dict[int, int] = field(default_factory=dict)  # Saison -> Produktionsjahr (Arbeitstabelle)


def schluessel(beet: str, saison: int, k: int, pflanze: str) -> Schluessel:
    return beet, saison, k, pflanze.casefold()


@dataclass
class PlanZeile:
    beet_index: int
    beet: BeetStand
    breite: float = 0.0                  # Beetgröße für die Saisonplanung (m)
    laenge: float = 0.0
    kompost: float = 0.0                 # Liter für das ganze Beet
    kompost_je_m2: float = 0.0           # Liter je m² (Reiter „Auswertung“)
    groesse_eigen: bool = False          # in der Saisonplanung geändert (weicht von der Fruchtfolgetabelle ab)
    k: int = 0                           # Kultur-Nr. in der Zelle
    pflanze: str = ""                    # leer: Beet ohne Kultur in dieser Saison
    leer_text: str = ""                  # z. B. "nicht belegt" oder "Gründüngung (aufgefüllt)"
    bezug: str = ""                      # Pflanzung oder Saat
    monat: int | None = None             # Beetstart
    vorjahr: bool = False
    monat_gewaehlt: bool = False         # vom Nutzer in der Saisonplanung geändert
    monate: list[int] = field(default_factory=list)  # Auswahl für den Beetstart
    werte: dict[str, float | None] = field(default_factory=dict)   # verwendeter Wert je Feld
    spannen: dict[str, ad.Spanne | None] = field(default_factory=dict)
    gewaehlt: set[str] = field(default_factory=set)  # Felder, die der Nutzer geändert hat
    saattiefe: ad.Spanne | None = None
    menge: ad.Menge | None = None
    zeitraum: Zeitraum | None = None
    hinweise: list[str] = field(default_factory=list)
    anbau_hinweis: str = ""
    schluessel: Schluessel | None = None
    steht_noch: str = ""                 # mehrjährige Pflanze aus einer früheren Saison (ohne eigene Menge)

    @property
    def ist_kultur(self) -> bool:
        return bool(self.pflanze)


def standard_monat(kultur: Kultur, daten: Kulturdaten | None) -> int | None:
    """Monat der Zelle, sonst der früheste mögliche Beetstart aus den Kulturdaten."""
    if kultur.monat is not None:
        return kultur.monat
    if daten is not None and daten.monate:
        return daten.monate[0]
    return None


def monatsauswahl(kultur: Kultur, daten: Kulturdaten | None) -> list[int]:
    """Monate, die für den Beetstart zur Wahl stehen."""
    if daten is None or not daten.dauer:
        return list(range(1, 13))
    if kultur.vorjahr and daten.ueberwinterung:
        return sorted(daten.ueberwinterung)
    return daten.monate


def beetgroesse(planung: Planung, beet: BeetStand) -> tuple[float, float, bool]:
    """(Breite, Länge, eigen): die in der Saisonplanung gewählte Größe, sonst die der Fruchtfolgetabelle."""
    eigene = planung.groessen.get(beet.name)
    if eigene is None:
        return beet.breite, beet.laenge, False
    return eigene[0], eigene[1], True


def beetgroesse_waehlen(planung: Planung, beet: BeetStand, breite: float, laenge: float) -> None:
    """Merkt die Beetgröße für die Saisonplanung. Gleich wie in der Fruchtfolgetabelle: nichts zu merken."""
    if breite <= 0 or laenge <= 0:
        raise ValueError("Breite und Länge müssen größer als 0 sein.")
    if (breite, laenge) == (beet.breite, beet.laenge):
        planung.groessen.pop(beet.name, None)
    else:
        planung.groessen[beet.name] = (breite, laenge)


def planen(stand: Tabellenstand, saison: int, daten: Pflanzendaten, planung: Planung) -> list[PlanZeile]:
    """Alle Zeilen der Saisonplanung für eine Saison (0 = erste Saison)."""
    zeilen = []
    for b, beet in enumerate(stand.beete):
        breite, laenge, eigen = beetgroesse(planung, beet)
        text = beet.zellen[saison] if saison < len(beet.zellen) else ""
        if text.strip() == FUELLUNG:
            zeilen.append(PlanZeile(b, beet, breite, laenge, eigen,
                                    leer_text="Gründüngung (aufgefüllt, keine bestimmte Pflanze)"))
            continue
        kulturen = zelle_lesen(text)
        if not kulturen:
            zeilen.append(PlanZeile(b, beet, breite, laenge, eigen, leer_text="in dieser Saison nicht belegt"))
            continue
        for k, kultur in enumerate(kulturen):
            if kultur.fortsetzung:  # eine mehrjährige Pflanze zählt nur in der Saison, in der sie gepflanzt wird
                zeilen.append(PlanZeile(b, beet, breite, laenge, eigen,
                                        leer_text=f"{kultur.name} (mehrjährig, steht noch)",
                                        steht_noch=kultur.name))
                continue
            zeile = PlanZeile(b, beet, breite, laenge, eigen)
            _kultur_fuellen(zeile, saison, k, kultur, daten, planung.auswahl)
            zeilen.append(zeile)
            if kultur.misch:  # teilt sich das Beet mit der Hauptfrucht, eigene Zeile direkt darunter
                hauptzeile = zeile
                zeile = PlanZeile(b, beet, breite, laenge, eigen)
                _kultur_fuellen(zeile, saison, MISCHFRUCHT_AB + k, Kultur(kultur.misch), daten, planung.auswahl)
                eintrag = next((m for m in daten.mischkulturen_von(kultur.name) if m.mischfrucht == kultur.misch), None)
                anordnung = _beet_teilen(hauptzeile, zeile, eintrag.anordnung if eintrag else "")
                hauptzeile.hinweise[:0] = [f"Mit Mischfrucht {kultur.misch}", anordnung]
                zeile.hinweise[:0] = [f"Mischfrucht zu {kultur.name}", anordnung]
                zeilen.append(zeile)
    for zeile in zeilen:
        kompost = zeile.beet.kompost
        zeile.kompost_je_m2 = kompost[saison] if saison < len(kompost) else 0.0
        zeile.kompost = zeile.kompost_je_m2 * zeile.breite * zeile.laenge
    return zeilen


@dataclass
class PflanzenSumme:
    """Eine Pflanze mit allen Beeten, in denen sie in der Saison steht, und der Menge zusammen."""
    name: str
    gramm: float = 0.0
    pflanzen: int = 0
    beete: list[tuple[str, str]] = field(default_factory=list)  # (Beet, Menge), eine Kultur je Eintrag
    unvollstaendig: bool = False  # für mindestens ein Beet fehlen Angaben

    @property
    def text(self) -> str:
        teile = ([f"{self.pflanzen} Pflanzen"] if self.pflanzen else []) + \
                ([f"{ad.gramm_text(self.gramm)} Saatgut"] if self.gramm else [])
        if not teile:
            return "Angaben fehlen" if self.unvollstaendig else STEHT_NOCH
        return " + ".join(teile) + (" + ?" if self.unvollstaendig else "")


def pflanzen_summen(zeilen: list[PlanZeile]) -> list[PflanzenSumme]:
    """Alle Pflanzen der Saison alphabetisch, jede einmal. Die Mengen aller Beete sind zusammengezählt."""
    summen: dict[str, PflanzenSumme] = {}
    for zeile in zeilen:
        name = zeile.pflanze or zeile.steht_noch
        if not name:
            continue
        summe = summen.setdefault(name.casefold(), PflanzenSumme(name))
        if zeile.steht_noch:
            summe.beete.append((zeile.beet.name, STEHT_NOCH))
            continue
        summe.beete.append((zeile.beet.name, zeile.menge.text))
        summe.gramm += zeile.menge.gramm
        summe.pflanzen += zeile.menge.pflanzen
        summe.unvollstaendig = summe.unvollstaendig or zeile.menge.fehlt
    return sorted(summen.values(), key=lambda s: s.name.casefold())


def _beet_teilen(haupt: PlanZeile, misch: PlanZeile, anordnung: str) -> str:
    """Berechnet die Mengen neu, weil sich beide Kulturen das Beet teilen. Zurück kommt die Anordnung."""
    anordnung, anteil_haupt, anteil_misch = aufteilung(
        anordnung, haupt.breite, haupt.werte.get("reihenabstand"), misch.werte.get("reihenabstand"))
    for zeile, anteil in ((haupt, anteil_haupt), (misch, anteil_misch)):
        if zeile.werte:  # leer: nicht in der Pflanzenliste, keine Menge
            zeile.menge = _menge(zeile, anteil)
    return anordnung


def _menge(zeile: PlanZeile, anteil: ad.Anteil = ad.Anteil()) -> ad.Menge:
    return ad.menge_pro_beet(zeile.bezug or PFLANZUNG, zeile.breite, zeile.laenge, zeile.werte["reihenabstand"],
                             zeile.werte["abstand"], zeile.werte["saatmenge"], anteil)


def _kultur_fuellen(zeile: PlanZeile, saison: int, k: int, kultur: Kultur,
                    daten: Pflanzendaten, auswahl: dict[Schluessel, Auswahl]) -> None:
    pflanze = daten.finde_pflanze(kultur.name)
    name = pflanze.name if pflanze else kultur.name
    zeile.k, zeile.pflanze, zeile.schluessel = k, name, schluessel(zeile.beet.name, saison, k, name)
    if pflanze is None:
        zeile.hinweise.append("Nicht in der Pflanzenliste")
        zeile.menge = ad.Menge("–", fehlt=True)
        return
    kd = daten.kulturdaten_von(name)
    anbau = daten.anbaudaten_von(name)
    gewaehlt = auswahl.get(zeile.schluessel)

    zeile.bezug = kd.bezug if kd else ""
    zeile.vorjahr = kultur.vorjahr
    zeile.monate = monatsauswahl(kultur, kd)
    zeile.monat = standard_monat(kultur, kd)
    if gewaehlt is not None and gewaehlt.monat is not None:
        if gewaehlt.monat_basis == kultur.monat:
            zeile.monat = gewaehlt.monat
            zeile.monat_gewaehlt = True
        else:
            gewaehlt.monat = None  # Monat in der Fruchtfolgetabelle geändert: der gilt wieder
    if zeile.monat is not None:
        zeile.zeitraum = zeitraum(kd, zeile.monat, kultur.vorjahr, kultur.ernte, kultur.jahre)

    for feld in WAEHLBAR:
        spanne = getattr(anbau, feld) if anbau else None
        zeile.spannen[feld] = spanne
        wert = spanne[0] if spanne else None  # Standard: der kleinere Wert
        if spanne and gewaehlt is not None and feld in gewaehlt.werte:
            gewuenscht = gewaehlt.werte[feld]
            if spanne[0] <= gewuenscht <= spanne[1]:
                wert = gewuenscht
                zeile.gewaehlt.add(feld)
            else:
                del gewaehlt.werte[feld]  # Spanne in der Pflanzenliste geändert
        zeile.werte[feld] = wert
    zeile.saattiefe = anbau.saattiefe if anbau else None
    zeile.anbau_hinweis = anbau.hinweis if anbau else ""
    zeile.menge = _menge(zeile)

    if kd is None or not kd.dauer:
        zeile.hinweise.append("Keine Kulturdaten hinterlegt")
    if anbau is None:
        zeile.hinweise.append("Keine Anbaudaten hinterlegt")
    if kultur.vorjahr:
        zeile.hinweise.append("überwintert aus der Vorsaison (Beetstart im Vorjahr)")
    elif kd is not None and zeile.monat in kd.ueberwinterung:
        zeile.hinweise.append("reicht ins Folgejahr")
    if kultur.monat is None and zeile.monat is not None and not zeile.monat_gewaehlt:
        zeile.hinweise.append("Beetstart: frühester möglicher Monat")


def monat_waehlen(auswahl: dict[Schluessel, Auswahl], zeile: PlanZeile, monat: int, zellmonat: int | None) -> None:
    """Merkt den gewählten Beetstart. zellmonat: Monat in der Fruchtfolgetabelle (None = keiner)."""
    if zeile.monate and monat not in zeile.monate:
        raise ValueError(f"Für {zeile.pflanze} ist dieser Monat kein möglicher Beetstart (siehe Kulturdaten).")
    eintrag = auswahl.setdefault(zeile.schluessel, Auswahl())
    eintrag.monat = monat
    eintrag.monat_basis = zellmonat


def wert_waehlen(auswahl: dict[Schluessel, Auswahl], zeile: PlanZeile, feld: str, wert: float) -> None:
    """Merkt einen gewählten Wert innerhalb der Spanne (außerhalb: ValueError)."""
    spanne = zeile.spannen.get(feld)
    if not spanne or not spanne[0] <= wert <= spanne[1]:
        raise ValueError(f"Der Wert muss zwischen {ad.spanne_text(spanne)} liegen.")
    eintrag = auswahl.setdefault(zeile.schluessel, Auswahl())
    if wert == spanne[0]:
        eintrag.werte.pop(feld, None)  # Standardwert, nichts zu merken
    else:
        eintrag.werte[feld] = wert


def zellmonat(stand: Tabellenstand, zeile: PlanZeile, saison: int) -> int | None:
    """Monat der Kultur in der Zelle der Fruchtfolgetabelle (None = keiner)."""
    kulturen = zelle_lesen(zeile.beet.zellen[saison]) if saison < len(zeile.beet.zellen) else []
    return kulturen[zeile.k].monat if zeile.k < len(kulturen) else None
