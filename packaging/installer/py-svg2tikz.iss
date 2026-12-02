; py-svg2tikz, which converts SVG drawings into TikZ code for LaTeX.
; Copyright (C) 2026 Nicolas Vaughan <nicolasvaughan@proton.me>
;
; This program is free software: you can redistribute it and/or modify it
; under the terms of the GNU General Public License as published by the
; Free Software Foundation, either version 3 of the License, or (at your
; option) any later version. This program is distributed WITHOUT ANY
; WARRANTY; see the LICENSE.txt file, or <https://www.gnu.org/licenses/>.
;
; El instalador de py-svg2tikz para Windows, hecho con Inno Setup 6.
; tools/bundle-installer.py arma la carpeta SourceDir (python\, con
; py-svg2tikz dentro, py-svg2tikz.cmd, py-svg2tikz-gui.pyw, py-svg2tikz.ico,
; LICENSE.txt) y corre ISCC con /D para cada valor (el archivo va en UTF-8
; con BOM, para que ISCC lea bien los acentos):
;
;   ISCC /DAppVersion=0.3.0 /DFileVersion=0.3.0.0 /DSourceDir=... \
;        /DOutputDir=... /DOutputName=... py-svg2tikz.iss
;
; Instala para el usuario (sin permisos de administrador) o para todos,
; según se elija al empezar (o /CURRENTUSER, /ALLUSERS). Silencioso:
; /VERYSILENT /SUPPRESSMSGBOXES [/TASKS="desktopicon,openwith,addtopath"].

#ifndef AppVersion
  #error Give the version: ISCC /DAppVersion=... (tools/bundle-installer.py does)
#endif
#ifndef FileVersion
  #define FileVersion AppVersion + ".0.0"
#endif
#ifndef SourceDir
  #define SourceDir "image"
#endif
#ifndef OutputDir
  #define OutputDir "."
#endif
#ifndef OutputName
  #define OutputName "py-svg2tikz-" + AppVersion + "-windows-x64-setup"
#endif

#define ProgId "py-svg2tikz.svg"

