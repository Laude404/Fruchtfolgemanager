"""Leiste der Tabellenblätter unter der Fruchtfolgetabelle (wie die Blätter in Excel).

Nur Darstellung und Eingabe; Wechseln, Anlegen, Umbenennen und Löschen macht der BlaetterController.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QTabBar, QWidget


class TabellenblaetterView(QWidget):
    gewechselt = pyqtSignal(int)      # Index des gewählten Blatts
    neu_gewuenscht = pyqtSignal()
    umbenennen_gewuenscht = pyqtSignal(int)
    kopieren_gewuenscht = pyqtSignal(int)
    loeschen_gewuenscht = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.leiste = QTabBar()
        self.leiste.setObjectName("blatt_leiste")
        self.leiste.setShape(QTabBar.Shape.RoundedSouth)
        self.leiste.setExpanding(False)
        self.leiste.setDrawBase(False)
        self.leiste.setToolTip("Tabellenblätter: verschiedene Fruchtfolgetabellen im selben Projekt.\n"
                               "Doppelklick: umbenennen. Rechtsklick: umbenennen, kopieren, löschen.")
        self.btn_neu = QPushButton("+")
        self.btn_neu.setObjectName("blatt_neu")
        self.btn_neu.setToolTip("Neues, leeres Tabellenblatt")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.leiste)
        layout.addWidget(self.btn_neu)
        layout.addStretch()

        self.leiste.currentChanged.connect(self.gewechselt)
        self.leiste.tabBarDoubleClicked.connect(lambda i: self.umbenennen_gewuenscht.emit(i) if i >= 0 else None)
        self.btn_neu.clicked.connect(self.neu_gewuenscht)
        self.leiste.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.leiste.customContextMenuRequested.connect(self._kontextmenue)

    def zeige(self, namen: list[str], aktiv: int) -> None:
        """Alle Blätter anzeigen, aktiv ist markiert (ohne gewechselt zu melden)."""
        self.leiste.blockSignals(True)
        while self.leiste.count():
            self.leiste.removeTab(0)
        for name in namen:
            self.leiste.addTab(name)
        self.leiste.setCurrentIndex(aktiv)
        self.leiste.blockSignals(False)

    def _kontextmenue(self, position) -> None:
        index = self.leiste.tabAt(position)
        if index < 0:
            return
        menue = QMenu(self)
        menue.addAction("Umbenennen …", lambda: self.umbenennen_gewuenscht.emit(index))
        menue.addAction("Kopieren", lambda: self.kopieren_gewuenscht.emit(index))
        loeschen = menue.addAction("Löschen …", lambda: self.loeschen_gewuenscht.emit(index))
        loeschen.setEnabled(self.leiste.count() > 1)
        menue.exec(self.leiste.mapToGlobal(position))
