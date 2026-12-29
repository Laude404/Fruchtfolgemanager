"""Verbindet das Regelwerk (models.regelwerk) mit dem Reiter „Regeln“."""
from __future__ import annotations

from models.pflanzendaten import Pflanzendaten
from models.regelwerk import regeln
from Views.regeln_view import RegelnView


class RegelnController:
    def __init__(self, daten: Pflanzendaten):
        self.daten = daten
        self.view = RegelnView()
        self.aktualisieren()

    def aktualisieren(self) -> None:
        """„Gilt für“ kann sich ändern: eigene Pflanzen, geänderte Kulturdaten."""
        self.view.zeige(regeln(self.daten))
