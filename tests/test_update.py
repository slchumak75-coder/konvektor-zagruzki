"""Обновление программы: поиск установщика, сравнение версий, команда запуска.

Сеть не используется: обновление — это скачанный пользователем файл
``Konvertor-Update-<версия>.exe`` (или ``Konvertor-Setup-<версия>.exe``),
который программа находит в «Загрузках»/рядом с собой или пользователь
указывает вручную, после чего запускает его тихо поверх установленной копии.
"""

from __future__ import annotations

import os

import pytest

from konvektor import __version__, update


def _touch(folder, name):
    path = os.path.join(str(folder), name)
    with open(path, "wb") as fh:
        fh.write(b"MZ")
    return path


# ------------------------------------------------------------ версии и имена
def test_parse_version():
    assert update.parse_version("1.10.0") == (1, 10, 0)
    assert update.parse_version("Konvertor-Update-1.9.29.exe") == (1, 9, 29)
    assert update.parse_version("Konvertor 2.0") == (2, 0)
    assert update.parse_version("без версии") is None
    assert update.parse_version("") is None


def test_version_text_round_trip():
    assert update.version_text((1, 10, 0)) == "1.10.0"
    assert update.version_text(update.parse_version("1.9.28")) == "1.9.28"


def test_is_newer_compares_numbers_not_strings():
    # «1.10.0» новее «1.9.29», хотя строкой «1.10» < «1.9» не было бы
    assert update.is_newer((1, 10, 0), (1, 9, 29)) is True
    assert update.is_newer((1, 9, 28), (1, 9, 28)) is False
    assert update.is_newer((1, 9, 27), (1, 9, 28)) is False
    # разная длина: 2.0 == 2.0.0, но 2.0.1 > 2.0
    assert update.is_newer((2, 0), (2, 0, 0)) is False
    assert update.is_newer((2, 0, 1), (2, 0)) is True
    assert update.is_newer((0, 9), (1, 0)) is False


def test_package_kind_and_version():
    assert update.package_kind("Konvertor-Update-1.10.0.exe") == update.KIND_UPDATE
    assert update.package_kind("Konvertor-Setup-1.10.0.exe") == update.KIND_SETUP
    assert update.package_kind("konvertor-update-1.10.0.EXE") == update.KIND_UPDATE
    assert update.package_kind("Konvertor.exe") == ""
    assert update.package_kind("Конвертор загрузки.exe") == ""
    assert update.package_kind("Konvertor-Update-1.10.0.zip") == ""
    assert update.version_of_package("Konvertor-Update-1.10.0.exe") == (1, 10, 0)
    assert update.version_of_package("Konvertor-Setup-2.0.1.exe") == (2, 0, 1)
    assert update.version_of_package("Konvertor.exe") is None


# ------------------------------------------------------------ поиск файла
def test_find_newest_package_picks_newest_newer(tmp_path):
    _touch(tmp_path, "Konvertor-Update-1.9.28.exe")   # равна установленной
    _touch(tmp_path, "Konvertor-Update-1.9.29.exe")
    _touch(tmp_path, "Konvertor-Update-1.10.0.exe")   # самая новая
    _touch(tmp_path, "Konvertor-Setup-1.10.0.exe")
    _touch(tmp_path, "Konvertor.exe")                 # сама программа — не пакет
    _touch(tmp_path, "что-то ещё.exe")

    found = update.find_packages([str(tmp_path)])
    assert found[0][0] == (1, 10, 0)
    assert found[0][1] == update.KIND_UPDATE  # при равной версии Update раньше
    assert len(found) == 4

    newest = update.find_newest_package([str(tmp_path)], current="1.9.28")
    assert os.path.basename(newest) == "Konvertor-Update-1.10.0.exe"


def test_no_update_when_nothing_newer(tmp_path):
    _touch(tmp_path, "Konvertor-Update-1.9.28.exe")
    _touch(tmp_path, "Konvertor-Setup-1.9.27.exe")
    assert update.find_newest_package([str(tmp_path)], current="1.9.28") is None


def test_find_packages_skips_missing_and_non_dirs(tmp_path):
    _touch(tmp_path, "Konvertor-Update-1.10.0.exe")
    found = update.find_packages([str(tmp_path / "нет такой папки"), "", str(tmp_path)])
    assert len(found) == 1


def test_find_packages_finds_setup_only(tmp_path):
    _touch(tmp_path, "Konvertor-Setup-1.10.0.exe")
    assert update.find_newest_package([str(tmp_path)], current="1.9.28").endswith(
        "Konvertor-Setup-1.10.0.exe"
    )


