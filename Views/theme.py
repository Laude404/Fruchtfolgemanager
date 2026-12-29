"""Aussehen: Farben, Schriftgrößen und Abstände der ganzen App an einer Stelle.

Die Farben stehen in style/themes/salbei.json, je ein Farbsatz für den hellen und den dunklen Modus.

Farbregeln (Layout_Fruchtfolgemanager.md):
- g0 bis g4 sind fünf leicht grünliche Grautöne: g0 Hintergrund, g1 Card, g2 Linie/Hover,
  g3 Nebentext, g4 Haupttext. Hell: Cards mit Schatten. Dunkel: dunkelster Ton als Hintergrund,
  Cards heller, Schrift fast weiß.
- primaer (Grün) nur für Bedienbares: Knöpfe, Checkboxen, Plus. zweit für Auswahl und Markierung,
  warnung für "nicht empfohlen", fehler für Fehlermeldungen.
- Drei Schriftgrößen (12, 14, 18 px), drei Abstände (4, 8, 16 px), Ecken 4 px (Felder) und 6 px (Cards).

Das Stylesheet style/style.qss ist eine Vorlage mit Platzhaltern wie @g1 oder @primaer.
Python-Code holt Farben mit farbe("name"), zum Beispiel für Zellen der Tabellen.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QPointF, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPalette, QPen, QPixmap

from utils import resource_path

# --- Größen (hell und dunkel gleich) -------------------------------------------------
SCHRIFT_KLEIN = 12   # Tabellen, Beschriftungen
SCHRIFT_MITTEL = 14  # Titel von Cards und Tabs
SCHRIFT_GROSS = 18   # Seitentitel
ABSTAND_KLEIN = 4
ABSTAND_MITTEL = 8
ABSTAND_GROSS = 16
RADIUS_FELD = 4
RADIUS_KARTE = 6

FARBNAMEN = ("g0", "g1", "g2", "g3", "g4", "primaer", "zweit", "warnung", "fehler", "markierung",
             "anzucht", "im_beet", "ernte", "ernte_hell")


@dataclass
class Theme:
    hell: dict
    dunkel: dict


# --- Farben rechnen -------------------------------------------------------------------
def mischen(a: str, b: str, anteil: float) -> str:
    """Farbe zwischen a und b (anteil 0 = a, 1 = b)."""
    ca, cb = QColor(a), QColor(b)
    teile = [round(x + (y - x) * anteil) for x, y in ((ca.red(), cb.red()), (ca.green(), cb.green()),
                                                       (ca.blue(), cb.blue()))]
    return QColor(*teile).name()


def _leuchtdichte(farbe: str) -> float:
    def kanal(v: int) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    c = QColor(farbe)
    return 0.2126 * kanal(c.red()) + 0.7152 * kanal(c.green()) + 0.0722 * kanal(c.blue())


def kontrast(a: str, b: str) -> float:
    hell, dunkel = sorted((_leuchtdichte(a), _leuchtdichte(b)), reverse=True)
    return (hell + 0.05) / (dunkel + 0.05)


def text_auf(farbe: str) -> str:
    """Weiß oder fast Schwarz, je nachdem was auf farbe besser lesbar ist."""
    return "#ffffff" if kontrast(farbe, "#ffffff") >= kontrast(farbe, "#111111") else "#111111"


def farbsatz(basis: dict, dunkel: bool) -> dict:
    """Alle Farben eines Modus: die Grundfarben aus der Datei plus abgeleitete Farben."""
    f = dict(basis)
    g1 = f["g1"]
    f["primaer_text"] = text_auf(f["primaer"])
    f["primaer_hover"] = mischen(f["primaer"], f["g4"], 0.18)
    f["primaer_flaeche"] = mischen(g1, f["primaer"], 0.22 if dunkel else 0.14)
    f["zweit_flaeche"] = mischen(g1, f["zweit"], 0.28 if dunkel else 0.16)
    f["zweit_leise"] = mischen(g1, f["zweit"], 0.12 if dunkel else 0.07)
    f["warn_flaeche"] = mischen(g1, f["warnung"], 0.28 if dunkel else 0.18)
    f["warnung_text"] = mischen(f["warnung"], f["g4"], 0.15 if dunkel else 0.35)
    f["fehler_flaeche"] = mischen(g1, f["fehler"], 0.25 if dunkel else 0.16)
    f["hover"] = mischen(g1, f["g2"], 0.75)
    # Hover auf dem Fensterhintergrund g0 (Haupt-Tabs, Menüleiste): hell braucht er mehr Kontrast als auf Cards
    f["hover_leiste"] = f["hover"] if dunkel else mischen(f["g0"], f["g3"], 0.22)
    f["leer"] = mischen(g1, f["g2"], 0.5)
    f["eingabe"] = f["g0"]
    f["beetstart"] = f["primaer"]
    f["markierung_rand"] = mischen(f["markierung"], f["g4"], 0.35)
    f["karte_rand"] = f["g2"] if dunkel else g1
    return f


# --- Laden -----------------------------------------------------------------------------
def theme_laden() -> Theme:
    """Liest die beiden Farbsätze (hell und dunkel) der App."""
    with open(resource_path(os.path.join("style", "themes", "salbei.json")), encoding="utf-8") as datei:
        daten = json.load(datei)
    for modus in ("hell", "dunkel"):
        fehlend = [n for n in (*FARBNAMEN, "aufbau", "schatten") if n not in daten[modus]]
        if fehlend:
            raise ValueError(f"salbei.json: Farben fehlen im Modus {modus}: {', '.join(fehlend)}")
    return Theme(daten["hell"], daten["dunkel"])


# --- Symbole für das Stylesheet (Haken der Checkbox, Pfeil der Dropdowns) ----------------
def _symbol(name: str, farbe: str, zeichnen) -> str:
    ordner = os.path.join(tempfile.gettempdir(), "fruchtfolgemanager_theme")
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, f"{name}_{farbe.lstrip('#')}.png")
    if not os.path.exists(pfad):
        bild = QPixmap(32, 32)
        bild.fill(Qt.GlobalColor.transparent)
        maler = QPainter(bild)
        maler.setRenderHint(QPainter.RenderHint.Antialiasing)
        stift = QPen(QColor(farbe), 4)
        stift.setCapStyle(Qt.PenCapStyle.RoundCap)
        stift.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        maler.setPen(stift)
        zeichnen(maler)
        maler.end()
        bild.save(pfad, "PNG")
    return pfad.replace(os.sep, "/")


def _haken(maler: QPainter) -> None:
    weg = QPainterPath(QPointF(7, 17))
    weg.lineTo(13, 23)
    weg.lineTo(25, 9)
    maler.drawPath(weg)


def _pfeil_hoch(maler: QPainter) -> None:
    weg = QPainterPath(QPointF(8, 20))
    weg.lineTo(16, 12)
    weg.lineTo(24, 20)
    maler.drawPath(weg)


def _pfeil(maler: QPainter) -> None:
    weg = QPainterPath(QPointF(8, 12))
    weg.lineTo(16, 20)
    weg.lineTo(24, 12)
    maler.drawPath(weg)


# --- Verwaltung -------------------------------------------------------------------------
class ThemeVerwaltung(QObject):
    """Heller oder dunkler Modus. Meldet jeden Wechsel mit geaendert (Tabellen färben sich dann neu)."""

    geaendert = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._einstellungen = QSettings("FruchtfolgeManager", "FruchtfolgeManager")
        self.theme = theme_laden()
        self.dunkel = self._einstellungen.value("theme/dunkel", False, type=bool)
        self.farben = farbsatz(self.theme.dunkel if self.dunkel else self.theme.hell, self.dunkel)

    def farbe(self, name: str) -> QColor:
        return QColor(self.farben[name])

    def aufbau_farbe(self, index: int) -> QColor:
        liste = self.farben["aufbau"]
        return QColor(liste[index % len(liste)])

    @property
    def schatten(self) -> bool:
        return bool(self.farben.get("schatten"))

    # --- Wechseln ---------------------------------------------------------------
    def setzen(self, dunkel: bool) -> None:
        self.dunkel = dunkel
        self._einstellungen.setValue("theme/dunkel", self.dunkel)
        self.farben = farbsatz(self.theme.dunkel if self.dunkel else self.theme.hell, self.dunkel)
        self.anwenden()
        self.geaendert.emit()

    # --- Anwenden ---------------------------------------------------------------
    def stylesheet(self) -> str:
        with open(resource_path(os.path.join("style", "style.qss")), encoding="utf-8") as datei:
            vorlage = datei.read()
        werte = {name: wert for name, wert in self.farben.items() if isinstance(wert, str)}
        werte["haken"] = _symbol("haken", self.farben["primaer_text"], _haken)
        werte["pfeil"] = _symbol("pfeil", self.farben["g3"], _pfeil)
        werte["pfeil_hoch"] = _symbol("pfeil_hoch", self.farben["g3"], _pfeil_hoch)
        werte.update({"schrift_klein": f"{SCHRIFT_KLEIN}px", "schrift_mittel": f"{SCHRIFT_MITTEL}px",
                      "schrift_gross": f"{SCHRIFT_GROSS}px", "abstand_klein": f"{ABSTAND_KLEIN}px",
                      "abstand_mittel": f"{ABSTAND_MITTEL}px", "abstand_gross": f"{ABSTAND_GROSS}px",
                      "radius_feld": f"{RADIUS_FELD}px", "radius_karte": f"{RADIUS_KARTE}px"})
        for name in sorted(werte, key=len, reverse=True):  # @g1 nicht vor @g10 ersetzen usw.
            vorlage = vorlage.replace("@" + name, werte[name])
        return vorlage

    def palette(self) -> QPalette:
        """Palette für alles, was das Stylesheet nicht erreicht (z. B. Systemdialoge, Listen)."""
        f = self.farben
        p = QPalette()
        for rolle, name in ((QPalette.ColorRole.Window, "g0"), (QPalette.ColorRole.Base, "g1"),
                            (QPalette.ColorRole.AlternateBase, "g0"), (QPalette.ColorRole.Button, "g1"),
                            (QPalette.ColorRole.WindowText, "g4"), (QPalette.ColorRole.Text, "g4"),
                            (QPalette.ColorRole.ButtonText, "g4"), (QPalette.ColorRole.ToolTipBase, "g4"),
                            (QPalette.ColorRole.ToolTipText, "g1"), (QPalette.ColorRole.Highlight, "zweit_flaeche"),
                            (QPalette.ColorRole.HighlightedText, "g4"), (QPalette.ColorRole.PlaceholderText, "g3"),
                            (QPalette.ColorRole.Link, "zweit"), (QPalette.ColorRole.Mid, "g2"),
                            (QPalette.ColorRole.Midlight, "g2")):
            p.setColor(rolle, QColor(f[name]))
        for rolle in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
            p.setColor(QPalette.ColorGroup.Disabled, rolle, QColor(f["g3"]))
        return p

    def anwenden(self) -> None:
        app = QGuiApplication.instance()
        if app is None:
            return
        app.setPalette(self.palette())
        app.setStyleSheet(self.stylesheet())


_verwaltung: ThemeVerwaltung | None = None


def verwaltung() -> ThemeVerwaltung:
    """Die eine Theme-Verwaltung der App (wird beim ersten Aufruf angelegt)."""
    global _verwaltung
    if _verwaltung is None:
        _verwaltung = ThemeVerwaltung()
    return _verwaltung


def druckfarben() -> dict:
    """Farben für PDF und Druck: immer der helle Farbsatz des Themes (Papier ist weiß)."""
    return farbsatz(verwaltung().theme.hell, False)


def farbe(name: str) -> QColor:
    """Farbe des aktuellen Themes, z. B. farbe("warn_flaeche")."""
    return verwaltung().farbe(name)


def schrift(groesse: int, fett: bool = False) -> QFont:
    f = QFont()
    f.setPixelSize(groesse)
    f.setBold(fett)
    return f
