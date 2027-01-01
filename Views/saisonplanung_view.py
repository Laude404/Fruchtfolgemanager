"""Tab "Saisonplanung": alle Kulturen einer Saison mit Anbaudaten, Menge pro Beet und Monatsübersicht.

Nur Darstellung und Eingabe. Berechnet wird in models.saisonplanung, verbunden im
SaisonplanungController. Gewählt werden können Beetstart-Monat und Werte innerhalb einer Spanne.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PyQt6.QtCore import QLocale, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.kulturdaten import MONATE
from Views.aussaattabelle_view import BESCHRIFTUNG, FARBEN, farbfeld
from Views.bausteine import HoverDelegate, hover_aktivieren, leise
from Views.theme import ABSTAND_MITTEL, farbe

SP_BEET = 0
SP_BREITE = 1
SP_LAENGE = 2
SP_KOMPOST = 3
SP_PFLANZE = 4
SP_BEZUG = 5
SP_START = 6
SP_REIHE = 7
SP_ABSTAND = 8
SP_TIEFE = 9
SP_SAATMENGE = 10
SP_MENGE = 11
SP_JAN = 12
SP_HINWEIS = SP_JAN + 12

ROHDATEN = (SP_REIHE, SP_ABSTAND, SP_TIEFE, SP_SAATMENGE)
BEET_SPALTEN = (SP_BEET, SP_BREITE, SP_LAENGE, SP_KOMPOST)  # pro Beet zusammengefasst
MONATSSPALTEN = tuple(range(SP_JAN, SP_JAN + 12))

KOPF = ["Beet", "Breite\n(m)", "Länge\n(m)", "Kompost\n(Liter)", "Pflanze", "Saat /\nPflanzung", "Beetstart", "Reihen-\nabstand (cm)", "Abstand in\nder Reihe (cm)",
        "Saattiefe\n(cm)", "Saatmenge\n(g/m²)", "Menge pro Beet", *MONATE, "Hinweis"]
BREITEN = {SP_BEET: 130, SP_BREITE: 65, SP_LAENGE: 65, SP_KOMPOST: 75, SP_PFLANZE: 130, SP_BEZUG: 80, SP_START: 105, SP_REIHE: 100, SP_ABSTAND: 110,
           SP_TIEFE: 80, SP_SAATMENGE: 90, SP_MENGE: 130}
BREITE_MONAT = 40

# Farbnamen im Theme (Views/theme.py)
FARBE_GEWAEHLT = "zweit_flaeche"   # vom Nutzer in der Saisonplanung gewählt
FARBE_WAEHLBAR = "zweit_leise"     # Doppelklick wählt einen Wert
FARBE_FEHLT = "warn_flaeche"
FARBE_LEER = "leer"
FARBE_BEET = "leer"


@dataclass
class Zelle:
    """Eine Zelle der Saisonplanung, vom Controller vorbereitet."""
    text: str = ""
    tooltip: str = ""
    farbe: str | None = None  # Farbname im Theme
    fett: bool = False
    # Auswahl per Doppelklick: ("monat", [(Text, Monat), ...], aktueller Monat)
    # oder ("zahl", min, max, aktueller Wert[, Nachkommastellen, Schrittweite])
    editor: tuple | None = None


@dataclass
class Zeile:
    zellen: dict[int, Zelle] = field(default_factory=dict)
    monatsfarben: dict[int, str] = field(default_factory=dict)  # Monat -> Stufe (wie Aussaattabelle)
    beet: int = -1  # Zeilen desselben Beets werden in der Beet-Spalte zusammengefasst
    pflanze: str = ""  # für die Markierung aus dem Pflanzen-ToDo


def _legenden_zeile(farbname: str, text: str) -> QHBoxLayout:
    zeile = QHBoxLayout()
    zeile.setSpacing(ABSTAND_MITTEL)
    zeile.addWidget(farbfeld(farbname), 0, Qt.AlignmentFlag.AlignTop)
    zeile.addWidget(leise(text), 1)
    return zeile


class _AuswahlDelegate(HoverDelegate):
    """Dropdown für den Beetstart, Zahlenfeld (mit Grenzen) für Abstände und Saatmenge."""

    gewaehlt = pyqtSignal(int, int, object)  # Zeile, Spalte, Wert

    def __init__(self, editor_info: Callable[[int, int], tuple | None], parent=None):
        super().__init__(parent)
        self._info = editor_info

    def createEditor(self, parent, option, index):
        info = self._info(index.row(), index.column())
        if info is None:
            return None
        if info[0] == "monat":
            combo = QComboBox(parent)
            combo.setObjectName("zellen_editor")
            for text, monat in info[1]:
                combo.addItem(text, monat)
            combo.setCurrentIndex(max(0, combo.findData(info[2])))
            combo.activated.connect(lambda _=0, c=combo: (self.commitData.emit(c), self.closeEditor.emit(c)))
            return combo
        box = QDoubleSpinBox(parent)
        box.setObjectName("zellen_editor")
        box.setLocale(QLocale(QLocale.Language.German, QLocale.Country.Germany))
        von, bis, wert = info[1], info[2], info[3]
        if len(info) > 4:
            box.setDecimals(info[4])
            box.setRange(von, bis)
            box.setSingleStep(info[5])
        else:
            box.setDecimals(0 if float(von).is_integer() and float(bis).is_integer() else 1)
            box.setRange(von, bis)
            box.setSingleStep(1 if box.decimals() == 0 else 0.5)
        box.setValue(wert)
        box.setToolTip(f"Wert zwischen {box.textFromValue(von)} und {box.textFromValue(bis)}")
        return box

    def setEditorData(self, editor, index):
        pass  # Startwert setzt createEditor

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            wert = editor.currentData()
        else:
            editor.interpretText()
            wert = editor.value()
        self.gewaehlt.emit(index.row(), index.column(), wert)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class SaisonplanungView(QWidget):
    blatt_gewaehlt = pyqtSignal(int)
    saison_gewaehlt = pyqtSignal(int)
    wert_gewaehlt = pyqtSignal(int, int, object)  # Tabellenzeile, Spalte, Wert

    def __init__(self, parent=None):
        super().__init__(parent)
        self._editoren: dict[tuple[int, int], tuple] = {}
        self._zeilen: list[Zeile] = []
        self.hervorgehoben: str | None = None  # Pflanze, die im Pflanzen-ToDo angeklickt ist

        self.blatt_box = QComboBox()
        self.blatt_box.setToolTip("Tabellenblatt der Fruchtfolgetabelle, das geplant wird")
        self.blatt_label = QLabel("")
        self.saison_box = QComboBox()
        self.rohdaten_box = QCheckBox("Rohdaten anzeigen")
        self.rohdaten_box.setToolTip("Reihenabstand, Abstand in der Reihe, Saattiefe und Saatmenge")
        self.rohdaten_box.setChecked(True)
        self.monate_box = QCheckBox("Monatsübersicht anzeigen")
        self.monate_box.setToolTip("Anzucht, Beetstart, im Beet und Erntebeginn (wie die Aussaattabelle)")
        self.monate_box.setChecked(True)
        self.hinweise_box = QCheckBox("Hinweise anzeigen")
        self.hinweise_box.setToolTip("Spalte „Hinweis“ (Erntebeginn, Überwinterung, Anbauhinweise)")
        self.hinweise_box.setChecked(True)
        self.btn_pdf = QPushButton("Als PDF speichern …")
        self.btn_pdf.setObjectName("zweit")
        self.btn_pdf.setToolTip("Eine Saison der Saisonplanung als PDF (A4 quer) speichern")

        self.blatt_label.setWordWrap(True)

        # --- Filter (rechte Card, baut das Hauptfenster ein, wie die Einstellungen der Fruchtfolgetabelle) ---
        self.filter = QWidget()
        spalte = QVBoxLayout(self.filter)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        raster = QGridLayout()
        raster.setHorizontalSpacing(ABSTAND_MITTEL)
        raster.setVerticalSpacing(ABSTAND_MITTEL)
        raster.addWidget(leise("Blatt"), 0, 0)
        raster.addWidget(self.blatt_box, 0, 1)
        raster.addWidget(self.blatt_label, 0, 1)  # statt der Auswahl, wenn es nur ein Blatt gibt
        raster.addWidget(leise("Saison"), 1, 0)
        raster.addWidget(self.saison_box, 1, 1)
        raster.setColumnStretch(1, 1)
        spalte.addLayout(raster)
        spalte.addWidget(self.rohdaten_box)
        spalte.addWidget(self.monate_box)
        spalte.addWidget(self.hinweise_box)
        spalte.addWidget(self.btn_pdf)
        spalte.addSpacing(ABSTAND_MITTEL)
        legende_titel = QLabel("Legende")
        legende_titel.setObjectName("titel")
        spalte.addWidget(legende_titel)
        for name, text in (("waehlbar", "Doppelklick: Wert wählen bzw. Beetgröße eingeben"),
                           ("gewaehlt", "in der Saisonplanung gewählt"),
                           ("fehlt", "Angaben fehlen")):
            spalte.addLayout(_legenden_zeile(name, text))
        self.monats_legende = QWidget()
        monate_layout = QVBoxLayout(self.monats_legende)
        monate_layout.setContentsMargins(0, ABSTAND_MITTEL, 0, 0)
        monate_layout.setSpacing(ABSTAND_MITTEL)
        for stufe, name in FARBEN.items():
            monate_layout.addLayout(_legenden_zeile(name, BESCHRIFTUNG[stufe]))
        spalte.addWidget(self.monats_legende)
        spalte.addStretch()

        self.hinweis = QLabel("")
        self.hinweis.setObjectName("leise")
        self.hinweis.setWordWrap(True)

        self.tabelle = QTableWidget(0, len(KOPF))
        self.tabelle.setHorizontalHeaderLabels(KOPF)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                     | QAbstractItemView.EditTrigger.EditKeyPressed)
        self._delegate = _AuswahlDelegate(lambda z, s: self._editoren.get((z, s)), self.tabelle)
        self._delegate.gewaehlt.connect(self.wert_gewaehlt)
        self.tabelle.setItemDelegate(self._delegate)
        hover_aktivieren(self.tabelle)
        self.tabelle.setShowGrid(False)
        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for spalte, breite in BREITEN.items():
            kopf.resizeSection(spalte, breite)
        for spalte in MONATSSPALTEN:
            kopf.resizeSection(spalte, BREITE_MONAT)
        kopf.setSectionResizeMode(SP_HINWEIS, QHeaderView.ResizeMode.Stretch)
        kopf.setMinimumSectionSize(30)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addWidget(self.hinweis)
        layout.addWidget(self.tabelle)

        self.blatt_box.activated.connect(self.blatt_gewaehlt)
        self.saison_box.activated.connect(self.saison_gewaehlt)
        self.rohdaten_box.toggled.connect(lambda _an: self._spalten_zeigen())
        self.monate_box.toggled.connect(lambda _an: self._spalten_zeigen())
        self.hinweise_box.toggled.connect(lambda _an: self._spalten_zeigen())
        self._spalten_zeigen()

    def _spalten_zeigen(self) -> None:
        for spalte in ROHDATEN:
            self.tabelle.setColumnHidden(spalte, not self.rohdaten_box.isChecked())
        for spalte in MONATSSPALTEN:
            self.tabelle.setColumnHidden(spalte, not self.monate_box.isChecked())
        self.monats_legende.setVisible(self.monate_box.isChecked())
        self.tabelle.setColumnHidden(SP_HINWEIS, not self.hinweise_box.isChecked())

    # --- Anzeige ---------------------------------------------------------------
    def zeige_auswahl(self, blaetter: list[str], blatt: int, saisons: list[str], saison: int) -> None:
        """Tabellenblätter und Saisons der Kopfleiste. Bei nur einem Blatt wird es automatisch geladen."""
        for box, eintraege, aktiv in ((self.blatt_box, blaetter, blatt), (self.saison_box, saisons, saison)):
            box.blockSignals(True)
            box.clear()
            box.addItems(eintraege)
            box.setCurrentIndex(aktiv)
            box.blockSignals(False)
        mehrere = len(blaetter) > 1
        self.blatt_box.setVisible(mehrere)
        self.blatt_label.setVisible(not mehrere)
        self.blatt_label.setText(f"{blaetter[blatt]} (einziges Blatt)" if blaetter else "")

    def hervorhebung_setzen(self, name: str | None) -> None:
        """Markiert alle Zeilen der Pflanze und holt die erste in den sichtbaren Bereich (None: keine)."""
        if name == self.hervorgehoben:
            return
        self.hervorgehoben = name
        self._zeilen_zeigen()
        erste = next((z for z, zeile in enumerate(self._zeilen) if self._ist_hervorgehoben(zeile)), None)
        if erste is not None:
            self.tabelle.scrollToItem(self.tabelle.item(erste, SP_PFLANZE))

    def _ist_hervorgehoben(self, zeile: Zeile) -> bool:
        return bool(self.hervorgehoben) and zeile.pflanze.casefold() == self.hervorgehoben.casefold()

    def zeige(self, zeilen: list[Zeile], hinweis: str = "") -> None:
        """zeilen: eine pro Kultur. Gleiche Beete nacheinander werden in der Beet-Spalte zusammengefasst."""
        self.hinweis.setText(hinweis)
        self.hinweis.setVisible(bool(hinweis))
        self._zeilen = zeilen
        self._zeilen_zeigen()

    def _zeilen_zeigen(self) -> None:
        zeilen = self._zeilen
        self._editoren = {}
        self.tabelle.clearSpans()
        self.tabelle.setRowCount(0)
        self.tabelle.setRowCount(len(zeilen))
        for z, zeile in enumerate(zeilen):
            markiert = self._ist_hervorgehoben(zeile)
            for spalte in range(len(KOPF)):
                zelle = zeile.zellen.get(spalte, Zelle())
                item = QTableWidgetItem(zelle.text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if zelle.tooltip:
                    item.setToolTip(zelle.tooltip)
                if zelle.farbe is not None:
                    item.setBackground(QBrush(farbe(zelle.farbe)))
                if markiert and spalte not in BEET_SPALTEN and spalte not in MONATSSPALTEN:
                    item.setBackground(QBrush(farbe("markierung")))
                if zelle.fett:
                    schrift = QFont(item.font())
                    schrift.setBold(True)
                    item.setFont(schrift)
                if spalte not in (SP_BEET, SP_PFLANZE, SP_HINWEIS):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if zelle.editor is not None:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    self._editoren[(z, spalte)] = zelle.editor
                if spalte in MONATSSPALTEN:
                    stufe = zeile.monatsfarben.get(spalte - SP_JAN + 1)
                    if stufe:
                        item.setBackground(QBrush(farbe(FARBEN[stufe])))
                        item.setToolTip(f"{MONATE[spalte - SP_JAN]}: {BESCHRIFTUNG[stufe]}")
                if spalte == SP_BEET:
                    item.setData(Qt.ItemDataRole.UserRole, zeile.beet)
                self.tabelle.setItem(z, spalte, item)
        self._beete_zusammenfassen()

    def _beete_zusammenfassen(self) -> None:
        start = 0
        for z in range(1, self.tabelle.rowCount() + 1):
            ende = z == self.tabelle.rowCount()
            if ende or self.tabelle.item(z, SP_BEET).data(Qt.ItemDataRole.UserRole) != \
                    self.tabelle.item(start, SP_BEET).data(Qt.ItemDataRole.UserRole):
                if z - start > 1:
                    for spalte in BEET_SPALTEN:
                        self.tabelle.setSpan(start, spalte, z - start, 1)
                start = z

