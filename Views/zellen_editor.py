"""Gemeinsame Teile der Editoren in einer Saison-Zelle der Fruchtfolgetabelle (nur Darstellung und Eingabe).

ZellenEditor:  Grundlage für den KulturenEditor (mehrere Kulturen pro Saison) und den
               MischfruchtEditor (Mischfrucht Vorschläge): Aufbau aus einem Zustand, Größe, Lage.
PflanzenSuche: Tippen in einem Pflanzen-Dropdown.
"""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QObject, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import QComboBox, QCompleter, QFrame

MIN_BREITE = 210  # auch die Breite der Saison-Spalten, solange die Zellen einen ZellenEditor haben
NICHT_GEFUNDEN = "– Eingabe nicht gefunden –"


class PflanzenSuche(QObject):
    """Tippen in einem Pflanzen-Dropdown: Unter der Eingabe stehen die Einträge der Auswahl, die den Text
    enthalten (Groß-/Kleinschreibung egal). Ohne Treffer steht dort nur NICHT_GEFUNDEN.

    Bewusst nicht QComboBox.setCompleter: Damit leert das Dropdown die Eingabe, wenn die gewählte Pflanze
    nicht in seiner Liste steht (so ließ sich eine unpassende erste Pflanze nicht wählen)."""
    gewaehlt = pyqtSignal(str)

    def __init__(self, combo: QComboBox):
        super().__init__(combo)
        self.quelle: list[str] = []
        combo.setCompleter(None)  # keine eingebaute Vervollständigung, nur diese Suche
        self._edit = combo.lineEdit()
        self._modell = QStandardItemModel(self)
        self._completer = QCompleter(self._modell, self)
        self._completer.setWidget(self._edit)
        self._completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._completer.setMaxVisibleItems(10)
        self._completer.activated[str].connect(self._gewaehlt)
        self._edit.textEdited.connect(self._suchen)
        self._edit.returnPressed.connect(self._enter)

    def treffer(self, text: str) -> list[str]:
        gesucht = text.strip().casefold()
        return [name for name in self.quelle if gesucht in name.casefold()]

    def alle_zeigen(self) -> None:
        """Liste aller Einträge unter dem leeren Eingabefeld, Tippen filtert sie."""
        self._suchen("", leer_zeigen=True)

    def _suchen(self, text: str, leer_zeigen: bool = False) -> None:
        self._modell.clear()
        if not text.strip() and not leer_zeigen:
            self._completer.popup().hide()
            return
        treffer = self.treffer(text)
        for name in treffer:
            self._modell.appendRow(QStandardItem(name))
        if not treffer:
            hinweis = QStandardItem(NICHT_GEFUNDEN)
            hinweis.setFlags(Qt.ItemFlag.NoItemFlags)  # nicht wählbar
            self._modell.appendRow(hinweis)
        self._completer.complete()

    def schliessen(self) -> None:
        self._completer.popup().hide()

    def _gewaehlt(self, name: str) -> None:
        if name in self.quelle:
            self._edit.setText(name)
            self.gewaehlt.emit(name)

    def _enter(self) -> None:
        """Enter übernimmt den Namen, wenn er genau passt oder nur ein Eintrag den Text enthält."""
        text = self._edit.text().strip()
        if not text:
            return
        treffer = [n for n in self.quelle if n.casefold() == text.casefold()] or self.treffer(text)
        if len(treffer) == 1:
            self._gewaehlt(treffer[0])
        else:
            self._suchen(text)


class ZellenEditor(QFrame):
    """Editor, der höher als seine Zelle sein darf (die Zeile wächst mit). abruf liefert den Zustand der Zelle,
    _neu_aufbauen (Unterklasse) zeigt ihn an."""
    groesse_geaendert = pyqtSignal()

    def __init__(self, abruf: Callable[[], object], parent=None):
        super().__init__(parent)
        self.setObjectName("kulturen_editor")
        self.setAutoFillBackground(True)
        self.setFrameShape(QFrame.Shape.Box)
        self._abruf = abruf
        self._zustand = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._neu_aufbauen)

    def aktualisieren(self) -> None:
        """Zustand neu holen. Beim ersten Mal sofort, danach verzögert: Die Meldung kommt oft aus
        einem Dropdown dieses Editors, das während seines eigenen Signals nicht umgebaut werden soll."""
        if self._zustand is None:
            self._neu_aufbauen()
        else:
            self._timer.start()

    def _neu_aufbauen(self) -> None:
        raise NotImplementedError

    # --- Größe und Lage ------------------------------------------------------
    def _hoehe_fuer(self, breite: int) -> int:
        """Nötige Höhe bei dieser Breite. Der Hinweistext bricht um und braucht dann mehr Zeilen;
        sizeHint() kennt die Breite nicht, damit wurde der Text unten abgeschnitten."""
        layout = self.layout()
        layout.activate()
        if layout.hasHeightForWidth():
            return max(layout.totalHeightForWidth(breite), self.minimumSizeHint().height())
        return self.sizeHint().height()

    def _groesse_anpassen(self) -> None:
        self.resize(self.width(), self._hoehe_fuer(self.width()))
        self.raise_()
        self.groesse_geaendert.emit()

    def platzieren(self, zelle: QRect) -> None:
        """Genau in die Zelle. Ist die Tabelle breiter als das Fenster, scrollt der Editor mit seiner Zelle
        und ragt mit ihr über den Rand (er wird nicht in den sichtbaren Bereich geschoben)."""
        alte_hoehe = self.height()
        self.setGeometry(QRect(zelle.topLeft(), QSize(zelle.width(), self._hoehe_fuer(zelle.width()))))
        if self.height() != alte_hoehe:
            self.groesse_geaendert.emit()
