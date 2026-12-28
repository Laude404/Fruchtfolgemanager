"""Zellen-Editor für "Mischfrucht Vorschläge" in der einfachen Tabelle (nur Darstellung und Eingabe).

Oben die Hauptfrucht (tippen oder wählen), darunter die passenden Mischfrüchte nach Rubriken
(geprüft, empfohlen, abgeleitet). Die Vorschläge liefert der Controller als MischfruchtZustand.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QVBoxLayout

from models.mischkultur import RUBRIKEN
from Views.zellen_editor import PflanzenSuche, ZellenEditor


@dataclass
class MischfruchtOption:
    name: str
    beschreibung: str = ""  # Anordnung, Zeitpunkt, Hinweis (Tooltip)


@dataclass
class MischfruchtZustand:
    hauptfrucht: str | None = None
    hauptfrucht_optionen: list[str] = field(default_factory=list)
    alle_namen: list[str] = field(default_factory=list)  # Suche der Hauptfrucht (alle Pflanzen)
    warnung: str = ""             # warum die Hauptfrucht nicht empfohlen ist
    mischfrucht: str | None = None
    misch_warnung: str = ""       # warum die gewählte Mischfrucht nicht (mehr) passt
    gruppen: list[tuple[str, list[MischfruchtOption]]] = field(default_factory=list)  # Rubrik -> Vorschläge
    grund: str = ""               # warum es keinen Vorschlag gibt
    info: str = ""                # Beschreibung der gewählten Mischfrucht


class MischfruchtEditor(ZellenEditor):
    hauptfrucht_gewaehlt = pyqtSignal(str)
    mischfrucht_gewaehlt = pyqtSignal(str)  # leer = ohne Mischfrucht

    def __init__(self, abruf: Callable[[], MischfruchtZustand], parent=None):
        super().__init__(abruf, parent)
        self._gemeldet = ""  # zuletzt gemeldete Hauptfrucht (nicht doppelt melden)

        self.hauptfrucht = QComboBox()
        self.hauptfrucht.setEditable(True)
        self.hauptfrucht.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.hauptfrucht.lineEdit().setPlaceholderText("Pflanze tippen oder wählen")
        self.suche = PflanzenSuche(self.hauptfrucht)
        self.mischfrucht = QComboBox()
        self.mischfrucht.setPlaceholderText("Mischfrucht wählen")
        for combo in (self.hauptfrucht, self.mischfrucht):
            combo.setObjectName("kulturen_combo")
            combo.setMaxVisibleItems(12)
            combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.btn_ohne = QPushButton("Ohne Mischfrucht")
        self.btn_ohne.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # siehe KulturenEditor
        self.text = QLabel("")
        self.text.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(3)
        for widget in (self.hauptfrucht, self.mischfrucht, self.text):
            layout.addWidget(widget)
        layout.addWidget(self.btn_ohne, alignment=Qt.AlignmentFlag.AlignLeft)
        self.setFocusProxy(self.hauptfrucht)

        self.suche.gewaehlt.connect(self._hauptfrucht_melden)
        self.hauptfrucht.activated.connect(lambda i: self._hauptfrucht_melden(self.hauptfrucht.itemText(i)))
        self.mischfrucht.activated.connect(self._mischfrucht_melden)
        self.btn_ohne.clicked.connect(lambda: self.mischfrucht_gewaehlt.emit(""))

    # --- Aufbau ------------------------------------------------------------
    def _neu_aufbauen(self) -> None:
        z = self._zustand = self._abruf()
        self._gemeldet = ""
        self._hauptfrucht_fuellen(z)
        self._mischfrucht_fuellen(z)

        gewaehlt = z.hauptfrucht is not None
        anzahl = sum(len(optionen) for _, optionen in z.gruppen)
        if not gewaehlt:
            text = f"{len(z.hauptfrucht_optionen)} Pflanzen passen als Hauptfrucht."
        elif z.mischfrucht:
            text = f"Passt nicht zur Fruchtfolge:\n- {z.misch_warnung}" if z.misch_warnung else z.info
        elif anzahl:
            text = "1 Mischfrucht passt." if anzahl == 1 else f"{anzahl} Mischfrüchte passen."
        else:
            text = z.grund
        self.text.setText(text)
        self.text.setObjectName("kulturen_grund" if z.misch_warnung else "leise")  # Warnfarbe nur bei Warnung
        self._stil_erneuern(self.text)
        self.text.setVisible(bool(text))
        zeigen = bool(z.mischfrucht or anzahl)
        fokus = QApplication.focusWidget()
        if not zeigen and fokus is self.mischfrucht:
            self.hauptfrucht.setFocus()  # Fokus vor dem Ausblenden umsetzen, sonst schließt die Tabelle den Editor
        self.mischfrucht.setVisible(zeigen)
        self.btn_ohne.setVisible(gewaehlt)
        self.btn_ohne.setText("Mischfrucht entfernen" if z.mischfrucht
                              else "Ohne Mischfrucht" if anzahl else "Weiter")
        self._groesse_anpassen()

    def _hauptfrucht_fuellen(self, z: MischfruchtZustand) -> None:
        combo = self.hauptfrucht
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(z.hauptfrucht_optionen)
        if z.hauptfrucht and z.hauptfrucht not in z.hauptfrucht_optionen:
            combo.addItem(z.hauptfrucht)  # nicht empfohlen, bleibt aber sichtbar gewählt
        combo.setCurrentIndex(combo.findText(z.hauptfrucht) if z.hauptfrucht else -1)
        combo.setEditText(z.hauptfrucht or "")
        self.suche.quelle = list(z.alle_namen)
        tipp = (f"Hauptfrucht der Saison, {len(z.hauptfrucht_optionen)} Pflanzen passen\n"
                "Tippen sucht in allen Pflanzen, unpassende werden orange markiert")
        combo.setToolTip(tipp + (f"\nNicht empfohlen:\n- {z.warnung}" if z.warnung else ""))
        self._warnung_zeigen(combo, bool(z.warnung))
        combo.blockSignals(False)

    def _mischfrucht_fuellen(self, z: MischfruchtZustand) -> None:
        combo = self.mischfrucht
        combo.blockSignals(True)
        combo.clear()
        for rubrik, optionen in z.gruppen:
            combo.addItem(rubrik.capitalize())  # Überschrift, nicht wählbar
            titel = combo.model().item(combo.count() - 1)
            titel.setFlags(Qt.ItemFlag.NoItemFlags)
            schrift = combo.font()
            schrift.setBold(True)
            titel.setFont(schrift)
            titel.setToolTip(RUBRIKEN.get(rubrik, ""))
            for option in optionen:
                combo.addItem("   " + option.name, option.name)
                combo.setItemData(combo.count() - 1, option.beschreibung, Qt.ItemDataRole.ToolTipRole)
        if z.mischfrucht and combo.findData(z.mischfrucht) < 0:
            combo.addItem("   " + z.mischfrucht, z.mischfrucht)  # passt nicht mehr, bleibt aber sichtbar gewählt
        combo.setCurrentIndex(combo.findData(z.mischfrucht) if z.mischfrucht else -1)
        erklaerung = "\n".join(f"{rubrik.capitalize()}: {text}" for rubrik, text in RUBRIKEN.items())
        combo.setToolTip("Mischfrüchte, die zur Hauptfrucht und zur Fruchtfolge des Beets passen.\n" + erklaerung)
        self._warnung_zeigen(combo, bool(z.misch_warnung))
        combo.blockSignals(False)

    @staticmethod
    def _warnung_zeigen(combo: QComboBox, an: bool) -> None:
        combo.setProperty("warnung", an)  # Farbe aus dem Theme (style.qss)
        MischfruchtEditor._stil_erneuern(combo)

    @staticmethod
    def _stil_erneuern(widget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # --- Eingaben ------------------------------------------------------------
    def _hauptfrucht_melden(self, name: str) -> None:
        name = name.strip()
        aktuell = (self._zustand.hauptfrucht or "") if self._zustand else ""
        if not name or name.casefold() in (aktuell.casefold(), self._gemeldet.casefold()):
            return
        self._gemeldet = name
        self.hauptfrucht_gewaehlt.emit(name)
        self.aktualisieren()  # auch wenn die Eingabe abgelehnt wurde und die Zelle gleich bleibt

    def _mischfrucht_melden(self, index: int) -> None:
        name = self.mischfrucht.itemData(index)
        if name:
            self.mischfrucht_gewaehlt.emit(name)
