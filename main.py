import argparse
import ctypes
import sqlite3
import sys
import os
from PyQt6.QtWidgets import QApplication, QMessageBox
from Controller.hilfe_controller import fehler_abfangen
from Views.hauptfenster_view import Hauptfenster
from PyQt6.QtCore import QStandardPaths
from PyQt6.QtGui import QFontDatabase, QFont, QIcon
from models.datenablage import nutzer_db_pfad, vorlage_pfad
from models.fehlerbericht import Protokoll
from models.pflanzenabgleich import vorlage_abgleichen
from models.pflanzendaten import Pflanzendaten
from Views import theme
import utils

SCHRIFT = os.path.join("style", "fonts", "Inter.ttf")


def schrift_laden() -> str | None:
    """Mitgelieferte Schrift laden. Gibt ihren Namen zurück, None: Die App nimmt die Systemschrift."""
    familien = QFontDatabase.applicationFontFamilies(
        QFontDatabase.addApplicationFont(utils.resource_path(SCHRIFT)))
    return familien[0] if familien else None


def app_logo_setzen(app: QApplication) -> None:
    """Logo für Titelleiste, Taskleiste und alle Dialoge."""
    if sys.platform == "win32" and not utils.als_store_paket():
        # Ohne eigene Kennung zeigt die Taskleiste beim Start mit python.exe das Python-Logo.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Laude404.Fruchtfolgemanager")
    app.setWindowIcon(QIcon(utils.resource_path(os.path.join("style", "icons", "Fruchtfolgemanager.ico"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FruchtfolgeManager")
    parser.add_argument("projekt", nargs="?", help="Projektdatei (.ffm) öffnen, zum Beispiel per Doppelklick")
    parser.add_argument("--nutzermodus", action="store_true",
                        help="Wie die fertige App: mit einer Kopie der Datenbank im Benutzerordner arbeiten")
    parser.add_argument("--datenordner", help="Ordner der Nutzerkopie (nur mit --nutzermodus), zum Beispiel ein Testordner")
    args, qt_args = parser.parse_known_args()

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("FruchtfolgeManager")
    app_logo_setzen(app)

    # Fehler aufzeichnen (Hilfe → Fehler melden), so früh wie möglich
    ordner = args.datenordner or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    protokoll = Protokoll(os.path.join(ordner, "Protokoll"))
    main_window = None
    fehler_abfangen(protokoll, lambda: main_window)

    schrift = schrift_laden()
    if schrift:
        app.setFont(QFont(schrift))

    # Aussehen: Fusion-Stil (folgt den Theme-Farben auch unter Windows im dunklen Systemdesign),
    # Farben und Stylesheet aus Views/theme.py
    app.setStyle("Fusion")
    theme.verwaltung().anwenden()

    # Fertige Datei (PyInstaller) arbeitet immer mit der Nutzerkopie, die Entwicklung direkt mit der Vorlage.
    nutzermodus = args.nutzermodus or bool(getattr(sys, "frozen", False))
    meldung = ""
    if nutzermodus:
        db_pfad = nutzer_db_pfad(ordner)
        try:
            meldung = vorlage_abgleichen(db_pfad).meldung()  # neue und korrigierte Pflanzendaten übernehmen
        except (OSError, sqlite3.Error) as fehler:
            meldung = ("Die neuen Pflanzendaten konnten nicht übernommen werden. Deine bisherige Pflanzenliste "
                       f"ist unverändert, die App versucht es beim nächsten Start wieder.\n\n{fehler}")
    else:
        db_pfad = vorlage_pfad()

    main_window = Hauptfenster(Pflanzendaten(db_pfad), db_pfad, nutzermodus)
    main_window.hilfe_controller.protokoll = protokoll
    main_window.show()
    if meldung:
        QMessageBox.information(main_window, "Pflanzendaten", meldung)

    main_window.hilfe_controller.absturz_anbieten()
    if args.projekt:
        main_window.projekt_controller.oeffnen(os.path.abspath(args.projekt))
    else:
        main_window.tutorial_controller.beim_ersten_start()

    ergebnis = app.exec()
    protokoll.beenden()
    sys.exit(ergebnis)
