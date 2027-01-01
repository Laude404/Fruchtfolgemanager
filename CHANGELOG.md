# Änderungen

## 0.1.5 (Testversion)
Verbesserungen aus dem Selbsttest: besserer Überblick über die angebauten Pflanzen, mehrjährige Pflanzen und die Pflanzenliste.

**Pflanzen-ToDo**
- „Alle aus der Tabelle übernehmen“ trägt alle Pflanzen des Tabellenblatts mit einem Klick in die Liste ein
- In der Saisonplanung zeigt das ToDo alle Pflanzen der gewählten Saison, jede einmal, mit der Menge aller Beete zusammen. Ein Klick zeigt die Beete und markiert die Pflanze in der Saisonplanung

**Mehrjährige Pflanzen**
- Sie stehen in der Saison, in der du sie pflanzt, und rutschen nicht mehr in die nächste
- „Fruchtfolgeglieder versetzt anlegen“ und Verschieben tragen sie auch über den Wechsel von der letzten zur ersten Saison ein. Ist dort schon etwas anderes geplant, gibt es einen Hinweis

**Pflanzenliste**
- Strg+C und Strg+V, auch für mehrere Zellen und aus einer Tabellenkalkulation
- Die Erntedauer ist frei einstellbar, in der Pflanzenliste und je Beet. Der bisherige Wert ist nur noch die Empfehlung
- „Ernte bis“ und die Pflanzenfamilie werden aus einer Liste gewählt
- 13 neue Pflanzenfamilien, zum Beispiel Rosengewächse, Lippenblütler und Spargelgewächse

**Auswertung**
- „Alle Beete ausgleichen“ berechnet den Kompost für alle Beete auf einmal

## 0.1.4 (Testversion)
Die App wertet den Humus aus, in der einfachen und der komplexen Tabelle.

- Unter jedem Beetnamen steht, ob die Fruchtfolge Humus verbraucht: „stark zehrend“, „zehrend“, „ausgeglichen“, „aufbauend“ oder „zu viel“ (ab 3 ausgefüllten Saisons). Ein Klick darauf öffnet die Auswertung
- Neuer Reiter „Auswertung“: ein Balken je Saison, Kompost je Saison zum Eintragen (Liter je m²) und ein Rat in Worten. Den Kompost-Vorschlag trägt ein Knopf ein
- Der Vorschlag gibt Kompost zuerst zu den Starkzehrern, dann zu den Mittelstarkzehrern, nie zu Schwachzehrern
- Saisonplanung und PDF: neue Spalte „Kompost“ mit den Litern für das ganze Beet
- Humuswert je Pflanze in der Pflanzenliste (Spalte „Humuswert“), Regeln und Quellen im Reiter „Regeln“

## 0.1.3 (Testversion)
Die App erklärt ihre Regeln.

- Neuer Reiter „Regeln“: alle Regeln der einfachen und der komplexen Tabelle mit Wert, Begründung, Sicherheit und Quelle. Die Suche zeigt, welche Regeln für eine Pflanze gelten
- Rotes Ausrufezeichen in jeder Zelle mit einer Warnung, in der einfachen und der komplexen Tabelle. Ein Klick zeigt die Warnungen in Kurzform, ein weiterer Klick öffnet die passende Regel. Das geht auch per Rechtsklick auf die Zelle

## 0.1.2 (Testversion)
„Mehrere Kulturen pro Saison“ hat neue Regeln und lässt sich einfacher bedienen. Die einfache Tabelle bleibt, wie sie war.

**Neue Regeln für mehrere Kulturen**
- Keine feste Reihenfolge Stark, Mittel, Schwach mehr. Starkzehrer können nach 3 Jahren wiederkommen, Mittel- und Schwachzehrer sind frei. Die Aufbauart gibt nur noch die Länge des Zyklus vor
- Volle Anbaupause nur nach Kulturen, deren Familie im Jahr länger als 14 Wochen auf dem Beet stand, sonst ein Hinweis. Bei Kreuzblütlern gelten immer 4 Jahre
- Phacelia, Buchweizen und Winterroggen dürfen jedes Jahr stehen (Roggen nicht direkt neben Zuckermais)
- Salat, Spinat und Radies sind mehrmals im selben Jahr möglich
- Kulturen, die über den Winter stehen, erscheinen in beiden Jahren (grau) und zählen in dem Jahr, in dem sie länger stehen
- Ist die Tabelle voll, prüft die App auch, ob die Folge wieder von vorn beginnen kann

**Erntedauer**
- Das Beet wird erst frei, wenn die Ernte vorbei ist, nicht schon beim Erntebeginn. Dafür hat jedes Gemüse eine Erntedauer
- Für jedes Beet einstellbar in der Aussaattabelle (Spalte „Ernte“), für alle Beete in der Pflanzenliste
- Mehrjährige Pflanzen wie Schnittlauch haben stattdessen eine Standdauer in Jahren

**Bedienung**
- Ist eine Saison fertig, öffnet sich die nächste, und die eben bearbeitete Zelle bleibt offen. Sie schließt sich erst, wenn du in einer anderen Zelle weiterarbeitest
- Fertig gewählte Kulturen stehen als Text in der Zelle, ein Klick darauf öffnet sie zum Ändern. Die Auswahl für Pflanze und Monat erscheint nur noch für die Kultur, die gerade an der Reihe ist

## 0.1.1 (Testversion)
Verbesserungen nach dem ersten Selbsttest, vor allem für „Mehrere Kulturen pro Saison“.

- Nach überwinterter Gründüngung kann Gemüse früher beginnen: nach Winterroggen und Winterraps ab April, nach Winterwicke und Inkarnatklee ab Mai. Ein Hinweis sagt, wann eingearbeitet werden sollte
- Steht Gründüngung am Anfang der Saison, prüft die App jetzt auch das Gemüse dahinter
- Pflanzen ohne Kulturdaten: Beetstart frei wählbar, danach lassen sich weitere Kulturen planen. Ein Hinweis erinnert an die fehlenden Daten
- Neue Pflanzen: Pflücksalat und Sommerporree. „Porree“ steht jetzt für Herbst- und Winterporree (Pflanzung Juni bis August)

## 0.1.0 (Testversion)
Erste Testversion.

- Fruchtfolgetabelle mit Vorschlägen und Hinweisen nach Zehrertyp und Pflanzenfamilie, mehrere Tabellenblätter
- Mischfrucht Vorschläge oder mehrere Kulturen pro Saison
- Pflanzen-ToDo, Saisonplanung mit Mengen, Arbeitskalender mit eigenen Aufgaben
- Export als PDF und Kalenderdatei (`.ics`)
- 53 Pflanzen mit Terminen, Abständen und Saatmengen, frei bearbeitbar
- Tutorial und Beispielprojekt
