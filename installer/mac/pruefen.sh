#!/bin/bash
# Prüft die Mac-ZIP auf dem GitHub-Rechner: entpacken, Signatur prüfen, starten.
set -euo pipefail
[ "${GITHUB_ACTIONS:-}" = "true" ] || { echo "Nur für GitHub Actions gedacht."; exit 1; }

fehler() { echo "FEHLER: $1"; exit 1; }

ordner="$RUNNER_TEMP/entpackt"
daten="$RUNNER_TEMP/Nutzerdaten"
ditto -x -k dist/Fruchtfolgemanager-Mac-*.zip "$ordner"
app="$ordner/Fruchtfolgemanager/Fruchtfolgemanager.app"
for datei in "Zuerst lesen.txt" LICENSE Lizenzen/README.md Quellcode.zip; do
    [ -e "$ordner/Fruchtfolgemanager/$datei" ] || fehler "$datei fehlt"
done
codesign --verify --deep --strict "$app" || fehler "Signatur der App ist beschädigt"
echo "ok  ZIP ist vollständig, Signatur ist in Ordnung"

open -n "$app" --args --datenordner "$daten"  # wie ein Doppelklick
sleep 30
screencapture -x dist/Bildschirmfoto.png || echo "Kein Bildschirmfoto möglich"
if [ -e "$daten/Protokoll/fehler.log" ]; then cat "$daten/Protokoll/fehler.log"; fehler "Die App hat einen Fehler aufgezeichnet"; fi
find "$daten/Protokoll" -name "absturz_*.txt" -size +0 -exec cat {} + 2>/dev/null || true
pgrep -f "Fruchtfolgemanager.app/Contents/MacOS" > /dev/null || fehler "App läuft nach 30 Sekunden nicht mehr"
echo "ok  App läuft nach 30 Sekunden"
[ -e "$daten/pflanzenliste.db" ] || fehler "Pflanzenliste fehlt"
echo "ok  Pflanzenliste ist angelegt"
pkill -f "Fruchtfolgemanager.app/Contents/MacOS" || true
