"""Обновление программы из файла установщика (без сети).

Заказчик просит выпускать два файла:

* ``Konvertor-Setup-<версия>.exe`` — полная установка: пользователь сам
  указывает папку (страница «Выбор папки» в установщике);
* ``Konvertor-Update-<версия>.exe`` — обновление поверх уже установленной
  копии: папка не спрашивается, берётся прежняя.

Сеть в рантайме не используется (репозиторий закрытый, и скачивать обновления
программе неоткуда): пользователь скачивает файл обновления, например в
«Загрузки», а в «Настройки → Обновление программы…» нажимает «Найти
обновление» или указывает файл вручную. Версия читается из имени файла
(``Konvertor-Update-1.10.0.exe`` → 1.10.0) и сравнивается с установленной.

Запускаем установщик тихо (ключи Inno Setup): ``/VERYSILENT``,
``/SP-``, ``/SUPPRESSMSGBOXES``, ``/NORESTART``, ``/CLOSEAPPLICATIONS``, плюс
``/DIR=<папка установленной программы>`` — чтобы обновление легло поверх, а не
в папку по умолчанию, и ``/RELAUNCH=1`` — установщик сам откроет программу
заново после обновления (см. installer/Konvertor.iss).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from typing import Iterable, List, Optional, Tuple

from . import __version__

#: Префиксы имён файлов установщиков (см. installer/Konvertor.iss).
UPDATE_PREFIX = "Konvertor-Update-"
SETUP_PREFIX = "Konvertor-Setup-"

#: Вид установщика по имени файла.
KIND_UPDATE = "update"
KIND_SETUP = "setup"

Version = Tuple[int, ...]

#: Версия в имени: одна или несколько групп цифр через точку («1.10.0»).
_VERSION_RE = re.compile(r"(\d+(?:\.\d+)+)")


def parse_version(text: str) -> Optional[Version]:
    """«1.10.0» / «Konvertor 1.9.28» → кортеж (1, 10, 0). Нет версии — None."""
    match = _VERSION_RE.search(text or "")
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def version_text(version: Version) -> str:
    """Кортеж версии обратно в строку: (1, 10, 0) → «1.10.0»."""
    return ".".join(str(part) for part in version)


def is_newer(candidate: Version, current: Version) -> bool:
    """Строго новее? «1.10.0» > «1.9.29» (сравниваем числами, не строками).

    Кортежи разной длины дополняем нулями: 2.0 == 2.0.0, а не «длиннее — значит новее».
    """
    length = max(len(candidate), len(current))
    left = tuple(candidate) + (0,) * (length - len(candidate))
    right = tuple(current) + (0,) * (length - len(current))
    return left > right


def _package_rest(filename: str):
    """Вернуть (вид, остаток имени после префикса) или ('', '').

    Наш установщик: «Konvertor-Update-<версия>.exe» / «Konvertor-Setup-<версия>.exe».
    Разделитель после «Konvertor-Update» / «Konvertor-Setup» — дефис, подчёркивание
    или пробел; «Konvertor-Update-1.10.0 (1).exe» (повторное скачивание) — тоже наш,
    а «Konvertor-Updater-1.0.exe» — нет.
    """
    name = os.path.basename(filename or "").strip()
    lower = name.lower()
    if not lower.endswith(".exe"):
        return "", ""
    stem = name[:-4]  # без «.exe»
    low_stem = stem.lower()
    for prefix, kind in ((UPDATE_PREFIX, KIND_UPDATE), (SETUP_PREFIX, KIND_SETUP)):
        base = prefix[:-1].lower()  # «konvertor-update»
        if not low_stem.startswith(base):
            continue
        rest = stem[len(base):]
        if rest and rest[0] in "-_ .":
            rest = rest[1:].lstrip()
        elif rest and rest[0].isalnum():
            continue  # «Konvertor-Updater»
        return kind, rest
    return "", ""


def package_kind(filename: str) -> str:
    """Вид установщика по имени файла: 'update', 'setup' или '' (не наш файл)."""
    return _package_rest(filename)[0]


def version_of_package(path: str) -> Optional[Version]:
    """Версия установщика из имени файла; для чужих файлов — None."""
    kind, rest = _package_rest(path)
    if not kind:
        return None
    return parse_version(rest)


def find_packages(folders: Iterable[str]) -> List[Tuple[Version, str, str]]:
    """Найти установщики Konvertor в папках.

    Возвращает список ``(версия, вид, путь)`` — сначала самые новые; при
    одинаковой версии Update идёт раньше Setup (для обновления он удобнее).
    """
    found: dict = {}
    for folder in folders:
        if not folder:
            continue
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            kind = package_kind(name)
            if not kind:
                continue
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            version = version_of_package(path)
            if version is None:
                continue
            found[os.path.abspath(path)] = (version, kind, path)
    return sorted(
        found.values(),
        key=lambda item: (item[0], item[1] == KIND_UPDATE),
        reverse=True,
    )


def find_newest_package(
    folders: Iterable[str], current: Optional[str] = None
) -> Optional[str]:
    """Самый новый установщик в папках, версия которого новее установленной."""
    cur = parse_version(current or __version__) or (0,)
    for version, _kind, path in find_packages(folders):
        if is_newer(version, cur):
            return path
    return None


def check_package(
    path: str, current: Optional[str] = None
) -> Tuple[bool, str]:
    """Проверить выбранный файл обновления.

    Возвращает ``(можно ли устанавливать, текст для пользователя)``.
    Установка разрешена, только если файл наш (Konvertor-Update-…/Setup-…),
    в имени есть версия и она новее установленной — случайно откатиться на
    старую версию нельзя.
    """
    cur = parse_version(current or __version__) or (0,)
    cur_text = version_text(cur)
    if not path:
        return False, "Файл обновления не выбран."
    if not os.path.isfile(path):
        return False, "Файл обновления не найден: " + path
    kind = package_kind(path)
    if not kind:
        return False, (
            "Это не файл обновления. Нужен Konvertor-Update-… .exe "
            "(или Konvertor-Setup-… .exe) — его собирает GitHub Actions."
        )
    version = version_of_package(path)
    if version is None:
        return False, (
            "В имени файла не указана версия — переименуйте его как "
            "Konvertor-Update-1.10.0.exe."
        )
    if not is_newer(version, cur):
        return False, (
            f"Установлена версия {cur_text} — файл {version_text(version)} "
            "не новее, установка не требуется."
        )
    title = "обновление" if kind == KIND_UPDATE else "установщик"
    return True, (
        f"Найдено {title} версии {version_text(version)} "
        f"(установлена {cur_text})."
    )


def desktop_dir() -> str:
    """Папка «Рабочий стол» текущего пользователя (русская или английская)."""
    home = os.path.expanduser("~")
    for name in ("Desktop", "Рабочий стол"):
        candidate = os.path.join(home, name)
        if os.path.isdir(candidate):
            return candidate
    return home


def default_search_dirs(
    app_dir: str = "", extra: Iterable[str] = ()
) -> List[str]:
    """Где искать скачанный установщик: папка программы, Загрузки, Рабочий стол, Документы.

    Плюс папки, которые передал пользователь (например, прошлый выбор) —
    без повторов и пустых строк.
    """
    from .pipeline import documents_dir, downloads_dir  # поздний импорт: не тянем pipeline зря

    candidates: List[str] = []
    if app_dir:
        candidates.append(app_dir)
    candidates.extend([downloads_dir(), desktop_dir(), documents_dir()])
    candidates.extend(extra or ())
    result: List[str] = []
    for folder in candidates:
        if not folder:
            continue
        full = os.path.abspath(folder)
        if full not in result and os.path.isdir(full):
            result.append(full)
    return result


def current_app_dir() -> str:
    """Папка установленной программы (куда её положил установщик).

    В собранном .exe (PyInstaller) это папка рядом с Konvertor.exe — её и
    передаём установщику как /DIR, чтобы обновление легло поверх. При запуске
    из исходников (разработка, тесты) папки установки нет — пустая строка.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return ""


