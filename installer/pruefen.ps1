# Prüft dist\Fruchtfolgemanager-Setup.exe auf dem GitHub-Rechner: installieren, starten, deinstallieren.
# Nicht auf dem eigenen PC ausführen, die installierte App wird am Ende entfernt.
$ErrorActionPreference = "Stop"
if ($env:GITHUB_ACTIONS -ne "true") { throw "Nur für GitHub Actions gedacht." }

function Pruefe($bedingung, $text) {
    if (-not $bedingung) { throw "FEHLER: $text" }
    Write-Host "ok  $text"
}

$ordner = Join-Path $env:RUNNER_TEMP "Fruchtfolgemanager"
$setup = Start-Process dist\Fruchtfolgemanager-Setup.exe -Wait -PassThru -ArgumentList `
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$ordner`""
Pruefe ($setup.ExitCode -eq 0) "Installation ohne Fehler"
foreach ($datei in "Fruchtfolgemanager.exe", "LICENSE", "Lizenzen\README.md", "Quellcode.zip") {
    Pruefe (Test-Path (Join-Path $ordner $datei)) "$datei ist installiert"
}
$typ = "HKCU:\Software\Classes\.ffm"
Pruefe ((Get-Item $typ).GetValue("") -eq "Fruchtfolgemanager.Projekt") ".ffm ist mit der App verknüpft"

$daten = Join-Path $env:RUNNER_TEMP "Nutzerdaten"
$app = Start-Process (Join-Path $ordner "Fruchtfolgemanager.exe") -PassThru -ArgumentList "--datenordner", "`"$daten`""
Start-Sleep -Seconds 20
Pruefe (-not $app.HasExited) "App läuft nach 20 Sekunden"
Pruefe (Test-Path (Join-Path $daten "pflanzenliste.db")) "Pflanzenliste ist angelegt"
$protokoll = Join-Path $daten "Protokoll\fehler.log"
if (Test-Path $protokoll) { Get-Content $protokoll; throw "FEHLER: Die App hat einen Fehler aufgezeichnet." }
Stop-Process -Id $app.Id -Force
Start-Sleep -Seconds 2

$weg = Start-Process (Join-Path $ordner "unins000.exe") -Wait -PassThru -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
Pruefe ($weg.ExitCode -eq 0) "Deinstallation ohne Fehler"
Start-Sleep -Seconds 5  # die Deinstallation räumt im Hintergrund zu Ende auf
Pruefe (-not (Test-Path (Join-Path $ordner "Fruchtfolgemanager.exe"))) "App ist entfernt"
Pruefe (Test-Path (Join-Path $daten "pflanzenliste.db")) "Nutzerdaten sind noch da"
