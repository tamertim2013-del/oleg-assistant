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
; The build script normalizes Windows Hidden attributes in the disposable frozen payload before compiling.
; File names and contents, including dot-prefixed files, remain unchanged.
Source: "dist\Олег\*"; DestDir: "{tmp}\OlegStage"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "scripts\windows\Transactional-Install.ps1"; DestDir: "{tmp}"; Flags: ignoreversion
Source: "scripts\windows\Setup-HealthCheck.ps1"; DestDir: "{tmp}"; Flags: ignoreversion

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Icons]
Name: "{autoprograms}\Олег"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\Олег"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{sys}\cmd.exe"; Parameters: "/c exit 0"; Flags: runhidden waituntilterminated; BeforeInstall: RunTransactionalInstall
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить Олега"; WorkingDir: "{app}"; Check: IsTransactionSucceeded; Flags: nowait postinstall skipifsilent

[Code]
const
  MinWindowsBuild = 19045;
  MinPhysicalMemoryBytes = 4 * 1024 * 1024 * 1024;
  MinFreeDiskMegabytes = 4 * 1024;
  MinTempDiskMegabytes = 2 * 1024;

type
  TMemoryStatusEx = record
    dwLength: DWORD;
    dwMemoryLoad: DWORD;
    ullTotalPhys: Int64;
    ullAvailPhys: Int64;
    ullTotalPageFile: Int64;
    ullAvailPageFile: Int64;
    ullTotalVirtual: Int64;
    ullAvailVirtual: Int64;
    ullAvailExtendedVirtual: Int64;
  end;

var
  TransactionSucceeded: Boolean;

function GlobalMemoryStatusEx(var lpBuffer: TMemoryStatusEx): BOOL;
  external 'GlobalMemoryStatusEx@kernel32.dll stdcall';

function InitializeSetup(): Boolean;
var
  Version: TWindowsVersion;
  MemoryStatus: TMemoryStatusEx;
begin
  TransactionSucceeded := False;
  Result := False;
  if not IsWin64 then
  begin
    MsgBox('Олег требует 64-разрядную Windows 10/11. / Oleg requires 64-bit Windows 10/11.', mbCriticalError, MB_OK);
    Exit;
  end;
  GetWindowsVersionEx(Version);
  if (Version.Major < 10) or
     ((Version.Major = 10) and (Version.Build < MinWindowsBuild)) then
  begin
    MsgBox('Требуется Windows 10 версии 22H2 (сборка 19045) или новее. / Windows 10 version 22H2 (build 19045) or newer is required.', mbCriticalError, MB_OK);
    Exit;
  end;
  MemoryStatus.dwLength := SizeOf(MemoryStatus);
  if not GlobalMemoryStatusEx(MemoryStatus) then
  begin
    MsgBox('Не удалось определить объём оперативной памяти. Установка остановлена. / Could not determine physical memory. Setup was stopped.', mbCriticalError, MB_OK);
    Exit;
  end;
  if MemoryStatus.ullTotalPhys < MinPhysicalMemoryBytes then
  begin
    MsgBox('Для установки Олега требуется не менее 4 ГБ оперативной памяти. / Oleg setup requires at least 4 GB of physical RAM.', mbCriticalError, MB_OK);
    Exit;
  end;
  Result := True;
end;

procedure RunTransactionalInstall();
var
  PowerShellPath, Parameters, BackupRoot, DataRoot: String;
  TransactionLogPath, SuccessMarkerPath: String;
  TransactionLogContents: AnsiString;
  ResultCode: Integer;
begin
  TransactionSucceeded := False;
  ResultCode := -1;
  PowerShellPath := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
  BackupRoot := ExtractFileDir(ExpandConstant('{app}')) + '\.oleg-backups';
  DataRoot := ExpandConstant('{localappdata}\OlegAssistant');
  TransactionLogPath := ExpandConstant('{tmp}\Oleg-transaction.log');
  SuccessMarkerPath := ExpandConstant('{tmp}\Oleg-transaction-committed.txt');
  DeleteFile(TransactionLogPath);
  DeleteFile(SuccessMarkerPath);
  Parameters :=
    '-NoProfile -NonInteractive -ExecutionPolicy Bypass ' +
    '-File "' + ExpandConstant('{tmp}\Transactional-Install.ps1') + '" ' +
    '-StageDir "' + ExpandConstant('{tmp}\OlegStage') + '" ' +
    '-InstallDir "' + ExpandConstant('{app}') + '" ' +
    '-BackupRoot "' + BackupRoot + '" ' +
    '-DataDir "' + DataRoot + '" ' +
    '-HealthCheckScript "' + ExpandConstant('{tmp}\Setup-HealthCheck.ps1') + '" ' +
    '-LogPath "' + TransactionLogPath + '" ' +
    '-SuccessMarkerPath "' + SuccessMarkerPath + '"';
  Log('Starting transactional install helper: ' + PowerShellPath);
  if not Exec(PowerShellPath, Parameters, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    ResultCode := -1;
    Log('Could not start PowerShell transaction helper.');
  end;
  if (ResultCode <> 0) or (not FileExists(SuccessMarkerPath)) then
  begin
    Log('Transactional install failed. PowerShell exit code: ' + IntToStr(ResultCode));
    if FileExists(SuccessMarkerPath) then
      Log('Transaction success marker exists despite non-zero result.')
    else
      Log('Transaction success marker is missing.');
    if FileExists(TransactionLogPath) and LoadStringFromFile(TransactionLogPath, TransactionLogContents) then
      Log('Transactional helper log: ' + TransactionLogContents);
    RaiseException('Безопасная установка Олега не завершилась успешно. Код: ' + IntToStr(ResultCode) +
      '. Предыдущая версия восстановлена, если она существовала. / Oleg transactional setup did not commit successfully. Exit code: ' +
      IntToStr(ResultCode) + '.');
  end;
  TransactionSucceeded := True;
  Log('Transactional install commit marker verified.');
end;

function IsTransactionSucceeded(): Boolean;
begin
  Result := TransactionSucceeded;
end;

function GetCustomSetupExitCode(): Integer;
begin
  if TransactionSucceeded then
    Result := 0
  else
    Result := 1;
  Log('Custom setup exit code: ' + IntToStr(Result));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  FreeMB, TotalMB: Cardinal;
  TempFreeMB, TempTotalMB: Cardinal;
begin
  Result := '';
  if not GetSpaceOnDisk(ExtractFileDrive(ExpandConstant('{app}')) + '\', True, FreeMB, TotalMB) then
  begin
    Result := 'Не удалось проверить свободное место на диске назначения. / Could not check free space on the destination drive.';
    Exit;
  end;
  if FreeMB < MinFreeDiskMegabytes then
  begin
    Result := 'На диске назначения требуется не менее 4 ГБ свободного места. / At least 4 GB of free space is required on the destination drive.';
    Exit;
  end;
  if not GetSpaceOnDisk(ExpandConstant('{tmp}'), True, TempFreeMB, TempTotalMB) then
  begin
    Result := 'Не удалось проверить свободное место на временном диске. / Could not check free space on the temporary drive.';
    Exit;
  end;
  if TempFreeMB < MinTempDiskMegabytes then
  begin
    Result := 'На временном диске требуется не менее 2 ГБ свободного места. / At least 2 GB of free space is required on the temporary drive.';
    Exit;
  end;
end;
