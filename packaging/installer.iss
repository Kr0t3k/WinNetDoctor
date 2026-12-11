; Inno Setup 6 installer script for WinNet Doctor
; Build with: iscc /DAppVersion=3.0.0 packaging\installer.iss
; Per-user installation (no Administrator privileges required).

#ifndef AppVersion
  #define AppVersion "3.0.0"
#endif

[Setup]
AppId={{7B6E39F1-8F59-4D17-9E19-6A5F62D2E1B4}
AppName=WinNet Doctor
AppVersion={#AppVersion}
AppPublisher=Andrei Dragusanu
AppPublisherURL=https://github.com/Kr0t3k/WinNetDoctor
AppSupportURL=https://github.com/Kr0t3k/WinNetDoctor/issues
DefaultDirName={localappdata}\Programs\WinNetDoctor
DefaultGroupName=WinNet Doctor
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=WinNetDoctor-Setup-v{#AppVersion}
SetupIconFile=..\src\winnet\assets\app_icon.ico
UninstallDisplayIcon={app}\WinNetDoctor.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\WinNetDoctor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\WinNet Doctor"; Filename: "{app}\WinNetDoctor.exe"
Name: "{autodesktop}\WinNet Doctor"; Filename: "{app}\WinNetDoctor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\WinNetDoctor.exe"; Description: "{cm:LaunchProgram,WinNet Doctor}"; Flags: nowait postinstall skipifsilent
