"""Tutorial-Leiste unter den Tabs: aktueller Schritt, nächster Handgriff, Zurück und Weiter.

Sie steht im Layout und nicht über der Tabelle, damit sie beim Mitmachen nichts verdeckt.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from Views.bausteine import Karte, leise
from Views.theme import ABSTAND_GROSS, ABSTAND_KLEIN, ABSTAND_MITTEL


def stil_auffrischen(widget: QWidget) -> None:
    """Nach einer geänderten Eigenschaft gilt das Stylesheet erst nach dem Neusetzen."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class TutorialView(Karte):
    zurueck = pyqtSignal()
    weiter = pyqtSignal()
    beenden = pyqtSignal()
    beispiel = pyqtSignal()

    def __init__(self, parent=None):
        inhalt = QWidget()
        super().__init__(inhalt, parent=parent)
        self.nummer = leise("")
        self.ueberschrift = QLabel()
        self.ueberschrift.setObjectName("titel")
        self.text = QLabel()
        self.hinweis = QLabel()
        self.hinweis.setObjectName("tutorial_hinweis")
        for label in (self.ueberschrift, self.text, self.hinweis):
            label.setTextFormat(Qt.TextFormat.PlainText)  # Pflanzen- und Beetnamen kommen vom Nutzer
            label.setWordWrap(True)

        self.btn_zurueck = QPushButton("Zurück")
        self.btn_zurueck.setObjectName("zweit")
        self.btn_weiter = QPushButton("Weiter")
        self.btn_ende = QPushButton("Tutorial schließen")
        self.btn_ende.setObjectName("zweit")
        self.btn_ende.setToolTip("Du kannst es unter „Hilfe“ jederzeit wieder öffnen.")
        self.btn_beispiel = QPushButton("Lieber erst ein fertiges Beispiel ansehen?")
        self.btn_beispiel.setObjectName("link")
        self.btn_beispiel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_beispiel.clicked.connect(lambda: self.beispiel.emit())
        self.btn_zurueck.clicked.connect(lambda: self.zurueck.emit())
        self.btn_weiter.clicked.connect(lambda: self.weiter.emit())
        self.btn_ende.clicked.connect(lambda: self.beenden.emit())

        links = QVBoxLayout()
        links.setSpacing(ABSTAND_KLEIN)
        for label in (self.nummer, self.ueberschrift, self.text, self.hinweis):
            links.addWidget(label)
        links.addWidget(self.btn_beispiel, 0, Qt.AlignmentFlag.AlignLeft)
        links.addStretch()
        blaettern = QHBoxLayout()
        blaettern.setSpacing(ABSTAND_MITTEL)
        blaettern.addWidget(self.btn_zurueck)
        blaettern.addWidget(self.btn_weiter)
        rechts = QVBoxLayout()
        rechts.setSpacing(ABSTAND_MITTEL)
        rechts.addLayout(blaettern)
        rechts.addWidget(self.btn_ende)
        rechts.addStretch()
        zeile = QHBoxLayout(inhalt)
        zeile.setContentsMargins(ABSTAND_MITTEL, 0, 0, 0)
        zeile.setSpacing(ABSTAND_GROSS)
        zeile.addLayout(links, 1)
        zeile.addLayout(rechts)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

    def zeige(self, nummer: int, anzahl: int, titel: str, text: str, hinweis: str, erledigt: bool) -> None:
        """nummer ab 1. Erledigt: Haken vor dem Hinweis und „Weiter“ als grüner Knopf."""
        letzter = nummer == anzahl
        self.nummer.setText(f"Tutorial, Schritt {nummer} von {anzahl}")
        self.ueberschrift.setText(titel)
        self.text.setText(text)
        self.hinweis.setText(("✓  " if erledigt else "→  ") + hinweis)
        self.btn_beispiel.setVisible(nummer == 1)
        self.btn_zurueck.setVisible(nummer > 1)
        self.btn_weiter.setText("Fertig" if letzter else "Weiter")
        self.btn_ende.setVisible(not letzter)
        for widget, name in ((self.btn_weiter, "" if erledigt else "zweit"),
                             (self.hinweis, "tutorial_erledigt" if erledigt else "tutorial_hinweis")):
            if widget.objectName() != name:
                widget.setObjectName(name)
                stil_auffrischen(widget)
