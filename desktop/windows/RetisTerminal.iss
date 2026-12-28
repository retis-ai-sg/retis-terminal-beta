; Retis Terminal for Windows: a per-user installer that needs no administrator rights.
; scripts/build_desktop_app.py --platform windows compiles it with:
;   iscc /DAppVersion=0.1.0-beta /DSourceDir=<staging folder> /DOutputDir=<dist> [/Sretis="signtool ... $f" /DSignTool=retis]
; The user's data lives in %LOCALAPPDATA%\Retis Terminal, outside the program folder: updates and uninstalling keep
; it unless the user chooses to remove it.
; One installer in the Terminal's six languages, chosen from Windows' display language with no language dialog. The
; build puts the five translations (pinned and checked) beside this script; without them it doesn't compile, so an
; installer missing a language can't be made by accident.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#ifndef SourceDir
  #error Pass /DSourceDir=<the staging folder build_desktop_app.py wrote>
#endif
#ifndef OutputDir
  #define OutputDir "."
#endif

[Setup]
AppId={{8F6C2B7E-3D4A-4C1B-9E2F-5A6D7C8B9E01}
AppName=Retis Terminal
AppVersion={#AppVersion}
AppVerName=Retis Terminal {#AppVersion}
AppPublisher=Retis
AppPublisherURL=https://github.com/retis-ai-sg/retis-terminal-beta
AppSupportURL=https://github.com/retis-ai-sg/retis-terminal-beta/issues
DefaultDirName={localappdata}\Programs\Retis Terminal
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=Retis-Terminal-Setup-{#AppVersion}
SetupIconFile={#SourceDir}\RetisTerminal.ico
UninstallDisplayIcon={app}\RetisTerminal.exe
UninstallDisplayName=Retis Terminal
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no
; Always Windows' display language: 0.1.0-beta installs recorded English, and an update would otherwise keep it.
UsePreviousLanguage=no
#ifdef SignTool
SignTool={#SignTool}
SignedUninstaller=yes
#endif

[Languages]
; Setup takes the language whose LanguageID matches the display language exactly (en-US, zh-TW, zh-CN, ja-JP, es-ES,
; fr-FR), then one of the same language (es-MX, fr-CA, en-GB...). For Chinese that second step also needs the same
; script, so zh-HK and zh-MO get Traditional and zh-SG Simplified. Any other language gets the first entry: English.
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh_hant"; MessagesFile: "ChineseTraditional.isl"
Name: "zh_hans"; MessagesFile: "ChineseSimplified.isl"
Name: "ja"; MessagesFile: "Japanese.isl"
Name: "es"; MessagesFile: "Spanish.isl"
Name: "fr"; MessagesFile: "French.isl"

[CustomMessages]
; Workspaces, settings and API keys use the Terminal's own terms (attas/data_terminal_phemar/web/ui-messages.tsv).
; The No button is Windows' own, in its display language.
en.RemoveData=Also remove your Retis Terminal data (workspaces, settings and API keys)?%n%nChoose No to keep it for a later reinstall.
en.OpenNow=Open Retis Terminal
zh_hant.RemoveData=要一併刪除 Retis Terminal 的資料嗎？（工作區、設定與 API 金鑰）%n%n選「否」會保留，重新安裝後可繼續使用。
zh_hant.OpenNow=開啟 Retis Terminal
zh_hans.RemoveData=要一并删除 Retis Terminal 的数据吗？（工作区、设置和 API 密钥）%n%n选择“否”会保留，重新安装后可继续使用。
zh_hans.OpenNow=打开 Retis Terminal
ja.RemoveData=Retis Terminal のデータ（ワークスペース、設定、API キー）も削除しますか？%n%n「いいえ」を選ぶと保持され、再インストール後も引き続き使えます。
ja.OpenNow=Retis Terminal を開く
es.RemoveData=¿Eliminar también sus datos de Retis Terminal (espacios de trabajo, configuración y claves API)?%n%nElija «No» para conservarlos y seguir usándolos si vuelve a instalarlo.
es.OpenNow=Abrir Retis Terminal
fr.RemoveData=Supprimer aussi vos données Retis Terminal (espaces de travail, paramètres et clés API) ?%n%nChoisissez « Non » pour les conserver et les retrouver après une réinstallation.
fr.OpenNow=Ouvrir Retis Terminal
; Said before an install closes a running Retis Terminal (A9); Finish is the installer's own button, in its language.
en.WillClose=Retis Terminal is running. Setup will close it now, with Retis MAS Manager and the programs it runs; if anything is unsaved, Retis Terminal asks you first. It opens again when you click Finish, and your data and sign-in stay.
en.NotClosed=Setup stopped; Retis Terminal keeps running. Run Setup again when you're ready.
zh_hant.WillClose=Retis Terminal 正在執行。安裝程式會先關閉它，以及 Retis MAS 管理員和它執行的程式；若有尚未儲存的內容，Retis Terminal 會先詢問您。按「完成」後會再開啟，您的資料和登入都會保留。
zh_hant.NotClosed=已停止安裝，Retis Terminal 繼續執行。準備好後再執行一次安裝程式。
zh_hans.WillClose=Retis Terminal 正在运行。安装程序会先关闭它，以及 Retis MAS 管理器和它运行的程序；如有尚未保存的内容，Retis Terminal 会先询问您。点击“完成”后会再打开，您的数据和登录都会保留。
zh_hans.NotClosed=已停止安装，Retis Terminal 继续运行。准备好后再运行一次安装程序。
ja.WillClose=Retis Terminal が実行中です。セットアップはこれから Retis Terminal を終了し、Retis MAS Manager とそれが実行しているプログラムも終了します。保存されていない内容がある場合は、Retis Terminal が先に確認します。「完了」をクリックすると再び開き、データとサインイン状態はそのまま残ります。
ja.NotClosed=セットアップを中止しました。Retis Terminal は引き続き実行されています。準備ができたら、もう一度セットアップを実行してください。
es.WillClose=Retis Terminal se está ejecutando. El programa de instalación lo cerrará ahora, junto con Retis MAS Manager y los programas que ejecuta; si hay algo sin guardar, Retis Terminal se lo preguntará antes. Se abrirá de nuevo al hacer clic en «Finalizar», y sus datos y su sesión se conservan.
es.NotClosed=La instalación se detuvo; Retis Terminal sigue ejecutándose. Vuelva a ejecutar el programa de instalación cuando esté listo.
fr.WillClose=Retis Terminal est en cours d’exécution. Le programme d’installation va le fermer maintenant, ainsi que Retis MAS Manager et les programmes qu’il exécute ; si quelque chose n’est pas enregistré, Retis Terminal vous le demandera d’abord. Il se rouvrira lorsque vous cliquerez sur « Terminer », et vos données et votre connexion sont conservées.
fr.NotClosed=Installation interrompue ; Retis Terminal continue de fonctionner. Relancez le programme d’installation quand vous serez prêt.

[Messages]
; Replaces Inno Setup's own first question, which asks to "completely remove" the app "and all of its components" and
; reads as if it deletes the user's data too. It removes only the program; RemoveData then asks about the data.
en.ConfirmUninstall=Remove the %1 program?%n%nIf your Retis Terminal data (workspaces, settings and API keys) is on this computer, the next question asks whether to remove it too.
zh_hant.ConfirmUninstall=要移除 %1 程式嗎？%n%n如果這台電腦上有 Retis Terminal 的資料（工作區、設定與 API 金鑰），接著會再問您是否一併刪除。
zh_hans.ConfirmUninstall=要移除 %1 程序吗？%n%n如果这台电脑上有 Retis Terminal 的数据（工作区、设置和 API 密钥），接着会再问您是否一并删除。
ja.ConfirmUninstall=%1 のプログラムを削除しますか？%n%nこのコンピューターに Retis Terminal のデータ（ワークスペース、設定、API キー）がある場合は、続けてデータも削除するかどうかを確認します。
es.ConfirmUninstall=¿Quitar el programa %1?%n%nSi sus datos de Retis Terminal (espacios de trabajo, configuración y claves API) están en este equipo, a continuación se le preguntará si también desea eliminarlos.
fr.ConfirmUninstall=Supprimer le programme %1 ?%n%nSi vos données Retis Terminal (espaces de travail, paramètres et clés API) sont sur cet ordinateur, la question suivante vous demandera si vous voulez aussi les supprimer.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; An update replaces the whole program; the user's data is elsewhere.
Type: filesandordirs; Name: "{app}\kit"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\pip"

[Icons]
Name: "{autoprograms}\Retis Terminal"; Filename: "{app}\RetisTerminal.exe"
Name: "{autodesktop}\Retis Terminal"; Filename: "{app}\RetisTerminal.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RetisTerminal.exe"; Description: "{cm:OpenNow}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; The MAS Manager and the components it runs (Local yfinance) use this app's Python: stop them and remove the
; manager's login item first, so no running program keeps the app's files.
Filename: "{app}\RetisTerminal.exe"; Parameters: "--quit-for-update"; Flags: runhidden waituntilterminated; RunOnceId: "QuitTray"
Filename: "{app}\python\RetisRuntime.exe"; Parameters: "-I ""{app}\kit\retis_desktop.py"" manager-stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopManager"
Filename: "{app}\python\RetisRuntime.exe"; Parameters: "-I ""{app}\kit\retis_desktop.py"" stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopTerminal"
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM RetisTerminal.exe"; Flags: runhidden waituntilterminated; RunOnceId: "StopTray"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
procedure EndTrayApp();
var
  Code, Tries: Integer;
begin
  { taskkill only starts a program's exit, and Windows holds RetisTerminal.exe until the exit is done: replacing it
    sooner fails with "DeleteFile failed; code 5". So ask again every quarter second, for up to ten seconds, until
    taskkill answers 128, no such program running. }
  for Tries := 1 to 40 do
  begin
    if not Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM RetisTerminal.exe', '', SW_HIDE, ewWaitUntilTerminated, Code) then
      Exit;
    if Code = 128 then
      Exit;
    Sleep(250);
  end;
end;

procedure AskTrayToQuit();
var
  Code: Integer;
begin
  { First ask a running tray app to quit, as its own Quit does: it stops the Terminal and, if that fails, asks the
    person. The new tray app, taken out of this installer, asks it (the app folder still holds the old one, which knows nothing
    of --quit-for-update). A tray app from before this one can't be asked; it, and one still stopping after the wait,
    are stopped below as before. }
  try
    ExtractTemporaryFile('RetisTerminal.exe');
    Exec(ExpandConstant('{tmp}\RetisTerminal.exe'), '--quit-for-update', '', SW_HIDE, ewWaitUntilTerminated, Code);
  except
  end;
end;

procedure StopRunning();
var
  Code: Integer;
  Python: String;
begin
  { Stop the MAS Manager with the components it runs, a running Terminal and the tray app before their files are
    replaced; the user's data stays. The manager starts its components again when the updated app runs it. An app
    from before the manager answers manager-stop with its usage and goes on. An older app has its
    Python under Python's own name. }
  Python := ExpandConstant('{app}\python\RetisRuntime.exe');
  if not FileExists(Python) then
    Python := ExpandConstant('{app}\python\python.exe');
  if FileExists(Python) then
  begin
    Exec(Python, '-I "' + ExpandConstant('{app}\kit\retis_desktop.py') + '" manager-stop',
         '', SW_HIDE, ewWaitUntilTerminated, Code);
    Exec(Python, '-I "' + ExpandConstant('{app}\kit\retis_desktop.py') + '" stop',
         '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
  EndTrayApp();
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  { A running Retis Terminal holds the tray's one-instance lock (RetisTerminal.cs SingleName): say first that it closes,
    and with it the MAS Manager and its programs, instead of letting them vanish mid-install (A9). Cancel leaves it
    running; a silent install isn't asked. }
  if CheckForMutexes('Local\RetisTerminalTray') then
    if SuppressibleMsgBox(CustomMessage('WillClose'), mbInformation, MB_OKCANCEL, IDOK) = IDCANCEL then
    begin
      Result := CustomMessage('NotClosed');
      Exit;
    end;
  AskTrayToQuit();
  StopRunning();
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  { Windows keeps the person's on/off choice for the MAS Manager's start at login under StartupApproved\Run, by the
    Run value's name. Only removing the app deletes it: an update never runs this uninstaller, so the choice survives
    updates. Other programs' choices stay. }
  if CurUninstallStep = usUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run',
                   'RetisMASManager');
  if CurUninstallStep = usPostUninstall then
  begin
    { The MAS Manager's start at login (the Run value). manager-stop removes it, but only when the app's Python runs;
      by this step nothing of the app is left to add it back (#185). Windows' firewall rules for the app's Python stay:
      this per-user uninstaller has no administrator rights, and rules for a removed program allow nothing. }
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'RetisMASManager');
    Data := ExpandConstant('{localappdata}\Retis Terminal');
    if DirExists(Data) then
      if SuppressibleMsgBox(CustomMessage('RemoveData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;
