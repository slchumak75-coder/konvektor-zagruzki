"""Окно «Обновление программы» — пункт меню «Настройки → Обновление программы…».

Показывает установленную версию, ищет скачанный установщик
(``Konvertor-Update-<версия>.exe`` / ``Konvertor-Setup-<версия>.exe``) в
папке программы, «Загрузках», на Рабочем столе и в «Документах», даёт
выбрать файл вручную и запускает его тихо поверх установленной копии.
"""

from __future__ import annotations

import os
from typing import Callable, List, Optional

from . import APP_NAME, __version__
from . import update as update_mod

try:  # pragma: no cover - зависит от сборки Python
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    TK_AVAILABLE = True
except Exception:  # noqa: BLE001 - без tkinter окно не нужно
    tk = None  # type: ignore[assignment]
    filedialog = messagebox = ttk = None  # type: ignore[assignment]
    TK_AVAILABLE = False


BG = "#F2F6FC"
CARD = "#FFFFFF"
TEXT = "#1A2B42"
MUTED = "#64748B"
NAVY = "#1E3A5F"
BORDER = "#D4DFEE"
ACCENT = "#2563EB"
OK_GREEN = "#059669"
ERROR_RED = "#DC2626"


class UpdateDialog:
    """Модальное окно обновления: найти файл, проверить версию, установить."""

    def __init__(
        self,
        master,
        on_install: Optional[Callable[[str], bool]] = None,
        current: str = "",
        search_dirs: Optional[List[str]] = None,
    ) -> None:
        self.master = master
        self.on_install = on_install
        self.current = current or __version__
        self.search_dirs = list(search_dirs or [])
        self.found: List[tuple] = []
        self.win = tk.Toplevel(master)
        self.path_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="")
        self.version_var = tk.StringVar(
            value=f"Установлена версия {self.current}"
        )
        self._build()
        self.refresh()

    # ------------------------------------------------------------------ вёрстка
    def _build(self) -> None:
        try:
            self.win.title("Обновление программы")
            self.win.configure(background=BG)
            self.win.transient(self.master)
            self.win.geometry("640x430")
            self.win.minsize(560, 380)
        except Exception:  # noqa: BLE001 - оформление не критично
            pass

        header = tk.Frame(self.win, background=NAVY, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header,
            text=f"  Обновление {APP_NAME}",
            background=NAVY,
            foreground="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="both", expand=True, padx=12, pady=8)

        tk.Label(
            self.win,
            textvariable=self.version_var,
            background=BG,
            foreground=NAVY,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", padx=16, pady=(12, 4))

        tk.Label(
            self.win,
            text="Скачанный файл обновления (Konvertor-Update-… .exe):",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=16, pady=(6, 2))

        row = tk.Frame(self.win, background=BG)
        row.pack(fill="x", padx=16)
        self.path_entry = ttk.Entry(row, textvariable=self.path_var, font=("Segoe UI", 10))
        self.path_entry.pack(side="left", fill="x", expand=True)
        self.browse_btn = ttk.Button(
            row, text="Выбрать файл…", style="Pick.TButton", command=self.browse
        )
        self.browse_btn.pack(side="left", padx=(6, 0))
        self.find_btn = ttk.Button(
            row, text="Найти обновление", style="Pick.TButton", command=self.refresh
        )
        self.find_btn.pack(side="left", padx=(6, 0))

        tk.Label(
            self.win,
            text="Найдено в стандартных папках (программа, Загрузки, Рабочий стол, Документы):",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=16, pady=(10, 2))

        list_wrap = tk.Frame(
            self.win, background=CARD, highlightbackground=BORDER, highlightthickness=1
        )
        list_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        self.listbox = tk.Listbox(
            list_wrap,
            font=("Segoe UI", 9),
            activestyle="none",
            selectbackground="#DBEAFE",
            selectforeground=TEXT,
            borderwidth=0,
            highlightthickness=0,
        )
        self.listbox.pack(fill="both", expand=True, padx=2, pady=2)
        try:
            self.listbox.bind("<<ListboxSelect>>", self._on_pick)
        except Exception:  # noqa: BLE001 - заглушка tk не умеет bind
            pass

        self.status_label = tk.Label(
            self.win,
            textvariable=self.status_var,
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9),
            justify="left",
            anchor="w",
            wraplength=600,
        )
        self.status_label.pack(fill="x", padx=16, pady=(0, 4))

        buttons = tk.Frame(self.win, background=BG)
        buttons.pack(fill="x", padx=16, pady=(4, 12))
        self.install_btn = ttk.Button(
            buttons,
            text="Установить обновление",
            style="PickPrimary.TButton",
            command=self.install,
        )
        self.install_btn.pack(side="right")
        self.cancel_btn = ttk.Button(
            buttons, text="Закрыть", style="Pick.TButton", command=self.close
        )
        self.cancel_btn.pack(side="right", padx=(0, 8))

        try:
            self.win.bind("<Escape>", lambda e: self.close())
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ действия
    def close(self) -> None:
        try:
            self.win.destroy()
        except Exception:  # noqa: BLE001
            pass

    def refresh(self) -> List[tuple]:
        """Пересканировать папки поиска и показать найденные установщики."""
        from .pipeline import documents_dir, downloads_dir  # поздний импорт

        dirs = update_mod.default_search_dirs(
            update_mod.current_app_dir(), self.search_dirs
        )
        if not dirs:
            dirs = [d for d in (documents_dir(), downloads_dir()) if d]
        self.found = update_mod.find_packages(dirs)
        try:
            self.listbox.delete(0, "end")
        except Exception:  # noqa: BLE001
            pass
        current_ver = update_mod.parse_version(self.current) or (0,)
        newest = None
        for version, kind, path in self.found:
            if update_mod.is_newer(version, current_ver):
                mark = "✓ " if newest is None else "  "
                if newest is None:
                    newest = path
            else:
                mark = "  "
            title = "обновление" if kind == update_mod.KIND_UPDATE else "установщик"
            try:
                self.listbox.insert("end", f"{mark}{os.path.basename(path)}  ({title})")
            except Exception:  # noqa: BLE001
                pass
        if newest:
            self.path_var.set(newest)
            ok, text = update_mod.check_package(newest, self.current)
            self._set_status(text, OK_GREEN if ok else MUTED)
        elif self.found:
            self.path_var.set("")
            self._set_status(
                "Скачанных обновлений новее установленной версии не найдено.", MUTED
            )
        else:
            self.path_var.set("")
            self._set_status(
                "Файл обновления не найден — скачайте Konvertor-Update-… .exe "
                "и укажите его кнопкой «Выбрать файл…».",
                MUTED,
            )
        return self.found

    def _set_status(self, text: str, color: str = MUTED) -> None:
        self.status_var.set(text)
        try:
            self.status_label.configure(foreground=color)
        except Exception:  # noqa: BLE001
            pass

    def _on_pick(self, event=None) -> None:
        """Клик по строке списка — подставить путь и перепроверить версию."""
        try:
            selection = self.listbox.curselection()
        except Exception:  # noqa: BLE001
            return
        if not selection:
            return
        index = int(selection[0])
        if 0 <= index < len(self.found):
            path = self.found[index][2]
            self.path_var.set(path)
            self.validate()

    def browse(self) -> None:
        """Выбрать файл обновления вручную (обычный диалог открытия файла)."""
        from .pipeline import downloads_dir  # поздний импорт

        start = os.path.dirname(self.path_var.get()) if self.path_var.get() else ""
        if not start or not os.path.isdir(start):
            start = (self.search_dirs or [""])[0] or downloads_dir()
        path = filedialog.askopenfilename(
            title="Файл обновления Konvertor",
            initialdir=start,
            filetypes=[("Установщик обновления", "Konvertor-*.exe *.exe"), ("Все файлы", "*.*")],
        )
        if path:
            self.path_var.set(path)
            self.validate()

    def validate(self) -> bool:
        """Проверить путь из поля и показать результат в строке состояния."""
        ok, text = update_mod.check_package(self.path_var.get().strip(), self.current)
        self._set_status(text, OK_GREEN if ok else ERROR_RED)
        return ok

    def install(self, confirm: bool = True) -> bool:
        """Установить обновление из выбранного файла (тихий запуск установщика)."""
        path = self.path_var.get().strip()
        ok, text = update_mod.check_package(path, self.current)
        if not ok:
            self._set_status(text, ERROR_RED)
            if confirm:
                try:
                    messagebox.showwarning("Обновление программы", text)
                except Exception:  # noqa: BLE001
                    pass
            return False
        if confirm:
            try:
                answer = messagebox.askyesno(
                    "Обновление программы",
                    f"{text}\n\nУстановить сейчас? Программа закроется и "
                    "откроется заново после обновления.",
                )
            except Exception:  # noqa: BLE001
                answer = None
            if not answer:
                return False
        if self.on_install is not None:
            started = bool(self.on_install(path))
            if started:
                self.close()
            else:
                fail = "Не удалось запустить установщик обновления."
                self._set_status(fail, ERROR_RED)
                if confirm:
                    try:
                        messagebox.showerror("Обновление программы", fail)
                    except Exception:  # noqa: BLE001
                        pass
            return started
        return False
