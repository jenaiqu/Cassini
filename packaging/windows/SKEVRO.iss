#ifndef BundleDir
  #error Pass /DBundleDir pointing to the PyInstaller application directory.
#endif
#ifndef AppVersion
  #error Pass /DAppVersion matching the Quasar package version.
#endif

[Setup]
AppId={{FEA161C2-95B0-4D70-89D7-09AB434FD40E}
AppName=SKEVRO
AppVersion={#AppVersion}
AppPublisher=SKEVRO
DefaultDirName={localappdata}\Programs\SKEVRO
DefaultGroupName=SKEVRO
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0.19045
OutputBaseFilename=SKEVRO-{#AppVersion}-Setup
#ifdef BrandIcon
SetupIconFile={#BrandIcon}
#endif
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName=SKEVRO
UninstallDisplayIcon={app}\SKEVRO.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=SKEVRO.exe
RestartApplications=no

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\SKEVRO"; Filename: "{app}\SKEVRO.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\SKEVRO"; Filename: "{app}\SKEVRO.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\SKEVRO.exe"; Description: "Open SKEVRO"; Flags: nowait postinstall skipifsilent
