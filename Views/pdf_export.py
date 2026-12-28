"""PDF-Export (A4 quer): Saisonplanung einer Saison und Arbeitskalender eines Monats.

Die Seiten werden als HTML gebaut und mit QTextDocument auf einen QPrinter (PDF) gedruckt. Lange
Tabellen gehen automatisch auf weitere Seiten. Farben: immer der helle Farbsatz des Themes.
"""
from __future__ import annotations

from datetime import date
from html import escape
from typing import Callable

from PyQt6.QtCore import QMarginsF, QSizeF, QTimer
from PyQt6.QtGui import QFont, QFontMetricsF, QPageLayout, QPageSize, QTextDocument
from PyQt6.QtPrintSupport import QPrinter, QPrintPreviewWidget
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from models.arbeitsplan import MONATSNAMEN, WOCHENTAGE, Aufgabe, Termin
from models.kulturdaten import MONATE
from Views.aussaattabelle_view import BESCHRIFTUNG, FARBEN
from Views.bausteine import leise
from Views.saisonplanung_view import FARBE_GEWAEHLT, FARBE_WAEHLBAR, KOPF, MONATSSPALTEN, SP_BEET, SP_JAN, SP_PFLANZE
from Views.theme import ABSTAND_KLEIN, ABSTAND_MITTEL, druckfarben

SCHRIFTGROESSE = 8    # pt, Grundschrift der PDFs (Arbeitskalender)
SCHRIFT_TABELLE = 9   # pt (= 12 px): Zellen der Saisonplanung, Wunsch des Nutzers 12 bis 14 px
SCHRIFT_KOPF = 8      # pt: Spaltenköpfe etwas kleiner, sonst passen nicht alle Spalten auf A4 quer
ZEILEN_PRO_TAG = 5    # Mindesthöhe eines Kalendertags im PDF (QTextDocument kennt keine Zellenhöhe)
BREITE_MONAT_PDF = 15  # pt
# Köpfe im PDF schmaler (mehr Zeilen), damit alle Spalten bei 12 px auf A4 quer passen
PDF_KOPF = {"Saat /\nPflanzung": "Saat /\nPflan-\nzung", "Beetstart": "Beet-\nstart",
            "Reihen-\nabstand (cm)": "Reihen-\nabstand\n(cm)", "Abstand in\nder Reihe (cm)": "Abstand\nin der\nReihe (cm)",
            "Saattiefe\n(cm)": "Saat-\ntiefe\n(cm)", "Saatmenge\n(g/m²)": "Saat-\nmenge\n(g/m²)",
            "Menge pro Beet": "Menge\npro Beet"}
# Blau hinterlegte Felder zeigen in der App, was sich bearbeiten lässt. Im PDF stören sie.
OHNE_FARBE_IM_PDF = {FARBE_WAEHLBAR, FARBE_GEWAEHLT}


def _drucker(pfad: str | None = None) -> QPrinter:
    """A4 quer, 10 mm Rand. Ohne Pfad für die Vorschau."""
    drucker = QPrinter(QPrinter.PrinterMode.HighResolution)
    if pfad:
        drucker.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        drucker.setOutputFileName(pfad)
    drucker.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                      QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter))
    return drucker


def html_drucken(html: str, drucker: QPrinter) -> None:
    """Druckt das HTML auf den Drucker (PDF-Datei oder Vorschau)."""
    dokument = QTextDocument()
    f = druckfarben()
    # Feste Schriftfarbe: sonst nähme das Dokument die Textfarbe der App (im dunklen Modus fast weiß)
    dokument.setDefaultStyleSheet(f"body, p, li, td, h2, h3, span, b, i {{ color: {f['g4']}; }} "
                                  f".leise {{ color: {f['g3']}; }}")
    schrift = QFont()
    schrift.setPointSize(SCHRIFTGROESSE)
    dokument.setDefaultFont(schrift)
    seite = drucker.pageRect(QPrinter.Unit.Point)
    dokument.setPageSize(QSizeF(seite.width(), seite.height()))
    dokument.setHtml(html)
    dokument.print(drucker)


def html_als_pdf(html: str, pfad: str) -> None:
    """Schreibt das HTML als PDF (A4 quer, 10 mm Rand)."""
    html_drucken(html, _drucker(pfad))


def _rahmen(schrift_td: int | None = None, schrift_th: int = 7) -> str:
    f = druckfarben()
    td = f" td {{ font-size: {schrift_td}pt; }}" if schrift_td else ""
    return (f'<style>h2 {{ margin: 0; }} '
            f'th {{ background-color: {f["g0"]}; color: {f["g3"]}; font-weight: 600; font-size: {schrift_th}pt; }} '
            f'td, th {{ border: 0.5px solid {f["g2"]}; }}{td}</style>')


