"""Arbeitskalender (Card unter der Saisonplanung): Monatskalender mit Kalenderwochen, Termine aus der
Saisonplanung und eigene Aufgaben. Nur Darstellung und Eingabe, gerechnet wird in models.arbeitsplan,
verbunden im ArbeitstabelleController.

Monat, Jahr und Export stehen in einer eigenen Card rechts daneben (``einstellungen``), die das
Hauptfenster einbaut, wie die Filter der Saisonplanung.

Bedienung per Klick: Klick auf einen Tag zeigt rechts seine Aufgaben, Doppelklick legt eine Aufgabe an.
Klick auf eine Aufgabe rechts bearbeitet sie. Klick auf einen Termin (Anzucht, Aussaat, Pflanzung)
übernimmt ihn als Aufgabe, nur der Tag fehlt dann noch.
"""
from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QDate, QEvent, QObject, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QFont, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.arbeitsplan import ANZUCHT, ERNTEBEGINN, MONATSNAMEN, WOCHENTAGE, Termin, tag_text
from Views.bausteine import HoverDelegate, hat_hintergrund, hover_aktivieren, kalender_einrichten, leise
from Views.theme import ABSTAND_KLEIN, ABSTAND_MITTEL, RADIUS_FELD, farbe

ROLLE_TAG = Qt.ItemDataRole.UserRole           # date des Kalendertags
ROLLE_EIGENE = Qt.ItemDataRole.UserRole + 1     # Texte der eigenen Aufgaben
ROLLE_VORJAHR = Qt.ItemDataRole.UserRole + 2    # Texte der Aufgaben vom Vorjahr
ROLLE_ID = Qt.ItemDataRole.UserRole + 3         # Aufgaben-ID in der Tagesliste
ROLLE_KLICK = Qt.ItemDataRole.UserRole + 4      # Listeneintrag reagiert auf Klick (Hover zeigt das an)

FARBE_TERMIN = {ANZUCHT: "anzucht", ERNTEBEGINN: "ernte"}  # sonst Aussaat/Pflanzung: primaer_flaeche
BREITE_KW = 34
ZEILENHOEHE = 52
PUNKT = "•  "


