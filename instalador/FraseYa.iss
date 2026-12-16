; Instalación por usuario: programa y conexión pública; nunca frases ni cuentas.
#ifndef ConfigPublica
  #error Genera el instalador con scripts/crear_instalador.ps1 para validar su conexion publica.
#endif
#ifndef AppVersion
  #define AppVersion "1.1.2"
#endif

[Setup]
AppId={{590C5A52-240B-4C92-9C2E-D331F44C34DA}
AppName=FraseYa
AppVersion={#AppVersion}
AppVerName=FraseYa
AppPublisher=FraseYa
DefaultDirName={localappdata}\Programs\FraseYa
DefaultGroupName=FraseYa
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=FraseYa-Instalador
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\FraseYa.exe
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
SetupIconFile=..\assets\fraseya.ico
; Imágenes generadas con scripts/crear_imagenes_instalador.py (varios tamaños por escala de pantalla).
WizardImageFile=imagenes\lateral_164.bmp,imagenes\lateral_192.bmp,imagenes\lateral_246.bmp
WizardSmallImageFile=imagenes\pequena_55.bmp,imagenes\pequena_64.bmp,imagenes\pequena_80.bmp,imagenes\pequena_110.bmp

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
spanish.WelcomeLabel1=Bienvenido a [name]
spanish.WelcomeLabel2=Este asistente instala [name/ver] en tu equipo.%n%nNo necesitas permisos de administrador y tus frases propias se conservan al actualizar.%n%nCierra FraseYa antes de continuar.
spanish.FinishedHeadingLabel=FraseYa está instalado
spanish.FinishedLabel=Para usar el asistente en WhatsApp Web, carga la extensión una sola vez:%n%n1. En el navegador que se abrirá, haz clic en la barra de direcciones, pega con Ctrl+V (la dirección de extensiones ya está copiada) y pulsa Enter.%n2. Activa «Modo de desarrollador» y pulsa «Cargar descomprimida».%n3. Elige la carpeta extension_wsp que se abrirá.%n%nSi prefieres, FraseYa te mostrará esta guía al abrirla por primera vez y avisará cuando la extensión quede conectada. También está en Asistente IA, botón «Conectar WhatsApp Web».

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked
Name: "extension"; Description: "Preparar la extensión de WhatsApp Web (al terminar te mostramos cómo cargarla)"

[Files]
Source: "{#ConfigPublica}"; DestDir: "{app}\datos"; DestName: "supabase.json"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\dist\FraseYa\FraseYa.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\FraseYa\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\extension_wsp\*"; DestDir: "{app}\extension_wsp"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\MANUAL_USUARIO.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\GUIA_ADMINISTRADOR.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\ACEPTACION_EQUIPOS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\VALIDACION.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\INSTALACION.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\INTERFAZ_QT.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\AUDITORIA_QT_2026-10-10.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\FraseYa"; Filename: "{app}\FraseYa.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\FraseYa"; Filename: "{app}\FraseYa.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\FraseYa.exe"; Description: "Abrir FraseYa"; Flags: nowait postinstall skipifsilent
Filename: "{win}\explorer.exe"; Parameters: """{app}\extension_wsp"""; Description: "Abrir la carpeta de la extensión de WhatsApp Web"; Flags: nowait postinstall skipifsilent; Check: QuiereExtension
Filename: "{code:RutaNavegador}"; Parameters: "{code:UrlExtensiones}"; Description: "Abrir el navegador (pega con Ctrl+V la dirección de extensiones, ya copiada)"; Flags: nowait postinstall skipifsilent; Check: QuiereExtensionYHayNavegador

; No hay UninstallDelete: las frases y configuración generadas por el usuario
; en datos se conservan al desinstalar o actualizar.

[Code]
var
  Navegador: string;      { ruta del ejecutable elegido }
  UrlExt: string;         { chrome://extensions o edge://extensions }
  Detectado: Boolean;

function BuscarEjecutable(const Clave, Respaldo1, Respaldo2: string): string;
var
  Ruta: string;
begin
  Result := '';
  if RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\' + Clave, '', Ruta) and FileExists(Ruta) then
    Result := Ruta
  else if RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\' + Clave, '', Ruta) and FileExists(Ruta) then
    Result := Ruta
  else if FileExists(ExpandConstant(Respaldo1)) then
    Result := ExpandConstant(Respaldo1)
  else if FileExists(ExpandConstant(Respaldo2)) then
    Result := ExpandConstant(Respaldo2);
end;

procedure DetectarNavegador;
var
  Ruta: string;
begin
  if Detectado then Exit;
  Detectado := True;
  Ruta := BuscarEjecutable('chrome.exe', '{commonpf64}\Google\Chrome\Application\chrome.exe', '{commonpf32}\Google\Chrome\Application\chrome.exe');
  if Ruta <> '' then
  begin
    Navegador := Ruta;
    UrlExt := 'chrome://extensions';
    Exit;
  end;
  Ruta := BuscarEjecutable('msedge.exe', '{commonpf32}\Microsoft\Edge\Application\msedge.exe', '{commonpf64}\Microsoft\Edge\Application\msedge.exe');
  if Ruta <> '' then
  begin
    Navegador := Ruta;
    UrlExt := 'edge://extensions';
  end;
end;

function RutaNavegador(Param: string): string;
begin
  DetectarNavegador;
  Result := Navegador;
end;

function UrlExtensiones(Param: string): string;
begin
  DetectarNavegador;
  Result := UrlExt;
end;

function QuiereExtension: Boolean;
begin
  Result := WizardIsTaskSelected('extension');
end;

function QuiereExtensionYHayNavegador: Boolean;
begin
  DetectarNavegador;
  Result := WizardIsTaskSelected('extension') and (Navegador <> '');
end;

{ Muestra «Paso n de 4» al principio de la descripción de cada página. }
procedure PonerPaso(Pagina: Integer; const Texto: string);
var
  Actual: string;
  Corte: Integer;
begin
  Actual := WizardForm.PageDescriptionLabel.Caption;
  Corte := Pos(' | ', Actual);
  if (Copy(Actual, 1, 5) = 'Paso ') and (Corte > 0) then
    Actual := Copy(Actual, Corte + 3, Length(Actual));
  WizardForm.PageDescriptionLabel.Caption := Texto + ' | ' + Actual;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  case CurPageID of
    wpSelectDir:   PonerPaso(CurPageID, 'Paso 1 de 4');
    wpSelectTasks: PonerPaso(CurPageID, 'Paso 2 de 4');
    wpReady:       PonerPaso(CurPageID, 'Paso 3 de 4');
    wpInstalling:  PonerPaso(CurPageID, 'Paso 4 de 4');
  end;
end;

{ Chrome ignora chrome://extensions pasado por la línea de comandos; se deja copiada
  la dirección para que el usuario la pegue en la barra de direcciones. }
procedure CopiarAlPortapapeles(const Texto: string);
var
  Codigo: Integer;
begin
  Exec(ExpandConstant('{cmd}'), '/C echo ' + Texto + '| clip', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    DetectarNavegador;
    if WizardIsTaskSelected('extension') and (UrlExt <> '') then
      CopiarAlPortapapeles(UrlExt);
  end;
end;
