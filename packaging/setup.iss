#ifndef AppVersion
  #define AppVersion "1.10.0"
#endif
#ifndef WebViewBootstrapper
  #error "Set WebViewBootstrapper to the signed Microsoft bootstrapper."
#endif
#define AppName "Threadscast"
; The id keeps the first name so this setup updates an earlier Replies Narration install.
#define AppId "RepliesNarration.Desktop"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Threadscast
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Let Restart Manager close the running copy at install time. [Run] handles reopening.
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#AppName}.exe
SetupIconFile=app.ico
OutputDir=..\dist
OutputBaseFilename=Threadscast-Setup-{#AppVersion}-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardImageFile=wizard.png
WizardSmallImageFile=wizard-small.png

[Files]
Source: "..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#WebViewBootstrapper}"; DestName: "MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy

[InstallDelete]
; Left by Replies Narration, the app's earlier name.
Type: files; Name: "{userprograms}\Replies Narration.lnk"
Type: files; Name: "{app}\Replies Narration.exe"

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; WorkingDir: "{app}"; AppUserModelID: "{#AppId}"

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeUninstall: Boolean;
begin
  Result := not CheckForMutexes('Local\{#AppId}');
  if not Result then
    MsgBox('Quit Threadscast from the system tray before uninstalling.', mbInformation, MB_OK);
end;

function HasWebView2: Boolean;
var
  Key, Version: String;
begin
  Key := 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result :=
    (RegQueryStringValue(HKLM32, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
begin
  Result := '';
  // A close request during an update must exit even with close-to-tray enabled.
  CreateMutex('Local\{#AppId}.Updating');
  if HasWebView2 then
    exit;
  ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '',
    SW_HIDE, ewWaitUntilTerminated, ExitCode) or (ExitCode <> 0) or not HasWebView2 then
    Result := 'The Microsoft Edge WebView2 Runtime could not be installed. Install the runtime and run this setup again.';
end;
