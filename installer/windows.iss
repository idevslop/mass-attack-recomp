; Single-file Windows installer for Mass Attack Recomp.
; Build with tools/build_installer.py (it passes the /D defines below).

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#ifndef MyReleaseDir
  #define MyReleaseDir "..\dist\MassAttackRecomp-Windows-x64"
#endif
#ifndef MyOutputDir
  #define MyOutputDir "..\dist"
#endif
#ifndef MyOutputBaseFilename
  #define MyOutputBaseFilename "MassAttackRecomp-Windows-x64-Setup"
#endif

#define MyAppName "Mass Attack Recomp"
#define MyAppId "{{D4B04E3D-1087-5B82-988D-10B397C05AC3}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=idevslop
AppPublisherURL=https://github.com/idevslop/mass-attack-recomp
AppSupportURL=https://github.com/idevslop/mass-attack-recomp/issues
AppUpdatesURL=https://github.com/idevslop/mass-attack-recomp/releases
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
DisableWelcomePage=no
OutputDir={#MyOutputDir}
OutputBaseFilename={#MyOutputBaseFilename}
SetupIconFile=..\assets\MassAttackLauncher.ico
UninstallDisplayIcon={app}\MassAttackLauncher.exe
LicenseFile=LICENSE-AND-NOTICE.txt
Compression=lzma2/max
SolidCompression=yes
; Match the launcher: near-black pages, built-in dark controls, monospace art.
WizardStyle=modern dark hidebevels includetitlebar
WizardBackColor=#0b0b0b
WizardImageBackColor=#0b0b0b
WizardSmallImageBackColor=#0b0b0b
WizardImageFile=..\assets\installer\wizard-large.png,..\assets\installer\wizard-large@2x.png
WizardSmallImageFile=..\assets\installer\wizard-small.png,..\assets\installer\wizard-small@2x.png
ArchitecturesAllowed=x64compatible
CloseApplications=yes
MinVersion=10.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MyReleaseDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove the previous launcher files, its unpack cache, old shortcuts and
; branding. Player builds and saves live under the profile and are untouched.
Type: files; Name: "{app}\KirbyLauncher.exe"
Type: filesandordirs; Name: "{app}\KirbyLauncher"
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\assets\KirbyLauncher.ico"
Type: files; Name: "{app}\assets\branding\kirby-mass-attack-*.png"
Type: filesandordirs; Name: "{localappdata}\idevslop\Kirby Mass Attack Recomp"
Type: filesandordirs; Name: "{localappdata}\idevslop\{#MyAppName}"
Type: filesandordirs; Name: "{autoprograms}\Kirby Mass Attack Recomp"
Type: files; Name: "{autodesktop}\Kirby Mass Attack Recomp.lnk"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\MassAttackLauncher.exe"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\MassAttackLauncher.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MassAttackLauncher.exe"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Nuitka onefile unpacks the launcher into a per-user cache. Remove it with
; the app; player builds and saves live under the profile and are preserved.
Type: filesandordirs; Name: "{localappdata}\idevslop\{#MyAppName}"
