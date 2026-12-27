; Compile through scripts/build_installer.py. AppId must stay fixed across releases.
#ifndef AppVersion
  #error AppVersion is required
#endif
#ifndef SourceDir
  #error SourceDir is required
#endif
#ifndef OutputDir
  #error OutputDir is required
#endif
#ifdef InstallerSmokeTest
  #ifndef SmokeReport
    #error SmokeReport is required for the test installer
  #endif
#endif

[Setup]
#ifdef InstallerSmokeTest
; A separately compiled test package must never register as the real application.
AppId=MagIDE-Installer-Smoke-Test
AppName=MagIDE Installer Smoke Test
AllowNoIcons=yes
#else
AppId={{6349A8CB-936D-4672-AACA-38BE6F861B1A}
AppName=MagIDE
#endif
AppVersion={#AppVersion}
AppPublisher=Mage
AppPublisherURL=https://github.com/mage19vn/magIDE
AppSupportURL=https://github.com/mage19vn/magIDE/issues
AppUpdatesURL=https://github.com/mage19vn/magIDE/releases
DefaultDirName={localappdata}\Programs\MagIDE
DefaultGroupName=MagIDE
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#OutputDir}
OutputBaseFilename=MagIDE-Setup-{#AppVersion}-windows-x64
SetupIconFile=..\apps\desktop\assets\branding\magide-icon.ico
UninstallDisplayIcon={app}\MagIDE.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
CloseApplications=yes
RestartApplications=no
RestartIfNeededByRun=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MagIDE"; Filename: "{app}\MagIDE.exe"; WorkingDir: "{app}"
Name: "{group}\Thi LAN - Hướng dẫn giáo viên"; Filename: "{app}\_internal\docs\thi-lan-giao-vien.pdf"
Name: "{group}\Thi LAN - Hướng dẫn học sinh"; Filename: "{app}\_internal\docs\thi-lan-hoc-sinh.pdf"
Name: "{autodesktop}\MagIDE"; Filename: "{app}\MagIDE.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
#ifdef InstallerSmokeTest
; Exercise the updater's real relaunch, using the app's isolated smoke profile.
Filename: "{app}\MagIDE.exe"; Parameters: "--smoke-test --smoke-report ""{#SmokeReport}"""; WorkingDir: "{app}"; Flags: skipifnotsilent runasoriginaluser; Check: IsMagIDEUpdate
#else
Filename: "{app}\MagIDE.exe"; Description: "Launch MagIDE"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent runasoriginaluser
Filename: "{app}\MagIDE.exe"; WorkingDir: "{app}"; Flags: nowait skipifnotsilent runasoriginaluser; Check: IsMagIDEUpdate
#endif

[Code]
function IsMagIDEUpdate: Boolean;
begin
  Result := ExpandConstant('{param:MAGIDEUPDATE|0}') = '1';
end;
