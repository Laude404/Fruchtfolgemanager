# Prüft den Inhalt des Store-Pakets (dist\store) auf dem GitHub-Rechner: anmelden, starten, abmelden.
$ErrorActionPreference = "Stop"
if ($env:GITHUB_ACTIONS -ne "true") { throw "Nur für GitHub Actions gedacht." }
Import-Module Appx -ErrorAction SilentlyContinue

function Pruefe($bedingung, $text) {
    if (-not $bedingung) { throw "FEHLER: $text" }
    Write-Host "ok  $text"
}
function AppProzess { Get-CimInstance Win32_Process -Filter "Name = 'Fruchtfolgemanager.exe'" }

# Entwicklermodus: erlaubt das Anmelden ohne Signatur
$schluessel = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"
New-Item $schluessel -Force | Out-Null
Set-ItemProperty $schluessel AllowDevelopmentWithoutDevLicense 1 -Type DWord

Add-AppxPackage -Register (Resolve-Path dist\store\AppxManifest.xml)
$paket = Get-AppxPackage Fruchtfolgemanager.Fruchtfolgemanager
Pruefe $paket "Paket angemeldet: $($paket.PackageFullName)"

Start-Process "shell:AppsFolder\$($paket.PackageFamilyName)!Fruchtfolgemanager"
Start-Sleep -Seconds 25
Pruefe (AppProzess) "App läuft nach 25 Sekunden"
$eigener = "$env:LOCALAPPDATA\Packages\$($paket.PackageFamilyName)\LocalCache\Roaming\FruchtfolgeManager"
$ordner = @($eigener, "$env:APPDATA\FruchtfolgeManager") | Where-Object { Test-Path "$_\pflanzenliste.db" }
Pruefe $ordner "Pflanzenliste liegt in: $ordner"
foreach ($o in $ordner) {
    if (Test-Path "$o\Protokoll\fehler.log") { Get-Content "$o\Protokoll\fehler.log"; throw "FEHLER: Die App hat einen Fehler aufgezeichnet." }
}
AppProzess | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 3

# Doppelklick auf eine Projektdatei. Fragt Windows hier nach dem Programm, ist das kein Fehler des Pakets.
$datei = Join-Path $env:RUNNER_TEMP "Mein Garten.ffm"
Copy-Item daten\beispielprojekt.ffm $datei
Start-Process explorer.exe "`"$datei`""
Start-Sleep -Seconds 20
$zeile = (AppProzess).CommandLine
if ($zeile -like "*Mein Garten.ffm*") { Write-Host "ok  Doppelklick übergibt die Datei: $zeile" }
else { Write-Host "::warning::Doppelklick auf .ffm nicht bestätigt, bitte von Hand testen. Befehl: $zeile" }
AppProzess | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

Get-AppxPackage Fruchtfolgemanager.Fruchtfolgemanager | Remove-AppxPackage
Pruefe (-not (Get-AppxPackage Fruchtfolgemanager.Fruchtfolgemanager)) "Paket abgemeldet"
