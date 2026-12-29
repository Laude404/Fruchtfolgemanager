"""Reiter „Regeln“: alle Regeln der App mit Begründung und Quelle (nur zum Lesen).

Lange Pflanzenlisten in „Gilt für“ scrollen in ihrer Zelle, damit die Zeilen niedrig bleiben.
"""
from __future__ import annotations

from html import escape

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.regelwerk import SICHERHEIT, Regel
from Views.bausteine import hover_aktivieren, leise
from Views.theme import ABSTAND_MITTEL, farbe

SP_TITEL, SP_GILT, SP_WERT, SP_WARUM, SP_SICHERHEIT, SP_QUELLE = range(6)
KOPF = ["Regel", "Gilt für", "Wert", "Warum?", "Wie sicher?", "Quelle"]
BREITEN = {SP_TITEL: 140, SP_GILT: 150, SP_WERT: 130, SP_SICHERHEIT: 85, SP_QUELLE: 125}
MIN_HOEHE = 76
RAND = 16  # Luft über und unter dem Text einer Zeile


class RegelnView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._zeilen: dict[str, int] = {}   # Schlüssel der Regel -> Tabellenzeile
        self._suchtexte: dict[int, str] = {}
        self._gruppen: dict[int, list[int]] = {}  # Zeile der Überschrift -> Zeilen ihrer Regeln
        self._markiert = ""
        self._anspringen = ""  # nach dem Setzen der Zeilenhöhen dorthin scrollen

        self.tabelle = QTableWidget(0, len(KOPF))
        self.tabelle.setHorizontalHeaderLabels(KOPF)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabelle.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tabelle.setShowGrid(False)
        self.tabelle.setWordWrap(True)
        hover_aktivieren(self.tabelle)
        kopf = self.tabelle.horizontalHeader()
        for spalte, breite in BREITEN.items():
            kopf.resizeSection(spalte, breite)
        kopf.setSectionResizeMode(SP_WARUM, QHeaderView.ResizeMode.Stretch)
        self._hoehen_timer = QTimer(self)
        self._hoehen_timer.setSingleShot(True)
        self._hoehen_timer.setInterval(0)
        self._hoehen_timer.timeout.connect(self._hoehen_setzen)
        self._sprung_timer = QTimer(self)
        self._sprung_timer.setSingleShot(True)
        self._sprung_timer.setInterval(30)
        self._sprung_timer.timeout.connect(self._springen)
        kopf.sectionResized.connect(lambda *_: self._hoehen_timer.start())

        # --- Filter (rechte Card, baut das Hauptfenster ein) ---
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Pflanze oder Regel suchen …")
        self.suche.setClearButtonEnabled(True)
        self.suche.textChanged.connect(lambda _t: self._filtern())
        self.filter = QWidget()
        spalte = QVBoxLayout(self.filter)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        spalte.addWidget(self.suche)
        spalte.addSpacing(ABSTAND_MITTEL)
        titel = QLabel("Wie sicher?")
        titel.setObjectName("titel")
        spalte.addWidget(titel)
        for name, text in SICHERHEIT.items():
            label = QLabel(f"<b>{escape(name)}</b><br>{escape(text)}")
            label.setWordWrap(True)
            spalte.addWidget(label)
        spalte.addStretch()
        spalte.addWidget(leise("Die App warnt nur und sperrt nichts. Wer sein Beet kennt, darf abweichen."))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabelle)

    # --- Anzeige -----------------------------------------------------------------
    def zeige(self, regeln: list[Regel]) -> None:
        self.tabelle.clearSpans()
        self.tabelle.setRowCount(0)
        self._zeilen.clear()
        self._suchtexte.clear()
        self._gruppen.clear()
        gruppe, kopfzeile = "", 0
        for regel in regeln:
            if regel.gruppe != gruppe:
                gruppe, kopfzeile = regel.gruppe, self._ueberschrift(regel.gruppe)
            self._gruppen[kopfzeile].append(self._regel(regel))
        self._filtern()
        self._markierung_zeigen()
        self._hoehen_timer.start()

    def _ueberschrift(self, text: str) -> int:
        zeile = self.tabelle.rowCount()
        self.tabelle.insertRow(zeile)
        item = QTableWidgetItem(text)
        schrift = item.font()
        schrift.setBold(True)
        item.setFont(schrift)
        item.setBackground(QBrush(farbe("g0")))
        self.tabelle.setItem(zeile, 0, item)
        self.tabelle.setSpan(zeile, 0, 1, len(KOPF))
        self._gruppen[zeile] = []
        return zeile

    def _regel(self, regel: Regel) -> int:
        zeile = self.tabelle.rowCount()
        self.tabelle.insertRow(zeile)
        texte = {SP_TITEL: regel.titel, SP_GILT: "", SP_WERT: regel.wert, SP_WARUM: regel.warum,
                 SP_SICHERHEIT: regel.sicherheit, SP_QUELLE: ""}
        for spalte, text in texte.items():
            item = QTableWidgetItem(text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.tabelle.setItem(zeile, spalte, item)
        self.tabelle.item(zeile, SP_SICHERHEIT).setToolTip(SICHERHEIT.get(regel.sicherheit, ""))
        gilt = QPlainTextEdit(regel.gilt_fuer_text or "–")
        gilt.setObjectName("regel_text")
        gilt.setReadOnly(True)
        gilt.setFrameShape(QFrame.Shape.NoFrame)
        gilt.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tabelle.setCellWidget(zeile, SP_GILT, gilt)
        if regel.quellen:
            link = QLabel("<br>".join(f'<a style="color: {farbe("primaer").name()}" href="{escape(q.url)}">'
                                      f'{escape(q.kurz)}</a>' for q in regel.quellen))
            link.setObjectName("regel_text")
            link.setWordWrap(True)
            link.setOpenExternalLinks(True)
            link.setToolTip("\n".join(q.name for q in regel.quellen) + "\n\nEin Klick öffnet die Quelle im Browser")
            self.tabelle.setCellWidget(zeile, SP_QUELLE, link)
        else:
            self.tabelle.item(zeile, SP_QUELLE).setText("–")
        self._zeilen[regel.schluessel] = zeile
        self._suchtexte[zeile] = " ".join(
            (regel.titel, regel.gilt_fuer_text, regel.wert, regel.warum)).casefold()
        return zeile

    def _hoehen_setzen(self) -> None:
        """Höhe nach den Textspalten und der Quelle, nicht nach der Pflanzenliste (die scrollt)."""
        for zeile in self._suchtexte:
            hoehe = max([MIN_HOEHE] + [self._texthoehe(zeile, s) for s in (SP_TITEL, SP_WERT, SP_WARUM)])
            link = self.tabelle.cellWidget(zeile, SP_QUELLE)
            if link is not None:
                hoehe = max(hoehe, link.heightForWidth(self.tabelle.columnWidth(SP_QUELLE)))
            self.tabelle.setRowHeight(zeile, hoehe)
        if self._anspringen:
            self._sprung_timer.start()  # erst nach dem neuen Layout, vorher stimmt der Scrollbereich nicht

    def _springen(self) -> None:
        if self._anspringen in self._zeilen:
            self.tabelle.scrollToItem(self.tabelle.item(self._zeilen[self._anspringen], SP_TITEL),
                                      QAbstractItemView.ScrollHint.PositionAtCenter)
        self._anspringen = ""

    def _texthoehe(self, zeile: int, spalte: int) -> int:
        breite = self.tabelle.columnWidth(spalte) - 2 * RAND
        text = self.tabelle.item(zeile, spalte).text()
        return self.tabelle.fontMetrics().boundingRect(
            0, 0, max(breite, 40), 10000, int(Qt.TextFlag.TextWordWrap), text).height() + RAND

    # --- Suchen und Anspringen ------------------------------------------------------
    def _filtern(self) -> None:
        gesucht = self.suche.text().strip().casefold()
        for kopfzeile, zeilen in self._gruppen.items():
            sichtbar = [z for z in zeilen if gesucht in self._suchtexte[z]]
            for zeile in zeilen:
                self.tabelle.setRowHidden(zeile, zeile not in sichtbar)
            self.tabelle.setRowHidden(kopfzeile, not sichtbar)

    def zeige_regel(self, schluessel: str) -> None:
        """Springt zur Regel und hebt sie hervor (aus einem „Warum?“-Link)."""
        if schluessel not in self._zeilen:
            return
        self.suche.clear()
        self._markiert = schluessel
        self._markierung_zeigen()
        self._anspringen = schluessel
        self._hoehen_timer.start()

    def _markierung_zeigen(self) -> None:
        for schluessel, zeile in self._zeilen.items():
            for spalte in range(len(KOPF)):
                self.tabelle.item(zeile, spalte).setData(
                    Qt.ItemDataRole.BackgroundRole,
                    QBrush(farbe("primaer_flaeche")) if schluessel == self._markiert else None)