class _TagDelegate(HoverDelegate):
    """Zeichnet einen Kalendertag: Tageszahl, darunter die eigenen Aufgaben, die vom Vorjahr grau."""

    def __init__(self, monat, parent=None):
        super().__init__(parent)
        self._monat = monat  # Callable: angezeigter Monat

    def paint(self, painter, option, index):
        tag = index.data(ROLLE_TAG)
        if not isinstance(tag, date):  # KW-Spalte
            super().paint(painter, option, index)
            return
        anderer_monat = tag.month != self._monat()
        if anderer_monat:
            painter.fillRect(option.rect, farbe("g0"))
        elif option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, farbe("zweit_flaeche"))
        elif index.row() == self.hover_zeile:
            painter.fillRect(option.rect, farbe("hover"))
        r = option.rect.adjusted(ABSTAND_KLEIN + 1, ABSTAND_KLEIN, -ABSTAND_KLEIN, -ABSTAND_KLEIN)
        metrik = option.fontMetrics
        painter.save()
        schrift = QFont(option.font)
        schrift.setBold(True)
        painter.setFont(schrift)
        zahl = QRect(r.left(), r.top(), metrik.height() + 6, metrik.height() + 2)
        if tag == date.today():
            painter.setRenderHint(painter.RenderHint.Antialiasing)
            painter.setBrush(farbe("primaer"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(zahl, 4, 4)
            painter.setPen(farbe("primaer_text"))
        else:
            painter.setPen(farbe("g3") if anderer_monat else farbe("g4"))
        painter.drawText(zahl, int(Qt.AlignmentFlag.AlignCenter), str(tag.day))
        painter.setFont(option.font)
        y = zahl.bottom() + 2
        zeilen = [(t, False) for t in index.data(ROLLE_EIGENE) or []] + \
                 [(f"Vorjahr: {t}", True) for t in index.data(ROLLE_VORJAHR) or []]
        for nr, (text, grau) in enumerate(zeilen):
            if y + metrik.height() > r.bottom() + 1:
                rest = len(zeilen) - nr
                painter.setPen(farbe("g3"))
                painter.drawText(QRect(r.left(), y - metrik.height(), r.width(), metrik.height()),
                                 int(Qt.AlignmentFlag.AlignRight), f"+{rest}")
                break
            painter.setPen(farbe("g3") if grau or anderer_monat else farbe("g4"))
            kursiv = QFont(option.font)
            kursiv.setItalic(grau)
            painter.setFont(kursiv)
            painter.drawText(QRect(r.left(), y, r.width(), metrik.height()),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                             metrik.elidedText("• " + text, Qt.TextElideMode.ElideRight, r.width()))
            y += metrik.height()
        painter.restore()
        self.linien_zeichnen(painter, option.rect)


class _KlickDelegate(QStyledItemDelegate):
    """Listeneintrag, der auf Klick reagiert (ROLLE_KLICK): Beim Hover bekommt er eine Fläche, farbige
    Einträge (Termine) einen grünen Rahmen. So ist erkennbar, dass der Eintrag ein Knopf ist."""

    def paint(self, painter, option, index):
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver) and bool(index.data(ROLLE_KLICK))
        option.state &= ~QStyle.StateFlag.State_MouseOver
        rechteck = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
        if hover and not hat_hintergrund(index):
            painter.save()
            painter.setRenderHint(painter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(farbe("hover"))
            painter.drawRoundedRect(rechteck, RADIUS_FELD, RADIUS_FELD)
            painter.restore()
        super().paint(painter, option, index)
        if hover and hat_hintergrund(index):
            painter.save()
            painter.setRenderHint(painter.RenderHint.Antialiasing)
            painter.setPen(QPen(farbe("primaer"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rechteck.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS_FELD, RADIUS_FELD)
            painter.restore()


class _ZeigerFilter(QObject):
    """Handzeiger über klickbaren Listeneinträgen."""

    def __init__(self, liste: QListWidget):
        super().__init__(liste)
        self._liste = liste

    def eventFilter(self, objekt, event):
        if event.type() == QEvent.Type.MouseMove:
            item = self._liste.itemAt(event.position().toPoint())
            klickbar = item is not None and bool(item.data(ROLLE_KLICK))
            self._liste.viewport().setCursor(Qt.CursorShape.PointingHandCursor if klickbar
                                             else Qt.CursorShape.ArrowCursor)
        return False


def _klickbare_liste() -> QListWidget:
    liste = QListWidget()
    liste.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    liste.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    liste.setWordWrap(True)
    liste.setSpacing(1)
    liste.setItemDelegate(_KlickDelegate(liste))
    liste.setMouseTracking(True)
    liste.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
    liste.viewport().installEventFilter(_ZeigerFilter(liste))
    return liste


class AufgabeDialog(QDialog):
    """Aufgabe anlegen oder bearbeiten: Datum, Text und Beet (optional). Beim Bearbeiten auch löschen."""

    KEIN_BEET = "– kein bestimmtes Beet –"
    LOESCHEN = 2  # Rückgabe von exec(), wenn der Nutzer „Aufgabe löschen“ wählt

    def __init__(self, titel: str, tag: date, text: str, beet: str, beete: list[str], parent=None,
                 loeschbar: bool = False):
        super().__init__(parent)
        self.setWindowTitle(titel)
        self.datum = QDateEdit(QDate(tag.year, tag.month, tag.day))
        kalender_einrichten(self.datum)
        self.text = QLineEdit(text)
        self.text.setPlaceholderText("z. B. Humusgabe, falsches Saatbeet anlegen, Ernteende")
        self.beet = QComboBox()
        self.beet.addItem(self.KEIN_BEET, "")
        for name in beete:
            self.beet.addItem(name, name)
        if beet and self.beet.findData(beet) < 0:
            self.beet.addItem(beet, beet)  # Beet gibt es im Blatt nicht mehr, bleibt aber wählbar
        self.beet.setCurrentIndex(max(0, self.beet.findData(beet)))
        self.fehler = QLabel("")
        self.fehler.setObjectName("fehlertext")
        formular = QFormLayout()
        formular.addRow("Datum:", self.datum)
        formular.addRow("Aufgabe:", self.text)
        formular.addRow("Beet:", self.beet)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QDialogButtonBox.StandardButton.Ok).setText("Übernehmen")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setObjectName("zweit")
        if loeschbar:
            loeschen = knoepfe.addButton("Aufgabe löschen", QDialogButtonBox.ButtonRole.DestructiveRole)
            loeschen.setObjectName("zweit")
            loeschen.clicked.connect(lambda: self.done(self.LOESCHEN))
        knoepfe.accepted.connect(self._pruefen)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(formular)
        layout.addWidget(self.fehler)
        layout.addWidget(knoepfe)
        self.setMinimumWidth(420)
        self.text.setFocus()

    def nur_tag_offen(self) -> None:
        """Text und Beet sind schon vorbelegt (Termin aus der Saisonplanung): der Tag ist das Einzige,
        was noch fehlt."""
        self.datum.setFocus()

    def _pruefen(self) -> None:
        if not self.text.text().strip():
            self.fehler.setText("Bitte einen Text für die Aufgabe eingeben.")
            return
        self.accept()

    def eingabe(self) -> tuple[date, str, str]:
        d = self.datum.date()
        return date(d.year(), d.month(), d.day()), self.text.text(), self.beet.currentData() or ""


class IcsDialog(QDialog):
    """Kalender-Export: Jahr und ob die Termine der Saisonplanung mitkommen."""

    def __init__(self, jahr: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Kalender exportieren (.ics)")
        self.jahr = QSpinBox()
        self.jahr.setRange(1900, 2200)
        self.jahr.setValue(jahr)
        self.termine = QCheckBox("Termine aus der Saisonplanung mitnehmen\n(als ganztägiger Eintrag am Monatsersten)")
        self.termine.setChecked(True)
        info = leise("Die Datei lässt sich in Google Kalender (Einstellungen → Importieren) und Apple Kalender "
                     "(Ablage → Importieren) einlesen. Sie ist eine Momentaufnahme: Spätere Änderungen in der App "
                     "kommen erst mit einem neuen Export in den Kalender. Tipp: einen eigenen Kalender „Garten“ "
                     "anlegen.")
        formular = QFormLayout()
        formular.addRow("Jahr:", self.jahr)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QDialogButtonBox.StandardButton.Ok).setText("Exportieren …")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setObjectName("zweit")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(formular)
        layout.addWidget(self.termine)
        layout.addWidget(info)
        layout.addWidget(knoepfe)
        self.setMinimumWidth(420)


class ArbeitstabelleView(QWidget):
    monat_gewaehlt = pyqtSignal(int, int)    # Jahr, Monat
    jahr_geaendert = pyqtSignal(int)         # Produktionsjahr der Saison
    tag_gewaehlt = pyqtSignal(object)        # date
    neu_gewuenscht = pyqtSignal(object)      # date
    termin_gewaehlt = pyqtSignal(object)     # Termin: als Aufgabe übernehmen
    bearbeiten_gewuenscht = pyqtSignal(str)  # Aufgaben-ID (Bearbeiten-Dialog kann auch löschen)
    pdf_gewuenscht = pyqtSignal()
    ics_gewuenscht = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._jahr, self._monat = date.today().year, date.today().month
        self._tag: date | None = None
        self._termine: list[Termin | None] = []  # je Zeile der Terminliste (None: nicht übernehmbar)

        # --- Einstellungen (rechte Card, baut das Hauptfenster ein) ------------------------------
        self.bezug = leise("")
        self.btn_zurueck = QPushButton("◀")
        self.btn_vor = QPushButton("▶")
        for knopf, tipp in ((self.btn_zurueck, "Vorheriger Monat"), (self.btn_vor, "Nächster Monat")):
            knopf.setObjectName("pfeil")
            knopf.setToolTip(tipp)
            knopf.setFixedWidth(28)  # schmal, damit Monat und Pfeile in die Einstellungs-Card passen
        self.monat_box = QComboBox()
        self.monat_box.addItems(MONATSNAMEN)
        self.jahr_box = QSpinBox()
        self.jahr_box.setRange(1900, 2200)
        self.jahr_box.setToolTip("Produktionsjahr: in diesem Jahr wird die gewählte Saison im Garten umgesetzt")
        self.btn_pdf = QPushButton("Monat als PDF …")
        self.btn_ics = QPushButton("Kalender exportieren …")
        for knopf in (self.btn_pdf, self.btn_ics):
            knopf.setObjectName("zweit")
        self.btn_pdf.setToolTip("Den angezeigten Monat als PDF (A4 quer) speichern")
        self.btn_ics.setToolTip("Aufgaben (und Termine) als .ics-Datei für Google oder Apple Kalender")

        self.einstellungen = QWidget()
        spalte = QVBoxLayout(self.einstellungen)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(ABSTAND_MITTEL)
        monat = QHBoxLayout()
        monat.setSpacing(ABSTAND_KLEIN)
        monat.addWidget(self.btn_zurueck)
        monat.addWidget(self.monat_box, 1)
        monat.addWidget(self.btn_vor)
        raster = QGridLayout()
        raster.setHorizontalSpacing(ABSTAND_MITTEL)
        raster.setVerticalSpacing(ABSTAND_MITTEL)
        raster.addWidget(leise("Monat"), 0, 0)
        raster.addLayout(monat, 0, 1)
        raster.addWidget(leise("Jahr"), 1, 0)
        raster.addWidget(self.jahr_box, 1, 1)
        raster.setColumnStretch(1, 1)
        spalte.addLayout(raster)
        spalte.addWidget(self.bezug)
        spalte.addWidget(self.btn_pdf)
        spalte.addWidget(self.btn_ics)
        spalte.addSpacing(ABSTAND_MITTEL)
        spalte.addWidget(leise("Klick auf einen Termin übernimmt ihn als Aufgabe. Doppelklick auf einen Tag legt "
                               "eine Aufgabe an, Klick auf eine Aufgabe bearbeitet sie. Grau: Aufgaben vom Vorjahr."))
        spalte.addStretch()

        # --- rechts oben: Termine aus der Saisonplanung ------------------------------------------
        self.termine_titel = QLabel("Termine")
        self.termine_titel.setObjectName("titel")
        self.termine_titel.setToolTip("Anzucht, Aussaat bzw. Pflanzung und Erntebeginn aus der Saisonplanung. "
                                      "Die Kulturdaten kennen nur Monate, darum stehen sie hier und nicht an einem Tag.")
        self.termine = _klickbare_liste()

        # --- Mitte: Kalender --------------------------------------------------------------
        self.kalender = QTableWidget(0, 8)
        self.kalender.setHorizontalHeaderLabels(["KW", *WOCHENTAGE])
        self.kalender.verticalHeader().setVisible(False)
        self.kalender.setShowGrid(False)
        self.kalender.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.kalender.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.kalender.setItemDelegate(_TagDelegate(lambda: self._monat, self.kalender))
        hover_aktivieren(self.kalender)
        kopf = self.kalender.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        kopf.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        kopf.resizeSection(0, BREITE_KW)
        self.kalender.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.kalender.verticalHeader().setMinimumSectionSize(ZEILENHOEHE)
        self.kalender.setToolTip("Klick: Aufgaben des Tages rechts anzeigen. Doppelklick: neue Aufgabe.")

        # --- rechts: Aufgaben des Tages -------------------------------------------------------
        self.tag_titel = QLabel("Kein Tag gewählt")
        self.tag_titel.setObjectName("titel")
        self.tagesliste = _klickbare_liste()
        self.btn_neu = QPushButton("+ Aufgabe")
        rechts = QVBoxLayout()
        rechts.setContentsMargins(0, 0, 0, 0)
        rechts.setSpacing(ABSTAND_MITTEL)
        rechts.addWidget(self.termine_titel)
        rechts.addWidget(self.termine, 1)
        rechts.addSpacing(ABSTAND_MITTEL)
        rechts.addWidget(self.tag_titel)
        rechts.addWidget(self.tagesliste, 1)
        rechts.addWidget(self.btn_neu)
        rechts_widget = QWidget()
        rechts_widget.setLayout(rechts)
        rechts_widget.setFixedWidth(260)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ABSTAND_MITTEL)
        layout.addWidget(self.kalender, 1)
        layout.addWidget(rechts_widget)

        # --- Signale ---------------------------------------------------------------------------
        self.monat_box.activated.connect(lambda i: self.monat_gewaehlt.emit(self._jahr, i + 1))
        self.btn_zurueck.clicked.connect(lambda: self._blaettern(-1))
        self.btn_vor.clicked.connect(lambda: self._blaettern(1))
        self.jahr_box.editingFinished.connect(self._jahr_eingegeben)
        self.jahr_box.valueChanged.connect(lambda _w: None if self.jahr_box.hasFocus() else self._jahr_eingegeben())
        self.kalender.cellClicked.connect(lambda z, s: self._tag_angeklickt(z, s, neu=False))
        self.kalender.cellDoubleClicked.connect(lambda z, s: self._tag_angeklickt(z, s, neu=True))
        self.btn_neu.clicked.connect(lambda: self.neu_gewuenscht.emit(self._tag or date(self._jahr, self._monat, 1)))
        self.tagesliste.itemClicked.connect(self._aufgabe_angeklickt)
        self.termine.itemClicked.connect(self._termin_angeklickt)
        self.btn_pdf.clicked.connect(self.pdf_gewuenscht)
        self.btn_ics.clicked.connect(self.ics_gewuenscht)

    # --- Eingaben ----------------------------------------------------------------------------
    def _blaettern(self, schritt: int) -> None:
        monat = self._monat + schritt
        jahr = self._jahr + (monat - 1) // 12
        self.monat_gewaehlt.emit(jahr, (monat - 1) % 12 + 1)

    def _jahr_eingegeben(self) -> None:
        if self.jahr_box.value() != self._jahr:
            self.jahr_geaendert.emit(self.jahr_box.value())

    def _tag_angeklickt(self, zeile: int, spalte: int, neu: bool) -> None:
        item = self.kalender.item(zeile, spalte)
        tag = item.data(ROLLE_TAG) if item else None
        if not isinstance(tag, date):
            return
        self.tag_gewaehlt.emit(tag)
        if neu:
            self.neu_gewuenscht.emit(tag)

    def _aufgabe_angeklickt(self, item: QListWidgetItem) -> None:
        aufgabe_id = item.data(ROLLE_ID)
        if aufgabe_id:
            self.bearbeiten_gewuenscht.emit(aufgabe_id)

    def _termin_angeklickt(self, item: QListWidgetItem) -> None:
        zeile = self.termine.row(item)
        termin = self._termine[zeile] if 0 <= zeile < len(self._termine) else None
        if termin is not None:
            self.termin_gewaehlt.emit(termin)

    # --- Anzeige ----------------------------------------------------------------------------
    def zeige_kopf(self, jahr: int, monat: int, bezug: str) -> None:
        self._jahr, self._monat = jahr, monat
        self.monat_box.setCurrentIndex(monat - 1)
        self.btn_zurueck.setEnabled(monat > 1)   # die Monate gehören zum Produktionsjahr
        self.btn_vor.setEnabled(monat < 12)
        self.jahr_box.blockSignals(True)
        self.jahr_box.setValue(jahr)
        self.jahr_box.blockSignals(False)
        self.bezug.setText(bezug)

    def zeige_termine(self, termine: list[Termin], leer_text: str) -> None:
        self.termine.clear()
        self._termine = []
        self.termine_titel.setText(f"Termine im {MONATSNAMEN[self._monat - 1]}")
        if not termine:
            item = QListWidgetItem(leer_text)
            item.setForeground(farbe("g3"))
            self.termine.addItem(item)
            self._termine.append(None)
            return
        for t in termine:
            item = QListWidgetItem(f"{t.text}\n{t.beet}")
            item.setBackground(QBrush(farbe(FARBE_TERMIN.get(t.art, "primaer_flaeche"))))
            tipp = f"{t.art} {t.pflanze} ({t.beet}), laut Saisonplanung im {MONATSNAMEN[t.monat - 1]}"
            uebernehmbar = t.art != ERNTEBEGINN
            if uebernehmbar:
                item.setData(ROLLE_KLICK, True)
                tipp += "\nKlick: als Aufgabe übernehmen (nur noch den Tag wählen)"
            item.setToolTip(tipp)
            self.termine.addItem(item)
            self._termine.append(t if uebernehmbar else None)

    def zeige_kalender(self, wochen: list[tuple[int, list[date]]], eigene: dict[date, list[str]],
                       vorjahr: dict[date, list[str]], gewaehlt: date | None) -> None:
        self.kalender.setRowCount(len(wochen))
        auswahl = None
        for z, (kw, tage) in enumerate(wochen):
            kw_item = QTableWidgetItem(str(kw))
            kw_item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            kw_item.setForeground(farbe("g3"))
            kw_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            kw_item.setToolTip(f"Kalenderwoche {kw}")
            self.kalender.setItem(z, 0, kw_item)
            for s, tag in enumerate(tage, start=1):
                item = QTableWidgetItem()
                item.setData(ROLLE_TAG, tag)
                item.setData(ROLLE_EIGENE, eigene.get(tag, []))
                item.setData(ROLLE_VORJAHR, vorjahr.get(tag, []))
                texte = eigene.get(tag, []) + [f"Vorjahr: {t}" for t in vorjahr.get(tag, [])]
                item.setToolTip(tag_text(tag) + ("\n• " + "\n• ".join(texte) if texte else ""))
                self.kalender.setItem(z, s, item)
                if tag == gewaehlt:
                    auswahl = (z, s)
        if auswahl:
            self.kalender.setCurrentCell(*auswahl)
        else:
            self.kalender.clearSelection()
        self.kalender.viewport().update()

    def zeige_tag(self, tag: date | None, eigene: list[tuple[str, str]], vorjahr: list[str]) -> None:
        """eigene: (ID, Text), per Klick bearbeitbar. vorjahr: Texte (nur zur Orientierung)."""
        self._tag = tag
        self.tag_titel.setText(tag_text(tag) if tag else "Kein Tag gewählt")
        self.tagesliste.clear()
        for aufgabe_id, text in eigene:
            item = QListWidgetItem(PUNKT + text)
            item.setData(ROLLE_ID, aufgabe_id)
            item.setData(ROLLE_KLICK, True)
            item.setToolTip("Klick: Aufgabe bearbeiten oder löschen")
            self.tagesliste.addItem(item)
        for text in vorjahr:
            item = QListWidgetItem(f"{PUNKT}Vorjahr: {text}")
            item.setForeground(farbe("g3"))
            schrift = item.font()
            schrift.setItalic(True)
            item.setFont(schrift)
            item.setToolTip("Aufgabe vom selben Tag im Vorjahr (zur Orientierung)")
            self.tagesliste.addItem(item)
        if tag and not eigene and not vorjahr:
            item = QListWidgetItem("Keine Aufgaben. Doppelklick auf den Tag oder „+ Aufgabe“.")
            item.setForeground(farbe("g3"))
            self.tagesliste.addItem(item)
