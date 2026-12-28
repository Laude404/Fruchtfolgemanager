"""Menü „Hilfe“ und Meldung unerwarteter Fehler.

Fehler im Programm laufen über fehler_abfangen(): Ohne eigenen sys.excepthook beendet PyQt6 die App bei jedem
Fehler in einem Klick. So bleibt sie offen, und der Nutzer kann speichern.
"""
from __future__ import annotations

import sys

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices
from PyQt6.QtWidgets import QApplication, QMessageBox

from models import app_info, fehlerbericht
from models.fehlerbericht import Protokoll
from Views.hilfe_view import FehlerDialog, UeberDialog


class HilfeController:
    def __init__(self, fenster, tutorial_starten):
        self.fenster = fenster
        self.protokoll: Protokoll | None = None  # setzt main.py
        self._gemeldet: set[str] = set()  # jeden Fehler nur einmal je Sitzung zeigen
        self._dialog_offen = False
        self.aktionen: list[QAction | None] = [  # None: Trennlinie
            self._aktion("Tutorial: Erste Schritte", tutorial_starten),
            self._aktion("Dokumentation", lambda: self.link_oeffnen(app_info.DOKUMENTATION)),
            None,
            self._aktion("Rückmeldung geben …", lambda: self.link_oeffnen(app_info.FRAGEBOGEN)),
            self._aktion("Fehler melden …", self.fehler_melden),
            None,
            self._aktion(f"Über {app_info.NAME}", self.ueber),
        ]

    def _aktion(self, text: str, ziel) -> QAction:
        aktion = QAction(text, self.fenster)
        aktion.triggered.connect(lambda _=False: ziel())
        return aktion

    def menue_fuellen(self, menue) -> None:
        for aktion in self.aktionen:
            menue.addSeparator() if aktion is None else menue.addAction(aktion)

    def link_oeffnen(self, adresse: str) -> None:
        if not QDesktopServices.openUrl(QUrl.fromEncoded(adresse.encode("ascii"))):
            QMessageBox.information(self.fenster, "Browser nicht gefunden",
                                    f"Die Seite ließ sich nicht öffnen. Die Adresse:\n{adresse}")

    def ueber(self) -> None:
        dialog = UeberDialog(self.fenster)
        dialog.link_geklickt.connect(self.link_oeffnen)
        dialog.exec()

    # --- Fehler ------------------------------------------------------------------
    def fehler_melden(self) -> None:
        letzter = self.protokoll.letzter if self.protokoll else ""
        self._dialog("Fehler melden",
                     "Hier steht der letzte Fehler, den die App aufgezeichnet hat." if letzter else
                     "Die App hat keinen Fehler aufgezeichnet. Du kannst trotzdem melden, was nicht stimmt.", letzter)

    def absturz_anbieten(self) -> None:
        """Beim Start: Hinweis, wenn die App beim letzten Mal abgestürzt ist."""
        if self.protokoll and self.protokoll.absturz_beim_letzten_mal:
            self.protokoll.absturz_beim_letzten_mal = False
            self._dialog("Die App ist beim letzten Mal abgestürzt",
                         "Das tut uns leid. Mit deinem Bericht lässt sich der Fehler finden.", self.protokoll.letzter)

    def fehler_zeigen(self, text: str) -> None:
        """Unerwarteter Fehler im laufenden Betrieb."""
        if text in self._gemeldet or self._dialog_offen:
            return
        self._gemeldet.add(text)
        self._dialog("Es ist ein Fehler aufgetreten",
                     "Die App läuft weiter. Speichere dein Projekt am besten unter einem neuen Namen und starte die "
                     "App neu.", text)

    def _dialog(self, titel: str, einleitung: str, fehler: str) -> None:
        dialog = FehlerDialog(titel, einleitung, fehlerbericht.bericht(fehler), self.fenster)
        dialog.formular_gewuenscht.connect(lambda: self.link_oeffnen(fehlerbericht.formular_adresse(fehler)))
        self._dialog_offen = True
        try:
            dialog.exec()
        finally:
            self._dialog_offen = False


def fehler_abfangen(protokoll: Protokoll, fenster_holen) -> None:
    """Unerwartete Fehler protokollieren und melden. fenster_holen: Hauptfenster oder None beim Start."""
    bekannt: set[str] = set()

    def haken(art, fehler, spur) -> None:
        if issubclass(art, KeyboardInterrupt):
            sys.__excepthook__(art, fehler, spur)
            return
        if sys.stderr is not None:  # fertige App ohne Konsole
            sys.__excepthook__(art, fehler, spur)
        kennung = f"{art.__name__}: {fehler}"
        if kennung in bekannt:  # z. B. Fehler beim Zeichnen: käme sonst bei jeder Mausbewegung
            return
        bekannt.add(kennung)
        text = protokoll.aufnehmen(art, fehler, spur)
        fenster = fenster_holen()
        if fenster is not None:
            # Erst nach dem laufenden Ereignis: Ein Fenster mitten im Zeichnen würde Qt stören.
            QTimer.singleShot(0, lambda: fenster.hilfe_controller.fehler_zeigen(text))
        elif QApplication.instance() is not None:
            QMessageBox.critical(None, app_info.NAME,
                                 f"Die App konnte nicht starten.\n\n{text.splitlines()[-1]}\n\n"
                                 f"Der ganze Bericht steht in:\n{protokoll.pfad}")

    sys.excepthook = haken
