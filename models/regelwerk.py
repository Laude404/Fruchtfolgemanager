"""Alle Regeln der App mit Begründung und Quelle, für den Reiter „Regeln“ (ohne Oberfläche).

Geprüft wird in models.fruchtfolge_regeln, models.mischfrucht_regeln und models.komplexe_regeln. Jede Meldung
dort (Grund) nennt mit ihrem Schlüssel die Regel, zu der sie gehört. Die Zahlen kommen aus denselben
Konstanten wie die Prüfung, damit Blatt und Prüfung nie auseinanderlaufen.
"""
from __future__ import annotations

from dataclasses import dataclass

from models import komplexe_regeln as kr
from models.pflanzendaten import KREUZBLUETLER, STARKZEHRER, Pflanze, Pflanzendaten

EINFACH = "Einfache Tabelle"
KOMPLEX = "Mehrere Kulturen pro Saison"

# Wie sicher ist eine Regel?
FACHREGEL = "Fachregel"
FAUSTREGEL = "Faustregel"
RECHENREGEL = "Rechenweg"
SICHERHEIT = {
    FACHREGEL: "steht so in einer Fachquelle",
    FAUSTREGEL: "bewährt oder aus Fachregeln abgeleitet, für die genaue Zahl gibt es keine feste Vorgabe",
    RECHENREGEL: "so rechnet die App, damit sie planen kann",
}


@dataclass(frozen=True)
class Quelle:
    kurz: str
    name: str   # Herausgeber und Titel
    url: str


LKSH = Quelle("LWK Schleswig-Holstein",
              "Landwirtschaftskammer Schleswig-Holstein: Fruchtfolge im Garten",
              "https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf")
FIBL = Quelle("FiBL / Bio Suisse", "FiBL: Bodenschutz und Fruchtfolge (Bio Suisse)",
              "https://www.fibl.org/fileadmin/documents/shop/1432-bodenschutz.pdf")
AGROSCOPE = Quelle("Agroscope", "Agroscope: Fruchtfolge im Freiland-Gemüsebau",
                   "https://ira.agroscope.ch/en-US/Page/Einzelpublikation/Download?einzelpublikationId=1458")
BZL = Quelle("BZL", "Bundesinformationszentrum Landwirtschaft: Gründüngung im Garten",
             "https://www.landwirtschaft.de/garten/selbst-anbauen/boden/"
             "gruenduengung-im-garten-boden-schuetzen-und-verbessern")
BIO_AUSTRIA = Quelle("BIO AUSTRIA", "BIO AUSTRIA: Gründüngungen im Gemüsebau",
                     "https://www.bio-austria.at/a/bauern/gruendungen-im-gemuesebau/")


@dataclass(frozen=True)
class Regel:
    schluessel: str
    gruppe: str           # EINFACH oder KOMPLEX
    titel: str
    wert: str
    warum: str
    sicherheit: str
    quellen: tuple[Quelle, ...] = ()
    gilt_fuer: str = ""   # Text; leer: pflanzen
    pflanzen: tuple[str, ...] = ()

    @property
    def gilt_fuer_text(self) -> str:
        return self.gilt_fuer or ", ".join(self.pflanzen)


@dataclass(frozen=True)
class Regelmeldung:
    """Eine Warnung oder ein Hinweis zu einer Zelle, mit der Regel dahinter."""
    regel: str       # Schlüssel der Regel
    kurz: str        # "Tomate: Abstand Starkzehrer"
    text: str        # ganzer Satz
    warnung: bool


def _jahre(anzahl: int) -> str:
    return "1 Jahr" if anzahl == 1 else f"{anzahl} Jahre"


