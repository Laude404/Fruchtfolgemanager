"""Reiter „Auswertung“: Humus-Bilanz je Beet mit Kompost (nur Darstellung und Eingabe).

Oben alle Beete des Tabellenblatts mit Bewertung, darunter das gewählte Beet: ein Balken je Saison (nach unten,
was die Kulturen verbrauchen, nach oben Gründüngung und Kompost), der Kompost zum Eintragen und ein Rat in
Worten. Gerechnet wird in models.humus, verbunden im AuswertungController.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PyQt6.QtCore import QEvent, QLocale, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from models.humus import MAX_LITER_STARK, SCHRITT_LITER, STUFEN
from Views.aussaattabelle_view import farbfeld
from Views.bausteine import Karte, hover_aktivieren, leise
from Views.theme import ABSTAND_MITTEL, farbe

KOPF = ["Beet", "Humus", "Bilanz\n(g/m² und Jahr)", "Kompost\n(Liter/m² und Jahr)", "Hinweis"]
BREITEN = (140, 130, 120, 140)

VERBRAUCH, GRUEN, KOMPOST = "warnung", "primaer", "zweit"  # Farbnamen im Theme
LEGENDE = ((VERBRAUCH, "Kulturen verbrauchen Humus"), (GRUEN, "Gründüngung baut auf"), (KOMPOST, "Kompost baut auf"))

BREITE_JAHR = 104
RAND_LINKS = 78
BALKEN = 30
HOEHE_BILD = 200
RAND_OBEN = 20
HOEHE_TEXT = 46      # Saison und Kulturen unter dem Diagramm
HOEHE_FELD = 28
MIN_SPANNE = 130     # g: So weit reicht die Skala mindestens nach oben und unten


@dataclass
class BeetZeile:
    name: str
    bewertung: str = ""
    farbe: str | None = None
    bilanz: str = ""
    kompost: str = ""
    hinweis: str = ""


@dataclass
class JahrSaeule:
    """Eine Saison im Diagramm (vom Controller berechnet)."""
    titel: str
    kulturen: str = ""
    verbrauch: list[float] = field(default_factory=list)  # negativ, stärkste Kultur zuerst
    gruen: float = 0.0
    kompost: float = 0.0
    liter: float = 0.0
    tipp: str = ""
    kompost_tipp: str = ""
    kompost_warnung: bool = False


class _LiterFeld(QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("kompost_feld")
        self.setLocale(QLocale(QLocale.Language.German, QLocale.Country.Germany))
        self.setRange(0, 20)
        self.setDecimals(1)
        self.setSingleStep(SCHRITT_LITER)
        self.setSuffix(" l")
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        event.ignore()  # sonst verstellt man den Kompost beim Scrollen


class HumusDiagramm(QWidget):
    """Balken je Saison, darunter das Feld für den Kompost."""
    liter_geaendert = pyqtSignal(int, float)  # Saison, Liter je m²

    def __init__(self, parent=None):
        super().__init__(parent)
        self._jahre: list[JahrSaeule] = []
        self._felder: list[_LiterFeld] = []
        self.setFixedHeight(RAND_OBEN + HOEHE_BILD + HOEHE_TEXT + HOEHE_FELD + 12)
        self.setMouseTracking(True)

    def zeige(self, jahre: list[JahrSaeule]) -> None:
        self._jahre = jahre
        while len(self._felder) < len(jahre):
            feld = _LiterFeld(self)
            feld.valueChanged.connect(lambda wert, s=len(self._felder): self.liter_geaendert.emit(s, wert))
            self._felder.append(feld)
        for s, feld in enumerate(self._felder):
            feld.setVisible(s < len(jahre))
            if s >= len(jahre):
                continue
            feld.blockSignals(True)
            feld.setValue(jahre[s].liter)
            feld.blockSignals(False)
            feld.setToolTip(jahre[s].kompost_tipp)
            feld.setProperty("warnung", jahre[s].kompost_warnung)
            feld.style().unpolish(feld)
            feld.style().polish(feld)
            feld.setGeometry(RAND_LINKS + s * BREITE_JAHR + 8, RAND_OBEN + HOEHE_BILD + HOEHE_TEXT + 4,
                             BREITE_JAHR - 16, HOEHE_FELD)
        self.setMinimumWidth(RAND_LINKS + len(jahre) * BREITE_JAHR + 8)
        self.update()

    def _skala(self) -> tuple[float, float]:
        """(größter Wert nach oben, nach unten), gerundet auf 50 g."""
        hoch = max([MIN_SPANNE] + [j.gruen + j.kompost for j in self._jahre])
        tief = max([MIN_SPANNE] + [-sum(j.verbrauch) for j in self._jahre])
        return (hoch // 50 + 1) * 50, (tief // 50 + 1) * 50

    def paintEvent(self, _event):
        if not self._jahre:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hoch, tief = self._skala()
        je_gramm = HOEHE_BILD / (hoch + tief)
        null = RAND_OBEN + hoch * je_gramm
        rechts = RAND_LINKS + len(self._jahre) * BREITE_JAHR
        metrik = p.fontMetrics()

        # Hilfslinien alle 100 g, die Nulllinie kräftiger
        for wert in range(-int(tief // 100) * 100, int(hoch) + 1, 100):
            y = round(null - wert * je_gramm)
            p.setPen(QPen(farbe("g3" if wert == 0 else "g2"), 1))
            p.drawLine(RAND_LINKS, y, rechts, y)
            p.setPen(farbe("g3"))
            p.drawText(QRect(0, y - 9, RAND_LINKS - 8, 18),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{'+' if wert > 0 else '−' if wert < 0 else ''}{abs(wert)} g")

        for s, jahr in enumerate(self._jahre):
            links = RAND_LINKS + s * BREITE_JAHR
            x = links + (BREITE_JAHR - BALKEN) / 2
            y = null
            for wert, name in ((jahr.gruen, GRUEN), (jahr.kompost, KOMPOST)):
                if wert > 0:
                    y = self._segment(p, x, y, -wert * je_gramm, name, letztes=name == KOMPOST or jahr.kompost <= 0)
            oben = y
            y = null
            for nr, wert in enumerate(jahr.verbrauch):
                y = self._segment(p, x, y, -wert * je_gramm, VERBRAUCH, letztes=nr == len(jahr.verbrauch) - 1)
            # Summen stehen am Ende der Balken, in Textfarbe
            p.setPen(farbe("g4"))
            mitte = int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            if jahr.gruen + jahr.kompost > 0:
                p.drawText(QRect(links, round(oben) - 18, BREITE_JAHR, 16), mitte, f"+{jahr.gruen + jahr.kompost:.0f}")
            if jahr.verbrauch:
                p.drawText(QRect(links, round(y) + 2, BREITE_JAHR, 16), mitte, f"−{-sum(jahr.verbrauch):.0f}")
            unten = RAND_OBEN + HOEHE_BILD
            schrift = p.font()
            schrift.setBold(True)
            p.setFont(schrift)
            p.drawText(QRect(links, unten + 14, BREITE_JAHR, 16), mitte, jahr.titel)
            schrift.setBold(False)
            p.setFont(schrift)
            p.setPen(farbe("g3"))
            p.drawText(QRect(links + 4, unten + 29, BREITE_JAHR - 8, 16), mitte,
                       metrik.elidedText(jahr.kulturen, Qt.TextElideMode.ElideRight, BREITE_JAHR - 8))
        p.setPen(farbe("g3"))
        p.drawText(QRect(0, RAND_OBEN + HOEHE_BILD + HOEHE_TEXT + 4, RAND_LINKS - 4, HOEHE_FELD),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                   "Kompost\nje m²")

    @staticmethod
    def _segment(p: QPainter, x: float, y: float, hoehe: float, name: str, letztes: bool) -> float:
        """Zeichnet ein Stück des Balkens ab y (negative Höhe: nach oben) mit 2 px Lücke zum nächsten."""
        ende = y + hoehe
        luecke = 1 if hoehe > 0 else -1
        flaeche = QRectF(x, min(y + luecke, ende), BALKEN, max(1.0, abs(hoehe) - 1))
        pfad = QPainterPath()
        if letztes:  # nur das freie Ende ist gerundet
            pfad.addRoundedRect(flaeche, 4, 4)
            eckig = QRectF(flaeche)
            if hoehe > 0:
                eckig.setBottom(flaeche.bottom() - min(4, flaeche.height() / 2))
            else:
                eckig.setTop(flaeche.top() + min(4, flaeche.height() / 2))
            pfad.addRect(eckig)
            pfad.setFillRule(Qt.FillRule.WindingFill)
        else:
            pfad.addRect(flaeche)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(farbe(name))
        p.drawPath(pfad)
        return ende + luecke

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            s = (event.pos().x() - RAND_LINKS) // BREITE_JAHR
            if event.pos().x() >= RAND_LINKS and s < len(self._jahre):
                QToolTip.showText(event.globalPos(), self._jahre[s].tipp, self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)


class AuswertungView(QWidget):
    beet_gewaehlt = pyqtSignal(int)
    liter_geaendert = pyqtSignal(int, float)   # Saison, Liter je m² (gewähltes Beet)
    plan_eintragen = pyqtSignal()
    alle_ausgleichen = pyqtSignal()
    regel_gewuenscht = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.titel = QLabel("Humus je Beet")
        self.titel.setObjectName("titel")
        self.tabelle = QTableWidget(0, len(KOPF))
        self.tabelle.setHorizontalHeaderLabels(KOPF)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabelle.setShowGrid(False)
        self.tabelle.setMinimumHeight(170)  # mindestens vier Beete sichtbar
        hover_aktivieren(self.tabelle)
        kopf = self.tabelle.horizontalHeader()
        for spalte, breite in enumerate(BREITEN):
            kopf.resizeSection(spalte, breite)
        kopf.setSectionResizeMode(len(KOPF) - 1, QHeaderView.ResizeMode.Stretch)
        self.tabelle.currentCellChanged.connect(
            lambda zeile, _s, vorher, _s2: self.beet_gewaehlt.emit(zeile) if zeile != vorher and zeile >= 0 else None)
        oben = QWidget()
        spalte = QVBoxLayout(oben)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        self.btn_alle = QPushButton("Alle Beete ausgleichen")
        self.btn_alle.setToolTip("Berechnet für jedes Beet den Kompost, der den Humusverlust ausgleicht, und trägt ihn ein")
        self.btn_alle.clicked.connect(self.alle_ausgleichen)
        kopf_zeile = QHBoxLayout()
        kopf_zeile.addWidget(self.titel)
        kopf_zeile.addStretch()
        kopf_zeile.addWidget(self.btn_alle)
        self.ergebnis = leise("")
        self.ergebnis.setVisible(False)
        spalte.addLayout(kopf_zeile)
        spalte.addWidget(self.ergebnis)
        spalte.addWidget(self.tabelle)

        self.beet_titel = QLabel("")
        self.beet_titel.setObjectName("titel")
        legende = QHBoxLayout()
        for name, text in LEGENDE:
            legende.addWidget(farbfeld(name))
            legende.addWidget(QLabel(text))
            legende.addSpacing(ABSTAND_MITTEL)
        legende.addStretch()
        self.diagramm = HumusDiagramm()
        self.diagramm.liter_geaendert.connect(self.liter_geaendert)
        bereich = QScrollArea()
        bereich.setObjectName("seiten_scroll")
        bereich.setWidgetResizable(True)
        bereich.setFrameShape(QFrame.Shape.NoFrame)
        bereich.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.diagramm.setObjectName("seiten_inhalt")
        bereich.setWidget(self.diagramm)
        bereich.setFixedHeight(self.diagramm.height() + 14)  # Platz für den Rollbalken bei vielen Saisons
        self.rat = QLabel("")
        self.rat.setWordWrap(True)
        self.rat.setTextFormat(Qt.TextFormat.RichText)
        self.btn_plan = QPushButton("Kompost-Vorschlag eintragen")
        self.btn_plan.setToolTip("Ersetzt den Kompost dieses Beets durch den Vorschlag")
        self.btn_plan.clicked.connect(self.plan_eintragen)
        knopf_zeile = QHBoxLayout()
        knopf_zeile.addWidget(self.btn_plan)
        knopf_zeile.addStretch()
        unten = QWidget()
        spalte = QVBoxLayout(unten)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        spalte.addWidget(self.beet_titel)
        spalte.addLayout(legende)
        spalte.addWidget(bereich)
        spalte.addWidget(self.rat)
        spalte.addLayout(knopf_zeile)
        spalte.addStretch()

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(Karte(oben))
        splitter.addWidget(Karte(unten))
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setChildrenCollapsible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)

        # --- Erklärung (rechte Card, baut das Hauptfenster ein) ---
        self.erklaerung = QWidget()
        spalte = QVBoxLayout(self.erklaerung)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        for stufe in STUFEN:
            zeile = QHBoxLayout()
            zeile.setSpacing(ABSTAND_MITTEL)
            zeile.addWidget(farbfeld(stufe.farbe), 0, Qt.AlignmentFlag.AlignTop)
            text = QLabel(f"<b>{stufe.name}</b><br>{stufe.bedeutung}")
            text.setWordWrap(True)
            zeile.addWidget(text, 1)
            spalte.addLayout(zeile)
        spalte.addSpacing(ABSTAND_MITTEL)
        kompost_titel = QLabel("Kompost")
        kompost_titel.setObjectName("titel")
        spalte.addWidget(kompost_titel)
        spalte.addWidget(leise(f"Zuerst zu den Starkzehrern, bis {MAX_LITER_STARK:.0f} Liter je m². Reicht das nicht, dann "
                               "auch zu den Mittelstarkzehrern. Schwachzehrer brauchen keinen."))
        self.btn_regel = QPushButton("So rechnet die App")
        self.btn_regel.setObjectName("zweit")
        self.btn_regel.clicked.connect(lambda: self.regel_gewuenscht.emit("humus_bilanz"))
        spalte.addWidget(self.btn_regel)
        spalte.addStretch()
        spalte.addWidget(leise("Richtwerte aus dem Feldanbau, keine Messung. Wie viel Humus dein Boden wirklich hat, "
                               "zeigt eine Bodenprobe."))

    # --- Anzeige ------------------------------------------------------------------
    def zeige_ergebnis(self, text: str) -> None:
        """Was „Alle Beete ausgleichen“ getan hat (leer: nichts anzeigen)."""
        self.ergebnis.setText(text)
        self.ergebnis.setVisible(bool(text))

    def zeige_beete(self, zeilen: list[BeetZeile], gewaehlt: int, blatt: str) -> None:
        self.titel.setText(f"Humus je Beet – {blatt}")
        self.tabelle.blockSignals(True)
        self.tabelle.setRowCount(len(zeilen))
        for z, zeile in enumerate(zeilen):
            for spalte, text in enumerate((zeile.name, zeile.bewertung, zeile.bilanz, zeile.kompost, zeile.hinweis)):
                item = QTableWidgetItem(text)
                if 0 < spalte < len(KOPF) - 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if spalte == 1 and zeile.farbe:
                    item.setBackground(QBrush(farbe(zeile.farbe)))
                self.tabelle.setItem(z, spalte, item)
        if 0 <= gewaehlt < len(zeilen):
            self.tabelle.setCurrentCell(gewaehlt, 0)
        self.tabelle.blockSignals(False)

    def zeige_beet(self, titel: str, jahre: list[JahrSaeule], rat: str, plan: bool) -> None:
        self.beet_titel.setText(titel)
        self.diagramm.zeige(jahre)
        self.rat.setText(rat)
        self.btn_plan.setVisible(plan)
