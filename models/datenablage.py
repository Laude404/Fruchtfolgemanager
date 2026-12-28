"""Wo die Datenbank liegt (ohne Oberfläche).

Vorlage:  daten/pflanzenliste_vorlage.db, mitgeliefert, wird im Nutzermodus nie verändert.
Beispiel: daten/beispielprojekt.ffm, mitgeliefert, wird nur gelesen.
Nutzerkopie: pflanzenliste.db im Benutzerordner, entsteht beim ersten Start aus der Vorlage.

Entwicklung: Die App arbeitet direkt mit der Vorlage (deine eigene Datenbank).
Nutzermodus: Die App arbeitet mit der Nutzerkopie, wie die fertige Datei.

Stand der Vorlage: PRAGMA user_version. Ändern sich Pflanzendaten der Vorlage, wird die Zahl um 1 erhöht.
Neue und korrigierte Werte kommen beim Start in die Nutzerkopie (models/pflanzenabgleich.py).
"""
from __future__ import annotations

import os
import shutil

from utils import resource_path

VORLAGE = os.path.join("daten", "pflanzenliste_vorlage.db")
BEISPIELPROJEKT = os.path.join("daten", "beispielprojekt.ffm")
NUTZER_DB_NAME = "pflanzenliste.db"


def vorlage_pfad() -> str:
    return resource_path(VORLAGE)


def beispielprojekt_pfad() -> str:
    return resource_path(BEISPIELPROJEKT)


def nutzer_db_pfad(ordner: str) -> str:
    """Pfad der Nutzerkopie. Legt Ordner und Kopie beim ersten Aufruf an."""
    os.makedirs(ordner, exist_ok=True)
    ziel = os.path.join(ordner, NUTZER_DB_NAME)
    if not os.path.exists(ziel):
        shutil.copyfile(vorlage_pfad(), ziel)
    return ziel
