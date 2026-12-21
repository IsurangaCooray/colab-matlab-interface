; Inno Setup Script for Colab MATLAB Launcher
; Builds a lightweight per-user Windows installer (no Admin rights required)

#define MyAppName "Colab MATLAB Launcher"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Colab MATLAB Interface"
#define MyAppURL "https://github.com/IsurangaCooray/colab-matlab-interface"
#define MyAppExeName "ColabMatlabLauncher.exe"

[Setup]
AppId={{8F3B9A12-4C7D-4E2A-9B10-5D6E7F8A9C01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\ColabMatlabLauncher
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=ColabMatlabLauncher-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
