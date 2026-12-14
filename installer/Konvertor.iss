; ============================================================================
;  Конвертор загрузки — установщик Inno Setup (Windows)
;
;  Из одного скрипта собираются ДВА файла (переменная ISPP Edition):
;
;    iscc /DMyAppVersion=1.10.0 /DEdition=setup  Konvertor.iss
;      -> installers\Konvertor-Setup-1.10.0.exe
;         полная установка: спрашивает папку (страница «Выбор папки»),
;         делает ярлыки, регистрирует программу в «Установка и удаление
;         программ», кладёт деинсталлятор unins000.exe.
;
;    iscc /DMyAppVersion=1.10.0 /DEdition=update Konvertor.iss
;      -> installers\Konvertor-Update-1.10.0.exe
;         обновление уже установленной копии: папка не спрашивается (берётся
;         прежняя из реестра или передаётся ключом /DIR=... из самой программы
;         «Настройки → Обновление программы…»), работает тихо.
;
;  Оба файла используют один AppId — поэтому Update встаёт ПОВЕРХ Setup
;  (общий журнал деинсталляции), а не рядом второй копией.
;
;  Сборка в CI: .github/workflows/build.yml, job «Сборка .exe (Windows)».
;  Файл в кодировке UTF-8 с BOM — так кириллица читается в любой версии
;  Inno Setup (6.3+ понимает UTF-8 и без BOM, старые — только с BOM).
; ============================================================================

; --- версия и издание (передаются из ISCC ключами /D из build.yml) ----------
; Значения /D — обычные строки (ISCC не вычисляет их как выражения).
#ifndef MyAppVersion
  #define MyAppVersion "1.9.29"
#endif
#ifndef Edition
  #define Edition "setup"
#endif

#define MyAppName "Конвертор загрузки"
#define MyAppShortName "Konvertor"
#define MyAppPublisher "Мирстроймаркет"
#define MyAppExeName "Konvertor.exe"
#define MyAppCliExe "Konvertor-cli.exe"

#if Edition == "update"
  #define IsUpdate
  #define OutputName "Konvertor-Update-" + MyAppVersion
#else
  #define OutputName "Konvertor-Setup-" + MyAppVersion
#endif

[Setup]
; AppId — один и тот же у Setup и Update: Inno Setup считает их одной
; программой, новый файл обновляет прежний, а не ставится второй копией.
; ВАЖНО: это значение больше никогда не менять.
AppId={{8E3B7F1A-4C2D-4D9A-9F6E-2A5C1D7B9E30}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

; Папка по умолчанию. {autopf} = Program Files (для всех пользователей) либо
; папка программ пользователя (при установке без прав администратора).
DefaultDirName={autopf}\{#MyAppShortName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes

; Без обязательных прав администратора: по умолчанию — установка для текущего
; пользователя, при желании можно выбрать «для всех пользователей» (диалог
; режима установки). При обновлении режим берётся прежний (UsePrevious*).
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
UsePreviousAppDir=yes
UsePreviousPrivileges=yes

#ifdef IsUpdate
  ; Обновление: папку не спрашиваем, сразу к делу. При ручном запуске
  ; (двойным щелчком) остаются страницы «Готово к установке» и «Завершение»
  ; с галочкой «Запустить программу»; при тихом запуске из программы страниц
  ; нет вообще, а программу заново открывает /RELAUNCH=1 (см. [Code]).
  DisableDirPage=yes
  DisableWelcomePage=yes
  DisableStartupPrompt=yes
#else
  ; Установка: страница «Выбор папки» обязательна — заказчик просит указывать
  ; папку установки вручную (DefaultDirName лишь подсказывает вариант).
  ; DisableStartupPrompt=yes: подсказка «This will install... Continue?» перед
  ; мастером не нужна, а при /VERYSILENT она иначе показывается и УСТАНОВЩИК
  ; ЗАВИСАЕТ, ожидая ответа (/SUPPRESSMSGBOXES её не гасит) — проверено в CI.
  DisableDirPage=no
  DisableWelcomePage=no
  DisableStartupPrompt=yes
#endif

OutputDir=..\installers
OutputBaseFilename={#OutputName}
SetupIconFile=..\assets\konvektor.ico
WizardStyle=modern

Compression=lzma2/max
SolidCompression=yes

; Если программа открыта — установщик закроет её (с подтверждением, а при
; тихом запуске — молча, /SUPPRESSMSGBOXES) и обновит файлы.
; RestartApplications=no: перезапуск делает только штатная галочка «Запустить»
; (ручная установка) или /RELAUNCH=1 (тихое обновление из программы) — иначе
; программа открылась бы дважды.
CloseApplications=yes
RestartApplications=no
RestartIfNeededByRun=no

; 32-битный режим установки не задаём: скрипт собирается любой версией
; Inno Setup 6.x, а 64-битный Konvertor.exe работает и из Program Files (x86).

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
russian.ConfirmUninstall=Удалить %1 и все его файлы?

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительно:"; Flags: checkedonce

[Files]
; Оба .exe из dist (собираются PyInstaller в CI). ignoreversion — всегда
; заменять файлы новой версией, даже если номер версии в .exe не изменился.
Source: "..\dist\Konvertor.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\Konvertor-cli.exe"; DestDir: "{app}"; Flags: ignoreversion
; Инструкция рядом с программой (если файл есть в репозитории).
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
; Ярлыки в меню «Пуск»: программа, консольная версия и удаление.
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Comment: "{#MyAppName} {#MyAppVersion}"
Name: "{group}\{#MyAppName} (консоль)"; Filename: "{app}\{#MyAppCliExe}"; WorkingDir: "{app}"
Name: "{group}\Удалить {#MyAppName}"; Filename: "{uninstallexe}"
; Ярлык на рабочем столе — по галочке в задачах.
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
; После установки — запустить программу (галочка на последней странице;
; при тихом обновлении запуск делает отдельная строка ниже по /RELAUNCH=1).
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Description: "Запустить {#MyAppName}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Flags: nowait; Check: ShouldRelaunch

[UninstallDelete]
; Служебные хвосты: кэш Python.
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
{ Запуск программы после тихого обновления: программа передаёт /RELAUNCH=1,
  когда сама вызывает установщик из «Настройки → Обновление программы…».
  Обычная (не тихая) установка использует штатную галочку «Запустить». }
function ShouldRelaunch(): Boolean;
var
  I: Integer;
begin
  Result := False;
  if not WizardSilent then
    Exit;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/RELAUNCH=1') = 0 then
    begin
      Result := True;
      Exit;
    end;
end;
