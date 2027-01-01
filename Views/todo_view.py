"""Seitenpanel "Pflanzen-ToDo": Wunschliste mit Haken und Ordneransicht (Pflanze -> Saisons -> Beete).

Ist die Saisonplanung offen, zeigt es stattdessen alle Pflanzen der gewählten Saison mit der Menge aller Beete
zusammen (Pflanze -> Beete). Die Wunschliste bleibt dabei unverändert.
"""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QFont
from PyQt6.QtWidgets import (
    QComboBox,
    QCompleter,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.saisonplanung import PflanzenSumme
from models.todo_liste import GEPLANT, JEDE_SAISON, Vorkommen
from Views.theme import ABSTAND_MITTEL, farbe

FARBE_HERVORHEBUNG = "markierung"  # Farbnamen im Theme, gleiche Markierung wie in der Fruchtfolgetabelle
FARBE_HAKEN = {GEPLANT: "primaer", JEDE_SAISON: "primaer"}
HAKEN = {GEPLANT: "✓", JEDE_SAISON: "✓✓"}
ROLLE_NAME = Qt.ItemDataRole.UserRole


class PflanzenAuswahl(QComboBox):
    """Eingabe mit Autovervollständigung. Die Pflanzen werden bei jedem Öffnen neu aus der Datenbank gelesen."""

    def __init__(self, namen: Callable[[], list[str]], parent=None):
        super().__init__(parent)
        self._namen = namen
        self._zuletzt: list[str] | None = None
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.lineEdit().setPlaceholderText("Pflanze wählen oder eintippen …")
        self._auffrischen()

    def _auffrischen(self) -> None:
        """Baut die Auswahl nur neu auf, wenn sich die Pflanzenliste geändert hat.

        Ein Neuaufbau bei jedem Öffnen würde die Auswahl auf den ersten Eintrag zurücksetzen.
        """
        namen = self._namen()
        if namen == self._zuletzt:
            return
        self._zuletzt = list(namen)
        text = self.currentText()
        self.clear()
        self.addItems(namen)
        completer = QCompleter(namen, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.setCompleter(completer)
        self.setEditText(text)

    def showPopup(self) -> None:
        self._auffrischen()
        super().showPopup()

    def focusInEvent(self, event) -> None:
        self._auffrischen()
        super().focusInEvent(event)


class TodoView(QWidget):
    hinzufuegen_gewuenscht = pyqtSignal(str)   # eingegebener Pflanzenname
    entfernen_gewuenscht = pyqtSignal(str)     # Name der markierten Pflanze
    pflanze_angeklickt = pyqtSignal(str)       # Name, schaltet die Markierung in der Tabelle an/aus
    uebernehmen_gewuenscht = pyqtSignal()      # alle Pflanzen der Tabelle in die Liste

    def __init__(self, namen: Callable[[], list[str]], parent=None):
        super().__init__(parent)
        self.setObjectName("todo_panel")
        self._saisonmodus = False
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # damit der helle Hintergrund aus dem Stylesheet gilt
        self.auswahl = PflanzenAuswahl(namen)
        self.btn_hinzu = QPushButton("Hinzufügen")
        self.btn_uebernehmen = QPushButton("Alle aus der Tabelle übernehmen")
        self.btn_uebernehmen.setObjectName("zweit")
        self.btn_uebernehmen.setToolTip("Trägt jede Pflanze ein, die im geöffneten Tabellenblatt steht und hier noch fehlt")
        self.btn_weg = QPushButton("Entfernen")
        self.btn_weg.setObjectName("zweit")
        self.btn_weg.setEnabled(False)
        self.meldung = QLabel("")
        self.meldung.setWordWrap(True)
        self.meldung.setObjectName("fehlertext")
        self.meldung.setVisible(False)
        self.leer_label = QLabel("Noch keine Pflanzen.\nHier sammelst du, was du anbauen möchtest.")
        self.leer_label.setWordWrap(True)
        self.leer_label.setObjectName("leise")
        self.saison_titel = QLabel("")
        self.saison_titel.setObjectName("titel")
        self.saison_titel.setWordWrap(True)
        self.saison_titel.setVisible(False)
        self.legende = QLabel("")
        self.legende.setWordWrap(True)
        self.legende.setObjectName("leise")
        self._legende_liste = ("✓ steht in der Tabelle   ✓✓ steht in jeder Saison\n"
                         "Klick auf eine Pflanze markiert sie in der Tabelle, nochmal klicken hebt die Markierung auf.")
        self.legende.setText(self._legende_liste)

        self.baum = QTreeWidget()
        self.baum.setColumnCount(3)
        self.baum.setHeaderLabels(["Pflanze", "", "Anzahl"])
        self.baum.setRootIsDecorated(True)
        self.baum.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.baum.setColumnWidth(0, 150)
        self.baum.setColumnWidth(1, 36)

        self.eingabe = QWidget()
        eingabe = QHBoxLayout(self.eingabe)
        eingabe.setContentsMargins(0, 0, 0, 0)
        eingabe.addWidget(self.auswahl, 1)
        eingabe.addWidget(self.btn_hinzu)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addWidget(self.saison_titel)
        layout.addWidget(self.eingabe)
        layout.addWidget(self.btn_uebernehmen)
        layout.addWidget(self.meldung)
        layout.addWidget(self.baum, 1)
        layout.addWidget(self.leer_label)
        layout.addWidget(self.btn_weg)
        layout.addWidget(self.legende)

        self.btn_hinzu.clicked.connect(self._hinzufuegen)
        self.auswahl.lineEdit().returnPressed.connect(self._hinzufuegen)
        self.btn_weg.clicked.connect(self._entfernen)
        self.btn_uebernehmen.clicked.connect(self.uebernehmen_gewuenscht)
        self.baum.itemClicked.connect(self._angeklickt)
        self.baum.itemSelectionChanged.connect(lambda: self.btn_weg.setEnabled(self.markierte_pflanze() is not None))
        self.baum.customContextMenuRequested.connect(self._kontextmenue)

    # --- Eingaben ------------------------------------------------------------
    def _hinzufuegen(self) -> None:
        self.hinzufuegen_gewuenscht.emit(self.auswahl.currentText())

    def _entfernen(self) -> None:
        name = self.markierte_pflanze()
        if name:
            self.entfernen_gewuenscht.emit(name)

    def _angeklickt(self, item: QTreeWidgetItem, _spalte: int) -> None:
        name = item.data(0, ROLLE_NAME)
        if name:
            self.pflanze_angeklickt.emit(name)

    def keyPressEvent(self, event) -> None:
        if self._saisonmodus:
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Delete and self.baum.hasFocus():
            self._entfernen()
            return
        super().keyPressEvent(event)

    def _kontextmenue(self, position) -> None:
        if self._saisonmodus:
            return
        item = self.baum.itemAt(position)
        if item is not None:
            self.baum.setCurrentItem(item)
        menue = QMenu(self)
        aktion = menue.addAction("Aus der Liste entfernen", self._entfernen)
        aktion.setEnabled(self.markierte_pflanze() is not None)
        menue.exec(self.baum.viewport().mapToGlobal(position))

    def markierte_pflanze(self) -> str | None:
        item = self.baum.currentItem()
        if item is None or not item.isSelected():
            return None
        return item.data(0, ROLLE_NAME)

    # --- Anzeige -------------------------------------------------------------
    def setze_saisonmodus(self, an: bool) -> None:
        """True: Pflanzen der Saison mit Mengen (zeige_saison). False: Wunschliste (zeige)."""
        if an == self._saisonmodus:
            return
        self._saisonmodus = an
        self.zeige_meldung("")
        self.baum.clear()
        self.baum.setHeaderLabels(["Pflanze", "", "Menge" if an else "Anzahl"])
        self.baum.setColumnHidden(1, an)
        self.saison_titel.setVisible(an)
        for widget in (self.eingabe, self.btn_uebernehmen, self.btn_weg):
            widget.setVisible(not an)
        self.leer_label.setText("In dieser Saison ist noch nichts geplant." if an
                                else "Noch keine Pflanzen.\nHier sammelst du, was du anbauen möchtest.")
        self.legende.setText("Mengen aller Beete zusammen. Klick auf eine Pflanze zeigt ihre Beete und markiert sie in "
                             "der Saisonplanung, nochmal klicken hebt die Markierung auf." if an else self._legende_liste)

    def zeige_saison(self, titel: str, summen: list[PflanzenSumme], hervorgehoben: str | None) -> None:
        """Alle Pflanzen einer Saison mit der Menge aller Beete. Die hervorgehobene ist aufgeklappt."""
        self.saison_titel.setText(titel)
        self.baum.clear()
        for summe in summen:
            item = QTreeWidgetItem([summe.name, "", summe.text])
            item.setData(0, ROLLE_NAME, summe.name)
            item.setToolTip(2, summe.text + ("\n? Für mindestens ein Beet fehlen Angaben" if summe.unvollstaendig else ""))
            for beet, menge in summe.beete:
                kind = QTreeWidgetItem([beet, "", menge])
                kind.setData(0, ROLLE_NAME, summe.name)
                kind.setToolTip(2, menge)
                item.addChild(kind)
            self.baum.addTopLevelItem(item)
            if hervorgehoben and summe.name.casefold() == hervorgehoben.casefold():
                for spalte in range(3):
                    item.setBackground(spalte, QBrush(farbe(FARBE_HERVORHEBUNG)))
                item.setExpanded(True)
        self.leer_label.setVisible(not summen)
        self.baum.setVisible(bool(summen))

    def zeige_meldung(self, text: str) -> None:
        self.meldung.setText(text)
        self.meldung.setVisible(bool(text))

    def eingabe_leeren(self) -> None:
        self.auswahl.setEditText("")

    def zeige(self, eintraege: list[tuple[str, Vorkommen, int]], saison_titel: Callable[[int], str],
              hervorgehoben: str | None) -> None:
        """eintraege: (Name, Vorkommen, Status). Aufgeklappte Pflanzen bleiben aufgeklappt."""
        offen = {self.baum.topLevelItem(i).data(0, ROLLE_NAME)
                 for i in range(self.baum.topLevelItemCount()) if self.baum.topLevelItem(i).isExpanded()}
        markiert = self.markierte_pflanze()
        self.baum.clear()
        for name, vorkommen, status in eintraege:
            item = QTreeWidgetItem([name, HAKEN.get(status, ""), str(vorkommen.anzahl) if vorkommen.anzahl else ""])
            item.setData(0, ROLLE_NAME, name)
            item.setToolTip(0, "Nicht in der Fruchtfolgetabelle" if status == 0
                            else f"{vorkommen.anzahl}x in der Tabelle, in {len(vorkommen.saisons)} Saison(s)")
            if status in FARBE_HAKEN:
                item.setForeground(1, QBrush(farbe(FARBE_HAKEN[status])))
                schrift = QFont(item.font(1))
                schrift.setBold(True)
                item.setFont(1, schrift)
            if hervorgehoben and name.casefold() == hervorgehoben.casefold():
                for spalte in range(3):
                    item.setBackground(spalte, QBrush(farbe(FARBE_HERVORHEBUNG)))
            for saison in sorted(vorkommen.saisons):
                kind = QTreeWidgetItem([f"{saison_titel(saison)}: {', '.join(vorkommen.saisons[saison])}", "", ""])
                kind.setData(0, ROLLE_NAME, name)  # Klick auf eine Saison schaltet dieselbe Pflanze
                item.addChild(kind)
            self.baum.addTopLevelItem(item)
            item.setExpanded(name in offen)
            if name == markiert:
                self.baum.setCurrentItem(item)
        self.leer_label.setVisible(not eintraege)
        self.baum.setVisible(bool(eintraege))
