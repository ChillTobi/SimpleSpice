; Inno Setup script. build.py calls it with /DVersion, /DKind and /DRoot.
; Kind: dynamic (a folder with the program and its DLLs) or static (one file).

[Setup]
; the same for both kinds, so that one replaces the other
AppId={{6E0B7C52-3B1D-4C0E-9B7B-5A5B0B1C7D21}
AppName=SimpleSpice
AppVersion={#Version}
AppVerName=SimpleSpice {#Version}
AppPublisher=SimpleSpice
AppPublisherURL=https://github.com/ChillTobi/SimpleSpice
DefaultDirName={autopf}\SimpleSpice
DisableProgramGroupPage=yes
; for this user, without administrator rights; the user can choose otherwise
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#Root}\LICENSE
SetupIconFile={#Root}\src\simplespice\icons\app.ico
UninstallDisplayIcon={app}\SimpleSpice.exe
OutputDir={#Root}\dist
OutputBaseFilename=SimpleSpice-{#Version}-windows-{#Kind}-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; files of the version before, which may have other DLLs
Type: filesandordirs; Name: "{app}\_internal"

[Files]
#if Kind == "dynamic"
Source: "{#Root}\dist\dynamic\SimpleSpice\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#else
Source: "{#Root}\dist\static\SimpleSpice.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\build\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs
#endif

[Icons]
Name: "{autoprograms}\SimpleSpice"; Filename: "{app}\SimpleSpice.exe"
Name: "{autodesktop}\SimpleSpice"; Filename: "{app}\SimpleSpice.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SimpleSpice.exe"; Description: "{cm:LaunchProgram,SimpleSpice}"; Flags: nowait postinstall skipifsilent
