from __future__ import annotations

from PyQt6.QtCore import QSettings, Qt, QTimer
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QDockWidget,
    QMainWindow,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from Controller.arbeitstabelle_controller import ArbeitstabelleController
from Controller.aussaat_controller import AussaatController
from Controller.auswertung_controller import AuswertungController
from Controller.blaetter_controller import BlaetterController
from Controller.daten_controller import DatenController
from Controller.hilfe_controller import HilfeController
from Controller.kulturen_controller import KulturenController
from Controller.mischfrucht_controller import MischfruchtController
from Controller.pflanzenliste_controller import PflanzenlisteController
from Controller.projekt_controller import ProjektController
from Controller.regeln_controller import RegelnController
from Controller.saisonplanung_controller import SaisonplanungController
from Controller.tabellen_controller import FruchtfolgeTabellenController
from Controller.todo_controller import TodoController
from Controller.tutorial_controller import TutorialController
from models import tutorial
from models.pflanzendaten import Pflanzendaten
from Views import theme
from Views.bausteine import Karte, KlappKarte, schatten_aktualisieren, scrollbar

BREITE_EINSTELLUNGEN = 260


def _seite(*widgets: QWidget) -> QWidget:
    """Inhalt eines Haupt-Tabs mit Außenabstand, damit die Cards Luft haben."""
    seite = QWidget()
    layout = QVBoxLayout(seite)
    layout.setContentsMargins(theme.ABSTAND_KLEIN, theme.ABSTAND_MITTEL, theme.ABSTAND_KLEIN, 0)
    layout.setSpacing(0)
    for widget in widgets:
        layout.addWidget(widget)
    return seite


