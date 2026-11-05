; Instalador do ToxiCleaner + Garga Intel (Inno Setup 6).
; Uso: ISCC.exe /DVersao=1.7 /DOrigem=<pasta com ToxiCleaner.exe> /DSaida=<pasta de saída> installer\ToxiCleaner.iss
; Instala só para o usuário atual, sem pedir administrador. A pasta é gravável: os dados do app ficam ao lado do .exe,
; por isso a atualização sobrescreve o programa e mantém os dados, e a desinstalação não apaga login nem histórico.

#ifndef Versao
  #error Informe /DVersao
#endif

[Setup]
AppId={{7F3C2A91-5D4E-4B6A-9C1F-2E8D6A4B7C10}
AppName=ToxiCleaner + Garga Intel
AppVersion={#Versao}
AppVerName=ToxiCleaner + Garga Intel {#Versao}
AppPublisher=Equipe de moderação
DefaultDirName={localappdata}\Programs\ToxiCleaner
DefaultGroupName=ToxiCleaner
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Saida}
OutputBaseFilename=ToxiCleaner_Setup_{#Versao}
SetupIconFile=..\app\assets\logo\app_icone_gc.ico
UninstallDisplayIcon={app}\ToxiCleaner.exe
UninstallDisplayName=ToxiCleaner + Garga Intel
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "{#Origem}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\ToxiCleaner"; Filename: "{app}\ToxiCleaner.exe"
Name: "{autoprograms}\ToxiCleaner"; Filename: "{app}\ToxiCleaner.exe"

[Run]
Filename: "{app}\ToxiCleaner.exe"; Description: "Abrir o ToxiCleaner"; Flags: nowait postinstall skipifsilent
