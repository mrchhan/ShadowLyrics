; Inno Setup script — makes ShadowLyrics-Setup-<version>.exe
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6C1E2B57-4D8A-4E77-9B0E-5A3F1C2D9E41}
AppName=ShadowLyrics
AppVersion={#AppVersion}
AppPublisher=Shadow Creative Studio
AppPublisherURL=https://www.thecreativeshadow.com
DefaultDirName={autopf}\ShadowLyrics
DefaultGroupName=ShadowLyrics
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=ShadowLyrics-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\ShadowLyrics.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\ShadowLyrics\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ShadowLyrics"; Filename: "{app}\ShadowLyrics.exe"
Name: "{group}\Uninstall ShadowLyrics"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ShadowLyrics"; Filename: "{app}\ShadowLyrics.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ShadowLyrics.exe"; Description: "Start ShadowLyrics"; Flags: nowait postinstall skipifsilent
