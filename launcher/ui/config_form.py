"""Typed forms for every supported launcher/option setting, no JSON required."""

from __future__ import annotations

import copy
from contextlib import suppress
from pathlib import Path

from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .widgets import CheckField

# key, human-readable label, input type, default
GENERAL = [
    ("name", "Название лаунчера", "text", "Лаунчер"),
    ("hint", "Подсказка", "text", "Выберите режим запуска"),
    ("footer", "Подпись внизу ({version}, {name})", "text", "Версия {version}"),
    ("accent", "Акцентный цвет", "color", "#c9821f"),
    ("language", "Язык интерфейса", "language", "ru"),
    (
        "show_tools",
        "Кнопка «Инструменты» в меню (для разработчиков)",
        "bool",
        True,
    ),
    (
        "show_mod_manager",
        "Бета-кнопка «Менеджер аддонов» в лаунчере",
        "bool",
        False,
    ),
    ("saves_path", "Сохранения (auto — из fsgame.ltx)", "dir", "auto"),
    ("logs_path", "Логи (auto — из fsgame.ltx)", "dir", "auto"),
]
APPEARANCE = [
    ("hero.kicker", "Надзаголовок", "text", ""),
    ("hero.title", "Заголовок", "text", ""),
    ("hero.subtitle", "Подзаголовок", "text", ""),
    ("window.width", "Ширина окна", "width", 470),
    ("window.hero_height", "Высота шапки (0 — скрыть)", "height", 150),
    ("assets.background", "Фоновое изображение", "file", ""),
    ("assets.icon", "Иконка", "file", ""),
]
GAME = [
    ("fsgame_path", "Файл файловой системы (auto — из -fsltx)", "file", "auto"),
    ("game.executable", "Исполняемый файл игры", "file", ""),
    ("game.required_files", "Обязательные файлы (по одному на строку)", "list", []),
    ("update.enabled", "Проверять обновления мода", "bool", True),
    ("update.repo", "GitHub: владелец/репозиторий", "text", ""),
    ("update.timeout", "Таймаут проверки, секунд", "number", 6.0),
]
OPTION = [
    ("title", "Название кнопки", "text", "Новая кнопка"),
    ("key", "Уникальный ключ (можно оставить пустым)", "text", ""),
    ("description", "Описание", "text", ""),
    ("action", "Действие", "action", "run"),
    ("target", "Файл запуска (пусто — файл игры)", "file", ""),
    ("args", "Аргументы (один аргумент на строку)", "list", []),
    ("url", "Ссылка http(s)", "text", ""),
    ("path", "Открываемый путь", "dir", ""),
    ("required_files", "Обязательные файлы (по одному на строку)", "list", []),
    ("keep_open", "Оставить лаунчер открытым", "bool", False),
    ("accent", "Выделить кнопку", "bool", False),
    ("hide_if_missing", "Скрывать при отсутствии файла/папки", "bool", False),
    ("elevated", "Запуск через UAC (Windows)", "bool", False),
]


def get_value(data, key, default):
    for part in key.split("."):
        if not isinstance(data, dict) or part not in data:
            return default
        data = data[part]
    return data if data is not None else default


def put_value(data, key, value):
    parts = key.split(".")
    for part in parts[:-1]:
        if not isinstance(data.get(part), dict):
            data[part] = {}
        data = data[part]
    data[parts[-1]] = value


class Fields(QWidget):
    def __init__(self, schema, base_directory):
        super().__init__()
        self.schema, self.base_directory = schema, base_directory
        self.inputs = {}
        form = QFormLayout(self)
        form.setSpacing(12)
        for key, label, kind, _default in schema:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            if kind == "bool":
                widget = CheckField()
            elif kind in ("width", "height"):
                widget = QSpinBox()
                widget.setRange(*((340, 1100) if kind == "width" else (0, 420)))
            elif kind == "number":
                widget = QDoubleSpinBox()
                widget.setRange(1, 3600)
            elif kind in ("action", "language"):
                widget = QComboBox()
                for title, value in (
                    [
                        ("Запуск файла", "run"),
                        ("Ссылка", "url"),
                        ("Папка / файл", "folder"),
                        ("Обновления", "update"),
                    ]
                    if kind == "action"
                    else [("Русский", "ru"), ("English", "en")]
                ):
                    widget.addItem(title, value)
            elif kind == "list":
                widget = QPlainTextEdit()
                widget.setMaximumHeight(90)
                widget.setPlaceholderText("Каждая строка — отдельный элемент")
            else:
                widget = QLineEdit()
                widget.setClearButtonEnabled(True)
            widget.setToolTip(key)
            layout.addWidget(widget)
            if kind in ("file", "dir", "color"):
                browse = QPushButton("…")
                browse.setMaximumWidth(40)
                browse.clicked.connect(lambda checked=False, w=widget, k=kind: self.browse(w, k))
                layout.addWidget(browse)
            self.inputs[key] = widget
            form.addRow(label, row)
        self.load({})

    def browse(self, widget, kind):
        base = self.base_directory()
        if kind == "color":
            color = QColorDialog.getColor(parent=self)
            if color.isValid():
                widget.setText(color.name())
            return
        if kind == "dir":
            path = QFileDialog.getExistingDirectory(self, "Выберите папку", str(base))
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Выберите файл", str(base))
        if path:
            with suppress(ValueError):
                path = str(Path(path).relative_to(base))
            widget.setText(path)

    def load(self, data):
        self.original = copy.deepcopy(data)
        for key, _, kind, default in self.schema:
            if key == "keep_open":
                default = data.get("action", "run") != "run"
            value = get_value(data, key, default)
            widget = self.inputs[key]
            if kind == "bool":
                widget.setChecked(value)
            elif kind in ("width", "height", "number"):
                widget.setValue(value)
            elif kind in ("action", "language"):
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif kind == "list":
                # Accept old string syntax without changing it until the user edits.
                widget.setPlainText("\n".join(value) if isinstance(value, list) else value)
            else:
                widget.setText(value)
        self.initial = self.values()

    def values(self):
        result = {}
        for key, _, kind, _ in self.schema:
            widget = self.inputs[key]
            if kind == "bool":
                value = widget.isChecked()
            elif kind in ("width", "height", "number"):
                value = widget.value()
            elif kind in ("action", "language"):
                value = widget.currentData()
            elif kind == "list":
                value = [line for line in widget.toPlainText().splitlines() if line.strip()]
            else:
                value = widget.text()
            result[key] = value
        return result

    def data(self):
        result = copy.deepcopy(self.original)
        for key, value in self.values().items():
            action_changed = (
                key == "keep_open"
                and "keep_open" not in self.original
                and self.values().get("action") != self.initial.get("action")
            )
            if value != self.initial[key] or action_changed:
                put_value(result, key, value)
        return result