# ------------------------------------------------------------ проверка файла
def test_check_package_accepts_newer_update(tmp_path):
    path = _touch(tmp_path, "Konvertor-Update-1.10.0.exe")
    ok, text = update.check_package(path, current="1.9.28")
    assert ok
    assert "1.10.0" in text and "1.9.28" in text
    assert "обновление" in text


def test_check_package_accepts_setup(tmp_path):
    path = _touch(tmp_path, "Konvertor-Setup-1.10.0.exe")
    ok, text = update.check_package(path, current="1.9.28")
    assert ok
    assert "установщик" in text


def test_check_package_rejects_same_or_older(tmp_path):
    same = _touch(tmp_path, "Konvertor-Update-1.9.28.exe")
    ok, text = update.check_package(same, current="1.9.28")
    assert not ok and "не новее" in text

    older = _touch(tmp_path, "Konvertor-Update-1.9.1.exe")
    ok, text = update.check_package(older, current="1.9.28")
    assert not ok


def test_check_package_rejects_foreign_and_missing(tmp_path):
    foreign = _touch(tmp_path, "ДругаяПрограмма-Setup-1.10.0.exe")
    ok, text = update.check_package(foreign, current="1.9.28")
    assert not ok and "не файл обновления" in text

    ok, text = update.check_package(str(tmp_path / "нет.exe"), current="1.9.28")
    assert not ok and "не найден" in text

    ok, text = update.check_package("", current="1.9.28")
    assert not ok and "не выбран" in text


def test_check_package_rejects_no_version_in_name(tmp_path):
    path = _touch(tmp_path, "Konvertor-Update.exe")
    ok, text = update.check_package(path, current="1.9.28")
    assert not ok and "версия" in text


# ------------------------------------------------------------ поиск по папкам
def test_default_search_dirs_includes_extra_and_no_dupes(tmp_path):
    extra = tmp_path / "моя папка"
    extra.mkdir()
    dirs = update.default_search_dirs(str(tmp_path), [str(extra), str(tmp_path), ""])
    assert str(tmp_path) in dirs
    assert str(extra) in dirs
    assert dirs.count(os.path.abspath(str(tmp_path))) == 1
    assert all(os.path.isdir(d) for d in dirs)


# ------------------------------------------------------------ команда запуска
def test_build_update_command_quiet_and_dir_quoted():
    cmd = update.build_update_command(
        r"C:\Загрузки\Konvertor-Update-1.10.0.exe",
        app_dir=r"C:\Users\Иван\AppData\Local\Programs\Konvertor",
    )
    assert cmd.startswith(r'"C:\Загрузки\Konvertor-Update-1.10.0.exe"')
    for key in ("/VERYSILENT", "/SP-", "/SUPPRESSMSGBOXES", "/NORESTART",
                "/CLOSEAPPLICATIONS", "/RELAUNCH=1"):
        assert key in cmd, cmd
    # /DIR — кавычки вокруг значения, а не вокруг ключа (так ждёт Inno Setup)
    assert r'/DIR="C:\Users\Иван\AppData\Local\Programs\Konvertor"' in cmd


def test_build_update_command_without_dir_or_relaunch():
    cmd = update.build_update_command(r"C:\tmp\Konvertor-Setup-1.10.0.exe",
                                      app_dir="", relaunch=False)
    assert "/DIR=" not in cmd
    assert "/RELAUNCH" not in cmd
    assert "/VERYSILENT" in cmd


def test_run_updater_launches_process(tmp_path, monkeypatch):
    installer = _touch(tmp_path, "Konvertor-Update-1.10.0.exe")
    calls = {}

    class _FakePopen:
        def __init__(self, command, **kwargs):
            calls["command"] = command
            calls["kwargs"] = kwargs

    monkeypatch.setattr(update.subprocess, "Popen", _FakePopen)
    assert update.run_updater(installer, app_dir=r"D:\Konvertor") is True
    assert installer in calls["command"]
    assert '/DIR="D:\\Konvertor"' in calls["command"]
    assert calls["kwargs"].get("close_fds") is True


