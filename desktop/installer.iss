; Instalador do NeuraVision VMS (Inno Setup 6)
#define AppName "NeuraVision VMS"
#ifndef AppVersion
  #define AppVersion "2.1.0"
#endif

[Setup]
AppId={{6B3C2E1A-7D4F-4A51-9E2B-NEURAVISION01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=NeuraVision
DefaultDirName={autopf}\NeuraVision
DefaultGroupName=NeuraVision
UninstallDisplayIcon={app}\NeuraVision.exe
SetupIconFile=assets\neuravision.ico
OutputDir=dist
OutputBaseFilename=NeuraVision_Setup_{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "dist\NeuraVision\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "MANUAL.md"; DestDir: "{app}"; DestName: "Manual NeuraVision.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\NeuraVision VMS"; Filename: "{app}\NeuraVision.exe"
Name: "{group}\Manual do NeuraVision"; Filename: "{app}\Manual NeuraVision.txt"
Name: "{group}\Desinstalar NeuraVision"; Filename: "{uninstallexe}"
Name: "{autodesktop}\NeuraVision VMS"; Filename: "{app}\NeuraVision.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NeuraVision.exe"; Description: "Abrir o NeuraVision agora"; Flags: nowait postinstall skipifsilent