[Setup]
; (no cambiar nunca: así Windows reconoce las versiones como un programa)
AppId={{67C390B0-22F2-4E3A-BE12-B21E643536B4}
AppName=py-svg2tikz
AppVersion={#AppVersion}
AppVerName=py-svg2tikz {#AppVersion}
AppPublisher=Nicolas Vaughan
AppPublisherURL=https://github.com/nivaca/py-svg2tikz
AppSupportURL=https://github.com/nivaca/py-svg2tikz/issues
AppUpdatesURL=https://github.com/nivaca/py-svg2tikz/releases
AppContact=nicolasvaughan@proton.me
AppCopyright=Copyright (C) 2026 Nicolas Vaughan
AppComments=Converts SVG drawings into TikZ code for LaTeX. GPL-3.0-or-later.
VersionInfoVersion={#FileVersion}
VersionInfoDescription=py-svg2tikz setup
VersionInfoProductName=py-svg2tikz
VersionInfoProductVersion={#FileVersion}
VersionInfoProductTextVersion={#AppVersion}
DefaultDirName={autopf}\py-svg2tikz
DefaultGroupName=py-svg2tikz
DisableProgramGroupPage=yes
LicenseFile={#SourceDir}\LICENSE.txt
; Per user by default; the first page offers to install for everyone
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
SetupIconFile={#SourceDir}\py-svg2tikz.ico
UninstallDisplayIcon={app}\py-svg2tikz.ico
UninstallDisplayName=py-svg2tikz {#AppVersion}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ChangesAssociations=yes
; (the command line goes into PATH: the change is announced to the open programs)
ChangesEnvironment=yes
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
english.Comment=Convert SVG drawings into TikZ code for LaTeX
spanish.Comment=Convertir dibujos SVG en código TikZ para LaTeX
english.TaskOpenWith=Offer py-svg2tikz in "Open with" for SVG files
spanish.TaskOpenWith=Ofrecer py-svg2tikz en «Abrir con» para los archivos SVG
english.TaskPath=Add the command py-svg2tikz to PATH (for the command line)
spanish.TaskPath=Añadir la orden py-svg2tikz al PATH (para la línea de comandos)
english.GroupOther=Other tasks:
spanish.GroupOther=Otras tareas:
english.SvgFile=SVG drawing
spanish.SvgFile=Dibujo SVG

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "openwith"; Description: "{cm:TaskOpenWith}"; GroupDescription: "{cm:GroupOther}"
Name: "addtopath"; Description: "{cm:TaskPath}"; GroupDescription: "{cm:GroupOther}"

[InstallDelete]
; Lo de la versión anterior, para que no queden archivos que ya no son del
; programa (la configuración del usuario está en otra parte)
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\py-svg2tikz"; Filename: "{app}\python\pythonw.exe"; Parameters: "-s ""{app}\py-svg2tikz-gui.pyw"""; WorkingDir: "{%USERPROFILE}"; IconFilename: "{app}\py-svg2tikz.ico"; Comment: "{cm:Comment}"
Name: "{autodesktop}\py-svg2tikz"; Filename: "{app}\python\pythonw.exe"; Parameters: "-s ""{app}\py-svg2tikz-gui.pyw"""; WorkingDir: "{%USERPROFILE}"; IconFilename: "{app}\py-svg2tikz.ico"; Comment: "{cm:Comment}"; Tasks: desktopicon

[Registry]
; «Abrir con»: un tipo de archivo propio (sin quitarle a nadie su programa
; predeterminado), con el nombre y el ícono de py-svg2tikz
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueData: "{cm:SvgFile}"; Flags: uninsdeletekey; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueData: "{app}\py-svg2tikz.ico"; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "py-svg2tikz"; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueData: """{app}\python\pythonw.exe"" -s ""{app}\py-svg2tikz-gui.pyw"" ""%1"""; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.svg\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.svgz\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: openwith
; The folder of py-svg2tikz.cmd, at the end of PATH (of the user, or of the
; system when installed for everyone); taken out again by [Code] on uninstall
Root: HKA; Subkey: "{code:EnvironmentKey}"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; Tasks: addtopath; Check: NotInPath(ExpandConstant('{app}'))

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-s ""{app}\py-svg2tikz-gui.pyw"""; WorkingDir: "{%USERPROFILE}"; Description: "{cm:LaunchProgram,py-svg2tikz}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; (the bytecode Python writes while it runs, if it could)
Type: filesandordirs; Name: "{app}\python"
Type: dirifempty; Name: "{app}"

[Code]
{ El PATH del usuario o, si se instala para todos, el del sistema }
function EnvironmentRoot: Integer;
begin
  if IsAdminInstallMode then
    Result := HKEY_LOCAL_MACHINE
  else
    Result := HKEY_CURRENT_USER;
end;

function EnvironmentKey(Param: String): String;
begin
  if IsAdminInstallMode then
    Result := 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'
  else
    Result := 'Environment';
end;

{ Si la carpeta ya está en el PATH, no se añade otra vez }
function NotInPath(Dir: String): Boolean;
var
  Paths: String;
begin
  if not RegQueryStringValue(EnvironmentRoot, EnvironmentKey(''), 'Path', Paths) then
    Result := True
  else
    Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Paths) + ';') = 0;
end;

{ Quita la carpeta del PATH, y nada más de lo que haya en él }
procedure RemoveFromPath(Dir: String);
var
  Paths: String;
  P: Integer;
begin
  if not RegQueryStringValue(EnvironmentRoot, EnvironmentKey(''), 'Path', Paths) then
    exit;
  P := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Paths) + ';');
  if P = 0 then
    exit;
  Paths := ';' + Paths + ';';
  Delete(Paths, P, Length(Dir) + 1);
  Paths := Copy(Paths, 2, Length(Paths) - 2);
  RegWriteExpandStringValue(EnvironmentRoot, EnvironmentKey(''), 'Path', Paths);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
