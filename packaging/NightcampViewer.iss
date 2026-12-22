#ifndef AppVersion
  #define AppVersion "0.3.4"
#endif
#ifndef StageDir
  #define StageDir "..\dist\installer\app\NightcampViewer"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist\installer"
#endif

[Setup]
AppId={{E2B8C41B-5B1B-4F7D-9D3A-4B1F2C9E7A10}
AppName=Nightcamp Viewer
AppVersion={#AppVersion}
AppVerName=Nightcamp Viewer {#AppVersion}
AppPublisher=Wachiizz
AppPublisherURL=https://github.com/Wachiizz/nightcamp-viewer
DefaultDirName={localappdata}\Programs\Nightcamp Viewer
DefaultGroupName=Nightcamp Viewer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=NightcampViewer-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\NightcampViewer.exe
UninstallDisplayName=Nightcamp Viewer
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "\data\*, \logs\*, \config\*"
Source: "{#StageDir}\config\*"; DestDir: "{app}\config"; Flags: ignoreversion onlyifdoesntexist

[Dirs]
Name: "{app}\data"
Name: "{app}\logs"

[Icons]
Name: "{autoprograms}\Nightcamp Viewer"; Filename: "{app}\NightcampViewer.exe"
Name: "{autodesktop}\Nightcamp Viewer"; Filename: "{app}\NightcampViewer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NightcampViewer.exe"; Description: "Launch Nightcamp Viewer"; Flags: nowait postinstall skipifsilent
