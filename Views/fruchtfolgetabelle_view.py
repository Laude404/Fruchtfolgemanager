"""Oberfläche der Fruchtfolgetabelle. Enthält keine Regeln, nur Darstellung und Eingabe."""
from __future__ import annotations

from datetime import date
from typing import Callable

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QLocale, QPersistentModelIndex, QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QFontInfo, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.kulturfolge import MISCH_TRENNER, TRENNER, alle_namen, erster_name, zelle_lesen
from models.anbaudaten import zahl_text
from models.mischkultur import RUBRIKEN
from models.regelwerk import Regelmeldung
from models.tabellenstand import STANDARD_BREITE, STANDARD_LAENGE, BeetStand, Tabellenstand
from Views.bausteine import HoverDelegate, Umschalter, hat_hintergrund, hover_aktivieren, leise
from Views.kulturen_editor import KulturenEditor, ZellenZustand
from Views.mischfrucht_editor import MischfruchtEditor, MischfruchtZustand
from Views.theme import ABSTAND_MITTEL, farbe, verwaltung
from Views.zellen_editor import MIN_BREITE, ZellenEditor

SPALTE_AUFBAU = 0
SPALTE_BEET = 1
START_SPALTE = 2  # Startzelle = erste Saison

BREITE_AUFBAU = 70
BREITE_BEET = 130
BREITE_SAISON = 120  # alle Saison-Spalten gleich breit
BREITE_SAISON_EDITOR = MIN_BREITE  # mehrere Kulturen oder Mischfrucht Vorschläge: so breit wie der Zellen-Editor
ZEILENHOEHE = 34
# Mehrere Kulturen: untereinander (oben beginnend), zwischen zwei Kulturen ein feiner Strich
KASTEN_RAND = 6       # Abstand zum Zellrand
KASTEN_INNEN = 3      # Abstand über und unter dem Text einer Kultur
KASTEN_ABSTAND = 4    # Lücke zwischen zwei Kulturen, darin der Strich
KULTUREN_MIN = 2      # Zeilen sind mindestens so hoch wie für zwei Kulturen nötig

# Ansichten der Saison-Zellen
EINFACH, MISCHFRUCHT, KOMPLEX = "einfach", "mischfrucht", "komplex"

ZEILENTRENNER = "\u2028"  # Zeilenumbruch in der Zellanzeige
ROLLE_AUFBAUART = Qt.ItemDataRole.UserRole       # voller Name der Aufbauart (Aufbau-Spalte)
ROLLE_LETZTER_WERT = Qt.ItemDataRole.UserRole + 1  # zuletzt angenommener Text (Pflanzenzellen)
ROLLE_BREITE = Qt.ItemDataRole.UserRole + 2        # Beetbreite in m (Beet-Spalte)
ROLLE_LAENGE = Qt.ItemDataRole.UserRole + 3        # Beetlänge in m (Beet-Spalte)
ROLLE_KOMPOST = Qt.ItemDataRole.UserRole + 6       # Kompost in Liter je m² (Saison-Zellen)
ROLLE_HUMUS = Qt.ItemDataRole.UserRole + 7         # Humus-Bewertung des Beets: (Wort, Farbname) (Beet-Spalte)
ROLLE_WARNUNG = Qt.ItemDataRole.UserRole + 5       # Zelle hat Warnungen: rotes Ausrufezeichen
ROLLE_UEBERHANG = Qt.ItemDataRole.UserRole + 4     # Kulturen aus Nachbarsaisons: (oben, unten), nur Anzeige

# Zellfarben kommen aus dem Theme (Views/theme.py): Warnung, Füllung, unvollständig, Markierung, Aufbauart
FARBE_STUFE = {"nicht_empfohlen": "warn_flaeche", "fuellung": "im_beet", "unvollstaendig": "fehler_flaeche"}
ZEICHEN_GROESSE = 16  # rotes Ausrufezeichen in Zellen mit Warnung
ZEICHEN_RAND = 4
ZEHRER_KURZ = {"Starkzehrer": "Stark", "Mittelstarkzehrer": "Mittel", "Schwachzehrer": "Schwach",
               "Gründüngung": "Gründüngung"}


def zeichen_rechteck(zelle: QRect) -> QRect:
    """Platz des Ausrufezeichens: oben rechts in der Zelle."""
    return QRect(zelle.right() - ZEICHEN_RAND - ZEICHEN_GROESSE, zelle.top() + ZEICHEN_RAND + 1,
                 ZEICHEN_GROESSE, ZEICHEN_GROESSE)


def humus_schrift(schrift: QFont) -> QFont:
    klein = QFont(schrift)
    klein.setPixelSize(max(9, QFontInfo(schrift).pixelSize() - 2))
    return klein


