"""Verbindet Fruchtfolgetabelle (View) mit den Regeln und den hinterlegten Listen."""
from __future__ import annotations

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMessageBox

from models.fruchtfolge_regeln import GRUNDAUFBAU, KUERZEL, Fruchtfolgeregeln, Grund
from models.humus import Bilanz, Humusrechner
from models.komplexe_regeln import KomplexeRegeln, Saisons
from models.mischfrucht_regeln import MischfruchtRegeln, beschreibung
from models.kulturfolge import Kultur, alle_namen, erste_kultur_ersetzen, erster_name, zelle_lesen, zelle_schreiben
from models.pflanzendaten import GRUENDUENGUNG, Pflanze, Pflanzendaten
from models.regelwerk import Regelmeldung, regeln
from models.tabellenstand import Tabellenstand
from models.zyklus_operationen import (
    ausgefuellte_laenge,
    neue_beetnamen,
    verschieben,
    versetzte_zeilen,
    zyklus_anhaengen,
)
from Views.fruchtfolgetabelle_view import SPALTE_BEET, START_SPALTE, FruchtfolgeTabelleView

KOMPOST_TRENNER = "\x1f"  # hängt den Kompost einer Saison an ihren Text, damit beide zusammen wandern
FUELLUNG = GRUENDUENGUNG  # Text einer aufgefüllten Zelle (keine bestimmte Pflanze)