def _kopf(titel: str, untertitel: str) -> str:
    return (f'<h2>{escape(titel)}</h2><p class="leise">{escape(untertitel)} · erstellt am '
            f'{date.today().strftime("%d.%m.%Y")}</p>')


def _feld(farbe: str, text: str) -> str:
    return (f'<td bgcolor="{farbe}" width="12">&nbsp;</td><td style="border: none;">&nbsp;{escape(text)}'
            f'&nbsp;&nbsp;&nbsp;</td>')


# --- Saisonplanung ------------------------------------------------------------------------------
def pdf_spalten() -> list[tuple[str, tuple[int, ...], bool]]:
    """Wählbare Spalten im PDF: (Beschriftung, Spalten der Tabelle, immer dabei). Die Monate sind eine
    Auswahl („Monatsübersicht“). Die Hinweisspalte kommt nicht ins PDF (zu lang für A4)."""
    spalten = [(KOPF[s].replace("-\n", "").replace("\n", " "), (s,), s in (SP_BEET, SP_PFLANZE))
               for s in range(SP_JAN)]
    spalten.append(("Monatsübersicht", MONATSSPALTEN, False))
    return spalten


class SaisonplanungPdfDialog(QDialog):
    """Umfang des PDFs: Blatt, Saison und jede Spalte einzeln (Beet und Pflanze immer). Rechts die
    Vorschau der Seiten, sie folgt jeder Änderung."""

    def __init__(self, blaetter: list[str], blatt: int, saisons_von: Callable[[int], list[str]], saison: int,
                 gewaehlt: set[int], html_von: Callable[[int, int, list[int]], str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Saisonplanung als PDF")
        self._saisons_von = saisons_von
        self._html_von = html_von
        self.blatt_box = QComboBox()
        self.blatt_box.addItems(blaetter)
        self.blatt_box.setCurrentIndex(blatt)
        self.saison_box = QComboBox()
        self._saisons_fuellen(saison)
        formular = QFormLayout()
        formular.addRow("Tabellenblatt:", self.blatt_box)
        formular.addRow("Saison:", self.saison_box)

        titel = QLabel("Spalten im PDF")
        titel.setObjectName("titel")
        self._boxen: list[tuple[QCheckBox, tuple[int, ...]]] = []
        links = QVBoxLayout()
        links.setSpacing(ABSTAND_MITTEL)
        links.addLayout(formular)
        links.addSpacing(ABSTAND_MITTEL)
        links.addWidget(titel)
        for text, spalten, fest in pdf_spalten():
            box = QCheckBox(text)
            box.setChecked(fest or any(s in gewaehlt for s in spalten))
            if fest:
                box.setEnabled(False)
                box.setToolTip("Steht immer im PDF")
            box.toggled.connect(self._vorschau_spaeter)
            links.addWidget(box)
            self._boxen.append((box, spalten))
        links.addSpacing(ABSTAND_KLEIN)
        links.addWidget(leise("Beet und Pflanze stehen immer im PDF. Die blau hinterlegten Felder der App "
                              "(wählbare Werte) erscheinen im PDF ohne Farbe."))
        links.addStretch()
        links_widget = QWidget()
        links_widget.setLayout(links)
        links_widget.setFixedWidth(260)

        self._drucker = _drucker()
        self.vorschau = QPrintPreviewWidget(self._drucker)
        self.vorschau.setZoomMode(QPrintPreviewWidget.ZoomMode.FitToWidth)
        self.vorschau.paintRequested.connect(self._vorschau_zeichnen)
        self._zeitgeber = QTimer(self)
        self._zeitgeber.setSingleShot(True)
        self._zeitgeber.setInterval(150)
        self._zeitgeber.timeout.connect(self.vorschau.updatePreview)

        inhalt = QHBoxLayout()
        inhalt.setSpacing(ABSTAND_MITTEL)
        inhalt.addWidget(links_widget)
        inhalt.addWidget(self.vorschau, 1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QDialogButtonBox.StandardButton.Ok).setText("PDF speichern …")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        knoepfe.button(QDialogButtonBox.StandardButton.Cancel).setObjectName("zweit")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(inhalt, 1)
        layout.addWidget(knoepfe)
        self.resize(1150, 720)
        self.blatt_box.currentIndexChanged.connect(lambda _i: (self._saisons_fuellen(0), self._vorschau_spaeter()))
        self.saison_box.currentIndexChanged.connect(lambda _i: self._vorschau_spaeter())

    def _saisons_fuellen(self, saison: int) -> None:
        self.saison_box.blockSignals(True)
        self.saison_box.clear()
        self.saison_box.addItems(self._saisons_von(self.blatt_box.currentIndex()))
        self.saison_box.setCurrentIndex(min(saison, self.saison_box.count() - 1))
        self.saison_box.blockSignals(False)

    def _vorschau_spaeter(self, *_args) -> None:
        self._zeitgeber.start()

    def _vorschau_zeichnen(self, drucker: QPrinter) -> None:
        html_drucken(self.html(), drucker)

    def spalten(self) -> list[int]:
        """Sichtbare Spalten in der Reihenfolge der Tabelle."""
        return sorted(s for box, spalten in self._boxen if box.isChecked() for s in spalten)

    def html(self) -> str:
        return self._html_von(self.blatt_box.currentIndex(), max(0, self.saison_box.currentIndex()), self.spalten())


def _breiten(kopf: str, zellen: list, ganz: bool) -> tuple[int, int]:
    """(kleinste, volle) Breite einer Spalte in pt. Kleinste: längste Kopfzeile bzw. längstes Wort der Zellen,
    so wird kein Wort getrennt (ganz=True: ganzer Text, z. B. Beet- und Pflanzennamen). Volle: jeder
    Zelltext in einer Zeile."""
    def metrik(pt: int, fett: bool) -> QFontMetricsF:
        s = QFont()
        s.setPointSize(pt)
        s.setBold(fett)
        return QFontMetricsF(s)
    luft = 2 * 2 + 3  # Zellabstand (cellpadding), Rahmen und etwas Luft
    klein = voll = max(metrik(SCHRIFT_KOPF, True).horizontalAdvance(z) for z in kopf.split("\n"))
    for zelle in zellen:
        if zelle is None or not zelle.text:
            continue
        m = metrik(SCHRIFT_TABELLE, zelle.fett)
        teile = [zelle.text] if ganz or " " not in zelle.text else zelle.text.split(" ")
        klein = max(klein, max(m.horizontalAdvance(t) for t in teile))
        voll = max(voll, m.horizontalAdvance(zelle.text))
    return int(klein) + luft, int(voll) + luft


def _spaltenbreiten(breiten: dict[int, tuple[int, int]], fest: int, verfuegbar: float) -> dict[int, int]:
    """Möglichst volle Breiten. Reicht der Platz nicht, brechen zuerst die Spalten um, die dabei am meisten
    Platz sparen. Ohne feste Breiten verteilt QTextDocument den Platz so, dass es Wörter mitten im Wort trennt."""
    ergebnis = {s: voll for s, (_klein, voll) in breiten.items()}
    for s in sorted(breiten, key=lambda s: breiten[s][1] - breiten[s][0], reverse=True):
        if sum(ergebnis.values()) + fest <= verfuegbar:
            break
        ergebnis[s] = breiten[s][0]
    return ergebnis


def saisonplanung_html(titel: str, untertitel: str, kopf: list[str], spalten: list[int], zeilen: list,
                       beet_spalten: tuple[int, ...], monatsspalten: tuple[int, ...], erster_monat: int,
                       hinweis: str = "", seitenbreite: float = 780) -> str:
    """zeilen: Views.saisonplanung_view.Zeile (wie in der App). spalten: sichtbare Spalten in dieser Reihenfolge.
    Aufeinanderfolgende Zeilen desselben Beets werden in den Beet-Spalten zusammengefasst.
    seitenbreite: nutzbare Breite in pt (A4 quer mit 10 mm Rand: 785)."""
    f = druckfarben()
    teile = [_rahmen(SCHRIFT_TABELLE, SCHRIFT_KOPF), _kopf(titel, untertitel)]
    if hinweis:
        teile.append(f'<p class="leise">{escape(hinweis)}</p>')
    teile.append('<table width="100%" cellspacing="0" cellpadding="2" style="border-collapse: collapse;"><tr>')
    # Köpfe nur an den vorgesehenen Stellen umbrechen. Monate mit einem Buchstaben, sonst passt die
    # Tabelle bei 12 px nicht auf A4 quer.
    texte = {s: kopf[s][0] if s in monatsspalten else PDF_KOPF.get(kopf[s], kopf[s]) for s in spalten}
    breiten = _spaltenbreiten(
        {s: _breiten(texte[s], [zeile.zellen.get(s) for zeile in zeilen], s in (SP_BEET, SP_PFLANZE))
         for s in spalten if s not in monatsspalten},
        BREITE_MONAT_PDF * sum(1 for s in spalten if s in monatsspalten), seitenbreite)
    for spalte in spalten:
        breite = BREITE_MONAT_PDF if spalte in monatsspalten else breiten[spalte]
        teile.append(f'<th width="{breite}" style="white-space: nowrap; border: 0.5px solid {f["g2"]};">'
                     f"{escape(texte[spalte]).replace(chr(10), '<br>')}</th>")
    teile.append("</tr>")
    for z, zeile in enumerate(zeilen):
        teile.append("<tr>")
        neues_beet = z == 0 or zeilen[z - 1].beet != zeile.beet
        laenge = 1
        while z + laenge < len(zeilen) and zeilen[z + laenge].beet == zeile.beet:
            laenge += 1
        for spalte in spalten:
            if spalte in beet_spalten and not neues_beet:
                continue
            zelle = zeile.zellen.get(spalte)
            text = escape(zelle.text) if zelle else ""
            farbe = f.get(zelle.farbe) if zelle and zelle.farbe and zelle.farbe not in OHNE_FARBE_IM_PDF else None
            if spalte in monatsspalten:
                stufe = zeile.monatsfarben.get(spalte - erster_monat + 1)
                farbe = f[FARBEN[stufe]] if stufe else None
            attribute = f' bgcolor="{farbe}"' if farbe else ""
            if spalte in beet_spalten and laenge > 1:
                attribute += f' rowspan="{laenge}"'
            if spalte not in monatsspalten and zelle and (" " not in zelle.text or spalte in (SP_BEET, SP_PFLANZE)):
                # Namen und einzelne Wörter nicht mitten im Wort umbrechen. Andere Texte mit Leerzeichen dürfen
                # umbrechen (sonst ist die Tabelle für A4 zu breit). Der Rahmen muss mit in den Stil.
                attribute += f' style="white-space: nowrap; border: 0.5px solid {f["g2"]};"'
            if zelle and zelle.fett:
                text = f"<b>{text}</b>"
            teile.append(f"<td{attribute}>{text}</td>")
        teile.append("</tr>")
    teile.append("</table>")
    if any(s in monatsspalten for s in spalten):
        teile.append('<p></p><table cellspacing="2" style="border: none;"><tr>')
        for stufe, name in FARBEN.items():
            teile.append(_feld(f[name], BESCHRIFTUNG[stufe]))
        teile.append("</tr></table>")
    return "".join(teile)


# --- Arbeitskalender ---------------------------------------------------------------------------
def arbeitstabelle_html(titel: str, untertitel: str, jahr: int, monat: int, termine: list[Termin],
                        wochen: list[tuple[int, list[date]]], aufgaben_am: Callable[[date], list[Aufgabe]],
                        vorjahr_am: Callable[[date], list[Aufgabe]]) -> str:
    """Monatsplan: links die Termine aus der Saisonplanung, darunter der Kalender mit KW und eigenen
    Aufgaben (Aufgaben vom Vorjahr grau)."""
    f = druckfarben()
    teile = [_rahmen(), _kopf(f"{titel}: {MONATSNAMEN[monat - 1]} {jahr}", untertitel)]
    teile.append(f"<h3>Aus der Saisonplanung ({MONATE[monat - 1]})</h3>")
    if termine:
        teile.append("<ul>" + "".join(f"<li>{escape(t.text)} <span class=\"leise\">({escape(t.beet)})</span></li>"
                                      for t in termine) + "</ul>")
    else:
        teile.append('<p class="leise">Keine Termine in diesem Monat.</p>')
    teile.append('<table width="100%" cellspacing="0" cellpadding="3" style="border-collapse: collapse;"><tr>'
                 '<th width="4%">KW</th>' + "".join(f'<th width="13.7%">{t}</th>' for t in WOCHENTAGE) + "</tr>")
    for kw, tage in wochen:
        teile.append(f'<tr><td align="center" class="leise">{kw}</td>')
        for tag in tage:
            if tag.month != monat:
                teile.append(f'<td bgcolor="{f["g0"]}">{"<br>".join(["&nbsp;"] * ZEILEN_PRO_TAG)}</td>')
                continue
            inhalt = [f"<b>{tag.day}</b>"]
            inhalt += [escape(a.anzeige) for a in aufgaben_am(tag)]
            inhalt += [f'<i><span class="leise">Vorjahr: {escape(a.anzeige)}</span></i>' for a in vorjahr_am(tag)]
            inhalt += ["&nbsp;"] * (ZEILEN_PRO_TAG - len(inhalt))  # Platz zum Ergänzen von Hand
            teile.append(f'<td valign="top">{"<br>".join(inhalt)}</td>')
        teile.append("</tr>")
    teile.append("</table>")
    return "".join(teile)
