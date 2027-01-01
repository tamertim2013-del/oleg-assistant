#define MyAppName "Олег"
#define MyAppVersion "4.2.0-dev6"
#define MyAppPublisher "Oleg Assistant"
#define MyAppExeName "Олег.exe"

[Setup]
AppId={{A7C3F1B0-7D9A-4E6B-9A2C-0E1F0A1B1000}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Oleg Assistant
DefaultGroupName=Олег
OutputDir=installer
OutputBaseFilename=Oleg_Setup_4.2.0-dev6_x64_20261226
ArchitecturesInstallIn64BitMode=x64os
ArchitecturesAllowed=x64os
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}

[Files]
Source: "dist_dev6\Олег\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Олег"; Filename: "{app}\Олег.exe"
Name: "{autodesktop}\Олег"; Filename: "{app}\Олег.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; Flags: unchecked

[Run]
Filename: "{app}\Олег.exe"; Description: "Запустить Олега"; Flags: nowait postinstall skipifsilent