def humus_rechteck(zelle: QRect, schrift: QFont, wort: str) -> QRect:
    """Platz der Humus-Bewertung: unten links in der Beet-Zelle, unter dem Namen."""
    metrik = QFontMetrics(humus_schrift(schrift))
    hoehe = metrik.height()
    oben = zelle.top() + max(zelle.height() // 2, zelle.height() - hoehe - 3) if zelle.height() <= ZEILENHOEHE + 4 \
        else zelle.center().y() + 2
    return QRect(zelle.left() + 4, oben, metrik.horizontalAdvance(wort) + 12, hoehe)


class ZellenDelegate(HoverDelegate):
    """Editoren der Tabelle: Aufbauart-Dropdown, Pflanzen-Dropdown mit Autovervollständigung,
    bei "Mehrere Kulturen pro Saison" der KulturenEditor (alle Kulturen der Saison untereinander),
    bei "Mischfrucht Vorschläge" der MischfruchtEditor (Hauptfrucht und Mischfrucht)."""

    kultur_pflanze = pyqtSignal(int, int, int, str)   # Zeile, Spalte, Kultur-Nr., Pflanze
    kultur_monat = pyqtSignal(int, int, int, int)     # Zeile, Spalte, Kultur-Nr., Monat (0 = keiner)
    kultur_entfernen = pyqtSignal(int, int)           # Zeile, Spalte: letzte Kultur entfernen
    misch_hauptfrucht = pyqtSignal(int, int, str)     # Zeile, Spalte, Hauptfrucht
    misch_mischfrucht = pyqtSignal(int, int, str)     # Zeile, Spalte, Mischfrucht (leer = ohne)
    regel_gewuenscht = pyqtSignal(str)                # „Warum?“: Schlüssel der Regel
    warnungen_gewuenscht = pyqtSignal(int, int, QPoint)  # Zeile, Spalte, Stelle für die Liste (global)
    zellen_editor_neu = pyqtSignal(object, object)    # ZellenEditor, QPersistentModelIndex seiner Zelle

    def __init__(self, vorschlaege: Callable[[int, int], list[str]],
                 alle_namen: Callable[[], list[str]],
                 darf_bearbeiten: Callable[[int, int], bool],
                 kuerzel: dict[str, str], modus: Callable[[], str],
                 folge_text: Callable[[str], str] = lambda _n: "", parent=None):
        super().__init__(parent)
        self._folge_text = folge_text
        self._modus = modus  # EINFACH, MISCHFRUCHT oder KOMPLEX
        self.kulturen_zustand: Callable[[int, int], ZellenZustand] | None = None  # setzt der Controller
        self.mischfrucht_zustand: Callable[[int, int], MischfruchtZustand] | None = None  # setzt der Controller
        self._vorschlaege = vorschlaege
        self._alle_namen = alle_namen
        self._darf_bearbeiten = darf_bearbeiten
        self._kuerzel = kuerzel
        self.hervorgehoben = ""  # Pflanzenname (casefold), der in der Tabelle farblich markiert wird

    def _ist_hervorgehoben(self, index) -> bool:
        return bool(self.hervorgehoben and index.column() >= START_SPALTE
                    and self.hervorgehoben in (n.casefold() for n in alle_namen(index.data() or "")))

    def displayText(self, value, locale):
        """Mehrere Kulturen einer Saison stehen untereinander (eine Kultur pro Textzeile), ebenso die
        Mischfrucht ("+ Kopfsalat") unter ihrer Hauptfrucht.
        Qt zeigt in Tabellenzellen kein "\n", daher der Unicode-Zeilentrenner."""
        text = super().displayText(value, locale)
        return text.replace(TRENNER, ZEILENTRENNER).replace(MISCH_TRENNER, ZEILENTRENNER + "+ ")

    def _kaesten(self, index) -> bool:
        """Mehrere Kulturen pro Saison: Saison-Zellen zeichnen ihre Kulturen selbst (paint)."""
        return index.column() >= START_SPALTE and self._modus() == KOMPLEX

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if index.column() >= START_SPALTE:
            option.features |= option.ViewItemFeature.WrapText
        if self._kaesten(index):
            option.text = ""  # Text zeichnet paint() in eigenen Kästen
        if index.column() == SPALTE_BEET and index.data(ROLLE_HUMUS):
            option.text = ""  # Name und Bewertung zeichnet paint()
        if self._ist_hervorgehoben(index):
            option.backgroundBrush = QBrush(farbe("markierung"))  # ersetzt die Zellfarbe, der Text bleibt lesbar

    def paint(self, painter, option, index):
        if index.row() == self.hover_zeile and not hat_hintergrund(index) and not self._ist_hervorgehoben(index):
            painter.fillRect(option.rect, farbe("hover"))
        QStyledItemDelegate.paint(self, painter, option, index)  # Hintergrund, Auswahl, Text (einfache Tabelle)
        if self._kaesten(index):
            self._kulturen_zeichnen(painter, option, index.data() or "", index.data(ROLLE_UEBERHANG),
                                   bool(index.data(ROLLE_WARNUNG)))
        if self._ist_hervorgehoben(index):
            painter.save()
            painter.setPen(QPen(farbe("markierung_rand"), 2))
            painter.drawRect(option.rect.adjusted(1, 1, -1, -1))
            painter.restore()
        if index.column() == SPALTE_BEET and index.data(ROLLE_HUMUS):
            self._humus_zeichnen(painter, option, index.data() or "", index.data(ROLLE_HUMUS))
        if index.data(ROLLE_WARNUNG):
            self._zeichen_malen(painter, zeichen_rechteck(option.rect))
        self.linien_zeichnen(painter, option.rect)

    @staticmethod
    def _humus_zeichnen(painter, option, name: str, bewertung: tuple[str, str]) -> None:
        wort, farbname = bewertung
        feld = humus_rechteck(option.rect, option.font, wort)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(farbe("g4"))
        platz = QRect(option.rect.left() + 4, option.rect.top(), option.rect.width() - 8, feld.top() - option.rect.top())
        ausrichtung = Qt.AlignmentFlag.AlignVCenter if platz.height() < 24 else Qt.AlignmentFlag.AlignBottom
        painter.drawText(platz, int(Qt.AlignmentFlag.AlignLeft | ausrichtung),
                         option.fontMetrics.elidedText(name, Qt.TextElideMode.ElideRight, platz.width()))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(farbe(farbname))
        painter.drawRoundedRect(feld, 4, 4)
        painter.setPen(farbe("g4"))
        painter.setFont(humus_schrift(option.font))
        painter.drawText(feld, int(Qt.AlignmentFlag.AlignCenter), wort)
        painter.restore()

    @staticmethod
    def _zeichen_malen(painter, rechteck: QRect) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(farbe("fehler"))
        painter.drawEllipse(rechteck)
        painter.setPen(farbe("g1"))
        schrift = painter.font()
        schrift.setBold(True)
        painter.setFont(schrift)
        painter.drawText(rechteck, int(Qt.AlignmentFlag.AlignCenter), "!")
        painter.restore()

    @staticmethod
    def _kulturen_zeichnen(painter, option, text: str, ueberhang=None, warnung: bool = False) -> None:
        """Die Kulturen stehen untereinander, oben beginnend (nicht senkrecht zentriert). Zwischen zwei Kulturen
        steht ein feiner Strich, so sieht man, dass sie nacheinander wachsen und nicht zusammen.
        Kulturen, die aus der Vorsaison noch stehen oder in die nächste überwintern, sind grau."""
        oben, unten = ueberhang or ([], [])
        eigene = [t.strip().replace(MISCH_TRENNER, " + ") for t in text.split(TRENNER.strip()) if t.strip()]
        teile = [*oben, *eigene, *unten]
        if not teile:
            return
        metrik = option.fontMetrics
        hoehe = metrik.height() + 2 * KASTEN_INNEN
        links = option.rect.left() + KASTEN_RAND
        breite = option.rect.width() - 2 * KASTEN_RAND
        painter.save()
        strich = QColor(farbe("g3"))
        strich.setAlpha(110)
        y = option.rect.top() + KASTEN_RAND
        for nr, teil in enumerate(teile):
            if nr > 0:  # Strich mittig in der Lücke zur vorigen Kultur
                mitte = y - KASTEN_ABSTAND // 2 - 1
                painter.setPen(QPen(strich, 1))
                painter.drawLine(links, mitte, links + breite, mitte)
            painter.setPen(farbe("g4" if len(oben) <= nr < len(oben) + len(eigene) else "g3"))
            innen = QRect(links + 2, y, breite - 2, hoehe)
            if warnung and nr == 0:  # Platz für das Ausrufezeichen
                innen.setRight(zeichen_rechteck(option.rect).left() - 2)
            painter.drawText(innen, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                             metrik.elidedText(teil, Qt.TextElideMode.ElideRight, innen.width()))
            y += hoehe + KASTEN_ABSTAND
        painter.restore()

    @staticmethod
    def kasten_hoehe(metrik, kulturen: int) -> int:
        """Zeilenhöhe für so viele Kulturen untereinander (siehe _kulturen_zeichnen)."""
        kulturen = max(kulturen, 1)
        return 2 * KASTEN_RAND + kulturen * (metrik.height() + 2 * KASTEN_INNEN) + (kulturen - 1) * KASTEN_ABSTAND

    def createEditor(self, parent, option, index):
        spalte = index.column()
        if spalte == SPALTE_BEET:
            editor = super().createEditor(parent, option, index)
            editor.setObjectName("zellen_editor")
            return editor
        if spalte == SPALTE_AUFBAU:
            combo = QComboBox(parent)
            combo.setObjectName("zellen_editor")
            self._scrollbar_zeigen(combo)
            for name, kuerzel in self._kuerzel.items():
                folge = self._folge_text(name)
                combo.addItem(f"{kuerzel} – {name}" + (f"   ({folge})" if folge else ""), name)
            # Die Spalte ist schmal: die Liste so breit wie der längste Eintrag
            combo.view().setMinimumWidth(combo.view().sizeHintForColumn(0) + 30)
            combo.activated.connect(lambda _=0, c=combo: self._fertig(c))
            return combo
        if not self._darf_bearbeiten(index.row(), spalte):
            return None  # Saison ohne ausgefüllte Vorgänger-Saison: keine Eingabe
        if self._modus() == KOMPLEX and self.kulturen_zustand is not None:
            return self._kulturen_editor(parent, index)
        if self._modus() == MISCHFRUCHT and self.mischfrucht_zustand is not None:
            return self._mischfrucht_editor(parent, index)
        combo = QComboBox(parent)
        combo.setObjectName("zellen_editor")
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.addItem("")
        vorschlaege = self._vorschlaege(index.row(), spalte)
        combo.addItems(vorschlaege)
        self._scrollbar_zeigen(combo)
        combo.setToolTip(f"{len(vorschlaege)} Pflanzen zur Auswahl")
        completer = QCompleter(self._alle_namen(), combo)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        combo.setCompleter(completer)
        combo.lineEdit().setPlaceholderText("Pflanze wählen …")
        combo.activated.connect(lambda _=0, c=combo: self._fertig(c))
        return combo

    def _kulturen_editor(self, parent, index) -> KulturenEditor:
        """Editor mit allen Kulturen der Saison. Zeile und Spalte werden beim Signal neu gelesen,
        falls sich die Tabelle inzwischen verschoben hat."""
        zelle = QPersistentModelIndex(index)
        editor = KulturenEditor(lambda: self.kulturen_zustand(zelle.row(), zelle.column()), parent)
        editor.pflanze_gewaehlt.connect(lambda k, name: self.kultur_pflanze.emit(zelle.row(), zelle.column(), k, name))
        editor.monat_gewaehlt.connect(lambda k, monat: self.kultur_monat.emit(zelle.row(), zelle.column(), k, monat))
        editor.regel_gewuenscht.connect(self.regel_gewuenscht)
        editor.warnungen_gewuenscht.connect(
            lambda stelle: self.warnungen_gewuenscht.emit(zelle.row(), zelle.column(), stelle))
        editor.kultur_entfernen.connect(lambda: self.kultur_entfernen.emit(zelle.row(), zelle.column()))
        self.zellen_editor_neu.emit(editor, zelle)
        return editor

    def _mischfrucht_editor(self, parent, index) -> MischfruchtEditor:
        """Editor mit Hauptfrucht und Mischfrucht. Mit der Wahl der Mischfrucht (oder "Ohne Mischfrucht")
        ist die Zelle fertig, ein per Doppelklick geöffneter Editor schließt sich dann."""
        zelle = QPersistentModelIndex(index)
        editor = MischfruchtEditor(lambda: self.mischfrucht_zustand(zelle.row(), zelle.column()), parent)
        editor.hauptfrucht_gewaehlt.connect(lambda name: self.misch_hauptfrucht.emit(zelle.row(), zelle.column(), name))

        def mischfrucht(name: str) -> None:
            self.misch_mischfrucht.emit(zelle.row(), zelle.column(), name)
            # Nach dem laufenden Signal schließen (bei dauerhaften Editoren macht das die Tabelle)
            QTimer.singleShot(0, lambda: self.closeEditor.emit(editor) if not sip.isdeleted(editor) else None)

        editor.mischfrucht_gewaehlt.connect(mischfrucht)
        self.zellen_editor_neu.emit(editor, zelle)
        return editor

    def eventFilter(self, editor, event):
        """Solange das Dropdown der Zelle geöffnet ist, darf der Verlust des Fokus den Editor nicht schließen.
        In den größeren Zellen-Editoren bestätigt Enter nur die Eingabe, der Editor bleibt offen
        (Monat bzw. Mischfrucht wählen)."""
        if (isinstance(editor, ZellenEditor) and event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            return True
        if (event.type() == QEvent.Type.FocusOut and isinstance(editor, QComboBox)
                and (editor.view().isVisible() or QApplication.activePopupWidget() is not None)):
            return False
        return super().eventFilter(editor, event)

    @staticmethod
    def _scrollbar_zeigen(combo: QComboBox) -> None:
        """Immer sichtbare Scrollleiste: ihre Länge zeigt, wie viele Einträge zur Auswahl stehen."""
        combo.setMaxVisibleItems(8)
        combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

    def _fertig(self, combo: QComboBox) -> None:
        self.commitData.emit(combo)
        self.closeEditor.emit(combo)

    def updateEditorGeometry(self, editor, option, index):
        if isinstance(editor, ZellenEditor):
            editor.platzieren(option.rect)
            return
        rechteck = option.rect
        rechteck.setHeight(max(rechteck.height(), ZEILENHOEHE - 4))
        editor.setGeometry(rechteck)

    def setEditorData(self, editor, index):
        if isinstance(editor, ZellenEditor):
            editor.aktualisieren()  # auch nach jeder Änderung der Zelle, solange der Editor offen ist
            return
        if index.column() == SPALTE_AUFBAU and isinstance(editor, QComboBox):
            editor.setCurrentIndex(max(0, editor.findData(index.data(ROLLE_AUFBAUART))))
        elif isinstance(editor, QComboBox):
            text = erster_name(index.data() or "")  # bearbeitet wird die erste Kultur, weitere bleiben
            gefunden = editor.findText(text, Qt.MatchFlag.MatchFixedString)
            if gefunden >= 0:
                editor.setCurrentIndex(gefunden)  # Dropdown zeigt die aktuelle Pflanze markiert
            editor.setEditText(text)
            editor.lineEdit().selectAll()
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, ZellenEditor):
            return  # jede Auswahl ist schon gespeichert
        if index.column() == SPALTE_AUFBAU and isinstance(editor, QComboBox):
            model.setData(index, editor.currentData(), ROLLE_AUFBAUART)
        elif isinstance(editor, QComboBox):
            model.setData(index, editor.currentText())
        else:
            super().setModelData(editor, model, index)


class FruchtfolgeTabelle(QTableWidget):
    """Tabelle, die die Entf-Taste meldet (wenn keine Zelle im Bearbeitungsmodus ist).

    Sie ist nur so hoch wie ihre Zeilen, damit „+ Beet“ direkt darunter steht. Reicht der Platz nicht,
    wird sie kleiner und scrollt."""
    entf_gedrueckt = pyqtSignal()
    humus_geklickt = pyqtSignal(int)                 # Humus-Bewertung in der Beet-Spalte: Zeile
    zeichen_geklickt = pyqtSignal(int, int, QPoint)  # Ausrufezeichen: Zeile, Spalte, Stelle für die Liste (global)

    def __init__(self, *args):
        super().__init__(*args)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.verticalHeader().sectionResized.connect(lambda *_: self.updateGeometry())
        self.horizontalScrollBar().rangeChanged.connect(lambda *_: self.updateGeometry())
        self.model().rowsInserted.connect(lambda *_: self.updateGeometry())
        self.model().rowsRemoved.connect(lambda *_: self.updateGeometry())

    def sizeHint(self):
        groesse = super().sizeHint()
        hoehe = 2 * self.frameWidth() + self.verticalHeader().length()
        if not self.horizontalHeader().isHidden():
            hoehe += self.horizontalHeader().sizeHint().height()
        if self.horizontalScrollBar().maximum() > 0:
            hoehe += self.horizontalScrollBar().sizeHint().height()
        groesse.setHeight(hoehe)
        return groesse

    def bearbeitet_gerade(self, index) -> bool:
        """Ist für diese Zelle ein Editor offen, der nicht dauerhaft ist (Doppelklick, Taste)?"""
        return (self.state() == QAbstractItemView.State.EditingState and index == self.currentIndex()
                and not QAbstractItemView.isPersistentEditorOpen(self, index))

    def _haengenden_zustand_loesen(self) -> None:
        """Sicherheitsnetz: Qt meldet "wird bearbeitet", obwohl kein normaler Editor mehr offen ist.
        Dann öffnet sich kein Editor mehr (nur dauerhafte Editoren liegen noch in der Tabelle)."""
        if self.state() != QAbstractItemView.State.EditingState:
            return
        for kind in self.viewport().children():
            if isinstance(kind, QWidget) and kind.isVisible():
                sichtbar = kind.geometry().intersected(self.viewport().rect())  # kann über den Rand ragen
                index = self.indexAt(sichtbar.topLeft() + QPoint(1, 1))
                if index.isValid() and not QAbstractItemView.isPersistentEditorOpen(self, index):
                    return  # ein normaler Editor ist offen
        self.setState(QAbstractItemView.State.NoState)

    def _zeichen_bei(self, stelle: QPoint):
        """Zelle, deren Ausrufezeichen an dieser Stelle liegt, sonst None."""
        index = self.indexAt(stelle)
        if index.isValid() and index.data(ROLLE_WARNUNG) and zeichen_rechteck(self.visualRect(index)).contains(stelle):
            return index
        return None

    def _humus_bei(self, stelle: QPoint):
        """Beet-Zelle, deren Humus-Bewertung an dieser Stelle liegt, sonst None."""
        index = self.indexAt(stelle)
        if index.isValid() and index.column() == SPALTE_BEET and index.data(ROLLE_HUMUS):
            if humus_rechteck(self.visualRect(index), self.font(), index.data(ROLLE_HUMUS)[0]).contains(stelle):
                return index
        return None

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        stelle = event.position().toPoint()
        if self._zeichen_bei(stelle) is not None or self._humus_bei(stelle) is not None:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().unsetCursor()

    def mousePressEvent(self, event):
        index = self._zeichen_bei(event.position().toPoint())
        if index is not None and event.button() == Qt.MouseButton.LeftButton:
            stelle = zeichen_rechteck(self.visualRect(index)).bottomLeft()
            self.zeichen_geklickt.emit(index.row(), index.column(), self.viewport().mapToGlobal(stelle))
            return  # nur die Liste öffnen, die Zelle weder markieren noch bearbeiten
        index = self._humus_bei(event.position().toPoint())
        if index is not None and event.button() == Qt.MouseButton.LeftButton:
            self.humus_geklickt.emit(index.row())
            return
        self._haengenden_zustand_loesen()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        stelle = event.position().toPoint()
        if self._zeichen_bei(stelle) is not None or self._humus_bei(stelle) is not None:
            return
        self._haengenden_zustand_loesen()
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        self._haengenden_zustand_loesen()
        if (event.key() == Qt.Key.Key_Delete
                and self.state() != QAbstractItemView.State.EditingState):
            self.entf_gedrueckt.emit()
            return
        super().keyPressEvent(event)


class FruchtfolgeTabelleView(QWidget):
    zelle_eingegeben = pyqtSignal(int, int, str)   # Zeile, Spalte (ab START_SPALTE), Text
    aufbauart_geaendert = pyqtSignal(int, str)     # Zeile, Name der Aufbauart
    saisons_geaendert = pyqtSignal(int)            # neue Anzahl Saisons
    beet_hinzufuegen = pyqtSignal(str)             # Aufbauart des neuen Beets
    beet_entfernen = pyqtSignal(int)
    fuellen_gewuenscht = pyqtSignal()
    versetzt_anlegen = pyqtSignal(list)            # markierte Zeilen
    verschieben = pyqtSignal(list, int)            # markierte Zeilen, Richtung (-1 nach rechts, +1 nach links)
    zyklus_kopieren = pyqtSignal(list)             # markierte Zeilen
    zellen_leeren = pyqtSignal(list)               # markierte Saison-Zellen als (Zeile, Spalte)
    inhalt_geaendert = pyqtSignal()                # irgendetwas in der Tabelle hat sich geändert
    beete_loeschen = pyqtSignal(list)              # Zeilen, deren Beetzelle markiert ist
    komplex_umgeschaltet = pyqtSignal(bool)        # Checkbox "Mehrere Kulturen pro Saison"
    mischfrucht_umgeschaltet = pyqtSignal(bool)    # Checkbox "Mischfrucht Vorschläge"
    zelle_gewaehlt = pyqtSignal(int, int)          # aktuelle Zelle (Zeile, Spalte), -1 wenn keine
    kultur_pflanze = pyqtSignal(int, int, int, str)  # Zellen-Editor: Zeile, Spalte, Kultur-Nr., Pflanze
    kultur_monat = pyqtSignal(int, int, int, int)    # Zellen-Editor: Zeile, Spalte, Kultur-Nr., Monat
    kultur_entfernen = pyqtSignal(int, int)          # Zellen-Editor: letzte Kultur der Zelle entfernen
    misch_hauptfrucht = pyqtSignal(int, int, str)    # Mischfrucht-Editor: Zeile, Spalte, Hauptfrucht
    humus_gewuenscht = pyqtSignal(int)               # Humus-Bewertung angeklickt: Zeile
    regel_gewuenscht = pyqtSignal(str)               # „Warum?“ im Zellen-Editor oder Kontextmenü: Schlüssel der Regel
    misch_mischfrucht = pyqtSignal(int, int, str)    # Mischfrucht-Editor: Zeile, Spalte, Mischfrucht (leer = ohne)

    def __init__(self, aufbauarten: dict[str, list[str]], kuerzel: dict[str, str],
                 alle_namen: Callable[[], list[str]],
                 vorschlaege: Callable[[int, int], list[str]],
                 darf_bearbeiten: Callable[[int, int], bool], parent=None):
        """aufbauarten: Name -> Abfolge der Zehrertypen (wird bei der Auswahl als Hinweis gezeigt)."""
        super().__init__(parent)
        self._gesperrt = False
        self._saison_breite = BREITE_SAISON
        self._kuerzel = kuerzel
        self._aufbauarten = dict(aufbauarten)
        self._farb_index = {name: i for i, name in enumerate(self._aufbauarten)}

        # --- Einstellungen (rechte Card, baut das Hauptfenster ein) ----------------------
        self.saison_anzahl = QSpinBox()
        self.saison_anzahl.setRange(1, 40)
        self.saison_anzahl.setValue(6)
        self.beschriftung_box = Umschalter(["Saisons", "Jahre"])
        self.beschriftung_box.setToolTip("Kopfzeile der Tabelle: Saison 1, 2, … oder Jahreszahlen")
        self.startjahr = QSpinBox()
        self.startjahr.setRange(1900, 2200)
        self.startjahr.setValue(date.today().year)
        self.komplex_box = QCheckBox("Mehrere Kulturen pro Saison")
        self.komplex_box.setToolTip("Mehrere Kulturen nacheinander in einer Saison planen.\n"
                                    "Doppelklick auf eine Saison-Zelle: Pflanzen und Beetstart-Monat wählen,\n"
                                    "mit „+ Kultur“ / „− Kultur“ weitere Kulturen planen.\n"
                                    "Fertige Kulturen zum Ändern anklicken.\n"
                                    "Rotes Ausrufezeichen: Warnungen ansehen, ein Klick darauf öffnet die Regel.\n"
                                    "Die Aussaattabelle darunter zeigt die Kulturen der markierten Zelle.\n"
                                    "Geprüft werden Anbaupausen, der Abstand zwischen Starkzehrern und ob das Beet frei ist.\n"
                                    "Die Aufbauart gibt hier nur die Länge des Zyklus vor.\n\n"
                                    "Nicht zusammen mit „Mischfrucht Vorschläge“ möglich.")
        self.mischfrucht_box = QCheckBox("Mischfrucht Vorschläge")
        self.mischfrucht_box.setToolTip(
            "Nach der Hauptfrucht eine passende Mischfrucht wählen, die sich das Beet mit ihr teilt.\n"
            "Vorgeschlagen wird nur, was auch zur Fruchtfolge des Beets passt.\n\n"
            + "\n".join(f"{rubrik.capitalize()}: {text}" for rubrik, text in RUBRIKEN.items())
            + "\n\nNicht zusammen mit „Mehrere Kulturen pro Saison“ möglich.")
        # Beetgröße des markierten Beets (gilt für alle Saisons, die Reihen laufen längs)
        self.breite_box = self._groessen_box("Beetbreite in Metern (gilt für alle Saisons des markierten Beets)")
        self.laenge_box = self._groessen_box("Beetlänge in Metern. Die Reihen laufen immer längs des Beets.")
        self.btn_fuellen = QPushButton("Leere Zellen füllen")
        self.btn_fuellen.setToolTip("Leere Saisons hinter einer Startpflanze mit Gründüngung füllen\n"
                                    "(gleiche Zeilenlänge für alle Beete)")

        self.einstellungen = QWidget()
        spalte = QVBoxLayout(self.einstellungen)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        raster = QGridLayout()
        raster.setHorizontalSpacing(ABSTAND_MITTEL)
        raster.setVerticalSpacing(ABSTAND_MITTEL)
        raster.addWidget(leise("Saisons"), 0, 0)
        raster.addWidget(self.saison_anzahl, 0, 1)
        raster.addWidget(leise("Kopfzeile"), 1, 0)
        raster.addWidget(self.beschriftung_box, 1, 1)
        self._startjahr_label = leise("Startjahr")
        raster.addWidget(self._startjahr_label, 2, 0)
        raster.addWidget(self.startjahr, 2, 1)
        raster.setColumnStretch(1, 1)
        spalte.addLayout(raster)
        spalte.addWidget(self.komplex_box)
        spalte.addWidget(self.mischfrucht_box)
        spalte.addSpacing(ABSTAND_MITTEL)
        beet_titel = QLabel("Markiertes Beet")
        beet_titel.setObjectName("titel")
        spalte.addWidget(beet_titel)
        groesse = QGridLayout()
        groesse.setHorizontalSpacing(ABSTAND_MITTEL)
        groesse.setVerticalSpacing(ABSTAND_MITTEL)
        groesse.addWidget(leise("Breite"), 0, 0)
        groesse.addWidget(self.breite_box, 0, 1)
        groesse.addWidget(leise("Länge"), 1, 0)
        groesse.addWidget(self.laenge_box, 1, 1)
        groesse.setColumnStretch(1, 1)
        spalte.addLayout(groesse)
        spalte.addSpacing(ABSTAND_MITTEL)
        spalte.addWidget(self.btn_fuellen)
        spalte.addSpacing(ABSTAND_MITTEL)
        aufbau_titel = QLabel("Aufbauarten")
        aufbau_titel.setObjectName("titel")
        spalte.addWidget(aufbau_titel)
        spalte.addWidget(leise("\n".join(f"{kuerzel.get(n, n[:1])} = {n}: {self.folge_text(n)}"
                                           for n in self._aufbauarten)))
        spalte.addStretch()
        spalte.addWidget(leise("Rechtsklick auf ein Beet: versetzt anlegen, verschieben, Zyklus kopieren, "
                               "löschen. Entf leert markierte Zellen."))

        # --- Tabelle (mittlere Card) -----------------------------------------------------
        self.hinweis_label = QLabel("")
        self.hinweis_label.setObjectName("hinweis_warnung")
        self.hinweis_label.setWordWrap(True)
        self.hinweis_label.setVisible(False)

        self.tabelle = FruchtfolgeTabelle(0, START_SPALTE)
        self._delegate = ZellenDelegate(vorschlaege, alle_namen, darf_bearbeiten, kuerzel,
                                        self.modus, self.folge_text, self.tabelle)
        for signal, weiter in ((self._delegate.kultur_pflanze, self.kultur_pflanze),
                               (self._delegate.kultur_monat, self.kultur_monat),
                               (self._delegate.kultur_entfernen, self.kultur_entfernen)):
            signal.connect(lambda zeile, spalte, *_: self._in_arbeit_merken(zeile, spalte))  # vor dem Schreiben
            signal.connect(weiter)
        self._delegate.regel_gewuenscht.connect(self.regel_gewuenscht)
        self._delegate.warnungen_gewuenscht.connect(self._warnungen_zeigen)
        self._regel_quelle: Callable[[int, int], list[Regelmeldung]] = lambda _z, _s: []
        self._delegate.misch_hauptfrucht.connect(self._misch_hauptfrucht)
        self._delegate.misch_mischfrucht.connect(self._misch_mischfrucht)
        self.tabelle.setItemDelegate(self._delegate)
        hover_aktivieren(self.tabelle)
        self.tabelle.setShowGrid(False)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.verticalHeader().setDefaultSectionSize(ZEILENHOEHE)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tabelle.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        kopf = self.tabelle.horizontalHeader()
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        kopf.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        # „+ Beet“ direkt unter der Aufbau-Spalte: fragt gleich nach der Aufbauart
        self.btn_plus = QPushButton("+ Beet")
        self.btn_plus.setObjectName("plus_beet")
        self.btn_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_plus.setToolTip("Neues Beet anlegen und dabei die Aufbauart wählen")
        plus_zeile = QHBoxLayout()
        plus_zeile.setContentsMargins(0, 0, 0, 0)
        plus_zeile.addWidget(self.btn_plus)
        plus_zeile.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addWidget(self.hinweis_label)
        layout.addWidget(self.tabelle)
        layout.addLayout(plus_zeile)  # direkt unter der letzten Zeile
        layout.addStretch(1)          # der Rest der Card bleibt frei

        # Offene Editoren: in jeder Zeile steht der Editor schon in der ersten unausgefüllten Zelle
        # und (mehrere Kulturen) in der Zelle, in der gerade gearbeitet wurde
        self._offene: list[list] = []  # [QPersistentModelIndex, Ansicht, Zeilentexte]
        self._in_arbeit: QPersistentModelIndex | None = None
        self._zellen_editoren: list[tuple[QPersistentModelIndex, ZellenEditor]] = []
        self._misch_wahl: list[QPersistentModelIndex] = []  # Hauptfrucht gewählt, Mischfrucht noch offen
        self._editoren_timer = self._einmal_timer(self._offene_editoren_setzen)
        self._hoehen_timer = self._einmal_timer(self._alle_zeilenhoehen)
        self._verlassen_timer = self._einmal_timer(self._arbeit_verlassen)
        self._verlassen_timer.setInterval(150)
        QApplication.instance().focusChanged.connect(self._fokus_gewechselt)
        self._delegate.zellen_editor_neu.connect(self._zellen_editor_merken)
        self.inhalt_geaendert.connect(self._editoren_timer.start)
        self._delegate.closeEditor.connect(lambda *_: self._editoren_timer.start())

        self.tabelle.cellChanged.connect(self._zelle_geaendert)
        self.saison_anzahl.valueChanged.connect(self._saisons_aendern)
        self.beschriftung_box.currentIndexChanged.connect(lambda _=0: self._beschriftung_geaendert())
        self.startjahr.valueChanged.connect(lambda _=0: self._kopfzeile_setzen())
        self.btn_plus.clicked.connect(self._plus_menue)
        self.btn_fuellen.clicked.connect(self.fuellen_gewuenscht)
        self.tabelle.entf_gedrueckt.connect(self._entf)
        self.tabelle.zeichen_geklickt.connect(self._warnungen_zeigen)
        self.tabelle.humus_geklickt.connect(self.humus_gewuenscht)
        self.komplex_box.toggled.connect(self._komplex_umschalten)
        self.mischfrucht_box.toggled.connect(self._mischfrucht_umschalten)
        self.tabelle.currentCellChanged.connect(lambda z, s, _z, _s: self._andere_zelle(z, s))
        self.tabelle.currentCellChanged.connect(lambda z, s, _z, _s: self._misch_wahl_verlassen(z, s))
        self.tabelle.currentCellChanged.connect(lambda z, s, _z, _s: self.zelle_gewaehlt.emit(z, s))
        self.tabelle.currentCellChanged.connect(lambda z, _s, _z, _s2: self._groesse_anzeigen(z))
        self.breite_box.valueChanged.connect(lambda wert: self._groesse_setzen(ROLLE_BREITE, wert))
        self.laenge_box.valueChanged.connect(lambda wert: self._groesse_setzen(ROLLE_LAENGE, wert))
        self.tabelle.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabelle.customContextMenuRequested.connect(self._kontextmenue)

        self._saisons_aendern(self.saison_anzahl.value())
        self._groesse_anzeigen(-1)
        self._beschriftung_geaendert()

    # --- Aufbauart -------------------------------------------------------------
    def folge_text(self, aufbauart: str) -> str:
        """Zehrertyp-Folge als Hinweis, z. B. "Stark → Mittel → Schwach"."""
        return " → ".join(ZEHRER_KURZ.get(z, z) for z in self._aufbauarten.get(aufbauart, []))

    def aufbauart_text(self, aufbauart: str) -> str:
        return f"{self._kuerzel.get(aufbauart, aufbauart[:1])} – {aufbauart}   ({self.folge_text(aufbauart)})"

    def _plus_menue(self) -> None:
        """Auswahl der Aufbauart für das neue Beet, mit der Zehrertyp-Folge als Hinweis."""
        menue = QMenu(self)
        for name in self._aufbauarten:
            menue.addAction(self.aufbauart_text(name), lambda n=name: self.beet_hinzufuegen.emit(n))
        menue.exec(self.btn_plus.mapToGlobal(self.btn_plus.rect().bottomLeft()))

    def farben_auffrischen(self) -> None:
        """Nach einem Theme-Wechsel: Farbcode der Aufbauarten neu setzen (die Prüfung färbt die Zellen)."""
        for zeile in range(self.tabelle.rowCount()):
            self.setze_aufbauart(zeile, self.aufbauart_der_zeile(zeile))
        self.tabelle.viewport().update()

    @staticmethod
    def _groessen_box(tooltip: str) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setLocale(QLocale(QLocale.Language.German, QLocale.Country.Germany))
        box.setRange(0.1, 100.0)
        box.setDecimals(2)
        box.setSingleStep(0.1)
        box.setSuffix(" m")
        box.setToolTip(tooltip)
        return box

    # --- Beetgröße -----------------------------------------------------------
    def beetgroesse(self, zeile: int) -> tuple[float, float]:
        """(Breite, Länge) des Beets in Metern."""
        item = self.tabelle.item(zeile, SPALTE_BEET)
        if item is None:
            return STANDARD_BREITE, STANDARD_LAENGE
        return (float(item.data(ROLLE_BREITE) or STANDARD_BREITE),
                float(item.data(ROLLE_LAENGE) or STANDARD_LAENGE))

    def setze_beetgroesse(self, zeile: int, breite: float, laenge: float) -> None:
        item = self.tabelle.item(zeile, SPALTE_BEET)
        if item is None:
            return
        self._gesperrt = True
        item.setData(ROLLE_BREITE, float(breite))
        item.setData(ROLLE_LAENGE, float(laenge))
        item.setToolTip(f"Beetgröße {zahl_text(breite)} × {zahl_text(laenge)} m (Breite × Länge, Reihen längs)")
        self._gesperrt = False
        if zeile == self.tabelle.currentRow():
            self._groesse_anzeigen(zeile)

    def _groesse_anzeigen(self, zeile: int) -> None:
        """Die Felder der Kopfleiste zeigen die Größe des markierten Beets."""
        vorhanden = 0 <= zeile < self.tabelle.rowCount()
        breite, laenge = self.beetgroesse(zeile) if vorhanden else (STANDARD_BREITE, STANDARD_LAENGE)
        for box, wert in ((self.breite_box, breite), (self.laenge_box, laenge)):
            box.blockSignals(True)
            box.setValue(wert)
            box.setEnabled(vorhanden)
            box.blockSignals(False)

    def _groesse_setzen(self, rolle, wert: float) -> None:
        """Eingabe in der Kopfleiste: gilt für alle markierten Beete."""
        for zeile in self.markierte_zeilen():
            breite, laenge = self.beetgroesse(zeile)
            if rolle == ROLLE_BREITE:
                breite = wert
            else:
                laenge = wert
            self.setze_beetgroesse(zeile, breite, laenge)
        self.inhalt_geaendert.emit()

    # --- Aufbau ------------------------------------------------------------
    def zeilenanzahl(self) -> int:
        return self.tabelle.rowCount()

    def saisonanzahl(self) -> int:
        return self.tabelle.columnCount() - START_SPALTE

    def ist_komplex(self) -> bool:
        return self.komplex_box.isChecked()

    def ist_mischfrucht(self) -> bool:
        return self.mischfrucht_box.isChecked()

    def modus(self) -> str:
        return KOMPLEX if self.ist_komplex() else MISCHFRUCHT if self.ist_mischfrucht() else EINFACH

    def setze_kulturen_quelle(self, zustand: Callable[[int, int], ZellenZustand]) -> None:
        """Liefert dem Zellen-Editor (mehrere Kulturen) Auswahl und Prüfung einer Zelle."""
        self._delegate.kulturen_zustand = zustand

    def setze_regel_quelle(self, regeln: Callable[[int, int], list[Regelmeldung]]) -> None:
        """Liefert die Warnungen und Hinweise einer Zelle (Ausrufezeichen und Kontextmenü)."""
        self._regel_quelle = regeln

    def setze_mischfrucht_quelle(self, zustand: Callable[[int, int], MischfruchtZustand]) -> None:
        """Liefert dem Mischfrucht-Editor Hauptfrucht und Vorschläge einer Zelle."""
        self._delegate.mischfrucht_zustand = zustand

    def _komplex_umschalten(self, an: bool) -> None:
        self.mischfrucht_box.setEnabled(not an)  # zwei verschiedene Anbaukonzepte, nie beide zugleich
        self._ansicht_wechseln()
        self.komplex_umgeschaltet.emit(an)
        self._editoren_timer.start()

    def _mischfrucht_umschalten(self, an: bool) -> None:
        self.komplex_box.setEnabled(not an)
        self._ansicht_wechseln()
        self.mischfrucht_umgeschaltet.emit(an)
        self._editoren_timer.start()

    def _ansicht_wechseln(self) -> None:
        """Breitere, höhere Zellen, damit mehrere Kulturen untereinander lesbar sind."""
        self._misch_wahl.clear()
        self._in_arbeit = None
        if self.tabelle.state() == QAbstractItemView.State.EditingState:
            zeile, spalte = self.aktuelle_zelle()
            self.tabelle.setCurrentCell(-1, -1)  # offenen Editor schließen, er passt nicht zur neuen Ansicht
            self.tabelle.setCurrentCell(zeile, spalte)
        self._offene_editoren_schliessen()  # Dropdown bzw. Zellen-Editor passen nicht zur neuen Ansicht
        self._saison_breite = BREITE_SAISON if self.modus() == EINFACH else BREITE_SAISON_EDITOR
        self.tabelle.verticalHeader().setDefaultSectionSize(self._mindesthoehe())
        self._alle_zeilenhoehen()
        self._kopfzeile_setzen()

    def _mindesthoehe(self) -> int:
        if self.modus() == EINFACH:
            return ZEILENHOEHE
        return ZellenDelegate.kasten_hoehe(self.tabelle.fontMetrics(), KULTUREN_MIN)

    def _zeilenhoehe_anpassen(self, zeile: int) -> None:
        """Einfache Tabelle: feste Höhe, mit Mischfrucht zwei Textzeilen. Mehrere Kulturen: so hoch, dass
        alle Kulturen untereinander passen. Ein offener Zellen-Editor passt immer in die Zeile (er liegt
        dann nicht über anderen Zeilen)."""
        zellen = [zelle_lesen(text) for text in self.zeile_texte(zeile)]
        modus = self.modus()
        hoehe = self._mindesthoehe()
        if modus == KOMPLEX:
            grau = [self.tabelle.item(zeile, START_SPALTE + s).data(ROLLE_UEBERHANG) or ([], [])
                    if self.tabelle.item(zeile, START_SPALTE + s) else ([], []) for s in range(len(zellen))]
            kulturen = max([len(zelle) + len(oben) + len(unten) for zelle, (oben, unten) in zip(zellen, grau)]
                           + [KULTUREN_MIN])
            hoehe = ZellenDelegate.kasten_hoehe(self.tabelle.fontMetrics(), kulturen)
        elif any(kultur.misch for zelle in zellen for kultur in zelle):
            hoehe = ZellenDelegate.kasten_hoehe(self.tabelle.fontMetrics(), 2)
        if modus != EINFACH:
            for zelle, editor in self._zellen_editoren:
                if zelle.isValid() and zelle.row() == zeile and not sip.isdeleted(editor):
                    hoehe = max(hoehe, editor.height() + 1)
        if self.tabelle.rowHeight(zeile) != hoehe:
            self.tabelle.setRowHeight(zeile, hoehe)

    def _alle_zeilenhoehen(self) -> None:
        for zeile in range(self.tabelle.rowCount()):
            self._zeilenhoehe_anpassen(zeile)

    # --- Offene Editoren -------------------------------------------------------
    def _einmal_timer(self, ziel) -> QTimer:
        """Später ausführen (nach dem laufenden Signal), mehrere Aufrufe zählen als einer."""
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(0)
        timer.timeout.connect(ziel)
        return timer

    def _zellen_editor_merken(self, editor: ZellenEditor, zelle: QPersistentModelIndex) -> None:
        """Jeder Zellen-Editor (offen oder per Doppelklick) macht seine Zeile so hoch, wie er ist."""
        self._zellen_editoren.append((zelle, editor))
        editor.groesse_geaendert.connect(self._hoehen_timer.start)
        editor.destroyed.connect(lambda _=None, e=editor: self._zellen_editor_weg(e))
        self._hoehen_timer.start()

    def _zellen_editor_weg(self, editor) -> None:
        self._zellen_editoren = [(z, e) for z, e in self._zellen_editoren if e is not editor]
        if not sip.isdeleted(self._hoehen_timer):  # beim Beenden ist die Tabelle schon weg
            self._hoehen_timer.start()
            self._editoren_timer.start()  # ein geschlossener Doppelklick-Editor kann jetzt dauerhaft öffnen

    # Mischfrucht: Nach der Hauptfrucht bleibt der Editor in seiner Zelle, bis die Mischfrucht gewählt oder
    # abgelehnt ist. Klickt der Nutzer in eine andere Zelle, geht es dort ohne Mischfrucht weiter.
    def _misch_hauptfrucht(self, zeile: int, spalte: int, name: str) -> None:
        zelle = QPersistentModelIndex(self.tabelle.model().index(zeile, spalte))
        if any(eintrag[0] == zelle for eintrag in self._offene) and zelle not in self._misch_wahl:
            self._misch_wahl.append(zelle)
        self.misch_hauptfrucht.emit(zeile, spalte, name)

    def _misch_mischfrucht(self, zeile: int, spalte: int, name: str) -> None:
        self._misch_wahl = [z for z in self._misch_wahl if z.isValid() and z.row() != zeile]
        self.misch_mischfrucht.emit(zeile, spalte, name)
        self._editoren_timer.start()

    def _misch_wahl_verlassen(self, zeile: int, spalte: int) -> None:
        bleibt = [z for z in self._misch_wahl if z.isValid() and (z.row(), z.column()) == (zeile, spalte)]
        if bleibt != self._misch_wahl:
            self._misch_wahl = bleibt
            self._editoren_timer.start()

    # Mehrere Kulturen: Ist die Saison fertig, öffnet sich die nächste. Die eben bearbeitete Zelle bleibt trotzdem
    # offen (zum Beispiel für "+ Kultur"), bis der Nutzer in eine andere Zelle geht.
    def _in_arbeit_merken(self, zeile: int, spalte: int) -> None:
        zelle = QPersistentModelIndex(self.tabelle.model().index(zeile, spalte))
        if any(eintrag[0] == zelle for eintrag in self._offene):  # Doppelklick-Editoren bleiben ohnehin offen
            self._in_arbeit = zelle

    def _andere_zelle(self, zeile: int, spalte: int) -> None:
        """Eine andere Zelle ist markiert: Die eben bearbeitete ist damit fertig."""
        zelle = self._in_arbeit
        if zelle is not None and zeile >= 0 and (zeile, spalte) != (zelle.row(), zelle.column()):
            self._in_arbeit = None
            self._editoren_timer.start()

    def _fokus_gewechselt(self, _alt, _neu) -> None:
        if self._in_arbeit is not None and not sip.isdeleted(self._verlassen_timer):
            self._verlassen_timer.start()

    def _arbeit_verlassen(self) -> None:
        """Schließt die fertige Zelle, wenn der Nutzer inzwischen woanders in der Tabelle arbeitet."""
        if self._in_arbeit is None:
            return
        if QApplication.activePopupWidget() is not None:  # eine offene Liste soll nicht verrutschen
            self._verlassen_timer.start()
            return
        if self._in_arbeit.isValid():
            fokus = QApplication.focusWidget()
            if fokus is None or not (fokus is self.tabelle or self.tabelle.isAncestorOf(fokus)):
                return  # Fokus außerhalb der Tabelle, zum Beispiel im Menü: offen lassen
            if self._hat_fokus(self._in_arbeit):
                return
            if fokus is self.tabelle and self.aktuelle_zelle() == (self._in_arbeit.row(), self._in_arbeit.column()):
                return
        self._in_arbeit = None
        self._editoren_timer.start()
        self.zelle_gewaehlt.emit(*self.aktuelle_zelle())

    def _ziel_spalte(self, zeile: int) -> int | None:
        """Erste unausgefüllte Saison der Zeile: leer, eine Hauptfrucht, deren Mischfrucht gerade gewählt wird,
        oder (mehrere Kulturen) eine Kultur ohne Beetstart, für die ein Monat wählbar ist.
        None: alles ausgefüllt."""
        for zelle in self._misch_wahl:
            if zelle.isValid() and zelle.row() == zeile and self.text(zeile, zelle.column()).strip():
                return zelle.column()
        komplex = self.ist_komplex() and self._delegate.kulturen_zustand is not None
        for spalte in range(START_SPALTE, self.tabelle.columnCount()):
            text = self.text(zeile, spalte).strip()
            if not text:
                return spalte
            if komplex and any(k.monat is None for k in zelle_lesen(text)):
                zustand = self._delegate.kulturen_zustand(zeile, spalte)
                if any(k.name and not k.monat and not k.monat_fest and k.monat_optionen for k in zustand.kulturen):
                    return spalte
        return None

    def _offene_editoren_setzen(self) -> None:
        """Öffnet in jeder Zeile den Editor (Dropdown bzw. Zellen-Editor) in der ersten unausgefüllten Zelle.
        Ein offener Editor bleibt, solange seine Zelle das Ziel ist oder dort gearbeitet wird; das Dropdown der einfachen Tabelle wird
        bei jeder Änderung der Zeile neu gebaut, damit seine Vorschläge stimmen."""
        modus = self.modus()
        self._offene = [e for e in self._offene if e[0].isValid()]  # gelöschte Zeilen
        for zeile in range(self.tabelle.rowCount()):
            ziel = self._ziel_spalte(zeile)
            texte = self.zeile_texte(zeile)
            bleibt = self._bleibt_offen(zeile)
            eintrag = None
            hier_gearbeitet = False
            for offen in [e for e in self._offene if e[0].row() == zeile]:
                spalte = offen[0].column()
                if (spalte not in (ziel, bleibt) or offen[1] != modus or (modus == EINFACH and offen[2] != texte)):
                    hier_gearbeitet = hier_gearbeitet or self._hat_fokus(offen[0])
                    self._editor_schliessen(offen)
                    continue
                if spalte == ziel:
                    eintrag = offen
                else:
                    hier_gearbeitet = hier_gearbeitet or self._hat_fokus(offen[0])
                if offen[2] != texte:  # Zeile geändert: Vorschläge neu berechnen
                    for zelle, editor in self._zellen_editoren:
                        if zelle == offen[0] and not sip.isdeleted(editor):
                            editor.aktualisieren()
                offen[2] = texte
            if eintrag is None and ziel is not None:
                item = self.tabelle.item(zeile, ziel)
                # Ist die Zelle gerade per Doppelklick offen, würde Qt diesen Editor zum dauerhaften machen und
                # danach im Zustand "wird bearbeitet" hängen bleiben (kein Editor ließ sich mehr öffnen).
                # Dann erst nach dem Schließen öffnen (closeEditor startet den Timer erneut).
                if item is not None and not self.tabelle.bearbeitet_gerade(self.tabelle.indexFromItem(item)):
                    self.tabelle.openPersistentEditor(item)
                    self._offene.append([QPersistentModelIndex(self.tabelle.indexFromItem(item)), modus, texte])
                    if hier_gearbeitet:  # die nächste Saison kann außerhalb des Fensters liegen
                        self.tabelle.scrollToItem(item)

    def _bleibt_offen(self, zeile: int) -> int | None:
        """Spalte der Zelle, in der gerade gearbeitet wird, auch wenn sie schon ausgefüllt ist."""
        zelle = self._in_arbeit
        if zelle is not None and zelle.isValid() and zelle.row() == zeile and self.text(zeile, zelle.column()).strip():
            return zelle.column()
        return None

    def _hat_fokus(self, zelle: QPersistentModelIndex) -> bool:
        """Arbeitet der Nutzer gerade im Editor dieser Zelle?"""
        editor = self.tabelle.indexWidget(self.tabelle.model().index(zelle.row(), zelle.column()))
        fokus = QApplication.focusWidget()
        return editor is not None and fokus is not None and (fokus is editor or editor.isAncestorOf(fokus))

    def _editor_schliessen(self, eintrag) -> None:
        if eintrag[0].isValid():
            item = self.tabelle.item(eintrag[0].row(), eintrag[0].column())
            if item is not None:
                self.tabelle.closePersistentEditor(item)
        self._offene.remove(eintrag)

    def _offene_editoren_schliessen(self) -> None:
        for eintrag in list(self._offene):
            self._editor_schliessen(eintrag)

    def aktuelle_zelle(self) -> tuple[int, int]:
        return self.tabelle.currentRow(), self.tabelle.currentColumn()

    def markierte_zeilen(self) -> list[int]:
        """Zeilen, in denen mindestens eine Zelle markiert ist (aufsteigend, ohne Doppelte)."""
        zeilen = {index.row() for index in self.tabelle.selectedIndexes()}
        if not zeilen and self.tabelle.currentRow() >= 0:
            zeilen = {self.tabelle.currentRow()}
        return sorted(zeilen)

    def _entf(self) -> None:
        """Entf: markierte Beetzellen löschen das ganze Beet, markierte Saison-Zellen werden geleert."""
        indizes = self.tabelle.selectedIndexes()
        beete = sorted({i.row() for i in indizes if i.column() == SPALTE_BEET})
        zellen = [(i.row(), i.column()) for i in indizes if i.column() >= START_SPALTE]
        if zellen:
            self.zellen_leeren.emit(zellen)
        elif beete:
            self.beete_loeschen.emit(beete)

    def _regeln_eintragen(self, menue: QMenu, zeile: int, spalte: int) -> bool:
        """Kurze Warnungen und Hinweise der Zelle, ein Klick öffnet die Regel. False, wenn es keine gibt."""
        meldungen = self._regel_quelle(zeile, spalte)
        menue.setToolTipsVisible(True)
        for ueberschrift, warnung in (("Nicht empfohlen", True), ("Gut zu wissen", False)):
            passend = [m for m in meldungen if m.warnung == warnung]
            if passend:
                menue.addAction(ueberschrift).setEnabled(False)  # Überschrift, nicht wählbar
            for m in passend:
                eintrag = menue.addAction(f"{m.kurz}  ›", lambda _=False, regel=m.regel: self.regel_gewuenscht.emit(regel))
                eintrag.setToolTip(m.text)
        return bool(meldungen)

    def _warnungen_zeigen(self, zeile: int, spalte: int, stelle: QPoint) -> None:
        """Klick auf das rote Ausrufezeichen: Liste der Warnungen direkt darunter."""
        menue = QMenu(self)
        menue.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if self._regeln_eintragen(menue, zeile, spalte):
            menue.popup(stelle)

    def _kontextmenue(self, position) -> None:
        index = self.tabelle.indexAt(position)
        if index.isValid() and index.row() not in self.markierte_zeilen():
            self.tabelle.selectRow(index.row())
        zeilen = self.markierte_zeilen()
        menue = QMenu(self)
        if index.isValid() and self._regeln_eintragen(menue, index.row(), index.column()):
            menue.addSeparator()
        menue.addAction("Fruchtfolgeglieder versetzt anlegen", lambda: self.versetzt_anlegen.emit(zeilen))
        menue.addAction("◀ Nach links verschieben", lambda: self.verschieben.emit(zeilen, 1))
        menue.addAction("Nach rechts verschieben ▶", lambda: self.verschieben.emit(zeilen, -1))
        menue.addAction("Zyklus kopieren", lambda: self.zyklus_kopieren.emit(zeilen))
        menue.addSeparator()
        loeschen = menue.addAction("Beet löschen" if len(zeilen) == 1 else "Markierte Beete löschen",
                                   lambda: self.beete_loeschen.emit(zeilen))
        loeschen.setToolTip("Wie die Entf-Taste auf der Beet-Zelle, mit Rückfrage")
        loeschen.setEnabled(bool(zeilen))
        menue.exec(self.tabelle.viewport().mapToGlobal(position))

    def zeile_anfuegen(self, beet_name: str, aufbauart: str, position: int | None = None,
                       groesse: tuple[float, float] = (STANDARD_BREITE, STANDARD_LAENGE)) -> None:
        """Fügt ein Beet am Ende ein, oder bei position davor (also direkt unter dem Beet position - 1)."""
        self._gesperrt = True
        zeile = self.tabelle.rowCount() if position is None else position
        self.tabelle.insertRow(zeile)
        for spalte in range(self.tabelle.columnCount()):
            self.tabelle.setItem(zeile, spalte, self._neues_item(beet_name if spalte == SPALTE_BEET else ""))
        self._gesperrt = False
        self.setze_aufbauart(zeile, aufbauart)
        self.setze_beetgroesse(zeile, *groesse)
        self.inhalt_geaendert.emit()

    def alle_zeilen_texte(self) -> list[list[str]]:
        return [self.zeile_texte(z) for z in range(self.zeilenanzahl())]

    def beet_namen(self) -> list[str]:
        return [self.text(z, SPALTE_BEET) for z in range(self.zeilenanzahl())]

    def saison_titel(self, saison: int) -> str:
        """Beschriftung der Saison-Spalte (Saison 1 oder Jahreszahl)."""
        kopf = self.tabelle.horizontalHeaderItem(START_SPALTE + saison)
        if kopf:
            return kopf.text()
        return str(self.startjahr.value() + saison) if self.beschriftung_box.currentIndex() == 1 \
            else f"Saison {saison + 1}"

    def hervorhebung_setzen(self, name: str | None) -> None:
        """Markiert alle Zellen mit dieser Pflanze farbig (None schaltet die Markierung aus)."""
        self._delegate.hervorgehoben = (name or "").strip().casefold()
        self.tabelle.viewport().update()

    def zeile_texte(self, zeile: int) -> list[str]:
        """Texte aller Saisons einer Zeile."""
        return [self.text(zeile, s) for s in range(START_SPALTE, START_SPALTE + self.saisonanzahl())]

    def setze_saisonanzahl(self, anzahl: int) -> None:
        self.saison_anzahl.setValue(anzahl)  # fügt Spalten hinzu, meldet saisons_geaendert

    @staticmethod
    def _neues_item(text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setData(ROLLE_LETZTER_WERT, text)
        return item

    def zeile_entfernen(self, zeile: int) -> None:
        self.tabelle.removeRow(zeile)
        self.inhalt_geaendert.emit()

    def _saisons_aendern(self, anzahl: int) -> None:
        self._gesperrt = True
        spalten = anzahl + START_SPALTE
        alt = self.tabelle.columnCount()
        self.tabelle.setColumnCount(spalten)
        for zeile in range(self.tabelle.rowCount()):
            for spalte in range(alt, spalten):
                self.tabelle.setItem(zeile, spalte, self._neues_item(""))
        self._gesperrt = False
        self._kopfzeile_setzen()
        self.saisons_geaendert.emit(anzahl)
        self.inhalt_geaendert.emit()

    def zeige_hinweis(self, text: str, saisons_markieren: bool = False) -> None:
        """Farbiger Hinweis über der Tabelle (leerer Text blendet ihn aus).
        saisons_markieren: die Saison-Anzahl mitfärben (zu wenige Saisons)."""
        self.hinweis_label.setText(text)
        self.hinweis_label.setVisible(bool(text))
        self.saison_anzahl.setProperty("warnung", saisons_markieren)  # Farbe aus dem Theme (style.qss)
        self.saison_anzahl.style().unpolish(self.saison_anzahl)
        self.saison_anzahl.style().polish(self.saison_anzahl)

    def _beschriftung_geaendert(self) -> None:
        jahre = self.beschriftung_box.currentIndex() == 1
        self.startjahr.setVisible(jahre)  # Startjahr nur, wenn die Kopfzeile Jahreszahlen zeigt
        self._startjahr_label.setVisible(jahre)
        self._kopfzeile_setzen()

    def _kopfzeile_setzen(self) -> None:
        jahre = self.beschriftung_box.currentIndex() == 1
        titel = ["Aufbau", "Beet"]
        for i in range(self.saisonanzahl()):
            titel.append(str(self.startjahr.value() + i) if jahre else f"Saison {i + 1}")
        self.tabelle.setHorizontalHeaderLabels(titel)
        kopf = self.tabelle.horizontalHeader()
        for spalte in range(self.tabelle.columnCount()):
            breite = (BREITE_AUFBAU if spalte == SPALTE_AUFBAU else BREITE_BEET if spalte == SPALTE_BEET
                      else self._saison_breite)
            kopf.resizeSection(spalte, breite)

    # --- Stand (Tabellenblätter) ----------------------------------------------
    def _bearbeitung_beenden(self) -> None:
        """Offenen Editor übernehmen und schließen (Qt übernimmt beim Wechsel der aktuellen Zelle)."""
        if self.tabelle.state() == QAbstractItemView.State.EditingState:
            self.tabelle.setCurrentCell(-1, -1)

    def stand(self, bearbeitung_beenden: bool = True) -> Tabellenstand:
        """Alles, was diese Tabelle ausmacht (Einstellungen und alle Beete).
        bearbeitung_beenden=False: nur lesen, ein offener Editor bleibt offen (Prüfung auf Änderungen)."""
        if bearbeitung_beenden:
            self._bearbeitung_beenden()
        return Tabellenstand(
            saisons=self.saisonanzahl(),
            jahreszahlen=self.beschriftung_box.currentIndex() == 1,
            startjahr=self.startjahr.value(),
            komplex=self.ist_komplex(),
            mischfrucht=self.mischfrucht_box.isChecked(),
            beete=[BeetStand(self.text(z, SPALTE_BEET), self.aufbauart_der_zeile(z), self.zeile_texte(z),
                             *self.beetgroesse(z), self.kompost(z))
                   for z in range(self.zeilenanzahl())],
        )

    def stand_setzen(self, stand: Tabellenstand) -> None:
        """Ersetzt den ganzen Inhalt durch stand (Prüfen und Markieren macht der Controller)."""
        self._bearbeitung_beenden()
        self.tabelle.setCurrentCell(-1, -1)
        self.tabelle.setRowCount(0)
        # Erst ausschalten, dann einschalten: beide zugleich gibt es nicht (ältere Projekte: mehrere Kulturen gilt)
        mischfrucht = stand.mischfrucht and not stand.komplex
        for box, an in sorted(((self.komplex_box, stand.komplex), (self.mischfrucht_box, mischfrucht)),
                              key=lambda eintrag: eintrag[1]):
            box.setChecked(an)
        self.beschriftung_box.setCurrentIndex(1 if stand.jahreszahlen else 0)
        self.startjahr.setValue(stand.startjahr)
        self.saison_anzahl.setValue(stand.saisons)
        for beet in stand.beete:
            self.zeile_anfuegen(beet.name, beet.aufbauart, groesse=(beet.breite, beet.laenge))
            zeile = self.zeilenanzahl() - 1
            for saison, text in enumerate(beet.zellen[:self.saisonanzahl()]):
                if text:
                    self.setze_text(zeile, START_SPALTE + saison, text)
            for saison, liter in enumerate(beet.kompost[:self.saisonanzahl()]):
                self.setze_kompost(zeile, START_SPALTE + saison, liter)
            self._zeilenhoehe_anpassen(zeile)
        self.inhalt_geaendert.emit()

    # --- Zellen ------------------------------------------------------------
    def _zelle_geaendert(self, zeile: int, spalte: int) -> None:
        if self._gesperrt or spalte == SPALTE_BEET:
            return
        if spalte == SPALTE_AUFBAU:
            self.setze_aufbauart(zeile, self.tabelle.item(zeile, spalte).data(ROLLE_AUFBAUART))
            self.aufbauart_geaendert.emit(zeile, self.aufbauart_der_zeile(zeile))
            return
        self.zelle_eingegeben.emit(zeile, spalte, self.text(zeile, spalte))

    def aufbauart_der_zeile(self, zeile: int) -> str:
        return self.tabelle.item(zeile, SPALTE_AUFBAU).data(ROLLE_AUFBAUART)

    def setze_aufbauart(self, zeile: int, aufbauart: str) -> None:
        """Zeigt Kürzel und Farbcode der Aufbauart in der ersten Spalte."""
        item = self.tabelle.item(zeile, SPALTE_AUFBAU)
        self._gesperrt = True
        item.setData(ROLLE_AUFBAUART, aufbauart)
        item.setText(self._kuerzel.get(aufbauart, aufbauart[:1]))
        item.setToolTip(aufbauart)
        index = self._farb_index.get(aufbauart)
        if index is None:
            item.setData(Qt.ItemDataRole.BackgroundRole, None)
        else:
            item.setBackground(QBrush(verwaltung().aufbau_farbe(index)))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self._gesperrt = False

    def text(self, zeile: int, spalte: int) -> str:
        item = self.tabelle.item(zeile, spalte)
        return item.text() if item else ""

    def letzter_wert(self, zeile: int, spalte: int) -> str:
        """Zuletzt angenommener Text der Zelle (vor der aktuellen Eingabe)."""
        item = self.tabelle.item(zeile, spalte)
        return (item.data(ROLLE_LETZTER_WERT) or "") if item else ""

    def setze_text(self, zeile: int, spalte: int, text: str) -> None:
        self._gesperrt = True
        item = self.tabelle.item(zeile, spalte)
        if item is None:
            item = self._neues_item("")
            self.tabelle.setItem(zeile, spalte, item)
        item.setText(text)
        item.setData(ROLLE_LETZTER_WERT, text)
        if not text.strip():
            item.setData(ROLLE_KOMPOST, None)
        self._gesperrt = False
        if spalte >= START_SPALTE:
            self._zeilenhoehe_anpassen(zeile)
        self.inhalt_geaendert.emit()

    def kompost(self, zeile: int) -> list[float]:
        """Kompost je Saison in Litern je m²."""
        items = [self.tabelle.item(zeile, s) for s in range(START_SPALTE, START_SPALTE + self.saisonanzahl())]
        return [float(item.data(ROLLE_KOMPOST) or 0) if item else 0.0 for item in items]

    def setze_kompost(self, zeile: int, spalte: int, liter: float) -> None:
        item = self.tabelle.item(zeile, spalte)
        if item is None or float(item.data(ROLLE_KOMPOST) or 0) == liter:
            return
        self._gesperrt = True
        item.setData(ROLLE_KOMPOST, liter or None)
        self._gesperrt = False
        self.inhalt_geaendert.emit()

    def setze_humus(self, zeile: int, bewertung: tuple[str, str] | None) -> None:
        """(Wort, Farbname) unter dem Beetnamen, None blendet das Feld aus."""
        item = self.tabelle.item(zeile, SPALTE_BEET)
        if item is None or item.data(ROLLE_HUMUS) == bewertung:
            return
        self._gesperrt = True
        item.setData(ROLLE_HUMUS, bewertung)
        self._gesperrt = False

    def setze_ueberhang(self, zeile: int, spalte: int, oben: list[str], unten: list[str]) -> None:
        """Kulturen, die aus der Vorsaison noch stehen (oben) oder in die nächste überwintern (unten)."""
        item = self.tabelle.item(zeile, spalte)
        if item is None or (item.data(ROLLE_UEBERHANG) or ([], [])) == (oben, unten):
            return
        self._gesperrt = True
        item.setData(ROLLE_UEBERHANG, (oben, unten))
        self._gesperrt = False
        self._zeilenhoehe_anpassen(zeile)

    def arbeitszelle(self) -> tuple[int, int]:
        """Zelle, an der gerade gearbeitet wird: im offenen Editor, sonst die markierte."""
        if self._in_arbeit is not None and self._in_arbeit.isValid():
            return self._in_arbeit.row(), self._in_arbeit.column()
        return self.aktuelle_zelle()

    def markiere(self, zeile: int, spalte: int, stufe: str, tooltip: str = "") -> None:
        """stufe: 'normal', 'nicht_empfohlen', 'fuellung' oder 'unvollstaendig'."""
        item = self.tabelle.item(zeile, spalte)
        if item is None:
            return
        self._gesperrt = True
        if stufe in FARBE_STUFE:
            item.setBackground(QBrush(farbe(FARBE_STUFE[stufe])))
        else:
            item.setData(Qt.ItemDataRole.BackgroundRole, None)  # keine eigene Farbe: Card-Farbe und Hover
        item.setData(ROLLE_WARNUNG, stufe == "nicht_empfohlen")
        item.setToolTip(tooltip)
        self._gesperrt = False
