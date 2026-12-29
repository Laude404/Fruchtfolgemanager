"""Editor einer Saison-Zelle bei "Mehrere Kulturen pro Saison" (nur Darstellung und Eingabe).

Öffnet sich in der Zelle der Fruchtfolgetabelle (Doppelklick oder Taste) und zeigt die Kulturen
untereinander, darunter "+ Kultur" und "− Kultur". Fertige Kulturen (Pflanze und Beetstart gewählt) stehen
als Text da, ein Klick öffnet sie wieder. Die beiden Dropdowns (Pflanze, Beetstart) gibt es immer nur für die
Kultur, die gerade gewählt wird.
Jede Auswahl wird sofort gemeldet; der Controller schreibt die Zelle, danach baut sich der Editor
aus dem neuen Zustand (ZellenZustand) wieder auf.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from typing import Callable

from PyQt6 import sip
from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from models.kulturdaten import MONATE
from Views.theme import farbe
from Views.zellen_editor import PflanzenSuche, ZellenEditor

KEIN_MONAT = 0  # Eintrag "–" im Monats-Dropdown


@dataclass
class Meldung:
    """Hinweis unter den Kulturen, mit Link „Warum?“ zum Reiter „Regeln“."""
    text: str
    regel: str = ""     # Schlüssel der Regel, leer = kein Link


@dataclass
class EditorKultur:
    """Eine Kultur im Zellen-Editor (vom Controller berechnet)."""
    name: str | None                     # None = leere Zelle, erste Pflanze noch nicht gewählt
    name_optionen: list[str] = field(default_factory=list)
    monat: int | None = None
    monat_optionen: list[int] = field(default_factory=list)
    monat_fest: bool = False             # Überwinterer aus dem Vorjahr: Monat nicht änderbar
    warnung: str = ""                    # Gründe "nicht empfohlen"
    meldungen: list[Meldung] = field(default_factory=list)  # stehen unter den Kulturen


@dataclass
class ZellenZustand:
    kulturen: list[EditorKultur]
    neue_optionen: list[str] = field(default_factory=list)  # Pflanzen für "+ Kultur"
    neue_hinweis: str = ""               # z. B. "Beetstart ab Jun"
    hinzufuegen: bool = False
    grund: str = ""                      # warum keine weitere Kultur möglich ist
    alle_namen: list[str] = field(default_factory=list)  # Suche der ersten Pflanze (alle Pflanzen)
    oben: list[str] = field(default_factory=list)   # stehen noch aus der Vorsaison (grau, nur Anzeige)
    unten: list[str] = field(default_factory=list)  # überwintern in die nächste Saison (grau, nur Anzeige)


def _fertig(kultur: EditorKultur) -> bool:
    """Pflanze und Beetstart stehen fest (oder es gibt keinen Monat zur Auswahl)."""
    return kultur.name is not None and bool(kultur.monat or kultur.monat_fest or not kultur.monat_optionen)


def _monat_text(kultur: EditorKultur) -> str:
    if not kultur.monat:
        return "Vorjahr" if kultur.monat_fest else ""
    return MONATE[kultur.monat - 1] + (" Vorjahr" if kultur.monat_fest else "")


class _Zeile:
    """Eine Kultur: fertig als Knopf mit Text, sonst als Pflanzen- und Beetstart-Dropdown."""

    def __init__(self, text: QPushButton, pflanze: QComboBox, monat: QComboBox, suche: PflanzenSuche):
        self.text = text
        self.pflanze = pflanze
        self.monat = monat
        self.suche = suche


class KulturenEditor(ZellenEditor):
    pflanze_gewaehlt = pyqtSignal(int, str)   # Kultur-Nr. (0 = erste), Pflanzenname
    monat_gewaehlt = pyqtSignal(int, int)     # Kultur-Nr., Monat 1-12 (0 = keiner)
    kultur_entfernen = pyqtSignal()           # letzte Kultur entfernen
    regel_gewuenscht = pyqtSignal(str)        # „Warum?“ angeklickt: Schlüssel der Regel
    warnungen_gewuenscht = pyqtSignal(QPoint)  # rotes Ausrufezeichen angeklickt: Stelle für die Liste (global)

    def __init__(self, abruf: Callable[[], ZellenZustand], parent=None):
        super().__init__(abruf, parent)
        self._zeilen: list[_Zeile] = []
        self._fokus_ziel = None   # Pflanzen-Dropdown der aktiven Kultur, sonst der Text der ersten
        self._neue_zeile = False  # "+ Kultur" gedrückt, Pflanze noch nicht gewählt
        self._geoeffnet: int | None = None  # fertige Kultur, die der Nutzer zum Ändern angeklickt hat
        self._anzahl = -1         # Anzahl Kulturen beim letzten Aufbau
        self._gemeldet: dict[int, str] = {}  # Kultur-Nr. -> zuletzt gemeldete Pflanze (nicht doppelt melden)

        self._raster = QGridLayout()
        self._raster.setContentsMargins(0, 0, 0, 0)
        self._raster.setHorizontalSpacing(4)
        self._raster.setVerticalSpacing(3)
        self._raster.setColumnStretch(0, 3)
        self._raster.setColumnStretch(1, 2)

        self.btn_plus = QPushButton("+ Kultur")
        self.btn_minus = QPushButton("− Kultur")
        self.btn_minus.setToolTip("Letzte Kultur der Saison entfernen")
        # Die Knöpfe nehmen keinen Fokus: Wird ein Widget mit Fokus deaktiviert, gibt Qt den Fokus weiter,
        # die Tabelle wertet das wie Tab und schließt den Editor (führte unter Windows zum Absturz).
        self.btn_warnung = QPushButton("!")
        self.btn_warnung.setObjectName("warnzeichen")
        self.btn_warnung.setFixedSize(20, 20)
        self.btn_warnung.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_warnung.setToolTip("Warnungen anzeigen")
        self.btn_warnung.setVisible(False)
        self.btn_warnung.clicked.connect(lambda: self.warnungen_gewuenscht.emit(
            self.btn_warnung.mapToGlobal(QPoint(0, self.btn_warnung.height()))))
        for knopf in (self.btn_plus, self.btn_minus, self.btn_warnung):
            knopf.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_plus.clicked.connect(self._plus)
        self.btn_minus.clicked.connect(self._minus)
        self.grund = QLabel("")
        self.grund.setObjectName("kulturen_grund")
        self.grund.setWordWrap(True)
        self.grund.setTextFormat(Qt.TextFormat.RichText)
        self.grund.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.grund.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # wie bei den Knöpfen
        self.grund.linkActivated.connect(self.regel_gewuenscht)
        knoepfe = QHBoxLayout()
        knoepfe.setContentsMargins(0, 0, 0, 0)
        knoepfe.addWidget(self.btn_plus)
        knoepfe.addWidget(self.btn_minus)
        knoepfe.addStretch()
        knoepfe.addWidget(self.btn_warnung)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(3)
        self.oben, self.unten = QLabel(""), QLabel("")
        for label in (self.oben, self.unten):
            label.setObjectName("leise")
            label.setVisible(False)
        layout.addWidget(self.oben)
        layout.addLayout(self._raster)
        layout.addWidget(self.unten)
        layout.addLayout(knoepfe)
        layout.addWidget(self.grund)

    # --- Aufbau ------------------------------------------------------------
    def _neu_aufbauen(self) -> None:
        self._zustand = self._abruf()
        kulturen = self._zustand.kulturen
        anzahl = len(kulturen)
        if anzahl != self._anzahl:
            self._neue_zeile = False
            self._geoeffnet = None
        elif self._geoeffnet in self._gemeldet and _fertig(kulturen[self._geoeffnet]):
            self._geoeffnet = None  # andere Pflanze gewählt, der Beetstart steht schon fest
        self._gemeldet.clear()
        self._anzahl = anzahl
        self._zeigen()

    def _aktive_zeile(self) -> int | None:
        """Die Kultur mit den Dropdowns: angeklickt, neu oder die erste unfertige. None: alle fertig."""
        kulturen = self._zustand.kulturen
        if self._geoeffnet is not None and self._geoeffnet < len(kulturen):
            return self._geoeffnet
        if self._neue_zeile:
            return len(kulturen)
        return next((k for k, kultur in enumerate(kulturen) if not _fertig(kultur)), None)

    def _zeigen(self) -> None:
        z = self._zustand
        for label, texte in ((self.oben, z.oben), (self.unten, z.unten)):
            label.setText("\n".join(texte))
            label.setVisible(bool(texte))
        aktiv = self._aktive_zeile()
        noetig = len(z.kulturen) + (1 if self._neue_zeile else 0)
        while len(self._zeilen) < noetig:
            self._zeile_anlegen(len(self._zeilen))
        # Erst zeigen, dann den Fokus umsetzen, dann ausblenden: Verschwindet das Widget mit Fokus, gibt Qt
        # ihn weiter und die Tabelle schließt den Editor (wie beim Ausgrauen, siehe __init__).
        for k, zeile in enumerate(self._zeilen[:noetig]):
            for widget in ((zeile.pflanze, zeile.monat) if k == aktiv else (zeile.text,)):
                widget.show()
        ziel = self._fokus_ziel = self._zeilen[0].text if aktiv is None else self._zeilen[aktiv].pflanze
        self.setFocusProxy(ziel)
        fokus = QApplication.focusWidget()
        if fokus is not None and self.isAncestorOf(fokus):
            zeile = None if aktiv is None else self._zeilen[aktiv]
            if zeile is None or fokus not in (zeile.pflanze, zeile.pflanze.lineEdit(), zeile.monat):
                ziel.setFocus()
        for k, zeile in enumerate(self._zeilen[:noetig]):
            if k == aktiv:
                zeile.text.hide()
            else:
                zeile.suche.schliessen()
                zeile.pflanze.hide()
                zeile.monat.hide()
        while len(self._zeilen) > noetig:
            zeile = self._zeilen.pop()
            zeile.suche.schliessen()
            for widget in (zeile.text, zeile.pflanze, zeile.monat):
                self._raster.removeWidget(widget)
                widget.hide()
                widget.deleteLater()

        for k, kultur in enumerate(z.kulturen):
            if k == aktiv:
                self._pflanze_fuellen(self._zeilen[k], k, kultur)
                self._monat_fuellen(self._zeilen[k].monat, kultur)
            else:
                self._text_fuellen(self._zeilen[k].text, kultur)
        if self._neue_zeile and aktiv == len(z.kulturen):
            neu = self._zeilen[-1]
            self._pflanze_fuellen(neu, aktiv, EditorKultur(None, z.neue_optionen))
            self._monat_fuellen(neu.monat, EditorKultur(None))

        erste_leer = z.kulturen and z.kulturen[0].name is None
        self.btn_warnung.setVisible(any(k.warnung for k in z.kulturen))
        self._aktivieren(self.btn_plus, z.hinzufuegen and not self._neue_zeile)
        self.btn_plus.setToolTip("Weitere Kultur nach der Ernte in dieser Saison planen" if z.hinzufuegen
                                 else z.grund)
        self._aktivieren(self.btn_minus, self._neue_zeile or len(z.kulturen) > 1)
        if self._neue_zeile:
            self.grund.setText(f"{len(z.neue_optionen)} Pflanzen passen. {z.neue_hinweis}".strip())
        elif erste_leer:
            self.grund.setText(f"{len(z.kulturen[0].name_optionen)} Pflanzen passen als Fruchtfolgeglied.")
        else:
            zeilen = [self._meldung_html(k.name, m) for k in z.kulturen for m in k.meldungen]
            self.grund.setText("<br>".join(zeilen + ([] if z.hinzufuegen else [escape(z.grund)])))
        self.grund.setVisible(bool(self.grund.text()))
        self._groesse_anpassen()

    @staticmethod
    def _meldung_html(name: str, meldung: Meldung) -> str:
        link = (f' <a style="color: {farbe("primaer").name()}" href="{escape(meldung.regel)}">Warum?</a>'
                if meldung.regel else "")
        return f"{escape(name)}: {escape(meldung.text)}.{link}"

    def _aktivieren(self, widget, an: bool) -> None:
        """Wie setEnabled, aber den Fokus vorher in die Pflanzen-Auswahl holen (siehe __init__)."""
        if not an and widget.hasFocus() and self._fokus_ziel is not None and widget is not self._fokus_ziel:
            self._fokus_ziel.setFocus()
        widget.setEnabled(an)

    def _zeile_anlegen(self, k: int) -> None:
        text = QPushButton(self)
        text.setObjectName("kulturen_text")
        text.setCursor(Qt.CursorShape.PointingHandCursor)
        text.clicked.connect(lambda _=False, nr=k: self._oeffnen(nr))
        pflanze = QComboBox(self)
        monat = QComboBox(self)
        for combo in (pflanze, monat):
            combo.setObjectName("kulturen_combo")
            combo.setMaxVisibleItems(10)
            combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        pflanze.setEditable(True)  # Pflanze kann eingetippt und gesucht werden
        pflanze.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        suche = PflanzenSuche(pflanze)
        suche.gewaehlt.connect(lambda name, nr=k: self._melden(nr, name))
        pflanze.activated.connect(lambda i, nr=k, c=pflanze: self._melden(nr, c.itemData(i)))
        monat.activated.connect(lambda _i, nr=k, c=monat: self._monat(nr, c))
        self._raster.addWidget(pflanze, k, 0)
        self._raster.addWidget(monat, k, 1)
        self._raster.addWidget(text, k, 0, 1, 2)
        for widget in (text, pflanze, monat):
            widget.hide()
        self._zeilen.append(_Zeile(text, pflanze, monat, suche))

    @staticmethod
    def _warnung_zeigen(widget, an: bool) -> None:
        widget.setProperty("warnung", an)  # Farbe aus dem Theme (style.qss)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _text_fuellen(self, knopf: QPushButton, kultur: EditorKultur) -> None:
        monat = _monat_text(kultur)
        knopf.setText((kultur.name or "") + (f" ({monat})" if monat else ""))
        knopf.setToolTip("Anklicken zum Ändern"
                         + (f"\nNicht empfohlen:\n- {kultur.warnung}" if kultur.warnung else ""))
        self._warnung_zeigen(knopf, bool(kultur.warnung))

    def _pflanze_fuellen(self, zeile: _Zeile, k: int, kultur: EditorKultur) -> None:
        combo = zeile.pflanze
        combo.blockSignals(True)
        combo.clear()
        for name in kultur.name_optionen:
            combo.addItem(name, name)
        if kultur.name is not None:
            index = combo.findData(kultur.name)
            if index < 0:  # nicht empfohlen, bleibt aber sichtbar gewählt
                combo.addItem(kultur.name, kultur.name)
                index = combo.count() - 1
            combo.setCurrentIndex(index)
        else:
            combo.setCurrentIndex(-1)
        combo.setEditText(kultur.name or "")
        combo.lineEdit().setPlaceholderText("Pflanze tippen oder wählen")
        # Erste Kultur (Fruchtfolgeglied): Suche in allen Pflanzen, eine unpassende wird orange markiert
        # wie in der einfachen Tabelle. Weitere Kulturen: nur die vorgefilterten Pflanzen.
        zeile.suche.quelle = list(self._zustand.alle_namen if k == 0 else kultur.name_optionen)
        tipp = (f"{len(kultur.name_optionen)} Pflanzen passen" if k > 0 or kultur.name is None
                else f"Fruchtfolgeglied der Saison, {len(kultur.name_optionen)} Pflanzen passen")
        tipp += ("\nTippen sucht in allen Pflanzen, unpassende werden orange markiert" if k == 0
                 else "\nTippen sucht in diesen Pflanzen")
        if kultur.warnung:
            tipp += "\nNicht empfohlen:\n- " + kultur.warnung
        combo.setToolTip(tipp)
        self._warnung_zeigen(combo, bool(kultur.warnung))
        combo.blockSignals(False)

    def _monat_fuellen(self, combo: QComboBox, kultur: EditorKultur) -> None:
        combo.blockSignals(True)
        combo.clear()
        aktion = False  # grüner Rahmen: Pflanze gewählt, Beetstart fehlt noch
        if kultur.name is None:
            combo.addItem("Beetstart", KEIN_MONAT)
            self._aktivieren(combo, False)
        elif kultur.monat_fest:
            combo.addItem(_monat_text(kultur), kultur.monat)
            self._aktivieren(combo, False)
            combo.setToolTip("Überwinterer: im Vorjahr gepflanzt oder gesät")
        else:
            combo.addItem("– Monat –", KEIN_MONAT)
            optionen = list(kultur.monat_optionen)
            if kultur.monat and kultur.monat not in optionen:
                optionen = sorted(optionen + [kultur.monat])  # gewählter Monat bleibt sichtbar
            for monat in optionen:
                combo.addItem(MONATE[monat - 1], monat)
            combo.setCurrentIndex(max(0, combo.findData(kultur.monat or KEIN_MONAT)))
            self._aktivieren(combo, bool(optionen))
            aktion = not kultur.monat and bool(optionen)
            combo.setToolTip("Bitte den Beetstart wählen: Monat der Pflanzung oder Direktsaat" if aktion
                             else "Beetstart: Monat der Pflanzung oder Direktsaat" if kultur.monat_optionen
                             else "Keine Kulturdaten mit passendem Monat hinterlegt (Pflanzenliste, Spalten „Kulturdaten“)")
        combo.setProperty("aktion", aktion)  # Farbe aus dem Theme (style.qss)
        combo.style().unpolish(combo)
        combo.style().polish(combo)
        combo.blockSignals(False)

    # --- Eingaben ------------------------------------------------------------
    def _melden(self, k: int, name) -> None:
        """Pflanze gewählt (Liste, Suche oder Enter). Dieselbe Wahl wird nur einmal gemeldet."""
        name = (name or "").strip() if isinstance(name, str) else ""
        if not name or self._zustand is None:
            return
        kulturen = self._zustand.kulturen
        aktuell = kulturen[k].name if k < len(kulturen) else None
        if (aktuell and aktuell.casefold() == name.casefold()) or self._gemeldet.get(k, "").casefold() == name.casefold():
            return
        self._gemeldet[k] = name
        self._neue_zeile = False  # eingetragen: Ein Überwinterer steht danach schon in der nächsten Saison
        self.pflanze_gewaehlt.emit(k, name)
        self.aktualisieren()  # auch wenn die Eingabe abgelehnt wurde und die Zelle gleich bleibt

    def _monat(self, k: int, combo: QComboBox) -> None:
        monat = combo.currentData()
        self._geoeffnet = None  # mit dem Monat ist die Kultur fertig
        self.monat_gewaehlt.emit(k, monat if isinstance(monat, int) else KEIN_MONAT)
        self.aktualisieren()  # auch wenn derselbe Monat gewählt wurde und die Zelle gleich bleibt

    def _oeffnen(self, k: int) -> None:
        """Fertige Kultur wieder ändern. Eine noch leere neue Kultur entfällt dabei."""
        self._geoeffnet = k
        self._neue_zeile = False
        self._zeigen()

    def _plus(self) -> None:
        self._geoeffnet = None
        self._neue_zeile = True
        self._zeigen()
        zeile = self._zeilen[-1]
        combo, suche = zeile.pflanze, zeile.suche
        combo.setFocus()
        # Später öffnen und vorher prüfen, ob es das Dropdown noch gibt (Editor kann inzwischen zu sein).
        # Die Suchliste statt des Dropdowns: so kann gleich getippt werden.
        QTimer.singleShot(0, lambda: suche.alle_zeigen()
                          if not sip.isdeleted(combo) and combo.isVisible() else None)

    def _minus(self) -> None:
        if self._neue_zeile:
            self._neue_zeile = False
            self._zeigen()
            return
        self.kultur_entfernen.emit()
