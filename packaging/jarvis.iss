; Instalador do Vértice (Inno Setup 6).
;
; Normalmente rodado pelo packaging\build.ps1, que passa a versao lida do pyproject.toml:
;   ISCC.exe /DAppVersion=0.12.1 /DDistDir=<raiz>\dist\Vertice packaging\jarvis.iss
;
; Por padrao instala SEM pedir administrador, na pasta do usuario, mas a pessoa pode
; escolher qualquer disco/pasta (C:, D:, outro SSD/HD). A desinstalacao remove o programa,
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
; A pessoa escolhe onde instalar: C:, D:, outro SSD/HD ou qualquer pasta.
; O padrao acima e a pasta do usuario (sem administrador). UsePreviousAppDir
; faz a atualizacao silenciosa reutilizar a pasta ja escolhida.
DisableDirPage=no
UsePreviousAppDir=yes
DirExistsWarning=no
PrivilegesRequired=lowest
; Se escolher pasta protegida (ex.: Arquivos de Programas), oferece elevar.
PrivilegesRequiredOverridesAllowed=dialog commandline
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

; Sem [UninstallDelete] de {app} inteiro: como a pessoa pode escolher qualquer
; pasta, desinstalar remove so os arquivos que o instalador colocou (registro
; do Inno), nunca outros arquivos que estejam na mesma pasta.
; %APPDATA%\Vértice e tratado no [Code]
// A pessoa pode instalar em qualquer disco/pasta (C:, D:, outro SSD/HD).
// So recusamos lugares onde misturar os arquivos do programa faria bagunca
// ou risco: raiz de um disco, pasta do Windows/sistema e a raiz das pastas
// pessoais. Nesses casos pedimos uma subpasta, ex.: D:\Vertice.
function PastaProibida(Pasta: String): Boolean;
var
  P: String;
begin
  P := RemoveBackslashUnlessRoot(Pasta);
  Result :=
    (Length(P) <= 3) or  // raiz de disco: C:\, D:\ etc.
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{win}'))) = 0) or
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{sys}'))) = 0) or
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{userprofile}'))) = 0) or
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{userdocs}'))) = 0) or
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{userdesktop}'))) = 0) or
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{userappdata}'))) = 0) or
    (CompareText(P, RemoveBackslashUnlessRoot(ExpandConstant('{localappdata}'))) = 0);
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
  if PastaProibida(ExpandConstant('{app}')) then
    Result := 'Escolha uma pasta própria para o Vértice, em qualquer disco.' + #13#10 +
              'Exemplo: D:\Vertice' + #13#10 + #13#10 +
              'Não instale direto na raiz do disco nem dentro do Windows ou ' +
              'das suas pastas pessoais (Documentos, Área de Trabalho).';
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
