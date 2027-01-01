# Installer bauen und veröffentlichen

Ergebnis ist `Fruchtfolgemanager-Setup.exe`. Sie installiert ohne Administratorrechte, eine neue Version ersetzt die alte. Projekte und Pflanzenliste der Nutzer bleiben erhalten.

## Neue Version veröffentlichen (GitHub baut)
1. `VERSION` in `models/app_info.py` erhöhen, in `CHANGELOG.md` oben einen Abschnitt `## 0.2.0` mit den Änderungen ergänzen. Beides committen und pushen.
2. Den passenden Tag pushen:
   ```
   git tag v0.2.0
   git push origin v0.2.0
   ```
3. Nach einigen Minuten liegt unter „Releases“ ein **Entwurf** mit Setup-Datei und Prüfsumme. Datei herunterladen und testen.
4. Entwurf öffnen, „Publish release“. „Set as a pre-release“ bleibt frei, sonst zeigt der Download-Knopf der Webseite auf die alte Version.

Nur probieren, ohne Release: auf GitHub „Actions → Installer → Run workflow“. Die Setup-Datei liegt danach unten auf der Seite des Laufs.

## Microsoft Store
Jeder Lauf baut auch `Fruchtfolgemanager.msix`. Sie liegt unten auf der Seite des Laufs als „Store-Paket“ und wird im [Partner Center](https://partner.microsoft.com/dashboard) hochgeladen. Signieren muss man sie nicht, das macht der Store.

Der Store erlaubt vorn keine 0 in der Versionsnummer. Deshalb wird aus 0.1.0 im Paket 1.1.0.0 und aus 1.0.0 dann 2.0.0.0. In der App steht die normale Version.

## Mac (Testversion)
Auf GitHub „Actions → Mac → Run workflow“. Der Lauf baut und startet die App auf zwei Macs. Danach liegen unten auf der Seite des Laufs eine ZIP für Macs mit Apple-Chip und eine für Intel-Macs, dazu Bildschirmfotos vom Test. Die App braucht macOS 14 oder neuer.

Die App ist nicht bei Apple angemeldet. Der Mac blockiert sie deshalb beim ersten Start, die Freigabe erklärt `mac/Zuerst lesen.txt` in der ZIP. Ein Release entsteht dabei nicht.

Auf dem eigenen Mac geht es mit `python installer/bauen.py`, nach `pip install -r requirements.txt -r installer/requirements.txt`.

## Auf dem eigenen PC bauen (Windows)

### Einmalig einrichten
1. Inno Setup von https://jrsoftware.org/isdl.php installieren, alle Vorgaben übernehmen.
2. Im Projektordner:
   ```
   .venv\Scripts\activate
   pip install -r requirements.txt -r installer\requirements.txt
   ```

### Bauen
Im Projektordner:
```
.venv\Scripts\activate
python installer\bauen.py
```
Das dauert einige Minuten. Das Skript bricht ab, wenn noch etwas nicht committet ist.

## Dateien
- `bauen.py`: führt alle Schritte aus
- `pruefen.ps1`: installiert, startet und deinstalliert die App, nur auf dem GitHub-Rechner
- `store.py`, `store/`: Paket für den Microsoft Store mit Angaben und Logos
- `pruefen_store.ps1`: meldet das Store-Paket an und startet es, nur auf dem GitHub-Rechner
- `mac/`: Anleitung für die ZIP und `pruefen.sh`, das die Mac-App auf dem GitHub-Rechner startet
- `release_text.py`: prüft den Tag und liest den Release-Text aus `CHANGELOG.md`
- `../.github/workflows/installer.yml`: Ablauf auf GitHub
- `../.github/workflows/mac.yml`: Ablauf auf GitHub für den Mac
- `Fruchtfolgemanager.spec`: PyInstaller, was in die App kommt
- `Fruchtfolgemanager.iss`: Inno Setup, was der Installer macht