def regeln(daten: Pflanzendaten) -> list[Regel]:
    """Alle Regeln in der Reihenfolge des Blatts. „Gilt für“ enthält auch die eigenen Pflanzen des Nutzers."""
    def auswahl(bedingung) -> tuple[str, ...]:
        return tuple(sorted((p.name for p in daten.pflanzen if bedingung(p)), key=str.casefold))

    def namen(schluessel) -> tuple[str, ...]:
        return auswahl(lambda p: p.name.casefold() in schluessel)

    def uebrige(p: Pflanze) -> bool:
        return p.pflanzenfamilie not in kr.ANBAUPAUSE_FAMILIE and p.name.casefold() not in kr.OHNE_PAUSE

    pause = kr.ANBAUPAUSE_FAMILIE
    wochen = kr.HAUPTKULTUR_TAGE // 7
    arten = {name.casefold(): name for name in daten.namen}
    pausen_art = ", ".join(f"{arten[art]} {_jahre(jahre)}" for art, jahre in kr.ANBAUPAUSE_PFLANZE.items()
                           if art in arten)
    kreuz = auswahl(lambda p: p.pflanzenfamilie == KREUZBLUETLER)
    stark = auswahl(lambda p: p.zehrertyp == STARKZEHRER)
    gruen = auswahl(lambda p: p.ist_gruenduengung)
    k, e = KOMPLEX, EINFACH
    return [
        # --- Einfache Tabelle ---
        Regel("zehrerfolge", e, "Reihenfolge der Zehrertypen", "Stark → Mittel → Schwach",
              "Starkzehrer nutzen den frisch gedüngten Boden, die folgenden Kulturen kommen mit dem Rest aus. "
              "Bei „plus Gründüngung“ folgt danach ein Jahr Gründüngung, bei „Kohl“ läuft die Folge zweimal.",
              FAUSTREGEL, (FIBL,), "alle Pflanzen, je nach Aufbauart"),
        Regel("familie_direkt", e, "Nicht zweimal dieselbe Familie", "nie direkt hintereinander",
              "Verwandte Pflanzen haben dieselben Krankheiten und Schädlinge. Ein Wechsel der Familie "
              "unterbricht sie.", FACHREGEL, (LKSH,), "alle Pflanzenfamilien"),
        Regel("gruen_kreuz", e, "Gründüngung nach Kohlgemüse", "keine Kreuzblütler",
              "Senf und Raps sind mit Kohl verwandt und können wie er Kohlhernie bekommen.",
              FACHREGEL, (BIO_AUSTRIA,),
              pflanzen=auswahl(lambda p: p.ist_gruenduengung and p.pflanzenfamilie == KREUZBLUETLER)),
        Regel("kohl_aufbau", e, "Kohl nur einmal je Zyklus", "Aufbauart „Kohl“: 1 von 2 Starkzehrern",
              "Der Zyklus hat 6 Jahre und zwei Starkzehrer. Wären beide Kohl, lägen nur 3 Jahre dazwischen.",
              FACHREGEL, (LKSH,),
              pflanzen=auswahl(lambda p: p.pflanzenfamilie == KREUZBLUETLER and p.zehrertyp == STARKZEHRER)),
        Regel("mischfrucht", e, "Mischfrüchte zählen mit", "Pausen wie bei „Mehrere Kulturen“",
              "Auch eine Mischfrucht kann Krankheiten ihrer Familie im Boden zurücklassen. Deshalb gelten für sie "
              "dieselben Pausen, unabhängig davon, wie lange sie stand.", FAUSTREGEL, (), "alle Mischfrüchte"),
        # --- Mehrere Kulturen pro Saison ---
        Regel("kreuzbluetler", k, "Anbaupause Kreuzblütler", f"{_jahre(pause[KREUZBLUETLER])}, immer",
              "Der Erreger der Kohlhernie überdauert viele Jahre im Boden. Deshalb zählt hier auch jede kurze Kultur "
              "wie Radies und jede Gründüngung wie Senf. War das Beet schon befallen: 7 bis 10 Jahre warten.",
              FACHREGEL, (LKSH, AGROSCOPE), pflanzen=kreuz),
        Regel("familie", k, "Anbaupause der Familie", f"{_jahre(kr.ANBAUPAUSE_STANDARD)} nach einer Hauptkultur",
              "Krankheiten und Schädlinge einer Familie reichern sich im Boden an, wenn sie zu oft am selben Platz "
              "steht. In der Pause gehen sie zurück.", FACHREGEL, (LKSH,), pflanzen=auswahl(uebrige)),
        Regel("korbbluetler", k, "Anbaupause Korbblütler", f"{_jahre(pause['Korbblütler'])} nach einer Hauptkultur",
              "Salate vertragen sich besser mit sich selbst als andere Gemüse. 2 Jahre sind der Mindestabstand von Bio "
              "Suisse. Nach Salatfäule (Sclerotinia) deutlich länger warten.", FACHREGEL, (FIBL, AGROSCOPE),
              pflanzen=auswahl(lambda p: p.pflanzenfamilie == "Korbblütler")),
        Regel("baldrian", k, "Anbaupause Baldriangewächse", "jedes Jahr möglich",
              "Feldsalat steht meist nur über den Winter und hat im Gemüsebeet kaum Verwandte.", FAUSTREGEL, (),
              pflanzen=auswahl(lambda p: p.pflanzenfamilie == "Baldriangewächse")),
        Regel("gleiche_art", k, "Längere Pause für dieselbe Art", pausen_art,
              "Diese Arten vertragen sich schlecht mit sich selbst. Die Pause gilt auch nach einer kurzen Kultur.",
              FACHREGEL, (LKSH, AGROSCOPE), pflanzen=namen(kr.ANBAUPAUSE_PFLANZE)),
        Regel("hauptkultur", k, "Hauptkultur oder kurze Kultur", f"Hauptkultur: über {wochen} Wochen",
              "Je länger eine Familie auf dem Beet steht, desto mehr reichern sich ihre Krankheiten an. Kurze "
              "Kulturen derselben Familie im selben Jahr werden zusammengezählt. Nach einer kurzen Kultur gibt die "
              "App nur einen Hinweis. Salate, Spinat und Feldsalat über den Winter zählen als kurz.",
              FACHREGEL, (FIBL,), "alle Familien außer Kreuzblütler"),
        Regel("gleiches_jahr", k, "Dieselbe Familie im selben Jahr", "nur bei verträglichen Arten",
              "Salate untereinander, Spinat und Radies lassen sich in mehreren Sätzen anbauen. Bei allen anderen "
              "steigt das Risiko für Krankheiten.", FACHREGEL, (AGROSCOPE,),
              "möglich bei: " + ", ".join(n for gruppe in kr.SELBSTVERTRAEGLICH for n in namen(gruppe))),
        Regel("starkzehrer", k, "Abstand Starkzehrer", f"{_jahre(kr.STARKZEHRER_ABSTAND)}, nur einer pro Jahr",
              "Starkzehrer brauchen viele Nährstoffe und zehren am Humus. Der Abstand stammt aus der klassischen Folge "
              "Stark, Mittel, Schwach: Dort kommt der nächste Starkzehrer auch nach 3 Jahren.",
              FAUSTREGEL, (FIBL,), pflanzen=stark),
        Regel("ohne_pause", k, "Gründüngung ohne Pause", "jedes Jahr möglich",
              "Sie sind mit fast keinem Gemüse verwandt. Nur Roggen und Zuckermais sind beide Gräser und sollen "
              "nicht direkt aufeinander folgen.", FACHREGEL, (BZL,), pflanzen=namen(kr.OHNE_PAUSE)),
        Regel("beet_frei", k, "Beet noch belegt", "erst nach der Ernte",
              "Die App rechnet vom Beetstart (Monatsmitte) bis zum mittleren Erntebeginn und zählt die Erntedauer "
              "dazu. Erntest du kürzer, stell die Dauer in der Aussaattabelle ein, dann ist das Beet früher frei.",
              RECHENREGEL, (), "alle Gemüse"),
        Regel("einarbeiten", k, "Gründüngung einarbeiten", "2 bis 3 Wochen vor der nächsten Kultur",
              "Der frische Aufwuchs muss erst verrotten. Überwinternde Gründüngung bildet ihre Masse erst im April. "
              "Wer sie früher einarbeitet, gewinnt Zeit, aber wenig Humus.", FACHREGEL, (BZL, BIO_AUSTRIA),
              pflanzen=gruen),
        Regel("zaehljahr", k, "Überwinterer zählen einmal", "im Jahr mit der längeren Standzeit",
              "Knoblauch oder Winterporree stehen in zwei Jahren auf dem Beet. Damit die Pausen stimmen, zählen sie "
              "nur in einem davon, bei Gleichstand im Jahr der Ernte.", RECHENREGEL, (),
              "alle Kulturen über den Jahreswechsel"),
        Regel("mehrjaehrig", k, "Mehrjährige Pflanzen", "Standdauer in Jahren",
              "Sie bleiben nach der Ernte stehen. Die Pause beginnt erst, wenn das Beet geräumt ist.",
              RECHENREGEL, (), pflanzen=auswahl(
                  lambda p: (d := daten.kulturdaten_von(p.name)) is not None and d.mehrjaehrig)),
        Regel("von_vorn", k, "Folge von vorn beginnen", "Übergang letztes → erstes Jahr",
              "Ist die Tabelle voll, prüft die App, ob du die Folge danach wiederholen kannst. Meldet sie etwas, "
              "hilft oft ein weiteres Jahr oder ein Tausch.", RECHENREGEL, (), "volle Tabellen"),
        Regel("keine_daten", k, "Pflanze ohne Kulturdaten", "Beet ab dem Folgemonat frei",
              "Ohne Kulturdaten weiß die App nicht, wie lange die Pflanze steht. Du kannst sie in der Pflanzenliste "
              "ergänzen (Spalten „Kulturdaten“).", RECHENREGEL, (), pflanzen=auswahl(
                  lambda p: (d := daten.kulturdaten_von(p.name)) is None or not d.dauer)),
    ]
