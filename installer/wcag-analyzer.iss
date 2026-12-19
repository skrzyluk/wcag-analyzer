; Instalator per-user (bez uprawnień administratora) — budowany w CI przez release.yml:
;   ISCC.exe /DMyAppVersion=0.9.0 installer\wcag-analyzer.iss
; Wymaga wcześniejszego .\build_exe.ps1 (folder backend\dist\WCAG-Analyzer z LICENSE i notkami).

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "WCAG 2.1 AA Analyzer"
#define MyAppExe "WCAG-Analyzer.exe"

[Setup]
AppId={{D8B425BA-59C2-49DC-8FB2-798D2CBF870E}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=skrzyluk
AppPublisherURL=https://github.com/skrzyluk/wcag-analyzer
AppSupportURL=https://github.com/skrzyluk/wcag-analyzer/issues
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\WCAG-Analyzer
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
SetupIconFile=..\backend\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
OutputDir=Output
OutputBaseFilename=WCAG-Analyzer-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; cały folder onedir, w tym LICENSE i THIRD_PARTY_NOTICES.txt
Source: "..\backend\dist\WCAG-Analyzer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; zapisany motyw (jasny/ciemny); wyniki audytów na Pulpicie zostają
Type: filesandordirs; Name: "{userappdata}\WCAG-Analyzer"
