# Разработка

## Окружение

* Python 3.9+ (в CI — 3.11). Для оконной версии нужен `tkinter` (в стандартной
  сборке Python для Windows он есть; на Debian: `apt install python3-tk`).
* Зависимости: `xlrd` (чтение .xls), `openpyxl` (чтение/запись .xlsx).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Тесты

```bash
python -m pytest                   # всё
python -m pytest tests/test_samples.py -v
python -m pytest -k barcode        # по имени
```

433 теста. Они работают **на реальных файлах-образцах из корня репозитория**:

| Файл тестов | Что проверяет |
|---|---|
| `tests/test_textutil.py` | разбор чисел (`1 006,75`), штрихкодов, артикулов, ставок |
| `tests/test_detect.py` | классификацию всех встречающихся заголовков, поиск шапки, итогов |
| `tests/test_readers.py` | формат по магическим байтам, cp1251, повреждённый xls, HTML/CSV, xlsx в .xls |
| `tests/test_samples.py` | по каждому образцу: число позиций, наличие полей, штрихкоды, артикулы, отсутствие расхождений |
| `tests/test_validate.py` | арифметические проверки, режимы НДС, достройку значений, сверку итогов |
| `tests/test_pipeline.py` | сквозной прогон, структура книги, режимы, битые файлы, `--selftest`, столбцы «Сводки» с поставщиком и датой |
| `tests/synthetic.py` | генератор 13 раскладок одного документа (корпус общности) |
| `tests/test_generality.py` | одни и те же данные из любой раскладки: позиции, все 10 полей, арифметика |
| `tests/test_analysis.py` | покрытие полей, доверие, «требует проверки», отчёт `--explain` |
| `tests/test_meta.py` | поставщик/УНП/тип/номер/дата документа, `parse_date`, имя файла, таблица `EXPECTED` по всем 10 образцам |
| `tests/test_cli.py` | `--json` (массив `documents`) и `--diagnose` (хороший, отсутствующий, битый файл) |
| `tests/test_gui_smoke.py` | логика окна на заглушке tkinter: один файл, автоочистка, предпросмотр таблицы |
| `tests/test_update.py` | обновление: версии из имён файлов, поиск `Konvertor-Update-*.exe`, проверка «новее ли», команда тихого запуска установщика, пункт меню «Обновление программы…» |

Важные числа-«замки» (при их изменении нужно осознанно обновить тесты):
301 позиция, 0 ошибок, 0 предупреждений, 140 рассчитанных значений.

Быстрая проверка без pytest:

```bash
python -m konvektor.cli --selftest .          # код возврата 0 = всё сошлось
python -m konvektor.cli --selftest . --json
```

Внимание: `--selftest .` по всему корню теперь включает и новые файлы поставщиков
(МАВ, Элсви, цветогамма, компл мир…), поэтому в них есть известные ошибки/предупреждения.
Эталон «301 позиция, 0 ошибок» проверяется на **10 файлах** из
`tests/conftest.py::KNOWN_FILES` — так же делает и CI (шаг «Самопроверка на 10 эталонных образцах»).

## Сборка .exe

```bash
pip install -r requirements-dev.txt

pyinstaller --noconfirm --onefile --noconsole --name Konvertor \
    --icon assets/konvektor.ico --add-data "assets/konvektor_icon.png;assets" app_gui.py

pyinstaller --noconfirm --onefile --console --name Konvertor-cli \
    --icon assets/konvektor.ico app_cli.py

dist\Konvertor.exe            # оконная версия
dist\Konvertor-cli.exe --selftest .
dist\Konvertor-cli.exe --diagnose "файл.XLS"   # проверка режима разбора
```

На Linux PyInstaller соберёт бинарник, но **не** `.exe` — Windows-сборка делается
в GitHub Actions на `windows-latest` (кросс-компиляции из Linux нет).

### Почему PyInstaller, а не .NET

Приложение целиком на Python: разбор Excel — самая содержательная часть, а
`xlrd`/`openpyxl` дают полный контроль над «грязными» файлами. PyInstaller
заворачивает всё в один `.exe` (~15 МБ), установка не требуется. CI собирает
именно то, что лежит в репозитории, — расхождения между исходниками и `.exe` нет.

## CI/CD (GitHub Actions)

`.github/workflows/build.yml` запускается **автоматически** на:

* любой `push` (в том числе в рабочую ветку) — то есть после каждого изменения;
* `pull_request`;
* ручной запуск (`workflow_dispatch`);
* тег `v*` — дополнительно создаётся релиз с готовыми файлами.

Работы:

1. **test** (Ubuntu): `pip install -r requirements-dev.txt`, `pytest`,
   `python -m konvektor.cli --selftest` по «чистой» папке из 10 эталонных
   образцов (`KNOWN_FILES`).
2. **build-windows** (Windows): две сборки PyInstaller, проверка
   `Konvertor-cli.exe --version`; сборка обоих установщиков Inno Setup
   (`Konvertor-Setup-*.exe` и `Konvertor-Update-*.exe`); тихая проверка
   установки в папку с пробелами, обновления поверх неё (без `/DIR`) и удаления;
   артефакт `Konvertor-windows` (оба `.exe`, оба установщика + ZIP),
   релиз на теге `v*`.

Inno Setup на `windows-latest` обычно уже стоит (`C:\Program Files (x86)\Inno Setup 6\ISCC.exe`);
если попадётся образ без него — workflow ставит его через `choco install innosetup`.

Забрать результат: **Actions** → нужный запуск → блок *Artifacts* →
`Konvertor-windows`.