class ConfigForm(QTabWidget):
    def __init__(self, base_directory):
        super().__init__()
        self.sections = []
        for title, schema in [
            ("Основное", GENERAL),
            ("Оформление", APPEARANCE),
            ("Игра и обновления", GAME),
        ]:
            fields = Fields(schema, base_directory)
            self.sections.append(fields)
            self.addTab(self.scroll(fields), title)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(
            QLabel("Кнопки в порядке отображения в лаунчере. Выберите кнопку для настройки.")
        )
        bar = QHBoxLayout()
        layout.addLayout(bar)
        for title, callback in [
            ("Добавить", self.add_option),
            ("Дублировать", self.duplicate),
            ("Удалить", self.remove),
            ("↑", lambda: self.move(-1)),
            ("↓", lambda: self.move(1)),
        ]:
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, cb=callback: cb())
            bar.addWidget(button)
        split = QSplitter()
        self.options_list = QListWidget()
        self.options_list.setMinimumWidth(150)
        self.option_fields = Fields(OPTION, base_directory)
        split.addWidget(self.options_list)
        split.addWidget(self.scroll(self.option_fields))
        split.setStretchFactor(1, 1)
        layout.addWidget(split)
        self.addTab(panel, "Кнопки")
        self.options_list.currentRowChanged.connect(self.select)
        self.option_fields.inputs["title"].textEdited.connect(self.rename)
        self.option_fields.inputs["action"].currentIndexChanged.connect(self.action_changed)
        self.current_option = -1
        self.options = []
        self.option_ids = []

    @staticmethod
    def scroll(widget):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(widget)
        return area

    def action_changed(self):
        action = self.option_fields.inputs["action"].currentData()
        for key in ["target", "args", "elevated", "required_files"]:
            self.option_fields.inputs[key].setEnabled(action == "run")
        self.option_fields.inputs["url"].setEnabled(action == "url")
        self.option_fields.inputs["path"].setEnabled(action == "folder")

    def rename(self, text):
        item = self.options_list.currentItem()
        if item:
            item.setText(text or "(без названия)")

    def flush(self):
        if 0 <= self.current_option < len(self.options):
            self.options[self.current_option] = self.option_fields.data()

    def select(self, row):
        self.flush()
        self.current_option = row
        self.option_fields.setEnabled(row >= 0)
        if row >= 0:
            self.option_fields.load(self.options[row])
            self.action_changed()

    def refresh(self, row):
        # Rebuild the list without emitting intermediate selection changes, then
        # explicitly load the requested row. Relying on currentRowChanged here
        # can leave the editor disabled after Add/Duplicate/Remove on some Qt
        # versions when clear() and setCurrentRow() are coalesced.
        self.current_option = -1
        was_blocked = self.options_list.signalsBlocked()
        self.options_list.blockSignals(True)
        self.options_list.clear()
        self.options_list.addItems([item.get("title", "(без названия)") for item in self.options])
        self.options_list.setCurrentRow(row)
        self.options_list.blockSignals(was_blocked)
        self.select(row)

    def load(self, data):
        self.original = copy.deepcopy(data)
        for fields in self.sections:
            fields.load(data)
        self.options = copy.deepcopy(data.get("options", []))
        self.option_ids = list(range(len(self.options)))
        self.refresh(0 if self.options else -1)

    def data(self):
        self.flush()
        result = copy.deepcopy(self.original)
        for fields in self.sections:
            changed = fields.data()
            for key, value in changed.items():
                if value != self.original.get(key):
                    result[key] = value
        result["options"] = copy.deepcopy(self.options)
        return result

    def add_option(self):
        self.flush()
        self.options.append({"title": "Новая кнопка", "action": "run"})
        self.option_ids.append(None)
        self.refresh(len(self.options) - 1)

    def duplicate(self):
        self.flush()
        if self.current_option >= 0:
            item = copy.deepcopy(self.options[self.current_option])
            item.pop("key", None)
            item["title"] = item.get("title", "") + " (копия)"
            self.options.insert(self.current_option + 1, item)
            self.option_ids.insert(self.current_option + 1, None)
            self.refresh(self.current_option + 1)

    def remove(self):
        self.flush()
        if self.current_option >= 0:
            row = self.current_option
            self.options.pop(row)
            self.option_ids.pop(row)
            self.refresh(min(row, len(self.options) - 1))

    def move(self, delta):
        self.flush()
        row = self.current_option
        new = row + delta
        if row >= 0 and 0 <= new < len(self.options):
            self.options[row], self.options[new] = self.options[new], self.options[row]
            self.option_ids[row], self.option_ids[new] = self.option_ids[new], self.option_ids[row]
            self.refresh(new)
