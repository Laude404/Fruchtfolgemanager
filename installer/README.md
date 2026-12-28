# Installer bauen (Windows)

Ergebnis ist `dist\Fruchtfolgemanager-Setup.exe`. Sie installiert ohne Administratorrechte, eine neue Version ersetzt die alte. Projekte und Pflanzenliste der Nutzer bleiben erhalten.

## Einmalig einrichten
1. Inno Setup von https://jrsoftware.org/isdl.php installieren, alle Vorgaben übernehmen.
2. Im Projektordner:
   ```
   .venv\Scripts\activate
   pip install -r requirements.txt -r installer\requirements.txt
   ```

## Neue Version bauen
1. `VERSION` in `models\app_info.py` erhöhen und committen.
2. Im Projektordner:
   ```
   .venv\Scripts\activate
   python installer\bauen.py
   ```
   Das dauert einige Minuten. Das Skript bricht ab, wenn noch etwas nicht committet ist.

## Dateien
- `bauen.py`: führt alle Schritte aus
- `Fruchtfolgemanager.spec`: PyInstaller, was in die App kommt
- `Fruchtfolgemanager.iss`: Inno Setup, was der Installer macht
