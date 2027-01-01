"""Regeln der komplexen Fruchtfolgetabelle: mehrere Kulturen pro Saison (ohne Oberfläche).

Eine Zeile ist eine Liste von Saisons, jede Saison eine Liste von Kulturen (models.kulturfolge).
Anders als in der einfachen Tabelle gibt es keine feste Reihenfolge Stark, Mittel, Schwach. Geprüft wird,
wann eine Pflanzenfamilie oder ein Starkzehrer zuletzt auf dem Beet stand und ob das Beet frei ist.
Die Aufbauart ist hier nur eine Vorlage für die Länge des Zyklus.

Begriffe
- Standzeit:   Beetstart bis Ernteende (models.kulturdaten).
- Zähljahr:    Saison mit der längeren Standzeit, bei Gleichstand die der Ernte. Jede Kultur zählt einmal.
- Hauptkultur: Eine Pflanzenfamilie, die im Zähljahr zusammen mehr als 14 Wochen auf dem Beet steht (Bio Suisse).
- Abstand:     Zähljahr der späteren minus Zähljahr der früheren Kultur.

Warnungen (nicht empfohlen, die Pflanze fehlt in der Auswahl)
- Anbaupause der Pflanzenfamilie nach einer Hauptkultur
- Kreuzblütler: 4 Jahre Pause nach jedem Kreuzblütler, auch nach kurzen Kulturen und Gründüngung (Kohlhernie)
- Starkzehrer: frühestens 3 Saisons nach dem letzten, nie zwei im selben Zähljahr
- Beet noch belegt
- dieselbe Pflanzenfamilie zweimal im selben Jahr, außer Arten, die sich gut mit sich selbst vertragen
Hinweise (sprechen nicht gegen die Pflanze)
- dieselbe Familie stand nur kurz auf dem Beet; Einarbeiten der Gründüngung; fehlende Kulturdaten;
  Überwinterung; Konflikte, wenn die Folge wieder von vorn beginnt

Gründüngung macht dem Gemüse früher Platz: Sie wird eingearbeitet, sobald es passt (siehe frei_ab).
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from models.fruchtfolge_regeln import Grund, Pruefung
from models.kulturdaten import MONATE, Zeitraum, monatsname, zeitraum
from models.kulturfolge import MAX_KULTUREN, Kultur
from models.pflanzendaten import KREUZBLUETLER, STARKZEHRER, Pflanze, Pflanzendaten

ANBAUPAUSE_STANDARD = 3
ANBAUPAUSE_FAMILIE = {KREUZBLUETLER: 4, "Korbblütler": 2, "Baldriangewächse": 1}
# Dieselbe Art braucht länger Pause, auch nach einer kurzen Kultur
ANBAUPAUSE_PFLANZE = {"erbse": 6, "wurzelpetersilie": 5, "mangold": 4}
# Mit fast keinem Gemüse verwandt, dürfen jedes Jahr stehen. Nur Roggen und Zuckermais sind beide Gräser.
OHNE_PAUSE = {"phacelia", "buchweizen", "winterroggen"}
GRAESER = {"winterroggen", "zuckermais"}
# Vertragen mehrere Sätze im selben Jahr, je Gruppe
SELBSTVERTRAEGLICH = ({"kopfsalat", "pflücksalat", "eisbergsalat", "endivie"}, {"spinat", "winterspinat"}, {"radies"})
# Über den Winter keine Hauptkultur, auch wenn sie lange stehen (Bio Suisse)
KURZE_WINTERKULTUR = {"feldsalat", "spinat", "winterspinat", "kopfsalat", "pflücksalat", "eisbergsalat", "endivie"}
HAUPTKULTUR_TAGE = 14 * 7
STARKZEHRER_ABSTAND = 3
JAHR = 365
UEBERHANG_TAGE = 14  # So lange muss eine Kultur ins Folgejahr reichen, damit sie dort angezeigt wird

# Frühester Beetstart nach überwinterter Gründüngung. Eingearbeitet wird meist ab Ende April, solange sie
# krautig ist, danach 2 bis 3 Wochen warten. Leguminosen bilden erst im April ihre Masse.
FREI_NACH_WINTERGRUEN = 4
FREI_NACH_WINTERLEGUMINOSE = 5
EMPFOHLEN_NACH_WINTERGRUEN = 5
LEGUMINOSEN = "Schmetterlingsblütler"

Saisons = list[list[Kultur]]


def anbaupause(pflanzenfamilie: str) -> int:
    return ANBAUPAUSE_FAMILIE.get(pflanzenfamilie, ANBAUPAUSE_STANDARD)


def _pausenregel(pflanzenfamilie: str) -> str:
    """Schlüssel der Regel in models.regelwerk"""
    return {"Korbblütler": "korbbluetler", "Baldriangewächse": "baldrian"}.get(pflanzenfamilie, "familie")


def _vor_jahren(abstand: int) -> str:
    return "vor 1 Jahr" if abstand == 1 else f"vor {abstand} Jahren"


@dataclass(frozen=True)
class Posten:
    """Eine Kultur auf dem Beet mit allem, was die Regeln brauchen."""
    s: int                   # Saison und Nummer der Zelle, in der sie steht
    k: int
    pflanze: Pflanze
    kultur: Kultur
    von: int                 # Zähljahr (Saison-Nr.); bei mehrjährigen Pflanzen das erste und das letzte Jahr
    bis: int
    tage: int                # Standzeit
    mischfrucht: bool = False

    @property
    def schluessel(self) -> str:
        return self.pflanze.name.casefold()

    @property
    def name(self) -> str:
        return f"Mischfrucht {self.pflanze.name}" if self.mischfrucht else self.pflanze.name


@dataclass
class Ueberhang:
    """Kulturen, die in einer Zelle zusätzlich (grau) stehen, weil sie in zwei Jahren auf dem Beet sind."""
    oben: list[str]    # aus der Vorsaison, z. B. "Porree (bis Mai)"
    unten: list[str]   # überwintern und zählen in der nächsten Saison, z. B. "Knoblauch (ab Okt)"


class KomplexeRegeln:
    def __init__(self, daten: Pflanzendaten):
        self.daten = daten

    @staticmethod
    def saison_titel(s: int) -> str:
        """Name einer Saison in den Texten. Der Controller ersetzt ihn durch die Kopfzeile der Tabelle."""
        return f"Saison {s + 1}"

    # --- Zeiten --------------------------------------------------------------
    def _pflanze(self, kultur: Kultur | None) -> Pflanze | None:
        return None if kultur is None else self.daten.finde_pflanze(kultur.name)

    def zeitraum_von(self, kultur: Kultur) -> Zeitraum | None:
        """Belegung des Beets durch die Kultur, None solange kein Monat gewählt ist."""
        if kultur.monat is None:
            return None
        return zeitraum(self.daten.kulturdaten_von(kultur.name), kultur.monat, kultur.vorjahr,
                        kultur.ernte, kultur.jahre)

    def frei_ab(self, kultur: Kultur) -> int | None:
        """Erster Monat (Monatszahl), in dem nach der Kultur die nächste beginnen kann. None ohne Beetstart."""
        z = self.zeitraum_von(kultur)
        if z is None:
            return None
        pflanze = self._pflanze(kultur)
        if pflanze is not None and pflanze.ist_gruenduengung:
            daten = self.daten.kulturdaten_von(kultur.name)
            if kultur.vorjahr or (daten is not None and kultur.monat in daten.ueberwinterung):
                ab = (FREI_NACH_WINTERLEGUMINOSE if pflanze.pflanzenfamilie == LEGUMINOSEN
                      else FREI_NACH_WINTERGRUEN)
                return ab if kultur.vorjahr else ab + 12
            if z.bekannt:
                return z.ernte_von + 1
        if not z.bekannt:
            return max(1, z.start + 1)  # keine Kulturdaten: der Nutzer weiß es besser
        return z.frei

    def _standzeit(self, pflanze: Pflanze, kultur: Kultur, naechste: Kultur | None) -> tuple[int, int] | None:
        """Beetstart und Ende in Tagen seit dem 1. Januar der Saison, None wenn unbekannt."""
        z = self.zeitraum_von(kultur)
        if z is None or z.tag_ende is None:
            return None
        ende = z.tag_ende
        if pflanze.ist_gruenduengung and naechste is not None and naechste.monat:
            folge = self.zeitraum_von(naechste).tag_start
            if folge > z.tag_start:
                ende = min(ende, folge)  # wird vor der nächsten Kultur eingearbeitet
        return z.tag_start, ende

    def _uebliche_tage(self, name: str) -> int:
        """Längste Standzeit der Pflanze, solange ihr Monat nicht feststeht. Ohne Daten gilt sie als lang."""
        daten = self.daten.kulturdaten_von(name)
        if daten is None or not daten.dauer:
            return JAHR
        zeiten = [zeitraum(daten, monat) for monat in daten.monate]
        return max(z.tag_ende - z.tag_start for z in zeiten)

    def vorlauf(self, saisons: Saisons) -> list[tuple[int, Kultur]]:
        """Mehrjährige Pflanzen, die in der ersten Saison schon stehen, weil die Folge im Kreis läuft (versetzt
        angelegt oder verschoben): Ihre Pflanzung steht am Ende der Zeile. Zurück kommt die gedachte Saison der
        Pflanzung vor der Tabelle (negativ) und die Pflanzung."""
        ergebnis = []
        for weiter in (k for k in (saisons[0] if saisons else []) if k.fortsetzung):
            pflanzung = self._letzte_pflanzung(saisons, weiter.name)
            z = self.zeitraum_von(pflanzung) if pflanzung is not None else None
            if z is None or not z.bekannt:
                continue
            folgejahre = (z.ende - 1) // 12
            anzahl = min(self._vorn_am_stueck(saisons, weiter), folgejahre)
            if anzahl > 0:
                ergebnis.append((anzahl - 1 - folgejahre, pflanzung))
        return ergebnis

    @staticmethod
    def _letzte_pflanzung(saisons: Saisons, name: str) -> Kultur | None:
        return next((k for saison in reversed(saisons) for k in reversed(saison)
                     if not k.fortsetzung and k.name.casefold() == name.casefold()), None)

    @staticmethod
    def _vorn_am_stueck(saisons: Saisons, weiter: Kultur) -> int:
        """In wie vielen Saisons ab der ersten die Pflanze noch steht."""
        anzahl = 0
        for saison in saisons:
            if weiter not in saison:
                break
            anzahl += 1
            if any(k.name == weiter.name and not k.fortsetzung for k in saison):
                break  # hier wird neu gepflanzt
        return anzahl

    def posten(self, saisons: Saisons, vorlauf: list[tuple[int, Kultur]] | None = None) -> list[Posten]:
        """Alle Kulturen der Zeile in der Reihenfolge der Tabelle, jede einmal. Was schon vor der Tabelle
        gepflanzt wurde (vorlauf), steht mit negativer Saison am Anfang."""
        ergebnis = []
        for nr, (s, kultur) in enumerate(self.vorlauf(saisons) if vorlauf is None else vorlauf):
            pflanze = self._pflanze(kultur)
            if pflanze is not None:
                ergebnis.append(Posten(s, -1 - nr, pflanze, kultur, *self._zaehljahr(s, pflanze, kultur, None)))
        for s, saison in enumerate(saisons):
            for k, kultur in enumerate(saison):
                pflanze = self._pflanze(kultur)
                if pflanze is None or kultur.fortsetzung:
                    continue
                von, bis, tage = self._zaehljahr(s, pflanze, kultur, saison[k + 1] if k + 1 < len(saison) else None)
                ergebnis.append(Posten(s, k, pflanze, kultur, von, bis, tage))
                misch = self.daten.finde_pflanze(kultur.misch) if kultur.misch else None
                if misch is not None:
                    ergebnis.append(Posten(s, k, misch, kultur, s, s, self._uebliche_tage(misch.name), True))
        return ergebnis

    def _zaehljahr(self, s: int, pflanze: Pflanze, kultur: Kultur, naechste: Kultur | None) -> tuple[int, int, int]:
        """(erstes, letztes Zähljahr, Standzeit in Tagen)"""
        zeit = self._standzeit(pflanze, kultur, naechste)
        if zeit is None:
            return s, s, self._uebliche_tage(pflanze.name)
        start, ende = zeit
        erstes, letztes = start // JAHR, ende // JAHR
        daten = self.daten.kulturdaten_von(pflanze.name)
        if daten.mehrjaehrig:
            return s + erstes, s + letztes, ende - start
        # Tage je Jahr, bei Gleichstand gewinnt das spätere Jahr (Ernte)
        jahr = max(range(erstes, letztes + 1),
                   key=lambda j: (min(ende, (j + 1) * JAHR) - max(start, j * JAHR), j))
        return s + jahr, s + jahr, ende - start

    # --- Prüfung -------------------------------------------------------------
    @staticmethod
    def _ist_hauptkultur(alle: list[Posten], q: Posten) -> bool:
        """Stand die Familie von q im Zähljahr von q zusammen länger als 14 Wochen?"""
        def zaehlt(p: Posten) -> bool:
            winter = p.schluessel == "feldsalat" or p.kultur.vorjahr or p.bis > p.s
            return not (p.schluessel in KURZE_WINTERKULTUR and winter)
        return sum(p.tage for p in alle
                   if p.pflanze.pflanzenfamilie == q.pflanze.pflanzenfamilie
                   and p.bis == q.bis and zaehlt(p)) > HAUPTKULTUR_TAGE

    def _familie(self, davor: list[Posten], p: Posten) -> tuple[list[Grund], list[Grund]]:
        """Anbaupausen: (Warnungen, Hinweise). Gemeldet wird nur der nächstliegende Konflikt."""
        hinweise: list[Grund] = []
        familie = p.pflanze.pflanzenfamilie
        for q in reversed(davor):
            if q.pflanze.pflanzenfamilie != familie or {p.schluessel, q.schluessel} & OHNE_PAUSE:
                continue
            abstand = p.von - q.bis
            if abstand <= 0:
                if not any({p.schluessel, q.schluessel} <= gruppe for gruppe in SELBSTVERTRAEGLICH):
                    return [Grund(f"Gleiche Pflanzenfamilie ({familie}) wie {q.name} im selben Jahr",
                                  "gleiches_jahr")], []
                continue
            pause = anbaupause(familie)
            if familie == KREUZBLUETLER:
                if abstand < pause:
                    return [Grund(f"{q.name} stand {_vor_jahren(abstand)} hier. "
                                  f"{pause} Jahre Pause bei Kreuzblütlern schützen vor Kohlhernie",
                                  "kreuzbluetler")], []
                continue
            pause_art = ANBAUPAUSE_PFLANZE.get(p.schluessel, 0) if p.schluessel == q.schluessel else 0
            if abstand < pause_art:
                return [Grund(f"{q.name} stand {_vor_jahren(abstand)} hier. "
                              f"Empfohlen sind {pause_art} Jahre Pause für {p.pflanze.name}", "gleiche_art")], []
            if abstand >= pause:
                continue
            if self._ist_hauptkultur(davor, q):
                return [Grund(f"{familie} ({q.name}) standen {_vor_jahren(abstand)} hier. "
                              f"Empfohlen sind {pause} Jahre Pause", _pausenregel(familie))], []
            if not hinweise:
                hinweise = [Grund(f"V{_vor_jahren(abstand)[1:]} stand hier kurz {q.name} (gleiche Familie). "
                                  "Bei gesunden Pflanzen kein Problem", "hauptkultur")]
        return [], hinweise

    @staticmethod
    def _starkzehrer(davor: list[Posten], p: Posten) -> list[Grund]:
        if p.pflanze.zehrertyp != STARKZEHRER:
            return []
        q = max((x for x in davor if x.pflanze.zehrertyp == STARKZEHRER), key=lambda x: x.bis, default=None)
        if q is None or p.von - q.bis >= STARKZEHRER_ABSTAND:
            return []
        if p.von <= q.bis:
            return [Grund(f"Pro Jahr nur ein Starkzehrer ({q.name} ist schon einer)", "starkzehrer")]
        return [Grund(f"{q.name}, auch ein Starkzehrer, stand {_vor_jahren(p.von - q.bis)} hier. "
                      f"Empfohlen sind mindestens {STARKZEHRER_ABSTAND} Jahre Abstand", "starkzehrer")]

    def _belegt_bis(self, saisons: Saisons, s: int, k: int,
                    vorlauf: list[tuple[int, Kultur]] | None = None) -> tuple[int | None, Kultur | None]:
        """Ab wann das Beet für Kultur k der Saison s frei ist (Monatszahl der Saison s) und welche Kultur bis
        dahin darauf steht. (None, None) wenn vorher nichts mit bekanntem Beetstart steht."""
        ab, belegt = None, None
        for t, kultur in self.vorlauf(saisons) if vorlauf is None else vorlauf:
            frei = self.frei_ab(kultur) - 12 * (s - t)
            if ab is None or frei >= ab:
                ab, belegt = frei, kultur
        for t, saison in enumerate(saisons[:s + 1]):
            for kultur in (saison[:k] if t == s else saison):
                frei = None if kultur.fortsetzung else self.frei_ab(kultur)
                if frei is not None and (ab is None or frei - 12 * (s - t) >= ab):
                    ab, belegt = frei - 12 * (s - t), kultur
        return ab, belegt

    def _zeit(self, saisons: Saisons, p: Posten) -> list[Grund]:
        if p.kultur.monat is None:
            return []
        ab, belegt = self._belegt_bis(saisons, p.s, p.k)
        start = p.kultur.monat - (12 if p.kultur.vorjahr else 0)
        if ab is None or start >= ab:
            return []
        return [Grund(f"Beetstart {monatsname(start)} ist zu früh: Nach {belegt.name} ist das Beet "
                      f"ab {monatsname(ab)} frei", "beet_frei")]

    def _hinweise(self, saisons: Saisons, p: Posten) -> list[Grund]:
        """Gut zu wissen, spricht aber nicht gegen die Pflanze."""
        kultur, pflanze = p.kultur, p.pflanze
        if kultur.monat is None or pflanze.ist_gruenduengung:
            return []
        hinweise = []
        z = self.zeitraum_von(kultur)
        daten = self.daten.kulturdaten_von(pflanze.name)
        if not z.bekannt:
            hinweise.append(Grund(("Für diesen Monat gibt es keine Kulturdaten." if daten is not None and daten.dauer
                             else "Es gibt keine Kulturdaten.")
                            + " Bitte prüfe selbst, wann das Beet frei wird", "keine_daten"))
        elif daten.mehrjaehrig:
            hinweise.append(Grund(f"Mehrjährig, steht bis {MONATE[(z.ende - 1) % 12]} "
                                  f"in {self.saison_titel(p.s + (z.ende - 1) // 12)}", "mehrjaehrig"))
        elif z.tag_start < 0 or z.tag_ende > JAHR + UEBERHANG_TAGE:
            hinweise.append(Grund(f"Steht bis {MONATE[(z.ende - 1) % 12]} "
                                  f"in {self.saison_titel(p.s + (z.ende - 1) // 12)} "
                                  f"und zählt für {self.saison_titel(p.von)}", "zaehljahr"))
        vorher = saisons[p.s][p.k - 1] if p.k > 0 else None
        q = self._pflanze(vorher)
        if q is not None and q.ist_gruenduengung and vorher.vorjahr:
            if self.frei_ab(vorher) <= kultur.monat < EMPFOHLEN_NACH_WINTERGRUEN:
                hinweise.append(Grund(f"{q.name} 2 bis 3 Wochen vorher einarbeiten (bringt wenig Humus). "
                                      f"Für frühe Kulturen passt Phacelia besser", "einarbeiten"))
            elif kultur.monat == EMPFOHLEN_NACH_WINTERGRUEN:
                hinweise.append(Grund(f"{q.name} Ende April einarbeiten, dann 2 bis 3 Wochen warten: "
                                      f"Beetstart ab Mitte Mai", "einarbeiten"))
        return hinweise

    def _pruefe(self, saisons: Saisons, davor: list[Posten], p: Posten) -> Pruefung:
        gruende, hinweise = self._familie(davor, p)
        gruende += self._starkzehrer(davor, p)
        if davor and {davor[-1].schluessel, p.schluessel} == GRAESER:
            gruende.append(Grund("Winterroggen und Zuckermais sind beide Gräser und sollen nicht direkt "
                                 "aufeinander folgen", "ohne_pause"))
        gruende += self._zeit(saisons, p)
        return Pruefung(not gruende, gruende, self._hinweise(saisons, p) + hinweise)

    def pruefe_zeile(self, saisons: Saisons) -> list[list[Pruefung | None]]:
        """Prüfung jeder Kultur jeder Saison (None für unbekannte Einträge, z. B. Füllung)."""
        alle = self.posten(saisons)
        ergebnis: list[list[Pruefung | None]] = [[None] * len(saison) for saison in saisons]
        voll = len(saisons) > 1 and all(saisons)
        for i, p in enumerate(alle):
            if p.s < 0:  # vor der Tabelle gepflanzt, zählt nur für die Kulturen danach
                continue
            if p.mischfrucht:  # gehört zur Kultur davor, geprüft werden nur die Anbaupausen
                davor = [q for q in alle[:i] if (q.s, q.k) != (p.s, p.k)]
                gruende = [Grund(f"{p.name}: {grund}", grund.regel) for grund in self._familie(davor, p)[0]]
                haupt = ergebnis[p.s][p.k]
                if gruende:
                    ergebnis[p.s][p.k] = Pruefung(False, haupt.gruende + gruende, haupt.hinweise)
                continue
            pruefung = self._pruefe(saisons, alle[:i], p)
            if voll:
                pruefung.hinweise += self._steht_am_anfang(saisons, p)
                pruefung.hinweise += self._von_vorn(alle, p, len(saisons), pruefung.gruende)
            ergebnis[p.s][p.k] = pruefung
        return ergebnis

    def _steht_am_anfang(self, saisons: Saisons, p: Posten) -> list[Grund]:
        """Mehrjährige Pflanze, die über die letzte Saison hinaus steht, obwohl vorn schon etwas anderes geplant ist."""
        daten = self.daten.kulturdaten_von(p.pflanze.name)
        ueber = p.bis - len(saisons) + 1
        if (daten is None or not daten.mehrjaehrig or ueber <= 0
                or self._vorn_am_stueck(saisons, Kultur(p.kultur.name, fortsetzung=True)) >= ueber):
            return []
        ende = MONATE[(self.zeitraum_von(p.kultur).ende - 1) % 12]
        return [Grund(f"Beginnt die Folge nach {self.saison_titel(len(saisons) - 1)} wieder von vorn: {p.name} steht "
                      f"dann noch bis {ende} in {self.saison_titel((ueber - 1) % len(saisons))}", "von_vorn")]

    def _von_vorn(self, alle: list[Posten], p: Posten, laenge: int, bekannt: list[Grund]) -> list[Grund]:
        """Übergang vom letzten zum ersten Jahr: Was wäre, wenn die Folge danach wieder von vorn beginnt?"""
        wieder = replace(p, von=p.von + laenge, bis=p.bis + laenge)
        gruende = self._familie(alle, wieder)[0] + self._starkzehrer(alle, wieder)
        return [Grund(f"Beginnt die Folge nach {self.saison_titel(laenge - 1)} wieder von vorn: {grund}", "von_vorn")
                for grund in gruende[:1] if grund not in bekannt]

    # --- Anzeige in zwei Jahren ------------------------------------------------
    def ueberhaenge(self, saisons: Saisons) -> list[Ueberhang]:
        """Je Saison die Kulturen, die zusätzlich zu den eingetragenen auf dem Beet stehen (nur Anzeige)."""
        ergebnis = [Ueberhang([], []) for _ in saisons]
        for s, saison in enumerate(saisons):
            for kultur in saison:
                z = None if kultur.fortsetzung else self.zeitraum_von(kultur)
                if z is None:
                    continue
                daten = self.daten.kulturdaten_von(kultur.name)
                if kultur.vorjahr and s > 0:
                    ergebnis[s - 1].unten.append(f"{kultur.name} (ab {MONATE[kultur.monat - 1]})")
                elif daten is not None and daten.mehrjaehrig:
                    continue  # steht als Fortsetzung in den folgenden Zellen
                elif z.tag_ende is not None and z.tag_ende > JAHR + UEBERHANG_TAGE and s + 1 < len(saisons):
                    pflanze = self._pflanze(kultur)
                    ende = self.frei_ab(kultur) - 1 if pflanze and pflanze.ist_gruenduengung else z.ende
                    ergebnis[s + 1].oben.append(f"{kultur.name} (bis {MONATE[(ende - 1) % 12]})")
        return ergebnis

    def mit_fortsetzungen(self, saisons: Saisons) -> Saisons:
        """Trägt mehrjährige Pflanzen in die folgenden Saisons ein, solange sie dort noch stehen. Saisons, in
        denen schon etwas anderes geplant ist, bleiben unverändert (dort warnt die Prüfung).

        Läuft die Folge im Kreis, steht die Pflanze auch in den ersten Saisons noch (siehe vorlauf). Das bleibt
        so, solange ihre Pflanzung weiter hinten in der Zeile steht."""
        ergebnis = [[k for k in saison if not k.fortsetzung] for saison in saisons]
        for weiter in (k for k in (saisons[0] if saisons else []) if k.fortsetzung):
            pflanzung = self._letzte_pflanzung(saisons, weiter.name)
            if pflanzung is None:
                continue
            anzahl = self._vorn_am_stueck(saisons, weiter)
            z = self.zeitraum_von(pflanzung)
            if z is not None and z.bekannt:
                anzahl = min(anzahl, (z.ende - 1) // 12)
            for t in range(anzahl):
                ergebnis[t].insert(0, weiter)
        for s, saison in enumerate(list(map(list, ergebnis))):
            for kultur in saison:
                if kultur.fortsetzung:
                    continue
                daten = self.daten.kulturdaten_von(kultur.name)
                z = self.zeitraum_von(kultur)
                if daten is None or not daten.mehrjaehrig or z is None or not z.bekannt:
                    continue
                for t in range(s + 1, min(s + (z.ende - 1) // 12, len(saisons) - 1) + 1):
                    weiter = Kultur(kultur.name, fortsetzung=True)
                    if weiter not in ergebnis[t] and (not ergebnis[t] or weiter in saisons[t]):
                        ergebnis[t].insert(0, weiter)
        return ergebnis

    # --- Auswahl für Dropdowns -----------------------------------------------
    def fruehester_start(self, saisons: Saisons, s: int, k: int,
                         vorlauf: list[tuple[int, Kultur]] | None = None) -> tuple[int | None, str]:
        """Frühester Beetstart-Monat für Kultur k der Saison s. (None, Grund) wenn keine Kultur k möglich ist."""
        if k >= MAX_KULTUREN:
            return None, f"Höchstens {MAX_KULTUREN} Kulturen pro Saison."
        vorher = saisons[s][k - 1] if k > 0 else None
        if vorher is not None and vorher.monat is None and not vorher.fortsetzung:
            return None, f"Erst den Beetstart von {vorher.name} wählen."
        ab, belegt = self._belegt_bis(saisons, s, k, vorlauf)
        if ab is None or ab <= 1:
            return 1, ""
        if ab > 12:
            z = self.zeitraum_von(belegt)
            if not z.bekannt:
                return None, f"Nach {belegt.name} im {monatsname(belegt.monat)} reicht die Saison nicht mehr."
            return None, f"{belegt.name} belegt das Beet, für eine weitere Kultur reicht die Saison nicht."
        return ab, ""

    def monate(self, pflanze: Pflanze, ab: int = 1) -> list[int]:
        """Mögliche Beetstart-Monate ab Monat ab. Ohne Kulturdaten kommt jeder Monat infrage."""
        daten = self.daten.kulturdaten_von(pflanze.name)
        moegliche = daten.monate if daten and daten.monate else range(1, 13)
        return [m for m in moegliche if m >= ab]

    def kandidaten(self, saisons: Saisons, s: int, k: int) -> list[Pflanze]:
        """Pflanzen, die als Kultur k der Saison s empfohlen sind (Regeln und Zeit)."""
        vorlauf = self.vorlauf(saisons)  # vor dem Kürzen, die Pflanzung steht weiter hinten
        saisons = [list(x) for x in saisons[:s + 1]]
        while len(saisons) <= s:
            saisons.append([])
        saisons[s] = saisons[s][:k]  # diese und spätere Kulturen nicht mitzählen
        ab, _ = self.fruehester_start(saisons, s, k, vorlauf)
        if ab is None:
            return []
        davor = self.posten(saisons, vorlauf)
        ergebnis = []
        for pflanze in self.daten.pflanzen:
            monate = self.monate(pflanze, ab)
            if not monate or (s == 0 and k == 0 and pflanze.ist_gruenduengung):
                continue
            # Weitere Kulturen überwintern oft, dann zählt der früheste mögliche Monat für das Zähljahr
            kultur = Kultur(pflanze.name, monate[0] if k > 0 else None)
            von, bis, tage = self._zaehljahr(s, pflanze, kultur, None)
            if self._pruefe(saisons, davor, Posten(s, k, pflanze, kultur, von, bis, tage)).empfohlen:
                ergebnis.append(pflanze)
        return ergebnis

    def weitere_kultur(self, saisons: Saisons, s: int) -> tuple[bool, str]:
        """Kann in Saison s noch eine Kultur dazukommen? Sonst mit Grund für den Nutzer."""
        saison = saisons[s] if s < len(saisons) else []
        if not saison:
            return False, "Erst die erste Pflanze der Saison in der Fruchtfolgetabelle eintragen."
        ab, grund = self.fruehester_start(saisons, s, len(saison))
        if ab is None:
            return False, grund
        if not self.kandidaten(saisons, s, len(saison)):
            return False, f"Ab {monatsname(ab)} passt nach den Fruchtfolgeregeln keine Pflanze mehr in diese Saison."
        return True, ""
