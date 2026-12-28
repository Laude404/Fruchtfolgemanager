# Fruchtfolgemanager

<img src="style/icons/Logo_alphakanal_rund.png" alt="Logo: Keimling im Kreislauf" width="120">

Kostenlose Windows-App zur Planung von Fruchtfolge, Mischkultur und Saison im Gemüsegarten.

- **Fruchtfolgen** nach Zehrertyp und Pflanzenfamilie, mit Vorschlägen und Hinweisen
- **Mischfrucht Vorschläge** oder mehrere Kulturen pro Saison
- **Saisonplanung** mit Terminen, Abständen und Mengen je Beet, auch als PDF
- **Arbeitskalender** mit eigenen Aufgaben und Kalender-Export

Anleitung, Download und Quellen der Pflanzendaten: https://laude404.github.io/mk_docs_FruchtfolgeManager/

## Aus dem Quellcode starten
Voraussetzung ist Python 3.12 oder neuer.
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py --nutzermodus
```
Mit `--nutzermodus` arbeitet die App wie die installierte Fassung mit einer Kopie der Pflanzendaten im Benutzerordner. Ohne die Option ändert sie die mitgelieferte Datenbank in `daten/`.

## Aufbau
- `models/`: Regeln, Daten und Berechnungen, ohne Oberfläche
- `Views/`: Fenster und Bedienelemente
- `Controller/`: verbindet beides
- `daten/`: mitgelieferte Pflanzendaten und Beispielprojekt
- `installer/`: Installer bauen, siehe [installer/README.md](installer/README.md)

## Mitmachen
Fehler meldest du am einfachsten in der App unter „Hilfe → Fehler melden“. Kontakt: fruchtfolge.manager@gmail.com

## Lizenz
[GPLv3](LICENSE). Die Lizenzen der verwendeten Bestandteile stehen in [Lizenzen/README.md](Lizenzen/README.md).
