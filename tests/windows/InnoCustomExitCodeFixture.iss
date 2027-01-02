#define FixtureAppId "{{5B8C0D4A-8E0C-4D7B-A18E-6F1B5A7D4E91}"
[Setup]
AppId={#FixtureAppId}
AppName=Oleg Inno Exit Code Fixture
AppVersion=1.0
DefaultDirName={tmp}\Oleg-Inno-Exit-Code-Fixture
Uninstallable=no
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=Oleg-Inno-Exit-Code-Fixture
SetupLogging=yes

[Run]
Filename: "{sys}\cmd.exe"; Parameters: "/c exit 0"; Flags: runhidden waituntilterminated; BeforeInstall: FailBeforeRun

[Code]
var
  TransactionSucceeded: Boolean;

function InitializeSetup(): Boolean;
begin
  TransactionSucceeded := False;
  Result := True;
end;

procedure FailBeforeRun();
begin
  RaiseException('Intentional failure for custom setup exit-code acceptance.');
end;

function GetCustomSetupExitCode(): Integer;
begin
  if TransactionSucceeded then
    Result := 0
  else
    Result := 42;
end;
