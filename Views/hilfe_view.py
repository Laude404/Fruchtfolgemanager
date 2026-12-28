"""Fenster des Hilfe-Menüs: „Fehler melden“ und „Über“."""
from __future__ import annotations

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

import utils
from models import app_info
from Views.bausteine import leise
from Views.theme import ABSTAND_GROSS, ABSTAND_MITTEL, farbe


class FehlerDialog(QDialog):
    """Zeigt den Bericht vollständig, bevor der Nutzer ihn selbst weitergibt."""

    formular_gewuenscht = pyqtSignal()

    def __init__(self, titel: str, einleitung: str, bericht: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Fehler melden")
        ueberschrift = QLabel(titel)
        ueberschrift.setObjectName("titel")
        text = QLabel(einleitung)
        text.setWordWrap(True)
        self.bericht = QPlainTextEdit(bericht)
        self.bericht.setObjectName("bericht")
        self.bericht.setReadOnly(True)
        self.btn_kopieren = QPushButton("Bericht kopieren")
        self.btn_kopieren.setObjectName("zweit")
        self.btn_kopieren.clicked.connect(self._kopieren)
        self.btn_formular = QPushButton("Formular öffnen")
        self.btn_formular.clicked.connect(lambda: self.formular_gewuenscht.emit())
        schliessen = QPushButton("Schließen")
        schliessen.setObjectName("zweit")
        schliessen.clicked.connect(self.reject)

        knoepfe = QHBoxLayout()
        knoepfe.setSpacing(ABSTAND_MITTEL)
        knoepfe.addWidget(self.btn_kopieren)
        knoepfe.addStretch()
        knoepfe.addWidget(schliessen)
        knoepfe.addWidget(self.btn_formular)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ABSTAND_GROSS, ABSTAND_GROSS, ABSTAND_GROSS, ABSTAND_GROSS)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addWidget(ueberschrift)
        layout.addWidget(text)
        layout.addWidget(self.bericht, 1)
        layout.addWidget(leise(
            "Die App sendet nichts von selbst. Das Formular öffnet sich im Browser, der Bericht ist dort schon "
            "eingetragen, ein langer Bericht gekürzt. Benutzername und Projektname sind entfernt. Lies ihn vor dem "
            "Absenden trotzdem kurz durch."))
        layout.addLayout(knoepfe)
        self.resize(600, 420)

    def _kopieren(self) -> None:
        QGuiApplication.clipboard().setText(self.bericht.toPlainText())
        self.btn_kopieren.setText("Kopiert ✓")


class UeberDialog(QDialog):
    link_geklickt = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Über {app_info.NAME}")
        logo = QLabel()
        logo.setPixmap(QIcon(utils.resource_path(os.path.join("style", "icons", "Fruchtfolgemanager.ico"))).pixmap(96, 96))
        name = QLabel(app_info.NAME)
        name.setObjectName("seitentitel")
        beschreibung = QLabel("Plant Fruchtfolgen für den Gemüseanbau, vom Beet bis zum Aussaattermin. Alle Termine, "
                              "Abstände und Mengen sind Richtwerte. Klima, Boden und Sorte verändern sie.")
        lizenz = QLabel("Freie Software unter der GNU General Public License, Version 3. "
                        "Sie wird ohne jede Gewährleistung bereitgestellt.")
        gruen = farbe("primaer").name()
        links = QLabel(" &nbsp;·&nbsp; ".join(
            f'<a style="color:{gruen}" href="{adresse}">{text}</a>' for text, adresse in (
                ("Webseite", app_info.WEBSEITE),
                ("Lizenzen", app_info.DOKUMENTATION + "lizenzen/"),
                ("Quellen der Pflanzendaten", app_info.DOKUMENTATION + "quellen/"))))
        links.linkActivated.connect(self.link_geklickt.emit)
        schliessen = QPushButton("Schließen")
        schliessen.clicked.connect(self.accept)

        spalte = QVBoxLayout()
        spalte.setSpacing(ABSTAND_MITTEL)
        spalte.addWidget(name)
        spalte.addWidget(leise(f"Version {app_info.VERSION}"))
        for label in (beschreibung, lizenz, links):
            label.setWordWrap(True)
            spalte.addWidget(label)
        spalte.addWidget(leise(app_info.COPYRIGHT))
        oben = QHBoxLayout()
        oben.setSpacing(ABSTAND_GROSS)
        oben.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        oben.addLayout(spalte, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ABSTAND_GROSS, ABSTAND_GROSS, ABSTAND_GROSS, ABSTAND_GROSS)
        layout.setSpacing(ABSTAND_GROSS)
        layout.addLayout(oben)
        layout.addWidget(schliessen, 0, Qt.AlignmentFlag.AlignRight)
        self.setMinimumWidth(480)
