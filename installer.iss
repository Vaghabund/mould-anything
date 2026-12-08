; Inno Setup script: wraps dist\mould-anything\ into dist\mould-anything-setup.exe
;
;   powershell -ExecutionPolicy Bypass -File build.ps1 -Installer
;
; (or run ISCC.exe installer.iss yourself after build.ps1). Needs Inno Setup 6.
; The installer copies the same portable folder into Program Files (or the user's own
; programs folder), adds Start menu / desktop shortcuts and an uninstaller.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "mould-anything"
#define AppExe "mould-anything.exe"

[Setup]
; never change AppId: Windows uses it to recognise updates and the uninstaller
AppId={{56D1166A-01E1-4032-A600-4B9B0C57E635}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; ask "for all users (admin)" or "just for me (no admin)"
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename={#AppName}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=yes
#if FileExists("icon.ico")
SetupIconFile=icon.ico
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; an update replaces the bundled libraries completely (no stale files from an older version)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
