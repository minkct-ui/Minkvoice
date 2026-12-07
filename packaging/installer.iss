; Inno Setup: tạo bộ cài MinkVoice-Setup.exe (shortcut Desktop + Start Menu, gỡ cài đặt sạch)
#define AppVersion GetEnv("MINKVOICE_VERSION")
[Setup]
AppId={{6C1B7F4E-3A51-4E0B-9C1E-6D8A2F4B9A11}
AppName=MinkVoice
AppVersion={#AppVersion}
AppPublisher=MinkVoice
DefaultDirName={localappdata}\Programs\MinkVoice
DefaultGroupName=MinkVoice
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=MinkVoice-Setup
SetupIconFile=..\assets\MinkVoice.ico
UninstallDisplayIcon={app}\MinkVoice.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng ngoài Desktop"; GroupDescription: "Biểu tượng:"

[Files]
Source: "..\dist\MinkVoice\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\MinkVoice"; Filename: "{app}\MinkVoice.exe"
Name: "{autodesktop}\MinkVoice"; Filename: "{app}\MinkVoice.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MinkVoice.exe"; Description: "Mở MinkVoice"; Flags: nowait postinstall skipifsilent