class Hauptfenster(QMainWindow):
    def __init__(self, daten: Pflanzendaten, db_pfad: str, nutzermodus: bool):
        super().__init__()
        self.resize(1400, 850)
        self.themes = theme.verwaltung()

        self.tabelle_controller = FruchtfolgeTabellenController(daten, self)
        self.blaetter_controller = BlaetterController(self.tabelle_controller, self)
        self.pflanzenliste_controller = PflanzenlisteController(
            daten, self, verwendet_in=self.blaetter_controller.beete_mit_pflanze,  # alle Tabellenblätter
            nach_aenderung=self._pflanzendaten_geaendert,
        )
        self.kulturen_controller = KulturenController(daten, self.tabelle_controller)
        self.mischfrucht_controller = MischfruchtController(daten, self.tabelle_controller)
        self.aussaat_controller = AussaatController(daten, self.tabelle_controller, self.kulturen_controller)
        self.saisonplanung_controller = SaisonplanungController(daten, self.blaetter_controller, self)
        self.todo_controller = TodoController(daten, self.tabelle_controller, self.saisonplanung_controller)
        self.arbeitstabelle_controller = ArbeitstabelleController(daten, self.blaetter_controller,
                                                                  self.saisonplanung_controller, self)
        self.regeln_controller = RegelnController(daten)
        self.tabelle_controller.view.regel_gewuenscht.connect(self._regel_zeigen)
        self.auswertung_controller = AuswertungController(self.tabelle_controller, self.blaetter_controller)
        self.tabelle_controller.view.humus_gewuenscht.connect(self._humus_zeigen)
        self.daten_controller = DatenController(
            daten, db_pfad, nutzermodus, self, self.pflanzenliste_controller, self.tabelle_controller
        )

        # --- Tab Fruchtfolgetabelle: Tabelle und Aussaattabelle als Cards, Einstellungen rechts ---
        tabelle_inhalt = QWidget()
        spalte = QVBoxLayout(tabelle_inhalt)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(theme.ABSTAND_MITTEL)
        spalte.addWidget(self.tabelle_controller.view, 1)
        spalte.addWidget(self.blaetter_controller.view)  # Tabellenblätter direkt unter der Tabelle
        tabelle_karte = Karte(tabelle_inhalt)
        # Aussaattabelle (sichtbar mit "Mehrere Kulturen pro Saison")
        self.aussaat_karte = Karte(self.aussaat_controller.view)
        self.aussaat_karte.setVisible(self.tabelle_controller.view.ist_komplex())
        self.tabelle_controller.view.komplex_umgeschaltet.connect(self.aussaat_karte.setVisible)

        links = QSplitter(Qt.Orientation.Vertical)
        links.addWidget(tabelle_karte)
        links.addWidget(self.aussaat_karte)
        links.setStretchFactor(0, 3)
        links.setStretchFactor(1, 2)
        links.setChildrenCollapsible(False)
        fruchtfolge = self._mit_seitenkarte(links, self.tabelle_controller.view.einstellungen, "Einstellungen")
        self.tabelle_seite = fruchtfolge
        saisonplanung = self._saisonplanung_seite()
        pflanzenliste = self._mit_seitenkarte(Karte(self.pflanzenliste_controller.view),
                                              self.pflanzenliste_controller.view.filter, "Filter")

        regeln = self._mit_seitenkarte(Karte(self.regeln_controller.view), self.regeln_controller.view.filter, "Suche")

        auswertung = self._mit_seitenkarte(self.auswertung_controller.view, self.auswertung_controller.view.erklaerung,
                                           "Bewertung")

        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.tabBar().setDrawBase(False)  # die Linie zieht die Menüleiste über die ganze Breite (style.qss)
        tabs.addTab(_seite(fruchtfolge), "Fruchtfolgetabelle")
        tabs.addTab(_seite(saisonplanung), "Saisonplanung")
        self._seite_auswertung = _seite(auswertung)
        tabs.addTab(self._seite_auswertung, "Auswertung")
        tabs.addTab(_seite(pflanzenliste), "Pflanzenliste")
        self._seite_regeln = _seite(regeln)
        tabs.addTab(self._seite_regeln, "Regeln")
        # Beim Öffnen neu berechnen: Fruchtfolgetabelle oder Pflanzendaten können sich geändert haben.
        self._seite_saisonplanung = tabs.widget(1)
        tabs.currentChanged.connect(
            lambda i: (self.saisonplanung_controller.aktualisieren(), self._planung_hoehen_setzen())
            if tabs.widget(i) is self._seite_saisonplanung
            else self.regeln_controller.aktualisieren() if tabs.widget(i) is self._seite_regeln
            else self.auswertung_controller.aktualisieren() if tabs.widget(i) is self._seite_auswertung else None)
        # Das Pflanzen-ToDo zeigt dort die Pflanzen der Saison mit Mengen statt der Wunschliste
        tabs.currentChanged.connect(
            lambda i: self.todo_controller.setze_saisonmodus(tabs.widget(i) is self._seite_saisonplanung))
        self.tabs = tabs

        # Pflanzen-ToDo als Seitenpanel neben der Tabelle (verschiebbar, über "Ansicht" ein- und ausblendbar)
        dock = QDockWidget("Pflanzen-ToDo", self)
        todo_karte = Karte(self.todo_controller.view)
        dock.setWidget(todo_karte)
        dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        dock.setMinimumWidth(280)
        # Nur links oder rechts andocken, nicht als eigenes Fenster lösen
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        self.todo_dock = dock

        # Tutorial als Leiste unter den Tabs
        self.tutorial_controller = TutorialController(
            daten, self.tabelle_controller, self.todo_controller,
            {tutorial.TODO: todo_karte.rahmen, tutorial.TABELLE: tabelle_karte.rahmen,
             tutorial.EINSTELLUNGEN: fruchtfolge.widget(1).rahmen},
            self._tutorial_bereich_zeigen)
        mitte = QWidget()
        spalte = QVBoxLayout(mitte)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(0)
        spalte.addWidget(tabs, 1)
        spalte.addWidget(self.tutorial_controller.view)
        self.setCentralWidget(mitte)

        # --- Menüs ---------------------------------------------------------------------
        zuruecksetzen = QAction("Pflanzenliste auf Standard zurücksetzen …", self)
        zuruecksetzen.setEnabled(nutzermodus)
        zuruecksetzen.setToolTip(f"Datenbank: {db_pfad}")
        zuruecksetzen.triggered.connect(self.daten_controller.zuruecksetzen)
        modus = "" if nutzermodus else " (Entwicklung, Vorlage-DB)"
        self.projekt_controller = ProjektController(self, self.blaetter_controller, self.saisonplanung_controller,
                                                    self.todo_controller, self.arbeitstabelle_controller, modus)
        pc = self.projekt_controller
        pc.nach_beispiel = self.tutorial_controller.ausblenden
        self.tutorial_controller.view.beispiel.connect(pc.beispiel_oeffnen)
        datei = self.menuBar().addMenu("Datei")
        datei.addAction(pc.aktion_neu)
        datei.addAction(pc.aktion_oeffnen)
        datei.addMenu(pc.menue_zuletzt)
        datei.addAction(pc.aktion_beispiel)
        datei.addSeparator()
        datei.addAction(pc.aktion_speichern)
        datei.addAction(pc.aktion_speichern_unter)
        datei.addSeparator()
        pdf = QAction("Saisonplanung als PDF …", self)
        pdf.triggered.connect(lambda _=False: self.saisonplanung_controller.pdf_speichern())
        datei.addAction(pdf)
        datei.addSeparator()
        datei.addAction(zuruecksetzen)
        datei.addSeparator()
        beenden = QAction("Beenden", self)
        beenden.setShortcut(QKeySequence(QKeySequence.StandardKey.Quit))
        beenden.triggered.connect(lambda _=False: self.close())
        datei.addAction(beenden)
        ansicht = self.menuBar().addMenu("Ansicht")
        ansicht.addAction(dock.toggleViewAction())
        self.kalender_aktion = QAction("Arbeitskalender", self, checkable=True)
        self.kalender_aktion.setChecked(self.kalender_karte.ist_offen())
        self.kalender_aktion.toggled.connect(self.kalender_karte.setze_offen)
        self.kalender_karte.umgeschaltet.connect(self.kalender_aktion.setChecked)
        ansicht.addAction(self.kalender_aktion)
        ansicht.addSeparator()
        self.dunkel_aktion = QAction("Dunkler Modus", self, checkable=True)
        self.dunkel_aktion.setChecked(self.themes.dunkel)
        self.dunkel_aktion.toggled.connect(lambda an: self.themes.setzen(dunkel=an))
        ansicht.addAction(self.dunkel_aktion)
        hilfe = self.menuBar().addMenu("Hilfe")
        self.hilfe_controller = HilfeController(self, self.tutorial_controller.starten)
        self.hilfe_controller.menue_fuellen(hilfe)

        # Umschalter Hell/Dunkel am rechten Rand der Menüleiste
        self.theme_knopf = QToolButton()
        self.theme_knopf.setObjectName("theme_schalter")
        self.theme_knopf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_knopf.setMinimumWidth(96)  # Text wechselt zwischen „Hell“ und „Dunkel“
        self.theme_knopf.clicked.connect(lambda: self.themes.setzen(dunkel=not self.themes.dunkel))
        self.menuBar().setCornerWidget(self.theme_knopf, Qt.Corner.TopRightCorner)
        self.statusBar().showMessage(f"Datenbank: {db_pfad}")

        self.themes.geaendert.connect(self._theme_geaendert)
        self._knopf_beschriften()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_planung_splitter"):  # Einstellungs-Card bleibt neben dem Kalender
            QTimer.singleShot(0, lambda: self._splitter_angleichen(*self._planung_splitter))

    def closeEvent(self, event) -> None:
        """Beim Beenden nach ungespeicherten Änderungen fragen."""
        if self.projekt_controller.schliessen_erlaubt():
            event.accept()
        else:
            event.ignore()

    def _saisonplanung_seite(self) -> QSplitter:
        """Saisonplanung oben, darunter der Arbeitskalender (wie die Aussaattabelle unter der
        Fruchtfolgetabelle). Rechts daneben je eine Card: Filter der Saisonplanung und Einstellungen des
        Arbeitskalenders, untereinander und jeweils scrollbar. Der Arbeitskalender lässt sich zuklappen."""
        atv = self.arbeitstabelle_controller.view
        self.kalender_karte = KlappKarte(atv, "Arbeitskalender")
        links = QSplitter(Qt.Orientation.Vertical)
        links.addWidget(Karte(self.saisonplanung_controller.view))
        links.addWidget(self.kalender_karte)
        rechts = QSplitter(Qt.Orientation.Vertical)
        rechts.addWidget(Karte(scrollbar(self.saisonplanung_controller.view.filter), titel="Filter"))
        self.kalender_einstellungen = Karte(scrollbar(atv.einstellungen), titel="Arbeitskalender")
        rechts.addWidget(self.kalender_einstellungen)
        for splitter in (links, rechts):
            splitter.setStretchFactor(0, 1)
            splitter.setStretchFactor(1, 1)
            splitter.setChildrenCollapsible(False)
        self._planung_splitter = (links, rechts)
        # Beide Seiten teilen sich die Höhe gleich: Die Einstellungs-Card steht neben dem Kalender.
        links.splitterMoved.connect(lambda *_: self._splitter_angleichen(links, rechts))
        rechts.splitterMoved.connect(lambda *_: self._splitter_angleichen(rechts, links))
        self.kalender_karte.umgeschaltet.connect(self._arbeitskalender_umgeschaltet)
        einstellungen = QSettings("FruchtfolgeManager", "FruchtfolgeManager")
        offen = einstellungen.value("ansicht/arbeitskalender", True, type=bool)
        if not offen:
            self.kalender_karte.setze_offen(False)
        return self._mit_seitenkarte(links, rechts)

    def _planung_hoehen_setzen(self) -> None:
        """Beim ersten Öffnen des Tabs halbe-halbe (vorher hat der Splitter noch keine echte Höhe), danach
        nur die rechte Seite an die linke angleichen."""
        links, rechts = self._planung_splitter
        if not getattr(self, "_planung_hoehen_gesetzt", False) and self.kalender_karte.ist_offen():
            hoehe = sum(links.sizes())
            if hoehe > 0:
                links.setSizes([hoehe // 2, hoehe - hoehe // 2])
                self._planung_hoehen_gesetzt = True
        self._splitter_angleichen(links, rechts)

    def _splitter_angleichen(self, quelle: QSplitter, ziel: QSplitter) -> None:
        if self.kalender_karte.ist_offen() and ziel.sizes() != quelle.sizes():
            ziel.blockSignals(True)
            ziel.setSizes(quelle.sizes())
            ziel.blockSignals(False)

    def _arbeitskalender_umgeschaltet(self, offen: bool) -> None:
        links, rechts = self._planung_splitter
        self.kalender_einstellungen.setVisible(offen)
        QSettings("FruchtfolgeManager", "FruchtfolgeManager").setValue("ansicht/arbeitskalender", offen)
        if offen:
            # wieder halbe-halbe (die Höhen von vorher passen nach dem Zuklappen nicht mehr)
            hoehe = sum(links.sizes())
            links.setSizes([hoehe // 2, hoehe - hoehe // 2])
            self._splitter_angleichen(links, rechts)

    def _mit_seitenkarte(self, inhalt: QWidget, seite: QWidget, titel: str = "") -> QSplitter:
        """Inhalt links, rechts eine schmale Card (Einstellungen bzw. Filter), in allen Tabs gleich. Ohne
        Titel ist ``seite`` schon fertig (z. B. mehrere Cards untereinander)."""
        karte = Karte(scrollbar(seite), titel=titel) if titel else seite
        karte.setMinimumWidth(220)
        karte.setMaximumWidth(360)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(inhalt)
        splitter.addWidget(karte)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([self.width() - BREITE_EINSTELLUNGEN, BREITE_EINSTELLUNGEN])
        splitter.setCollapsible(0, False)  # die rechte Card lässt sich ganz zuklappen, der Inhalt nicht
        return splitter

    # --- Hell und Dunkel ------------------------------------------------------------------------
    def _knopf_beschriften(self) -> None:
        dunkel = self.themes.dunkel
        self.theme_knopf.setText("☀  Hell" if dunkel else "☾  Dunkel")
        self.theme_knopf.setToolTip("Zum hellen Modus wechseln" if dunkel else "Zum dunklen Modus wechseln")
        self.theme_knopf.adjustSize()
        self.dunkel_aktion.blockSignals(True)
        self.dunkel_aktion.setChecked(dunkel)
        self.dunkel_aktion.blockSignals(False)

    def _tutorial_bereich_zeigen(self, bereich: str) -> None:
        """Holt nach vorn, was der Schritt des Tutorials braucht (auch wenn es ausgeblendet war)."""
        self.tabs.setCurrentIndex(0)
        self.todo_dock.show()  # die Haken im Pflanzen-ToDo braucht jeder Schritt
        if bereich == tutorial.EINSTELLUNGEN:
            splitter = self.tabelle_seite
            if splitter.sizes()[1] == 0:  # Card ganz zugeklappt
                splitter.setSizes([sum(splitter.sizes()) - BREITE_EINSTELLUNGEN, BREITE_EINSTELLUNGEN])

    def _humus_zeigen(self, zeile: int) -> None:
        """Humus-Bewertung in der Fruchtfolgetabelle angeklickt: das Beet in der Auswertung zeigen."""
        self.tabs.setCurrentWidget(self._seite_auswertung)
        self.auswertung_controller.beet_zeigen(zeile)

    def _regel_zeigen(self, schluessel: str) -> None:
        """„Warum?“ in der Fruchtfolgetabelle: Reiter „Regeln“ öffnen und die Regel hervorheben."""
        self.tabs.setCurrentWidget(self._seite_regeln)
        self.regeln_controller.view.zeige_regel(schluessel)

    def _theme_geaendert(self) -> None:
        """Neue Farben: Schatten der Cards und alle selbst gefärbten Zellen neu setzen."""
        self._knopf_beschriften()
        schatten_aktualisieren()
        self.tabelle_controller.view.farben_auffrischen()
        self.tabelle_controller.alle_zeilen_pruefen()
        self.tabelle_controller.saisons_pruefen()
        self.aussaat_controller.aktualisieren()
        self.pflanzenliste_controller.aktualisieren()
        self.regeln_controller.aktualisieren()
        self.auswertung_controller.aktualisieren()
        self.todo_controller.aktualisieren()
        if self.tabs.currentWidget() is self._seite_saisonplanung:
            self.saisonplanung_controller.aktualisieren()

    def _pflanzendaten_geaendert(self) -> None:
        """Geänderte Kultur- oder Anbaudaten: Prüfung der Fruchtfolgetabelle und Aussaattabelle neu."""
        self.tabelle_controller.alle_zeilen_pruefen()
        self.aussaat_controller.aktualisieren()
