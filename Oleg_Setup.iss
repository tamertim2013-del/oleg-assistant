#define MyAppName "Олег"
#define MyAppVersion "4.3.0.dev12"
#define MyAppPublisher "Oleg Assistant"
#define MyAppExeName "Олег.exe"

[Setup]
AppId={{A7C3F1B0-7D9A-4E6B-9A2C-0E1F0A1B1000}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/tamertim2013-del/oleg-assistant
DefaultDirName={localappdata}\Programs\Oleg Assistant
DefaultGroupName=Олег
DisableProgramGroupPage=yes
OutputDir=dist\installer
OutputBaseFilename=Oleg-Setup-{#MyAppVersion}-x64
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.19045
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern
Compression=lzma2/ultra64
SolidCompression=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupLogging=yes
Uninstallable=yes
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousGroup=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные задачи:"; Flags: unchecked

[Files]
Source: "dist\Олег\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Олег"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\Олег"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить Олега"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  if not IsWin64 then
  begin
    MsgBox('Олег требует 64-разрядную Windows 10/11. / Oleg requires 64-bit Windows 10/11.', mbCriticalError, MB_OK);
    Result := False;
  end;
end;