class FruchtfolgeTabellenController:
    def __init__(self, daten: Pflanzendaten, fenster):
        self.daten = daten
        self.fenster = fenster
        self.regeln = Fruchtfolgeregeln(daten)
        self.komplexe_regeln = KomplexeRegeln(daten)
        self.humus = Humusrechner(daten, self.komplexe_regeln)
        self.mischfrucht_regeln = MischfruchtRegeln(daten)
        self.view = FruchtfolgeTabelleView(
            aufbauarten=dict(daten.aufbauarten),
            kuerzel=KUERZEL,
            alle_namen=lambda: daten.namen,  # live, damit neue Pflanzen sofort vorgeschlagen werden
            vorschlaege=self.vorschlaege,
            darf_bearbeiten=self.darf_bearbeiten,
        )
        self.view.zelle_eingegeben.connect(self.zelle_eingegeben)
        self.view.aufbauart_geaendert.connect(self._aufbauart_geaendert)
        self.komplexe_regeln.saison_titel = self.view.saison_titel
        self.view.saisons_geaendert.connect(lambda _anzahl: self.saisons_pruefen())
        # Die Hinweise nennen Saisons und prüfen, ob die Folge wieder von vorn beginnen kann
        for signal in (self.view.saisons_geaendert, self.view.beschriftung_box.currentIndexChanged,
                       self.view.startjahr.valueChanged):
            signal.connect(lambda _wert: self.alle_zeilen_pruefen() if self.view.ist_komplex() else None)
        self.view.beet_hinzufuegen.connect(lambda aufbauart: self.beet_hinzufuegen(aufbauart))
        self.view.beet_entfernen.connect(self.beet_entfernen)
        self.view.fuellen_gewuenscht.connect(self.leere_zellen_fuellen)
        self.view.versetzt_anlegen.connect(self.versetzt_anlegen)
        self.view.verschieben.connect(self.verschieben)
        self.view.zyklus_kopieren.connect(self.zyklus_kopieren)
        self.view.zellen_leeren.connect(self.zellen_leeren)
        self.view.beete_loeschen.connect(self.beete_loeschen)
        self.view.komplex_umgeschaltet.connect(lambda _an: self.alle_zeilen_pruefen())
        self.view.mischfrucht_umgeschaltet.connect(lambda _an: self.alle_zeilen_pruefen())
        self._regel_titel = {regel.schluessel: regel.titel for regel in regeln(daten)}
        self.view.setze_regel_quelle(self.regeln_der_zelle)
        self._meldung = ""  # Hinweis zur letzten Aktion, wird über der Tabelle angezeigt

        self.neue_tabelle()

    # --- Zeilen lesen --------------------------------------------------------
    def _zeile(self, zeile: int) -> list[Pflanze | None]:
        """Glieder einer Zeile ab der Startzelle (erste Kultur jeder Saison). Leer oder Füllung = None."""
        return [
            self.daten.finde_pflanze(erster_name(self.view.text(zeile, spalte)))
            for spalte in range(START_SPALTE, START_SPALTE + self.view.saisonanzahl())
        ]

    def saisons(self, zeile: int) -> Saisons:
        """Alle Kulturen der Zeile, pro Saison eine Liste."""
        return [zelle_lesen(text) for text in self.view.zeile_texte(zeile)]

    def kulturen_setzen(self, zeile: int, spalte: int, kulturen: list[Kultur]) -> None:
        """Schreibt die Kulturen einer Zelle (aus dem Zellen-Editor) und prüft die Zeile neu."""
        self.view.setze_text(zeile, spalte, zelle_schreiben(kulturen))
        self.zeile_pruefen(zeile)

    def _ausgefuellt(self, zeile: int, spalte: int) -> bool:
        return bool(self.view.text(zeile, spalte).strip())

    def _folgende_ausgefuellt(self, zeile: int, spalte: int) -> bool:
        """Mehrjährige Pflanzen, die nur noch dastehen, zählen nicht: Sie verschwinden mit ihrer ersten Saison."""
        saisons = self.saisons(zeile)[spalte - START_SPALTE + 1:]
        return any(not kultur.fortsetzung for saison in saisons for kultur in saison)

    def vorschlaege(self, zeile: int, spalte: int) -> list[str]:
        if self.view.ist_komplex():
            return [p.name for p in self.komplexe_regeln.kandidaten(self.saisons(zeile), spalte - START_SPALTE, 0)]
        aufbauart = self.view.aufbauart_der_zeile(zeile)
        s, saisons = spalte - START_SPALTE, self.saisons(zeile)
        return [p.name for p in self.regeln.empfehlungen(aufbauart, self._zeile(zeile), s)
                if not self.mischfrucht_regeln.rueckblick(saisons, s, p, nur_mischfruechte=True)]

    def darf_bearbeiten(self, zeile: int, spalte: int) -> bool:
        """Eine Saison ist erst bearbeitbar, wenn die vorherige ausgefüllt ist."""
        return spalte == START_SPALTE or self._ausgefuellt(zeile, spalte - 1)

    # --- Eingabe -------------------------------------------------------------
    def zelle_eingegeben(self, zeile: int, spalte: int, text: str) -> None:
        text = text.strip()
        if not text:
            if self._folgende_ausgefuellt(zeile, spalte):
                self._ablehnen(zeile, spalte, "Saison nicht leerbar",
                               "Diese Saison kann nicht geleert werden, solange spätere Saisons ausgefüllt sind.\n"
                               "Eine Fruchtfolge baut aufeinander auf.")
                return
            self.view.setze_text(zeile, spalte, "")
        elif not self.darf_bearbeiten(zeile, spalte):
            self._ablehnen(zeile, spalte, "Vorherige Saison fehlt",
                           "Bitte zuerst die vorherige Saison ausfüllen.\n"
                           "Eine Fruchtfolge baut aufeinander auf.")
            return
        elif text.casefold() == FUELLUNG.casefold() and spalte != START_SPALTE:
            self.view.setze_text(zeile, spalte, FUELLUNG)
        else:
            kulturen = zelle_lesen(text)
            name = kulturen[0].name if kulturen else text
            pflanze = self.daten.finde_pflanze(name)
            if pflanze is None:
                self._ablehnen(zeile, spalte, "Nicht in der Pflanzenliste",
                               f"„{name}“ befindet sich nicht in der Pflanzenliste.\nBitte erneut eingeben.")
                return
            if spalte == START_SPALTE and pflanze.ist_gruenduengung:
                self._ablehnen(zeile, spalte, "Gründüngung nicht erlaubt",
                               f"„{pflanze.name}“ ist eine Gründüngung.\n"
                               "Als Startpflanze ist nur Gemüse erlaubt. Bitte erneut eingeben.")
                return
            # Weitere Kulturen der Saison bleiben erhalten, nur die erste wird ersetzt.
            alter_text = self.view.letzter_wert(zeile, spalte)
            neuer_text = erste_kultur_ersetzen("" if alter_text == FUELLUNG else alter_text, pflanze.name)
            self.view.setze_text(zeile, spalte, neuer_text)
        self.zeile_pruefen(zeile)

    def _ablehnen(self, zeile: int, spalte: int, titel: str, meldung: str) -> None:
        """Die Eingabe bleibt nicht in der Zelle (alter Inhalt kommt zurück), ein Popup nennt den Grund."""
        self.view.setze_text(zeile, spalte, self.view.letzter_wert(zeile, spalte))
        self.zeile_pruefen(zeile)
        QTimer.singleShot(0, lambda: QMessageBox.warning(self.fenster, titel, meldung))

    def zeile_pruefen(self, zeile: int) -> None:
        """Prüft die ganze Zeile nach ihrer Aufbauart und markiert nicht empfohlene Glieder."""
        self._gruende_markieren(zeile)
        bilanz = self.humusbilanz(zeile)
        self.view.setze_humus(zeile, (bilanz.stufe.name, bilanz.stufe.farbe) if bilanz.aussagekraeftig else None)

    # --- Humus -----------------------------------------------------------------
    def humusbilanz(self, zeile: int) -> Bilanz:
        return self.humus.bilanz(self.saisons(zeile), self.view.kompost(zeile))

    def kompost_setzen(self, zeile: int, liter: list[float]) -> None:
        """Kompost eines Beets in Litern je m², eine Zahl je Saison ab der ersten."""
        for s, menge in enumerate(liter[:self.view.saisonanzahl()]):
            self.view.setze_kompost(zeile, START_SPALTE + s, menge)
        self.zeile_pruefen(zeile)

    # --- Prüfung -----------------------------------------------------------------
    def _gruende_markieren(self, zeile: int) -> None:
        if self.view.ist_komplex():
            self._zeile_pruefen_komplex(zeile)
            return
        saisons = self.saisons(zeile)
        for index, (haupt, misch) in enumerate(self.gruende_der_zeile(zeile)):
            spalte = index + START_SPALTE
            if self.view.text(zeile, spalte) == FUELLUNG:
                self.view.markiere(zeile, spalte, "fuellung", "Aufgefüllt mit Gründüngung")
            elif haupt or misch:
                name = saisons[index][0].misch if saisons[index] else ""
                gruende = haupt + [f"Mischfrucht {name}: {grund}" for grund in misch]
                self.view.markiere(zeile, spalte, "nicht_empfohlen", "Nicht empfohlen:\n- " + "\n- ".join(gruende))
            else:
                self.view.markiere(zeile, spalte, "normal", self._mischfrucht_text(saisons[index]))

    def gruende_der_zeile(self, zeile: int) -> list[tuple[list[str], list[str]]]:
        """Einfache Tabelle, je Saison: warum die Hauptfrucht und warum die Mischfrucht nicht empfohlen ist."""
        pruefungen = self.regeln.pruefe_zeile(self.view.aufbauart_der_zeile(zeile), self._zeile(zeile))
        mischfruechte = self.mischfrucht_regeln.pruefe_zeile(self.saisons(zeile))
        return [((list(p.gruende) if p is not None and not p.empfohlen else []) + haupt, misch)
                for p, (haupt, misch) in zip(pruefungen, mischfruechte)]

    def regeln_der_zelle(self, zeile: int, spalte: int) -> list[Regelmeldung]:
        """Alle Warnungen und Hinweise der Zelle, Warnungen zuerst."""
        s = spalte - START_SPALTE
        if s < 0 or self.view.text(zeile, spalte) in ("", FUELLUNG):
            return []
        saison = self.saisons(zeile)[s]
        gruende: list[tuple[str, Grund, bool]] = []  # Pflanze, Grund, ist Warnung
        if self.view.ist_komplex():
            for kultur, p in zip(saison, self.komplexe_regeln.pruefe_zeile(self.saisons(zeile))[s]):
                if p is not None:
                    gruende += [(kultur.name, g, True) for g in p.gruende] + [(kultur.name, g, False) for g in p.hinweise]
        else:
            haupt, misch = self.gruende_der_zeile(zeile)[s]
            gruende = [(saison[0].name, g, True) for g in haupt] + [(saison[0].misch, g, True) for g in misch]
        meldungen = [Regelmeldung(g.regel, f"{name}: {self._regel_titel.get(g.regel, g.regel)}", f"{name}: {g}", warnung)
                     for name, g, warnung in gruende]
        return sorted(dict.fromkeys(meldungen), key=lambda m: not m.warnung)

    def _mischfrucht_text(self, saison: list[Kultur]) -> str:
        """Tooltip einer Zelle mit Mischfrucht: Anordnung, Zeitpunkt und Hinweis."""
        if not saison or not saison[0].misch:
            return ""
        kultur = saison[0]
        eintrag = self.mischfrucht_regeln.eintrag(kultur.name, kultur.misch)
        titel = f"{kultur.name} mit Mischfrucht {kultur.misch}"
        return f"{titel}\n{beschreibung(eintrag)}" if eintrag else titel

    def _zeile_pruefen_komplex(self, zeile: int) -> None:
        """Wie zeile_pruefen, aber für jede Kultur der Saison, mit Anbaupausen und Zeitfolge."""
        vorher = self.saisons(zeile)
        saisons = self.komplexe_regeln.mit_fortsetzungen(vorher)
        for index, (alt, neu) in enumerate(zip(vorher, saisons)):
            if alt != neu:
                self.view.setze_text(zeile, START_SPALTE + index, zelle_schreiben(neu))
        for index, ueberhang in enumerate(self.komplexe_regeln.ueberhaenge(saisons)):
            self.view.setze_ueberhang(zeile, START_SPALTE + index, ueberhang.oben, ueberhang.unten)
        for index, pruefungen in enumerate(self.komplexe_regeln.pruefe_zeile(saisons)):
            spalte = index + START_SPALTE
            if self.view.text(zeile, spalte) == FUELLUNG:
                self.view.markiere(zeile, spalte, "fuellung", "Aufgefüllt mit Gründüngung")
                continue
            gruende = [f"{kultur.name}: {grund}"
                       for kultur, pruefung in zip(saisons[index], pruefungen)
                       if pruefung is not None for grund in pruefung.gruende]
            hinweise = [f"{kultur.name}: {hinweis}"
                        for kultur, pruefung in zip(saisons[index], pruefungen)
                        if pruefung is not None for hinweis in pruefung.hinweise]
            zusatz = "\n\nHinweis:\n- " + "\n- ".join(hinweise) if hinweise else ""
            if gruende:
                self.view.markiere(zeile, spalte, "nicht_empfohlen",
                                   "Nicht empfohlen:\n- " + "\n- ".join(gruende) + zusatz)
            else:
                self.view.markiere(zeile, spalte, "normal", self.view.text(zeile, spalte).replace(" + ", "\n")
                                   .replace(" & ", " mit Mischfrucht ") + zusatz)

    def _aufbauart_geaendert(self, zeile: int, _name: str) -> None:
        self.zeile_pruefen(zeile)
        self.saisons_pruefen()

    def saisons_pruefen(self) -> None:
        """Hinweis, wenn die Saison-Anzahl für die Aufbauart eines Beets nicht reicht."""
        anzahl = self.view.saisonanzahl()
        zu_kurz = []
        for zeile in range(self.view.zeilenanzahl()):
            aufbauart = self.view.aufbauart_der_zeile(zeile)
            noetig = len(self.daten.aufbauarten[aufbauart])
            if anzahl < noetig:
                zu_kurz.append(f"{self.view.text(zeile, SPALTE_BEET)} ({aufbauart}) braucht mindestens {noetig}")
        teile = []
        if zu_kurz:
            teile.append(f"Zu wenige Saisons ({anzahl} eingestellt): " + "; ".join(zu_kurz) + ".")
        if self._meldung:
            teile.append(self._meldung)
        self.view.zeige_hinweis("  ".join(teile), saisons_markieren=bool(zu_kurz))

    def meldung_setzen(self, text: str) -> None:
        """Hinweis zur letzten Aktion über der Tabelle (leerer Text entfernt ihn)."""
        if text != self._meldung:
            self._meldung = text
            self.saisons_pruefen()

    def beete_mit_pflanze(self, name: str) -> list[str]:
        """Namen der Beete, in denen die Pflanze eingetragen ist."""
        gesucht = name.casefold()
        return [
            self.view.text(zeile, SPALTE_BEET)
            for zeile in range(self.view.zeilenanzahl())
            if any(gesucht in (n.casefold() for n in alle_namen(self.view.text(zeile, s)))
                   for s in range(START_SPALTE, START_SPALTE + self.view.saisonanzahl()))
        ]

    def alle_zeilen_pruefen(self) -> None:
        for zeile in range(self.view.zeilenanzahl()):
            self.zeile_pruefen(zeile)

    # --- Tabellenblätter --------------------------------------------------------
    def stand(self, bearbeitung_beenden: bool = True) -> Tabellenstand:
        return self.view.stand(bearbeitung_beenden)

    def stand_laden(self, stand: Tabellenstand) -> None:
        """Zeigt einen gemerkten Stand (anderes Tabellenblatt) und prüft alle Beete neu."""
        self._meldung = ""
        self.view.stand_setzen(stand)
        self.alle_zeilen_pruefen()
        self.saisons_pruefen()

    def neue_tabelle(self) -> None:
        """Leere Tabelle mit Standard-Einstellungen und drei Beeten."""
        self.stand_laden(Tabellenstand())
        for _ in range(3):
            self.beet_hinzufuegen(GRUNDAUFBAU)
        self.saisons_pruefen()

    # --- Aktionen ------------------------------------------------------------
    def beet_hinzufuegen(self, aufbauart: str | None = None) -> None:
        """Neues Beet am Ende (Aufbauart aus dem Menü von „+ Beet“, sonst Grundaufbau)."""
        if not aufbauart or aufbauart not in self.daten.aufbauarten:
            aufbauart = GRUNDAUFBAU if GRUNDAUFBAU in self.daten.aufbauarten else next(iter(self.daten.aufbauarten))
        self.view.zeile_anfuegen(f"Beet {self.view.zeilenanzahl() + 1}", aufbauart)
        self.saisons_pruefen()

    def beet_entfernen(self, zeile: int) -> None:
        if 0 <= zeile < self.view.zeilenanzahl():
            self.view.zeile_entfernen(zeile)
            self.saisons_pruefen()

    def leere_zellen_fuellen(self) -> None:
        """Gleiche Zeilenlänge: leere Zellen hinter einer Startpflanze werden mit Gründüngung gefüllt."""
        for zeile in range(self.view.zeilenanzahl()):
            if not self._ausgefuellt(zeile, START_SPALTE):
                continue
            for spalte in range(START_SPALTE + 1, START_SPALTE + self.view.saisonanzahl()):
                if not self._ausgefuellt(zeile, spalte):
                    self.view.setze_text(zeile, spalte, FUELLUNG)
            self.zeile_pruefen(zeile)

    # --- Zyklus-Aktionen (markierte Zeilen) ----------------------------------
    def _zyklus_laenge(self, zeile: int) -> int:
        """Anzahl der Fruchtfolgeglieder der Aufbauart dieses Beets (3, 4 oder 6)."""
        return len(self.daten.aufbauarten[self.view.aufbauart_der_zeile(zeile)])

    def _markierung_fehlt(self, zeilen: list[int]) -> bool:
        if zeilen:
            return False
        QMessageBox.information(self.fenster, "Kein Beet markiert", "Bitte zuerst mindestens ein Beet markieren.")
        return True

    def _texte_mit_kompost(self, zeile: int) -> list[str]:
        """Texte der Zeile, der Kompost hängt hinten dran. So wandert er beim Verschieben und Kopieren mit."""
        return [f"{text}{KOMPOST_TRENNER}{liter}" if text.strip() and liter else text
                for text, liter in zip(self.view.zeile_texte(zeile), self.view.kompost(zeile))]

    def _zeile_setzen(self, zeile: int, texte: list[str]) -> None:
        for index, eintrag in enumerate(texte):
            text, _, liter = eintrag.partition(KOMPOST_TRENNER)
            self.view.setze_text(zeile, START_SPALTE + index, text)
            self.view.setze_kompost(zeile, START_SPALTE + index, float(liter or 0))
        self.zeile_pruefen(zeile)

    def versetzt_anlegen(self, zeilen: list[int]) -> None:
        """Legt pro markiertem Beet n - 1 weitere Beete direkt darunter an, je um ein Glied versetzt.

        n ist die Anzahl der Fruchtfolgeglieder der Aufbauart. So wird jedes Glied der Fruchtfolge
        in jeder Saison angebaut.
        """
        if self._markierung_fehlt(zeilen):
            return
        self._meldung = ""
        unvollstaendig = [z for z in zeilen
                          if ausgefuellte_laenge(self.view.zeile_texte(z)) < self._zyklus_laenge(z)]
        if unvollstaendig:
            namen = ", ".join(self.view.text(z, SPALTE_BEET) for z in unvollstaendig)
            QMessageBox.information(
                self.fenster, "Zyklus unvollständig",
                f"Für {namen} ist der Zyklus nicht vollständig ausgefüllt.\n"
                "Die Fruchtfolgeglieder können erst versetzt angelegt werden, wenn alle Glieder der Aufbauart "
                "(Grundaufbau 3, plus Gründüngung 4, Kohl 6) eingetragen sind.")
            return
        # Von unten nach oben, damit die Zeilennummern der noch offenen Beete gültig bleiben.
        for zeile in sorted(zeilen, reverse=True):
            texte = self._texte_mit_kompost(zeile)
            aufbauart = self.view.aufbauart_der_zeile(zeile)
            groesse = self.view.beetgroesse(zeile)  # versetzte Beete gleich groß wie das Original
            neue = versetzte_zeilen(texte, self._zyklus_laenge(zeile))
            vorhandene = [self.view.text(z, SPALTE_BEET) for z in range(self.view.zeilenanzahl())]
            namen = neue_beetnamen(self.view.text(zeile, SPALTE_BEET), vorhandene, len(neue))
            for versatz, (name, inhalt) in enumerate(zip(namen, neue), start=1):
                position = zeile + versatz
                self.view.zeile_anfuegen(name, aufbauart, position, groesse)
                self._zeile_setzen(position, inhalt)
        self.saisons_pruefen()

    def verschieben(self, zeilen: list[int], richtung: int) -> None:
        """Verschiebt die Glieder der markierten Beete zyklisch um eine Saison (+1 links, -1 rechts)."""
        if self._markierung_fehlt(zeilen):
            return
        self._meldung = ""
        for zeile in zeilen:
            self._zeile_setzen(zeile, verschieben(self._texte_mit_kompost(zeile), richtung))
        self.saisons_pruefen()

    def zyklus_kopieren(self, zeilen: list[int]) -> None:
        """Hängt den Zyklus der markierten Beete einmal hinten an. Die Tabelle wächst mit.

        Ist weniger als ein ganzer Zyklus ausgefüllt, wird trotzdem kopiert, die kopierten Glieder
        werden aber rot markiert und ein Hinweis erscheint über der Tabelle.
        """
        if self._markierung_fehlt(zeilen):
            return
        neue_zeilen = {}
        unvollstaendig = []
        for zeile in zeilen:
            texte = self._texte_mit_kompost(zeile)
            if ausgefuellte_laenge(texte) == 0:
                continue
            neu, vollstaendig = zyklus_anhaengen(texte, self._zyklus_laenge(zeile))
            neue_zeilen[zeile] = (neu, ausgefuellte_laenge(texte))
            if not vollstaendig:
                unvollstaendig.append(zeile)
        if not neue_zeilen:
            QMessageBox.information(self.fenster, "Nichts zu kopieren", "Die markierten Beete sind noch leer.")
            return
        benoetigt = max(ausgefuellte_laenge(neu) for neu, _ in neue_zeilen.values())
        if benoetigt > self.view.saison_anzahl.maximum():
            QMessageBox.warning(self.fenster, "Zu viele Saisons",
                                f"Die Tabelle kann höchstens {self.view.saison_anzahl.maximum()} Saisons enthalten.")
            return
        if benoetigt > self.view.saisonanzahl():
            self.view.setze_saisonanzahl(benoetigt)
        for zeile, (neu, alte_laenge) in neue_zeilen.items():
            texte = neu + [""] * (self.view.saisonanzahl() - len(neu))
            self._zeile_setzen(zeile, texte)
            if zeile in unvollstaendig:
                for spalte in range(START_SPALTE + alte_laenge, START_SPALTE + ausgefuellte_laenge(texte)):
                    self.view.markiere(zeile, spalte, "unvollstaendig",
                                       "Der kopierte Zyklus war unvollständig")
        if unvollstaendig:
            namen = ", ".join(self.view.text(z, SPALTE_BEET) for z in unvollstaendig)
            self._meldung = (f"Unvollständiger Zyklus kopiert bei: {namen} "
                             f"(rot markiert, es fehlen Fruchtfolgeglieder).")
        else:
            self._meldung = ""
        self.saisons_pruefen()

    # --- Entf-Taste ----------------------------------------------------------
    def zellen_leeren(self, zellen: list[tuple[int, int]]) -> None:
        """Leert die markierten Saison-Zellen. Von hinten nach vorn, damit keine Lücke entsteht.

        Eine Saison bleibt stehen, wenn spätere Saisons ausgefüllt sind (die Fruchtfolge baut aufeinander auf).
        """
        gesperrt = []
        betroffen = set()
        for zeile, spalte in sorted(zellen, key=lambda z: (z[0], -z[1])):
            if not self._ausgefuellt(zeile, spalte):
                continue
            if self._folgende_ausgefuellt(zeile, spalte):
                gesperrt.append(self.view.text(zeile, SPALTE_BEET))
                continue
            self.view.setze_text(zeile, spalte, "")
            betroffen.add(zeile)
        for zeile in betroffen:
            self.zeile_pruefen(zeile)
        if gesperrt:
            namen = ", ".join(dict.fromkeys(gesperrt))
            QMessageBox.information(
                self.fenster, "Saison nicht leerbar",
                f"Nicht alle markierten Saisons wurden geleert ({namen}).\n"
                "Eine Saison kann nicht geleert werden, solange spätere Saisons ausgefüllt sind.\n"
                "Markiere die späteren Saisons mit, dann werden sie von hinten nach vorn geleert.")

    def beete_loeschen(self, zeilen: list[int]) -> None:
        """Löscht die Beete, deren Beetzelle markiert ist, nach Rückfrage."""
        namen = ", ".join(self.view.text(z, SPALTE_BEET) for z in zeilen)
        antwort = QMessageBox.question(
            self.fenster, "Beet löschen",
            f"Soll das Beet wirklich gelöscht werden?\n{namen}" if len(zeilen) == 1
            else f"Sollen die markierten Beete wirklich gelöscht werden?\n{namen}")
        if antwort != QMessageBox.StandardButton.Yes:
            return
        for zeile in sorted(zeilen, reverse=True):
            self.view.zeile_entfernen(zeile)
        self.saisons_pruefen()