def build_update_command(
    installer: str, app_dir: str = "", relaunch: bool = True
) -> str:
    """Командная строка тихого запуска установщика (Inno Setup).

    Возвращаем строку, а не список: Inno Setup ждёт ``/DIR="C:\\Папка с пробелами"``
    — кавычки именно вокруг значения, а не вокруг всего ключа.
    """
    parts = [
        f'"{installer}"',
        "/VERYSILENT",
        # /SP- гасит подсказку «This will install... Continue?»: даже при
        # /VERYSILENT она показывается, если DisableStartupPrompt=no (см.
        # docs: Setup Command-Line Parameters) и установщик зависает навсегда.
        "/SP-",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/CLOSEAPPLICATIONS",
    ]
    if relaunch:
        parts.append("/RELAUNCH=1")
    if app_dir:
        parts.append(f'/DIR="{app_dir}"')
    return " ".join(parts)


def run_updater(
    installer: str, app_dir: str = "", relaunch: bool = True
) -> bool:
    """Запустить установщик обновления в отдельном процессе.

    True — процесс запущен (программа должна закрыться, установщик сам
    обновит файлы и откроет программу заново). False — файла нет или
    запустить не удалось.
    """
    if not installer or not os.path.isfile(installer):
        return False
    command = build_update_command(installer, app_dir, relaunch)
    try:
        kwargs = {"close_fds": True}
        if os.name == "nt":
            # отдельный процесс: не умрёт вместе с программой и без консоли
            kwargs["creationflags"] = getattr(
                subprocess, "DETACHED_PROCESS", 0
            ) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(command, **kwargs)  # noqa: S603 - путь выбирает пользователь
        return True
    except Exception:  # noqa: BLE001 - сообщение покажет диалог
        return False