### Установщики: Setup и Update

Оба файла собираются из одного скрипта `installer/Konvertor.iss` (Inno Setup 6,
язык русский, UTF-8 с BOM для совместимости со старыми компиляторами):

| Издание (`/DEdition=`) | Результат | Что делает |
|---|---|---|
| `setup` | `installers/Konvertor-Setup-<версия>.exe` | полная установка: спрашивает папку («Выбор папки»), ярлыки, запись в «Установка и удаление программ», деинсталлятор |
| `update` | `installers/Konvertor-Update-<версия>.exe` | обновление: папку не спрашивает (`DisableDirPage=yes`), берёт прежнюю из реестра (`UsePreviousAppDir=yes`) или из `/DIR=...`, тихо ставится |

```powershell
iscc /DMyAppVersion=1.9.29 /DEdition=setup  installer\Konvertor.iss
iscc /DMyAppVersion=1.9.29 /DEdition=update installer\Konvertor.iss
```

Важно: `AppId` в `.iss` у обоих изданий один и тот же — только поэтому Update
встаёт поверх Setup, а не рядом второй копией. Это значение не менять никогда.

После установки в CI (шаг «Проверить установку и обновление») выполняется
тихая проверка: Setup `/VERYSILENT /SP- /DIR=<папка с пробелами>` → там появляются
`Konvertor.exe`, `Konvertor-cli.exe`, `unins000.exe`; Update `/VERYSILENT`
(без `/DIR`) → встаёт в **ту же** папку, второй копии в папке по умолчанию нет;
затем тихое удаление.

Внутри программы: «Настройки ▾ → Обновление программы…» (`konvektor/update.py`,
`konvektor/update_dialog.py`). Сеть не используется — окно ищет **скачанный**
`Konvertor-Update-<версия>.exe` (или `Konvertor-Setup-…`) в папке программы,
«Загрузках», на Рабочем столе, в «Документах»; версия читается из имени файла;
запуск — `Konvertor-Update-….exe /VERYSILENT /SP- /SUPPRESSMSGBOXES /NORESTART
/CLOSEAPPLICATIONS /RELAUNCH=1 /DIR="<папка установленной программы>"`
(`/SP-` гасит подсказку «This will install... Continue?» — без неё тихий запуск
может зависнуть: подсказка показывается даже при `/VERYSILENT`, если в `.iss`
`DisableStartupPrompt=no`).
`/RELAUNCH=1` обрабатывает `[Code]`-функция `ShouldRelaunch` в `.iss` — после
тихого обновления программа открывается заново. При запуске окно тихо проверяет
те же папки и при нахождении более нового установщика пишет подсказку внизу.

### Как выпустить версию

```bash
# 1. обновить __version__ в konvektor/__init__.py, pyproject.toml,
#    CHANGELOG.md и (на случай ручной сборки) в installer/Konvertor.iss
# 2. закоммитить и запушить изменения
# 3. поставить тег и запушить его — CI соберёт релиз
git tag v1.9.29
git push origin v1.9.29
```

После этого в *Releases* появятся `Konvertor-Setup-1.9.29.exe`,
`Konvertor-Update-1.9.29.exe`, `Konvertor.exe`, `Konvertor-cli.exe`,
`Konvertor-windows.zip`. Без тега оба установщика лежат в артефакте
`Konvertor-windows` любой успешной сборки из Actions.

## Отладка

* `KONVEKTOR_DEBUG=1 Konvertor-cli.exe файл.xls -o out.xlsx` — печатать traceback
  по нечитаемым файлам.
* `--json` — компактный машинный итог (позиции, ошибки, предупреждения).
* Лист «Сводка» в результате показывает, каким ридером и какие листы прочитаны,
  и все «Замечания по чтению файлов».
* Быстро посмотреть конкретный файл:

  ```bash
  python - <<'PY'
  from konvektor.readers import read_source
  from konvektor.extract import extract_file
  from konvektor.validate import validate_items
  sf = read_source("файл.xls"); print(sf.reader, [s.name for s in sf.sheets])
  r = extract_file(sf); print(len(r.items), r.warnings)
  rep = validate_items(r.items)
  for i in rep.issues: print(i.severity, i.row, i.field, i.message)
  PY
  ```

## Типовые проблемы

| Симптом | Причина / решение |
|---|---|
| `ModuleNotFoundError: tkinter` | Нет пакета Tk (Linux). `apt install python3-tk` или используйте CLI |
| `CompDocError: Workbook corruption` | «Кривой» .xls из 1С. Открывать с `ignore_workbook_corruption=True` (уже сделано в `_read_xls`) |
| Кракозябры в тексте | В файле нет записи CODEPAGE. `_read_xls` перечитывает с `cp1251` |
| `pyinstaller: command not found` | `pip install -r requirements-dev.txt` |
| `iscc: command not found` | Нет Inno Setup 6. `choco install innosetup` или установить с jrsoftware.org; `ISCC.exe` лежит в `C:\Program Files (x86)\Inno Setup 6` |
| Установщик не собирается / кракозябры в русском тексте | `installer/Konvertor.iss` должен быть в UTF-8 **с BOM** (файл уже сохранён так; не пересохранять без BOM) |
| `Konvertor-Update` поставил вторую копию рядом | Ставить только поверх установленной версии; `AppId` в `.iss` не менять никогда |
| Артефакт не появился | Сборка упала на шаге тестов — смотрите лог работы `test` |
| Excel не пересчитал ИТОГО | Формулы пересчитываются при открытии; в предпросмотре некоторых программ их нет — это нормально |
