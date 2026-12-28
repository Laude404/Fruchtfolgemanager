"""Aussaattabelle unter der Fruchtfolgetabelle (nur Anzeige, keine Eingabe, keine Regeln).

Zeigt die markierte Zelle der Fruchtfolgetabelle (ein Beet in einer Saison):
eine Zeile pro Kultur, Kopf Januar bis Dezember, farbig markiert:
Anzucht (hellblau), Beetstart (grün), im Beet (hellgrün), Erntebeginn (orange).
Bearbeitet werden die Kulturen im Zellen-Editor der Fruchtfolgetabelle.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.kulturdaten import ANZUCHT, BEETSTART, ERNTEBEGINN, IM_BEET, MONATE
from Views.bausteine import hover_aktivieren
from Views.theme import ABSTAND_MITTEL, farbe

SPALTE_KULTUR = 0
SPALTE_MONAT = 1
SPALTE_JAN = 2
SPALTE_HINWEIS = SPALTE_JAN + 12

BREITE_KULTUR = 150
BREITE_MONAT = 90
BREITE_MONATSSPALTE = 46
ZEILENHOEHE = 32

# Stufe -> Farbname im Theme (Views/theme.py)
FARBEN = {
    ANZUCHT: "anzucht",
    BEETSTART: "beetstart",
    IM_BEET: "im_beet",
    ERNTEBEGINN: "ernte",
}
BESCHRIFTUNG = {
    ANZUCHT: "Anzucht",
    BEETSTART: "Beetstart (Pflanzung / Saat)",
    IM_BEET: "im Beet",
    ERNTEBEGINN: "Erntebeginn",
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


class AussaattabelleView(QWidget):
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
        hinweis = QLabel("Bearbeiten: Doppelklick auf die Saison-Zelle in der Fruchtfolgetabelle")
        hinweis.setObjectName("leise")
        legende.addWidget(hinweis)

        kopf = QHBoxLayout()
        kopf.addWidget(self.titel)
        kopf.addWidget(self.zelle_label)
        kopf.addStretch()

        self.tabelle = QTableWidget(0, SPALTE_HINWEIS + 1)
        self.tabelle.setHorizontalHeaderLabels(["Kultur", "Beetstart", *MONATE, "Hinweis"])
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
        self.tabelle.setRowCount(0)
        self.tabelle.setRowCount(len(zeilen))
        for k, zeile in enumerate(zeilen):
            name = QTableWidgetItem(zeile.name)
            if zeile.warnung:
                name.setBackground(QBrush(farbe("warn_flaeche")))
                name.setToolTip("Nicht empfohlen:\n- " + zeile.warnung)
            self.tabelle.setItem(k, SPALTE_KULTUR, name)
            self.tabelle.setItem(k, SPALTE_MONAT, QTableWidgetItem(zeile.beetstart))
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
