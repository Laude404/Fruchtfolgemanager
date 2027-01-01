"""Pflanzenliste: eine große Datentabelle aller Pflanzen und der Dialog zum Hinzufügen einer Pflanze.

Spaltengruppen lassen sich über Checkboxen ein- und ausblenden (Pflanzenfamilie, Zehrertyp,
Kulturdaten, Anbaudaten), eine Suchleiste filtert nach dem Pflanzennamen.
Kulturdaten und Anbaudaten sind per Doppelklick bearbeitbar. Prüfen und Speichern macht der
PflanzenlisteController.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.kulturdaten import MONATE, PFLANZUNG, SAAT
from Views.bausteine import HoverDelegate, hover_aktivieren, leise
from Views.theme import ABSTAND_MITTEL, farbe

# Spalten und Spaltengruppen
SP_NAME = 0
SP_FAMILIE = 1
SP_ZEHRERTYP = 2
SP_HUMUS = 3
SP_BEZUG = 4
SP_ANZUCHT = 5
SP_JAN = 6
SP_UEBERWINTERUNG = SP_JAN + 12
SP_ERNTE = SP_UEBERWINTERUNG + 1
SP_ERNTE_BIS = SP_ERNTE + 1
SP_QUELLE = SP_ERNTE_BIS + 1
SP_REIHE = SP_QUELLE + 1
SP_ABSTAND = SP_REIHE + 1
SP_TIEFE = SP_ABSTAND + 1
SP_SAATMENGE = SP_TIEFE + 1
SP_ANBAU_HINWEIS = SP_SAATMENGE + 1

KOPF = ["Name", "Familie", "Zehrertyp", "Humus\n(g/m²)", "Bezug", "Anzucht\n(Tage)", *MONATE, "Über-\nwinterung",
        "Ernte\n(Wochen)", "Ernte\nbis",
        "Quelle\n(Kulturdaten)", "Reihen-\nabstand (cm)", "Abstand in\nder Reihe (cm)", "Saattiefe\n(cm)",
        "Saatmenge\n(g/m²)", "Hinweis\n(Anbaudaten)"]

GRUPPE_FAMILIE = "Pflanzenfamilie"
GRUPPE_ZEHRERTYP = "Zehrertyp"
GRUPPE_HUMUS = "Humuswert"
GRUPPE_KULTUR = "Kulturdaten"
GRUPPE_ANBAU = "Anbaudaten"
GRUPPEN = {
    GRUPPE_FAMILIE: [SP_FAMILIE],
    GRUPPE_ZEHRERTYP: [SP_ZEHRERTYP],
    GRUPPE_HUMUS: [SP_HUMUS],
    GRUPPE_KULTUR: list(range(SP_BEZUG, SP_QUELLE + 1)),
    GRUPPE_ANBAU: list(range(SP_REIHE, SP_ANBAU_HINWEIS + 1)),
}
GRUPPEN_TOOLTIP = {
    GRUPPE_FAMILIE: "Pflanzenfamilie (für die Fruchtfolge-Regeln)",
    GRUPPE_ZEHRERTYP: "Stark-, Mittelstark-, Schwachzehrer oder Gründüngung",
    GRUPPE_HUMUS: "Gramm Humus-Kohlenstoff je m² und Kultur. Negativ zehrt, positiv baut auf.\n"
                  "Grundlage der Humus-Auswertung. Leer eingeben: Vorgabe nach dem Zehrertyp.",
    GRUPPE_KULTUR: "Bezug (Pflanzung/Saat), Anzucht, Tage bis Erntebeginn je Beetstart-Monat, Überwinterung.\n"
                   "Monatsspalte: Tage von Pflanzung bzw. Saat bis Erntebeginn (z. B. 60-70). Leer = kein Beetstart.\n"
                   "Überwinterung: Beetstart-Monate, deren Kultur ins Folgejahr reicht (z. B. 6,7,8).\n"
                   "Ernte: Wochen vom Erntebeginn, bis das Beet frei ist. Mehrjährige Pflanzen: Standdauer, z. B. 2 J.\n"
                   "Ernte bis: Monat, in dem die Ernte spätestens endet (Frost).",
    GRUPPE_ANBAU: "Reihenabstand, Abstand in der Reihe, Saattiefe (cm) und Saatmenge (g/m², nur bei Saat).\n"
                  "Spannen wie 25-30 sind erlaubt. Die Saisonplanung nimmt den kleineren Wert,\n"
                  "dort lässt sich ein Wert in der Spanne wählen.",
}
STANDARD_SICHTBAR = {GRUPPE_FAMILIE, GRUPPE_ZEHRERTYP, GRUPPE_ANBAU}

# Feldnamen, die der Controller mit dem Signal bekommt
FELD_FAMILIE = "stamm:familie"
FELD_HUMUS = "humus:wert"
FELD_BEZUG = "kultur:bezug"
FELD_ANZUCHT = "kultur:anzucht"
FELD_UEBERWINTERUNG = "kultur:ueberwinterung"
FELD_ERNTE = "kultur:ernte"
FELD_ERNTE_BIS = "kultur:ernte_bis"
FELD_QUELLE = "kultur:hinweis"
# Monatsspalten melden "kultur:monat:1" bis "kultur:monat:12"
FELD_ANBAU = {SP_REIHE: "anbau:reihenabstand", SP_ABSTAND: "anbau:abstand", SP_TIEFE: "anbau:saattiefe",
              SP_SAATMENGE: "anbau:saatmenge", SP_ANBAU_HINWEIS: "anbau:hinweis"}

FARBE_OHNE_DATEN = "warn_flaeche"  # Farbnamen im Theme (Views/theme.py)
FARBE_MONAT = "im_beet"
LINKSBUENDIG = {SP_NAME, SP_FAMILIE, SP_ZEHRERTYP, SP_QUELLE, SP_ANBAU_HINWEIS}


@dataclass
class PflanzenZeile:
    """Alles, was die Pflanzenliste zu einer Pflanze zeigt (vom Controller als Text vorbereitet)."""
    name: str
    familie: str = ""
    zehrertyp: str = ""
    humus: str = ""
    humus_vorgabe: bool = False  # kein eigener Wert, nach dem Zehrertyp geschätzt
    bezug: str = ""
    anzucht: str = ""
    monate: dict[int, str] = field(default_factory=dict)  # Monat -> "60-70"
    ueberwinterung: str = ""
    ernte: str = ""        # "3" (Wochen) oder "2 J" (Jahre)
    ernte_tipp: str = ""
    ernte_bis: str = ""    # Monatsname
    quelle: str = ""
    hat_kulturdaten: bool = False
    anbau: dict[int, str] = field(default_factory=dict)   # Spalte -> Text
    hat_anbaudaten: bool = False


def feld_der_spalte(spalte: int) -> str | None:
    if spalte == SP_FAMILIE:
        return FELD_FAMILIE
    if spalte == SP_HUMUS:
        return FELD_HUMUS
    if spalte == SP_BEZUG:
        return FELD_BEZUG
    if spalte == SP_ANZUCHT:
        return FELD_ANZUCHT
    if SP_JAN <= spalte < SP_JAN + 12:
        return f"kultur:monat:{spalte - SP_JAN + 1}"
    if spalte == SP_UEBERWINTERUNG:
        return FELD_UEBERWINTERUNG
    if spalte == SP_ERNTE:
        return FELD_ERNTE
    if spalte == SP_ERNTE_BIS:
        return FELD_ERNTE_BIS
    if spalte == SP_QUELLE:
        return FELD_QUELLE
    return FELD_ANBAU.get(spalte)


KEIN_MONAT = "–"


class _AuswahlDelegate(HoverDelegate):
    """Familie, Bezug und „Ernte bis“ werden aus einem Dropdown gewählt, so sind keine Tippfehler möglich."""

    def __init__(self, familien: Callable[[], list[str]], parent=None):
        super().__init__(parent)
        self._auswahl = {SP_FAMILIE: familien, SP_BEZUG: lambda: [PFLANZUNG, SAAT],
                         SP_ERNTE_BIS: lambda: [KEIN_MONAT, *MONATE]}

    def createEditor(self, parent, option, index):
        if index.column() not in self._auswahl:
            editor = super().createEditor(parent, option, index)
            editor.setObjectName("zellen_editor")
            return editor
        combo = QComboBox(parent)
        combo.setObjectName("zellen_editor")
        combo.addItems(self._auswahl[index.column()]())
        combo.setMaxVisibleItems(13)
        combo.view().setMinimumWidth(combo.view().sizeHintForColumn(0) + 30)  # die Spalte kann schmaler sein
        combo.activated.connect(lambda _=0, c=combo: (self.commitData.emit(c), self.closeEditor.emit(c)))
        return combo

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            editor.setCurrentIndex(max(0, editor.findText(index.data() or (SAAT if index.column() == SP_BEZUG else ""))))
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            text = editor.currentText()
            model.setData(index, "" if text == KEIN_MONAT else text)
        else:
            super().setModelData(editor, model, index)


class PflanzeHinzufuegenDialog(QDialog):
    """Name eintippen, Familie und Zehrertyp aus Dropdowns wählen.

    pruefer(name, familie, zehrertyp) liefert eine Fehlermeldung oder None.
    Erst bei sauberer Eingabe schließt der Dialog mit Accepted.
    """

    def __init__(self, familien: list[str], zehrertypen: list[str],
                 pruefer: Callable[[str, str, str], str | None], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Neue Pflanze")
        self.setModal(True)
        self._pruefer = pruefer

        self.name_feld = QLineEdit()
        self.familie_box = QComboBox()
        self.familie_box.addItem("– bitte wählen –", "")
        for familie in familien:
            self.familie_box.addItem(familie, familie)
        self.zehrertyp_box = QComboBox()
        self.zehrertyp_box.addItem("– bitte wählen –", "")
        for zehrertyp in zehrertypen:
            self.zehrertyp_box.addItem(zehrertyp, zehrertyp)
        self.fehler_label = QLabel("")
        self.fehler_label.setObjectName("fehlertext")
        self.fehler_label.setWordWrap(True)

        formular = QFormLayout()
        formular.addRow("Name:", self.name_feld)
        formular.addRow("Pflanzenfamilie:", self.familie_box)
        formular.addRow("Zehrertyp:", self.zehrertyp_box)

        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QDialogButtonBox.StandardButton.Ok).setText("Hinzufügen")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        knoepfe.accepted.connect(self._bestaetigen)
        knoepfe.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(formular)
        layout.addWidget(self.fehler_label)
        layout.addWidget(knoepfe)
        self.name_feld.setFocus()

    def eingabe(self) -> tuple[str, str, str]:
        return (self.name_feld.text().strip(),
                self.familie_box.currentData() or "",
                self.zehrertyp_box.currentData() or "")

    def _bestaetigen(self) -> None:
        fehler = self._pruefer(*self.eingabe())
        if fehler:
            self.fehler_label.setText(fehler)
            return
        self.accept()


class PflanzenlisteView(QWidget):
    """Alle Pflanzen in einer Tabelle, Spaltengruppen über Checkboxen, Suche nach dem Namen."""

    neue_pflanze_gewuenscht = pyqtSignal()
    loeschen_gewuenscht = pyqtSignal(str)        # Name der markierten Pflanze
    wert_geaendert = pyqtSignal(str, str, str)   # Pflanze, Feld, eingegebener Text
    werte_eingefuegt = pyqtSignal(list)          # Strg+V: [(Pflanze, Feld, Text), ...]

    def __init__(self, familien: Callable[[], list[str]] = list, parent=None):
        super().__init__(parent)
        self._gesperrt = False
        self.btn_neu = QPushButton("Pflanze hinzufügen …")
        self.btn_loeschen = QPushButton("Markierte Pflanze löschen")
        self.btn_loeschen.setObjectName("zweit")
        self.btn_loeschen.setEnabled(False)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Pflanze suchen …")
        self.suche.setClearButtonEnabled(True)
        self.gruppen_boxen: dict[str, QCheckBox] = {}
        for gruppe in GRUPPEN:
            box = QCheckBox(gruppe)
            box.setChecked(gruppe in STANDARD_SICHTBAR)
            box.setToolTip(GRUPPEN_TOOLTIP[gruppe])
            box.toggled.connect(lambda _an: self._spalten_zeigen())
            self.gruppen_boxen[gruppe] = box
        hinweis = leise("Klick auf eine Spaltenüberschrift sortiert (▲ ▼). Doppelklick bearbeitet eine Zelle, "
                        "Strg+C und Strg+V kopieren und fügen ein, auch mehrere Zellen auf einmal. Orange = keine Daten hinterlegt. Erklärung der Spalten: Maus über die "
                        "Checkboxen halten.")

        self.tabelle = QTableWidget(0, len(KOPF))
        self.tabelle.setHorizontalHeaderLabels(KOPF)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.setItemDelegate(_AuswahlDelegate(familien, self.tabelle))
        hover_aktivieren(self.tabelle)
        self.tabelle.setShowGrid(False)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                     | QAbstractItemView.EditTrigger.EditKeyPressed
                                     | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.tabelle.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        kopf.setMinimumSectionSize(40)
        breiten = {SP_NAME: 140, SP_FAMILIE: 150, SP_ZEHRERTYP: 130, SP_HUMUS: 70, SP_BEZUG: 85, SP_ANZUCHT: 70,
                   SP_UEBERWINTERUNG: 80, SP_ERNTE: 75, SP_ERNTE_BIS: 60, SP_QUELLE: 220, SP_REIHE: 100, SP_ABSTAND: 110, SP_TIEFE: 80,
                   SP_SAATMENGE: 90, SP_ANBAU_HINWEIS: 260}
        for spalte, breite in breiten.items():
            kopf.resizeSection(spalte, breite)
        for spalte in range(SP_JAN, SP_JAN + 12):
            kopf.resizeSection(spalte, 52)
        kopf.setStretchLastSection(True)
        kopf.setSortIndicator(SP_NAME, Qt.SortOrder.AscendingOrder)  # Start: alphabetisch A–Z

        # --- Filter (rechte Card, baut das Hauptfenster ein, wie die Einstellungen der Fruchtfolgetabelle) ---
        self.filter = QWidget()
        spalte = QVBoxLayout(self.filter)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        spalte.addWidget(self.suche)
        spalte.addSpacing(ABSTAND_MITTEL)
        spalten_titel = QLabel("Spalten anzeigen")
        spalten_titel.setObjectName("titel")
        spalte.addWidget(spalten_titel)
        for box in self.gruppen_boxen.values():
            spalte.addWidget(box)
        spalte.addSpacing(ABSTAND_MITTEL)
        pflanzen_titel = QLabel("Pflanzen")
        pflanzen_titel.setObjectName("titel")
        spalte.addWidget(pflanzen_titel)
        spalte.addWidget(self.btn_neu)
        spalte.addWidget(self.btn_loeschen)
        spalte.addStretch()
        spalte.addWidget(hinweis)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addWidget(self.tabelle)

        self.btn_neu.clicked.connect(self.neue_pflanze_gewuenscht)
        self.btn_loeschen.clicked.connect(self._loeschen_angefordert)
        self.tabelle.itemSelectionChanged.connect(
            lambda: self.btn_loeschen.setEnabled(self.markierte_pflanze() is not None)
        )
        self.tabelle.customContextMenuRequested.connect(self._kontextmenue)
        self.tabelle.horizontalHeader().sortIndicatorChanged.connect(lambda *_: self._kopf_beschriften())
        self.tabelle.cellChanged.connect(self._zelle_geaendert)
        for taste, aktion in ((QKeySequence.StandardKey.Copy, self.kopieren),
                              (QKeySequence.StandardKey.Paste, self.einfuegen)):
            kuerzel = QShortcut(QKeySequence(taste), self.tabelle)
            kuerzel.setContext(Qt.ShortcutContext.WidgetShortcut)  # beim Bearbeiten gilt die Taste im Eingabefeld
            kuerzel.activated.connect(aktion)
        self.suche.textChanged.connect(lambda _t: self._filtern())
        self._spalten_zeigen()

    # --- Ansicht ----------------------------------------------------------------
    def _spalten_zeigen(self) -> None:
        for gruppe, spalten in GRUPPEN.items():
            sichtbar = self.gruppen_boxen[gruppe].isChecked()
            for spalte in spalten:
                self.tabelle.setColumnHidden(spalte, not sichtbar)

    def _filtern(self) -> None:
        """Zeigt nur Pflanzen, deren Name den Suchtext enthält (Groß-/Kleinschreibung egal)."""
        gesucht = self.suche.text().strip().casefold()
        for zeile in range(self.tabelle.rowCount()):
            item = self.tabelle.item(zeile, SP_NAME)
            name = item.text().casefold() if item else ""
            self.tabelle.setRowHidden(zeile, bool(gesucht) and gesucht not in name)

    def markierte_pflanze(self) -> str | None:
        zeile = self.tabelle.currentRow()
        item = self.tabelle.item(zeile, SP_NAME) if zeile >= 0 and self.tabelle.selectedItems() else None
        return item.text() if item else None

    def _loeschen_angefordert(self) -> None:
        name = self.markierte_pflanze()
        if name:
            self.loeschen_gewuenscht.emit(name)

    def _kontextmenue(self, position) -> None:
        item = self.tabelle.itemAt(position)
        if item is not None and not item.isSelected():
            self.tabelle.setCurrentItem(item)
        menue = QMenu(self)
        kopieren = menue.addAction("Kopieren\tStrg+C", self.kopieren)
        kopieren.setEnabled(bool(self.tabelle.selectedItems()))
        einfuegen = menue.addAction("Einfügen\tStrg+V", self.einfuegen)
        einfuegen.setEnabled(bool(self.tabelle.selectedItems()) and bool(QApplication.clipboard().text()))
        menue.addSeparator()
        menue.addAction("Pflanze hinzufügen …", self.neue_pflanze_gewuenscht.emit)
        loeschen = menue.addAction("Markierte Pflanze löschen", self._loeschen_angefordert)
        loeschen.setEnabled(self.markierte_pflanze() is not None)
        menue.exec(self.tabelle.viewport().mapToGlobal(position))

    # --- Kopieren und Einfügen --------------------------------------------------
    def _markierter_block(self) -> tuple[list[int], list[int]]:
        """Sichtbare Zeilen und Spalten der Markierung."""
        zellen = [(i.row(), i.column()) for i in self.tabelle.selectedIndexes()
                  if not self.tabelle.isRowHidden(i.row()) and not self.tabelle.isColumnHidden(i.column())]
        return sorted({z for z, _ in zellen}), sorted({s for _, s in zellen})

    def kopieren(self) -> None:
        """Markierte Zellen in die Zwischenablage, mit Tabulator und Zeilenumbruch wie in einer Tabellenkalkulation."""
        zeilen, spalten = self._markierter_block()
        if zeilen:
            QApplication.clipboard().setText("\n".join(
                "\t".join(self.tabelle.item(z, s).text() for s in spalten) for z in zeilen))

    def einfuegen(self) -> None:
        """Zwischenablage ab der markierten Zelle einfügen. Ein einzelner Wert füllt die ganze Markierung.
        Name und Zehrertyp lassen sich nicht ändern, sie werden übersprungen."""
        text = QApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n")
        zeilen, spalten = self._markierter_block()
        if not zeilen or not text:
            return
        block = [zeile.split("\t") for zeile in text.removesuffix("\n").split("\n")]
        if len(block) > 1 or len(block[0]) > 1:
            zeilen = [z for z in range(zeilen[0], self.tabelle.rowCount()) if not self.tabelle.isRowHidden(z)]
            spalten = [s for s in range(spalten[0], self.tabelle.columnCount()) if not self.tabelle.isColumnHidden(s)]
            ziele = [(z, s, wert) for z, werte in zip(zeilen, block) for s, wert in zip(spalten, werte)]
        else:
            ziele = [(z, s, block[0][0]) for z in zeilen for s in spalten]
        werte = [(self.tabelle.item(z, SP_NAME).text(), feld_der_spalte(s), wert.strip())
                 for z, s, wert in ziele
                 if feld_der_spalte(s) and wert.strip() != self.tabelle.item(z, s).text()]
        if werte:
            self.werte_eingefuegt.emit(werte)

    def _kopf_beschriften(self) -> None:
        """Zeigt die Sortierung als Pfeil im Spaltenkopf, so sieht der Nutzer, dass er sortieren kann."""
        kopf = self.tabelle.horizontalHeader()
        kopf.setSortIndicatorShown(False)  # eigener Pfeil im Text, der Standardpfeil ist im Stylesheet nicht sichtbar
        titel = []
        for spalte, name in enumerate(KOPF):
            pfeil = ""
            if spalte == kopf.sortIndicatorSection():
                pfeil = " ▲" if kopf.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder else " ▼"
            titel.append(name + pfeil)
        self.tabelle.setHorizontalHeaderLabels(titel)

    # --- Anzeige ----------------------------------------------------------------
    def zeige(self, zeilen: list[PflanzenZeile]) -> None:
        self._gesperrt = True
        # Die markierte Zelle und der Ausschnitt bleiben, auch wenn sich die Reihenfolge ändert.
        pflanze, markierte_spalte = self.markierte_pflanze(), self.tabelle.currentColumn()
        ausschnitt = [(leiste, leiste.value()) for leiste in (self.tabelle.verticalScrollBar(),
                                                              self.tabelle.horizontalScrollBar())]
        self.tabelle.setSortingEnabled(False)
        self.tabelle.setRowCount(0)
        self.tabelle.setRowCount(len(zeilen))
        for z, daten in enumerate(zeilen):
            self._setze(z, SP_NAME, daten.name, editierbar=False)
            self._setze(z, SP_FAMILIE, daten.familie, "Doppelklick: andere Familie wählen")
            self._setze(z, SP_ZEHRERTYP, daten.zehrertyp, editierbar=False)
            self._setze(z, SP_HUMUS, daten.humus, "Geschätzt nach dem Zehrertyp" if daten.humus_vorgabe else
                        "Gramm Humus-Kohlenstoff je m² und Kultur. Negativ zehrt, positiv baut auf.")
            bezug = self._setze(z, SP_BEZUG, daten.bezug, "Pflanzung oder Saat (Doppelklick: auswählen)")
            if not daten.hat_kulturdaten:
                bezug.setBackground(QBrush(farbe(FARBE_OHNE_DATEN)))
                bezug.setToolTip("Keine Kulturdaten hinterlegt: Die Pflanze erscheint nicht in der Aussaattabelle.")
            self._setze(z, SP_ANZUCHT, daten.anzucht, "Nur bei Pflanzung: Tage der Anzucht vor dem Pflanzen")
            for monat in range(1, 13):
                text = daten.monate.get(monat, "")
                item = self._setze(z, SP_JAN + monat - 1, text,
                                   f"{MONATE[monat - 1]}: Tage bis Erntebeginn bei Beetstart in diesem Monat")
                if text:
                    item.setBackground(QBrush(farbe(FARBE_MONAT)))
            self._setze(z, SP_UEBERWINTERUNG, daten.ueberwinterung,
                        "Beetstart-Monate (Zahlen), deren Kultur ins Folgejahr reicht")
            self._setze(z, SP_ERNTE, daten.ernte, daten.ernte_tipp)
            self._setze(z, SP_ERNTE_BIS, daten.ernte_bis, "Spätestens Ende dieses Monats ist das Beet geräumt (Doppelklick: Monat wählen)")
            self._setze(z, SP_QUELLE, daten.quelle, daten.quelle)
            tooltips = {SP_REIHE: "Reihenabstand in cm, z. B. 25-30", SP_ABSTAND: "Abstand in der Reihe in cm",
                        SP_TIEFE: "Saattiefe in cm (bei Pflanzung: Anzucht)",
                        SP_SAATMENGE: "Saatmenge in g/m² (nur bei Saat; 10 kg/ha = 1 g/m²)",
                        SP_ANBAU_HINWEIS: daten.anbau.get(SP_ANBAU_HINWEIS, "")}
            for spalte, tooltip in tooltips.items():
                item = self._setze(z, spalte, daten.anbau.get(spalte, ""), tooltip)
                if not daten.hat_anbaudaten and spalte == SP_REIHE:
                    item.setBackground(QBrush(farbe(FARBE_OHNE_DATEN)))
                    item.setToolTip("Keine Anbaudaten hinterlegt: Die Saisonplanung kann keine Menge berechnen.")
        self.tabelle.setSortingEnabled(True)
        self._kopf_beschriften()
        self._filtern()
        if pflanze is not None:
            for z in range(self.tabelle.rowCount()):
                if self.tabelle.item(z, SP_NAME).text() == pflanze:
                    self.tabelle.setCurrentCell(z, markierte_spalte)
                    break
        for leiste, wert in ausschnitt:
            leiste.setValue(wert)
        self._gesperrt = False

    def _setze(self, zeile: int, spalte: int, text: str, tooltip: str = "",
               editierbar: bool = True) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        if not editierbar:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        if spalte not in LINKSBUENDIG:
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if tooltip:
            item.setToolTip(tooltip)
        self.tabelle.setItem(zeile, spalte, item)
        return item

    def _zelle_geaendert(self, zeile: int, spalte: int) -> None:
        if self._gesperrt:
            return
        feld = feld_der_spalte(spalte)
        name = self.tabelle.item(zeile, SP_NAME)
        if feld and name:
            self.wert_geaendert.emit(name.text(), feld, self.tabelle.item(zeile, spalte).text())
