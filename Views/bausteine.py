"""Wiederkehrende Bausteine der Oberfläche: Card, Umschalter, Zeilen-Hover der Tabellen."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QLocale, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QIcon, QTextCharFormat
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDateEdit,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

QWIDGETSIZE_MAX = (1 << 24) - 1  # wie in Qt: "keine Höchstgröße"

from Views import theme

_KARTEN: list = []  # alle Cards, damit der Schatten beim Wechsel Hell/Dunkel umgeschaltet wird


class Karte(QWidget):
    """Card: heller Kasten mit runden Ecken. Hell mit weichem Schatten, dunkel ohne (dort ist die Card heller).

    Der Schatten liegt auf einem leeren Rahmen hinter dem Inhalt. Ein Schatteneffekt direkt auf dem
    Inhalt würde jede Tabelle bei jedem Neuzeichnen als Bild rechnen und die Editoren stören.
    """

    def __init__(self, inhalt: QWidget | None = None, titel: str = "", parent=None,
                 innenabstand: int = theme.ABSTAND_MITTEL):
        super().__init__(parent)
        raster = QGridLayout(self)
        raster.setContentsMargins(theme.ABSTAND_KLEIN, theme.ABSTAND_KLEIN, theme.ABSTAND_KLEIN, theme.ABSTAND_MITTEL)
        self._schatten_rahmen = QFrame()
        self._schatten_rahmen.setObjectName("kartenschatten")
        self.rahmen = QFrame()
        self.rahmen.setObjectName("karte")
        raster.addWidget(self._schatten_rahmen, 0, 0)
        raster.addWidget(self.rahmen, 0, 0)
        self.layout_innen = QVBoxLayout(self.rahmen)
        self.layout_innen.setContentsMargins(innenabstand, innenabstand, innenabstand, innenabstand)
        self.layout_innen.setSpacing(theme.ABSTAND_MITTEL)
        if titel:
            self.titel = QLabel(titel)
            self.titel.setObjectName("titel")
            self.layout_innen.addWidget(self.titel)
        if inhalt is not None:
            self.layout_innen.addWidget(inhalt, 1)
        _KARTEN.append(self)
        self.schatten_setzen(theme.verwaltung().schatten)

    def schatten_setzen(self, an: bool) -> None:
        if not an:
            self._schatten_rahmen.setGraphicsEffect(None)
            return
        effekt = QGraphicsDropShadowEffect(self._schatten_rahmen)
        effekt.setBlurRadius(14)
        effekt.setOffset(0, 2)
        effekt.setColor(QColor(20, 30, 20, 40))
        self._schatten_rahmen.setGraphicsEffect(effekt)


class KlappKarte(Karte):
    """Card mit Titel als Knopf: Klick klappt den Inhalt zu (nur der Titel bleibt) und wieder auf."""

    umgeschaltet = pyqtSignal(bool)  # True: aufgeklappt

    def __init__(self, inhalt: QWidget, titel: str, parent=None):
        super().__init__(None, "", parent)
        self._titel = titel
        self.knopf = QToolButton()
        self.knopf.setObjectName("klapp_titel")
        self.knopf.setCheckable(True)
        self.knopf.setChecked(True)
        self.knopf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.inhalt = inhalt
        self.layout_innen.addWidget(self.knopf, 0, Qt.AlignmentFlag.AlignLeft)
        self.layout_innen.addWidget(inhalt, 1)
        self.knopf.toggled.connect(self._umschalten)
        self._beschriften()

    def ist_offen(self) -> bool:
        return self.knopf.isChecked()

    def setze_offen(self, an: bool) -> None:
        self.knopf.setChecked(an)

    def _beschriften(self) -> None:
        offen = self.knopf.isChecked()
        self.knopf.setText(("▾  " if offen else "▸  ") + self._titel)
        self.knopf.setToolTip(f"{self._titel} {'zuklappen' if offen else 'aufklappen'}")

    def _umschalten(self, an: bool) -> None:
        self.inhalt.setVisible(an)
        self._beschriften()
        # Zugeklappt nur so hoch wie der Titel, damit der Splitter den Platz der Card darüber gibt.
        # Selbst gerechnet: minimumSizeHint() zählt den eben versteckten Inhalt noch mit.
        aussen, innen = self.layout().contentsMargins(), self.layout_innen.contentsMargins()
        hoehe = (self.knopf.sizeHint().height() + innen.top() + innen.bottom() + aussen.top() + aussen.bottom()
                 + 2 * self.rahmen.frameWidth() + 2)
        self.setMaximumHeight(QWIDGETSIZE_MAX if an else hoehe)
        self.umgeschaltet.emit(an)


def scrollbar(inhalt: QWidget) -> QScrollArea:
    """Inhalt einer Seiten-Card: scrollt senkrecht, wenn die Card niedriger ist als ihr Inhalt."""
    bereich = QScrollArea()
    bereich.setObjectName("seiten_scroll")
    bereich.setWidgetResizable(True)
    bereich.setFrameShape(QFrame.Shape.NoFrame)
    bereich.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    inhalt.setObjectName(inhalt.objectName() or "seiten_inhalt")
    bereich.setWidget(inhalt)
    return bereich


def kalender_einrichten(datum: QDateEdit) -> None:
    """Datumsfeld mit Kalender-Popup im Stil der App: deutsch, Woche ab Montag, Pfeile als Text
    (die Symbole von Fusion wären im dunklen Modus kaum zu sehen)."""
    deutsch = QLocale(QLocale.Language.German, QLocale.Country.Germany)
    datum.setCalendarPopup(True)
    datum.setDisplayFormat("dd.MM.yyyy")
    datum.setLocale(deutsch)
    kalender = datum.calendarWidget()
    kalender.setLocale(deutsch)
    kalender.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
    kalender.setGridVisible(False)
    for name, text in (("qt_calendar_prevmonth", "◀"), ("qt_calendar_nextmonth", "▶")):
        knopf = kalender.findChild(QToolButton, name)
        if knopf is not None:
            knopf.setIcon(QIcon())
            knopf.setText(text)
            knopf.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    # Wochenende nicht rot (Standard von Qt), sondern wie die übrigen Tage
    normal = QTextCharFormat()
    normal.setForeground(theme.farbe("g4"))
    for tag in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
        kalender.setWeekdayTextFormat(tag, normal)


def schatten_aktualisieren() -> None:
    an = theme.verwaltung().schatten
    for karte in list(_KARTEN):
        try:
            karte.schatten_setzen(an)
        except RuntimeError:  # Card wurde schon gelöscht
            _KARTEN.remove(karte)


class Umschalter(QWidget):
    """Zwei oder mehr Möglichkeiten nebeneinander, eine ist gewählt (z. B. Saisons | Jahre).

    Verhält sich wie ein QComboBox mit currentIndex/setCurrentIndex/currentIndexChanged.
    """

    currentIndexChanged = pyqtSignal(int)

    def __init__(self, texte: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("umschalter")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self._gruppe = QButtonGroup(self)
        self._gruppe.setExclusive(True)
        for i, text in enumerate(texte):
            knopf = QPushButton(text)
            knopf.setObjectName("segment")
            knopf.setCheckable(True)
            knopf.setCursor(Qt.CursorShape.PointingHandCursor)
            self._gruppe.addButton(knopf, i)
            layout.addWidget(knopf)
        self._gruppe.button(0).setChecked(True)
        self._gruppe.idToggled.connect(lambda i, an: self.currentIndexChanged.emit(i) if an else None)

    def currentIndex(self) -> int:
        return self._gruppe.checkedId()

    def setCurrentIndex(self, index: int) -> None:
        knopf = self._gruppe.button(index)
        if knopf is not None:
            knopf.setChecked(True)

    def knopf(self, index: int) -> QPushButton:
        return self._gruppe.button(index)


class HoverDelegate(QStyledItemDelegate):
    """Färbt die Zeile unter dem Mauszeiger und zieht feine Linien unter und rechts neben jede Zelle,
    damit die Zellen erkennbar sind (in allen Tabellen gleich). Eigene Zellfarben (Warnung usw.) bleiben sichtbar."""

    hover_zeile = -1

    def paint(self, painter, option, index):
        if index.row() == self.hover_zeile and not hat_hintergrund(index):
            painter.fillRect(option.rect, theme.farbe("hover"))
        super().paint(painter, option, index)
        self.linien_zeichnen(painter, option.rect)

    @staticmethod
    def linien_zeichnen(painter, rechteck) -> None:
        painter.save()
        painter.setPen(theme.farbe("g2"))
        unten, rechts = rechteck.bottom(), rechteck.right()
        painter.drawLine(rechteck.left(), unten, rechts, unten)
        painter.drawLine(rechts, rechteck.top(), rechts, unten)
        painter.restore()


def hat_hintergrund(index) -> bool:
    wert = index.data(Qt.ItemDataRole.BackgroundRole)
    if isinstance(wert, QColor):
        return wert.isValid()
    return isinstance(wert, QBrush) and wert.style() != Qt.BrushStyle.NoBrush


class _HoverFilter(QObject):
    def __init__(self, tabelle: QAbstractItemView):
        super().__init__(tabelle)
        self._tabelle = tabelle

    def eventFilter(self, objekt, event):
        if event.type() in (QEvent.Type.MouseMove, QEvent.Type.Leave, QEvent.Type.HoverMove):
            zeile = -1
            if event.type() != QEvent.Type.Leave:
                zeile = self._tabelle.indexAt(event.position().toPoint()).row()
            delegate = self._tabelle.itemDelegate()
            if isinstance(delegate, HoverDelegate) and delegate.hover_zeile != zeile:
                delegate.hover_zeile = zeile
                self._tabelle.viewport().update()
        return False


def hover_aktivieren(tabelle: QAbstractItemView) -> None:
    """Zeilen-Hover für eine Tabelle (ihr Delegate muss ein HoverDelegate sein)."""
    if not isinstance(tabelle.itemDelegate(), HoverDelegate):
        tabelle.setItemDelegate(HoverDelegate(tabelle))
    tabelle.setMouseTracking(True)
    tabelle.viewport().setMouseTracking(True)
    tabelle.viewport().installEventFilter(_HoverFilter(tabelle))


def leise(text: str) -> QLabel:
    """Untergeordneter Text (geringerer Kontrast)."""
    label = QLabel(text)
    label.setObjectName("leise")
    label.setWordWrap(True)
    return label
