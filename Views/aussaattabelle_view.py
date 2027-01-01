"""Aussaattabelle unter der Fruchtfolgetabelle (keine Regeln).

Zeigt die markierte Zelle der Fruchtfolgetabelle (ein Beet in einer Saison):
eine Zeile pro Kultur, Kopf Januar bis Dezember, farbig markiert:
Anzucht (hellblau), Beetstart (grün), im Beet (hellgrün), Erntebeginn (orange), Ernte (hellorange).
Bearbeitet werden die Kulturen im Zellen-Editor der Fruchtfolgetabelle. Nur die Erntedauer (bei
mehrjährigen Pflanzen die Standdauer) wird hier eingestellt, sie gilt für dieses Beet.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.kulturdaten import ANZUCHT, BEETSTART, ERNTE, ERNTEBEGINN, IM_BEET, MONATE
from Views.bausteine import hover_aktivieren
from Views.theme import ABSTAND_MITTEL, farbe

SPALTE_KULTUR = 0
SPALTE_MONAT = 1
SPALTE_ERNTE = 2
SPALTE_JAN = 3
SPALTE_HINWEIS = SPALTE_JAN + 12

BREITE_KULTUR = 130
BREITE_MONAT = 80
BREITE_ERNTE = 105
BREITE_MONATSSPALTE = 42
ZEILENHOEHE = 32

# Stufe -> Farbname im Theme (Views/theme.py)
FARBEN = {
    ANZUCHT: "anzucht",
    BEETSTART: "beetstart",
    IM_BEET: "im_beet",
    ERNTEBEGINN: "ernte",
    ERNTE: "ernte_hell",
}
BESCHRIFTUNG = {
    ANZUCHT: "Anzucht",
    BEETSTART: "Beetstart (Pflanzung / Saat)",
    IM_BEET: "im Beet",
    ERNTEBEGINN: "Erntebeginn",
    ERNTE: "Ernte",
}


def farbfeld(name: str) -> QLabel:
    """Kleines Farbfeld für Legenden. Die Farbe kommt aus dem Stylesheet (QLabel#farbe_<name>)."""
    feld = QLabel()
    feld.setObjectName(f"farbe_{name}")
    feld.setProperty("farbfeld", True)
    feld.setFixedSize(14, 14)
    return feld


@dataclass
class KulturZeile:
    """Was die Aussaattabelle für eine Kultur anzeigt (vom Controller berechnet)."""
    name: str
    beetstart: str = ""                    # z. B. "Mär", "Sep (Vorjahr)" oder "–"
    farben: dict[int, str] = field(default_factory=dict)
    hinweis: str = ""
    quelle: str = ""                       # Tooltip des Hinweises (Herkunft der Daten)
    warnung: str = ""                      # Gründe "nicht empfohlen"
    dauer: int | None = None               # Erntedauer (Wochen) oder Standdauer (Jahre), None = nicht einstellbar
    dauer_max: int = 1
    dauer_jahre: bool = False              # mehrjährig: Standdauer in Jahren
    dauer_vorgabe: int | None = None       # Wert der Pflanzenliste


class _DauerFeld(QSpinBox):
    """Erntedauer einer Kultur. Das Mausrad ändert nichts, sonst verstellt man sie beim Scrollen."""

    def __init__(self):
        super().__init__()
        self.setObjectName("zellen_editor")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setKeyboardTracking(False)
        self.setMinimum(1)

    def wheelEvent(self, event):
        event.ignore()


class AussaattabelleView(QWidget):
    dauer_geaendert = pyqtSignal(int, int)  # Kultur-Nr., Wochen bzw. Jahre

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("aussaat_panel")

        self.titel = QLabel("Aussaattabelle")
        self.titel.setObjectName("titel")
        self.zelle_label = QLabel("")
        legende = QHBoxLayout()
        for stufe, name in FARBEN.items():
            legende.addWidget(farbfeld(name))
            legende.addWidget(QLabel(BESCHRIFTUNG[stufe]))
            legende.addSpacing(ABSTAND_MITTEL)
        legende.addStretch()
        hinweis = QLabel("Spalte „Ernte“: danach ist das Beet frei")
        hinweis.setObjectName("leise")
        legende.addWidget(hinweis)

        kopf = QHBoxLayout()
        kopf.addWidget(self.titel)
        kopf.addWidget(self.zelle_label)
        kopf.addStretch()

        self.tabelle = QTableWidget(0, SPALTE_HINWEIS + 1)
        self.tabelle.setHorizontalHeaderLabels(["Kultur", "Beetstart", "Ernte", *MONATE, "Hinweis"])
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.verticalHeader().setDefaultSectionSize(ZEILENHOEHE)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabelle.setShowGrid(False)
        hover_aktivieren(self.tabelle)
        kopfzeile = self.tabelle.horizontalHeader()
        kopfzeile.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        kopfzeile.resizeSection(SPALTE_KULTUR, BREITE_KULTUR)
        kopfzeile.resizeSection(SPALTE_MONAT, BREITE_MONAT)
        kopfzeile.resizeSection(SPALTE_ERNTE, BREITE_ERNTE)
        for spalte in range(SPALTE_JAN, SPALTE_JAN + 12):
            kopfzeile.resizeSection(spalte, BREITE_MONATSSPALTE)
        kopfzeile.setSectionResizeMode(SPALTE_HINWEIS, QHeaderView.ResizeMode.Stretch)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addLayout(kopf)
        layout.addLayout(legende)
        layout.addWidget(self.tabelle)
        self.zeige_leer("Bitte eine Saison-Zelle in der Fruchtfolgetabelle markieren.")

    def zeige_leer(self, text: str) -> None:
        self.zelle_label.setText(text)
        self.tabelle.setRowCount(0)

    def zeige(self, titel: str, zeilen: list[KulturZeile]) -> None:
        self.zelle_label.setText(titel)
        self.tabelle.setRowCount(len(zeilen))  # vorhandene Zeilen bleiben, damit das Zahlenfeld den Fokus behält
        for k, zeile in enumerate(zeilen):
            name = QTableWidgetItem(zeile.name)
            if zeile.warnung:
                name.setBackground(QBrush(farbe("warn_flaeche")))
                name.setToolTip("Nicht empfohlen:\n- " + zeile.warnung)
            self.tabelle.setItem(k, SPALTE_KULTUR, name)
            self.tabelle.setItem(k, SPALTE_MONAT, QTableWidgetItem(zeile.beetstart))
            self._dauer_zeigen(k, zeile)
            for monat in range(1, 13):
                item = QTableWidgetItem("")
                stufe = zeile.farben.get(monat)
                if stufe:
                    item.setBackground(QBrush(farbe(FARBEN[stufe])))
                    item.setToolTip(f"{MONATE[monat - 1]}: {BESCHRIFTUNG[stufe]}")
                self.tabelle.setItem(k, SPALTE_JAN + monat - 1, item)
            hinweis = QTableWidgetItem(zeile.hinweis)
            hinweis.setToolTip("\n".join(t for t in (zeile.hinweis, zeile.quelle) if t))
            self.tabelle.setItem(k, SPALTE_HINWEIS, hinweis)

    def _dauer_zeigen(self, k: int, zeile: KulturZeile) -> None:
        feld = self.tabelle.cellWidget(k, SPALTE_ERNTE)
        if zeile.dauer is None:
            if feld is not None:
                self.tabelle.removeCellWidget(k, SPALTE_ERNTE)
            self.tabelle.setItem(k, SPALTE_ERNTE, QTableWidgetItem(""))
            return
        if feld is None:
            feld = _DauerFeld()
            feld.valueChanged.connect(lambda wert, nr=k: self.dauer_geaendert.emit(nr, wert))
            self.tabelle.setCellWidget(k, SPALTE_ERNTE, feld)
        feld.blockSignals(True)
        feld.setMaximum(zeile.dauer_max)
        feld.setValue(zeile.dauer)
        feld.blockSignals(False)
        einheit = ("Jahr", "Jahre") if zeile.dauer_jahre else ("Woche", "Wochen")
        feld.setSuffix(f" {einheit[0] if zeile.dauer == 1 else einheit[1]}")
        feld.setToolTip(("Standdauer: So viele Jahre steht die Pflanze auf dem Beet.\n" if zeile.dauer_jahre else
                         "Erntedauer: So lange erntest du, danach ist das Beet frei.\n")
                        + f"Empfehlung: {zeile.dauer_vorgabe} {einheit[0] if zeile.dauer_vorgabe == 1 else einheit[1]}. "
                        f"Du kannst frei wählen (1 bis {zeile.dauer_max}).\n"
                        "Gilt nur für dieses Beet. Die Vorgabe für alle Beete steht in der Pflanzenliste.")
