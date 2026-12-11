; Inno Setup script - builds FocusStacker-Setup.exe from the PyInstaller output in dist\FocusStacker
#define AppName "Focus Stacker"
#define AppVersion "1.0.0"

[Setup]
AppId={{6E1B7C3A-4F2D-4C59-9B7E-F0C5A1D2E3B4}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Focus Stacker
DefaultDirName={autopf}\FocusStacker
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=FocusStacker-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\FocusStacker.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "hebrew"; MessagesFile: "compiler:Languages\Hebrew.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\FocusStacker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\FocusStacker.exe"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\FocusStacker.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\FocusStacker.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
