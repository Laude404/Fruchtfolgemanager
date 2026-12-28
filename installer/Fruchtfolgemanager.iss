; Inno Setup: verpackt dist\Fruchtfolgemanager\ zu dist\Fruchtfolgemanager-Setup.exe.
; Aufruf über installer\bauen.py, das Name und Version aus models\app_info.py übergibt.
#ifndef AppVersion
  #error Bitte über installer\bauen.py bauen
#endif

[Setup]
; Die AppId nie ändern: Daran erkennt Windows, dass eine neue Version die alte ersetzt.
AppId={{68D84684-AD4E-40B9-99F2-A2918D810B1E}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
AppPublisherURL={#AppWebseite}
AppSupportURL={#AppWebseite}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppName}.exe
VersionInfoVersion={#AppVersion}
; Ohne Administratorrechte, nur für den angemeldeten Benutzer
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SourceDir=..
OutputDir=dist
; Fester Name ohne Version, damit der Download-Link auf der Webseite immer gleich bleibt
OutputBaseFilename={#AppName}-Setup
SetupIconFile=style\icons\Fruchtfolgemanager.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
; Windows nach der Installation sagen, dass sich die Zuordnung von .ffm geändert hat
ChangesAssociations=yes
RestartApplications=no

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Programmdateien der alten Version entfernen. Projekte und Pflanzenliste liegen woanders und bleiben.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "Lizenzen\*"; DestDir: "{app}\Lizenzen"; Flags: ignoreversion
Source: "dist\Quellcode.zip"; DestDir: "{app}"; Flags: ignoreversion

[Registry]
; Projektdateien (.ffm) mit Icon anzeigen und per Doppelklick öffnen
Root: HKA; Subkey: "Software\Classes\.ffm"; ValueType: string; ValueName: ""; ValueData: "{#AppName}.Projekt"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.ffm\OpenWithProgids"; ValueType: string; ValueName: "{#AppName}.Projekt"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\{#AppName}.Projekt"; ValueType: string; ValueName: ""; ValueData: "{#AppName}-Projekt"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\{#AppName}.Projekt\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppName}.exe,0"
Root: HKA; Subkey: "Software\Classes\{#AppName}.Projekt\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppName}.exe"" ""%1"""

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; AppUserModelID: "Laude404.Fruchtfolgemanager"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; AppUserModelID: "Laude404.Fruchtfolgemanager"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