def test_run_updater_returns_false_for_missing_file(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(update.subprocess, "Popen", lambda *a, **k: called.append(1))
    assert update.run_updater(str(tmp_path / "нет.exe")) is False
    assert called == []


def test_run_updater_returns_false_when_popen_fails(tmp_path, monkeypatch):
    installer = _touch(tmp_path, "Konvertor-Update-1.10.0.exe")

    def boom(*a, **k):
        raise OSError("нет прав")

    monkeypatch.setattr(update.subprocess, "Popen", boom)
    assert update.run_updater(installer) is False


def test_current_app_dir_empty_when_not_frozen(monkeypatch):
    monkeypatch.delattr(update.sys, "frozen", raising=False)
    assert update.current_app_dir() == ""


def test_current_app_dir_is_exe_folder_when_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(update.sys, "frozen", True, raising=False)
    monkeypatch.setattr(update.sys, "executable", str(tmp_path / "Konvertor.exe"))
    assert update.current_app_dir() == str(tmp_path)


def test_desktop_dir_exists_or_home():
    assert os.path.isdir(update.desktop_dir())


# ------------------------------------------------------------ меню «Настройки»
def test_settings_menu_has_update_item():
    """Пункт «Обновление программы…» есть в тексте окна (меню «Настройки ▾»)."""
    import importlib
    import sys

    from tests import fake_tk

    fake_tk.install()
    try:
        import konvektor.gui as gui_module

        module = importlib.reload(gui_module)
        # создаём окно без файлов — меню строится в _build_ui
        app = module.KonvertorApp()
        labels = [str(call.get("label", "")) for call in fake_tk.RECORDS]
        assert any(label == "Обновление программы…" for label in labels), labels
        # и обработчик есть, и он открывает диалог
        assert hasattr(app, "on_check_update")
        assert hasattr(app, "_check_update_on_start")
        assert hasattr(app, "_install_update")
        app._update_dialog = None

        class _FakeDialog:
            def __init__(self, *a, **k):
                self.win = type("W", (), {"grab_set": lambda self: None,
                                          "wait_window": lambda self: None})()

        monkeypatch_target = module.UpdateDialog
        module.UpdateDialog = _FakeDialog
        try:
            app.on_check_update()
            assert app._update_dialog is not None
        finally:
            module.UpdateDialog = monkeypatch_target
    finally:
        for name in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"):
            sys.modules.pop(name, None)
        import konvektor.gui as gui_module

        importlib.reload(gui_module)


def test_startup_check_hints_when_update_found(tmp_path, monkeypatch):
    """Тихая проверка при запуске: нашелся новый установщик — подсказка в окне."""
    import importlib
    import sys

    from tests import fake_tk

    dialogs = fake_tk.install()
    try:
        import konvektor.gui as gui_module

        module = importlib.reload(gui_module)
        app = module.KonvertorApp.__new__(module.KonvertorApp)
        # минимальный «скелет» окна: только то, что нужно проверке
        class _Var:
            def __init__(self):
                self.value = ""

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        app.hint_var = _Var()
        app.winfo_exists = lambda: True
        app._update_settings_data = lambda: {"last_update_file": ""}

        _touch(tmp_path, "Konvertor-Update-99.0.0.exe")
        monkeypatch.setattr(
            module.update_mod, "default_search_dirs", lambda app_dir, extra: [str(tmp_path)]
        )
        app._check_update_on_start()
        assert "Найдено обновление 99.0.0" in app.hint_var.get()
        assert "Обновление программы" in app.hint_var.get()
        assert app._update_found.endswith("Konvertor-Update-99.0.0.exe")

        # если уже есть сообщение в подсказке — не перетираем его
        app.hint_var.set("идёт конвертация")
        app._check_update_on_start()
        assert app.hint_var.get() == "идёт конвертация"
    finally:
        for name in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"):
            sys.modules.pop(name, None)
        import konvektor.gui as gui_module

        importlib.reload(gui_module)


def test_install_update_runs_updater_and_closes(tmp_path, monkeypatch):
    """«Установить обновление» : установщик запущен -> настройки сохранены, окно закрыто."""
    import importlib
    import sys

    from tests import fake_tk

    fake_tk.install()
    try:
        import konvektor.gui as gui_module

        module = importlib.reload(gui_module)
        app = module.KonvertorApp.__new__(module.KonvertorApp)
        app._running = False
        closed = []
        saved = {}
        app._on_close = lambda: closed.append(True)
        app._app_dir_for_update = lambda d: ""
        installer = _touch(tmp_path, "Konvertor-Update-99.0.0.exe")

        monkeypatch.setattr(module.update_mod, "run_updater", lambda *a, **k: False)
        assert app._install_update(installer) is False
        assert closed == []          # установщик не стартовал — окно не закрываем

        launched = {}
        monkeypatch.setattr(
            module.update_mod,
            "run_updater",
            lambda path, app_dir="", relaunch=True: launched.update(
                path=path, app_dir=app_dir, relaunch=relaunch
            ) or True,
        )
        monkeypatch.setattr(
            module.app_settings,
            "save_settings",
            lambda data: saved.update(data),
        )
        assert app._install_update(installer) is True
        assert closed == [True]      # окно закрыто после запуска установщика
        assert launched["path"] == installer and launched["relaunch"] is True
        assert saved.get("last_update_file") == installer
    finally:
        for name in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"):
            sys.modules.pop(name, None)
        import konvektor.gui as gui_module

        importlib.reload(gui_module)
