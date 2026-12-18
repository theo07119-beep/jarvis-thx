; Instalador do Vértice (Inno Setup 6).
;
; Normalmente rodado pelo packaging\build.ps1, que passa a versao lida do pyproject.toml:
;   ISCC.exe /DAppVersion=0.12.1 /DDistDir=<raiz>\dist\Vertice packaging\jarvis.iss
;
; Instala SEM pedir administrador, na pasta do usuario. A desinstalacao remove o programa,
; mas NAO apaga as configuracoes (%APPDATA%\Vértice: chave, preferencias e logs) sem perguntar.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef DistDir
  #define DistDir "..\dist\Vertice"
#endif
#define AppName "Vértice"
#define AppExe "Vertice.exe"

[Setup]
AppId={{6F1C2B9E-3D47-4A8B-9C51-7E2A0D4B8F13}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Theo Marques Melo
AppPublisherURL=https://github.com/theo07119-beep/vertice
AppSupportURL=https://github.com/theo07119-beep/vertice
DefaultDirName={localappdata}\Programs\Vertice
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Pasta fixa: o [UninstallDelete] apaga {app} inteiro, entao a pessoa nao pode escolher
; uma pasta com outras coisas dentro (ex.: Documentos).
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Vertice-Setup-{#AppVersion}
SetupIconFile=..\src\jarvis\ui\vertice.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Sem mutex de aplicativo de proposito: com ele, o instalador silencioso da atualizacao automatica
; desistia sem instalar nada se o Jarvis ainda estivesse aberto (foi o bug da 0.11.0).
; CloseApplications usa o Restart Manager para fechar o Vértice aberto, instala por cima
; e o [Run] abaixo reabre o app atualizado, inclusive no modo silencioso.
CloseApplications=yes
RestartApplications=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\src\jarvis\ui\vertice.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "LEIA-ME-INSTALADOR.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\vertice.ico"; Comment: "Vértice - assistente de voz"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\vertice.ico"; Comment: "Vértice - assistente de voz"; Tasks: desktopicon

[Run]
; Sem skipifsilent: na atualizacao automatica (instalador silencioso) o Vértice reabre
; sozinho ja atualizado. As configuracoes em %APPDATA%\Vértice nao sao tocadas aqui:
; so a desinstalacao manual pergunta se apaga (veja CurUninstallStepChanged).
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall

[UninstallDelete]
; Somente a pasta do programa. %APPDATA%\Vértice e tratado no [Code], perguntando antes.
Type: filesandordirs; Name: "{app}"

[Code]
// Pasta unica aceita. DisableDirPage esconde a escolha, mas "Vertice-Setup.exe /DIR=..." ainda
// mudaria {app}; como o [UninstallDelete] apaga {app} inteiro, outra pasta (ex.: Documentos)
// seria apagada ao desinstalar. Por isso instalar e desinstalar fora dela e recusado.
function PastaEsperada(): String;
begin
  Result := ExpandConstant('{localappdata}\Programs\Vertice');
end;

function PastaDoAppValida(): Boolean;
begin
  Result := CompareText(RemoveBackslashUnlessRoot(ExpandConstant('{app}')), PastaEsperada()) = 0;
end;

procedure MigrarConfigAntiga();
var
  Antiga, Nova: String;
begin
  Antiga := ExpandConstant('{userappdata}\Jarvis');
  Nova := ExpandConstant('{userappdata}\Vértice');
  if DirExists(Antiga) and (not DirExists(Nova)) then
  begin
    ForceDirectories(Nova);
    FileCopy(Antiga + '\preferencias.json', Nova + '\preferencias.json', False);
    FileCopy(Antiga + '\.env', Nova + '\.env', False);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  MigrarConfigAntiga();
  Result := '';
  if not PastaDoAppValida() then
    Result := 'O Vértice só pode ser instalado em ' + PastaEsperada() + '.' + #13#10 +
              'Rode o instalador sem o parâmetro /DIR.';
end;

function InitializeUninstall(): Boolean;
begin
  Result := PastaDoAppValida();
  if not Result then
    MsgBox('Este Vértice está numa pasta inesperada (' + ExpandConstant('{app}') + ').' + #13#10 +
           'Para não apagar outros arquivos, a desinstalação automática foi cancelada.' + #13#10 +
           'Apague manualmente só os arquivos do Vértice.', mbError, MB_OK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  PastaConfig: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    PastaConfig := ExpandConstant('{userappdata}\Vértice');
    if DirExists(PastaConfig) and (not UninstallSilent) then
    begin
      if MsgBox('Deseja apagar também as suas configurações do Vértice?' + #13#10 + #13#10 +
                'Isso inclui a sua chave do Google, as preferências (voz, nome, visual) e os logs, em:' + #13#10 +
                PastaConfig + #13#10 + #13#10 +
                'Escolha "Não" para mantê-las (útil se for instalar de novo).',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(PastaConfig, True, True, True);
      end;
    end;
  end;
end;
