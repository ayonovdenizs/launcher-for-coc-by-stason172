"""Standalone authoring application. Not imported by the launcher UI."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .config import example_config_text, loads_jsonc, parse_config


def main():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import (
        QApplication,
        QComboBox,
        QFileDialog,
        QFormLayout,
        QFrame,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QVBoxLayout,
    )

    from . import app_version
    from .paths import resource_path
    from .ui.editor_style import EditorBackdrop, stylesheet
    from .ui.main_window import _TitleBar
    from .ui.widgets import TitleBarButton

    class Editor(QMainWindow):
        def __init__(self):
            super().__init__()
            self.path = None
            self.setWindowTitle("Launcher Config Editor — отдельное приложение")
            self.resize(960, 820)
            self.setMinimumSize(760, 680)
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setWindowIcon(QIcon(str(resource_path("assets", "icon.ico"))))
            panel = EditorBackdrop()
            self.setCentralWidget(panel)
            layout = QVBoxLayout(panel)
            layout.setContentsMargins(0, 0, 0, 12)
            layout.setSpacing(12)
            titlebar = _TitleBar(self)
            titlebar.layout().addWidget(QLabel("LAUNCHER  /  CONFIG EDITOR"))
            titlebar.layout().addStretch()
            minimize = TitleBarButton("minimize")
            minimize.clicked.connect(self.showMinimized)
            close = TitleBarButton("close")
            close.clicked.connect(self.close)
            titlebar.layout().addWidget(minimize)
            titlebar.layout().addWidget(close)
            layout.addWidget(titlebar)

            body = QVBoxLayout()
            body.setContentsMargins(24, 0, 24, 0)
            body.setSpacing(12)
            layout.addLayout(body)
            kicker = QLabel("ИНСТРУМЕНТЫ АВТОРА СБОРКИ")
            kicker.setObjectName("heroKicker")
            body.addWidget(kicker)
            heading = QLabel("Редактор конфигурации")
            heading.setObjectName("heroTitle")
            body.addWidget(heading)
            subtitle = QLabel("Настройте свой лаунчер — без изменения исходного кода.")
            subtitle.setObjectName("heroSubtitle")
            body.addWidget(subtitle)
            self.file_label = QLabel("Новый config.launcher")
            self.file_label.setObjectName("status")
            self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.file_label.setWordWrap(True)
            body.addWidget(self.file_label)
            bar = QHBoxLayout()
            bar.setSpacing(8)
            body.addLayout(bar)
            for title, callback in [
                ("Новый / New", self.new),
                ("Открыть / Open", self.open),
                ("Проверить / Validate", self.validate),
                ("Сохранить как / Save as", self.save),
            ]:
                button = QPushButton(title)
                if callback == self.save:
                    button.setObjectName("primaryAction")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda checked=False, cb=callback: self.guard(cb))
                bar.addWidget(button)
            card = QFrame()
            card.setObjectName("editorCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 14, 16, 16)
            section = QLabel("ОСНОВНЫЕ ПАРАМЕТРЫ")
            section.setObjectName("sectionTitle")
            card_layout.addWidget(section)
            form = QFormLayout()
            form.setSpacing(10)
            card_layout.addLayout(form)
            body.addWidget(card)
            self.fields = {}
            for key in ["name", "saves_path", "logs_path"]:
                field = QLineEdit()
                self.fields[key] = field
                labels = {
                    "name": "Название лаунчера",
                    "saves_path": "Папка сохранений",
                    "logs_path": "Папка логов",
                }
                field.setToolTip(key)
                field.setClearButtonEnabled(True)
                form.addRow(labels[key], field)
            self.language = QComboBox()
            self.language.addItems(["ru", "en"])
            form.addRow("Язык интерфейса", self.language)
            section = QLabel("ДОПОЛНИТЕЛЬНЫЕ ПАРАМЕТРЫ  /  JSONC")
            section.setObjectName("sectionTitle")
            body.addWidget(section)
            self.text = QPlainTextEdit()
            self.text.setPlaceholderText("JSONC: options, game, assets, update…")
            body.addWidget(self.text, 1)
            note = QLabel(
                "Перед сохранением конфиг проверяется. Комментарии не сохраняются; предыдущий файл копируется в .bak."
            )
            note.setObjectName("heroSubtitle")
            note.setWordWrap(True)
            body.addWidget(note)
            footer = QLabel(f"Launcher Config Editor  ·  {app_version()}  ·  stason172")
            footer.setObjectName("footer")
            footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            body.addWidget(footer)
            self.new()

        def guard(self, callback):
            try:
                callback()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

        def confirm(self):
            return (
                QMessageBox.question(
                    self, "Editor", "Отбросить несохранённые изменения? / Discard unsaved changes?"
                )
                == QMessageBox.StandardButton.Yes
            )

        def load(self, text):
            data = loads_jsonc(text)
            for key, field in self.fields.items():
                field.setText(
                    data.get(
                        key,
                        {"saves_path": "_appdata_/savedgames", "logs_path": "_appdata_/logs"}.get(
                            key, "Лаунчер"
                        ),
                    )
                )
            self.language.setCurrentText(data.get("language", "ru"))
            for key in [*self.fields, "language"]:
                data.pop(key, None)
            self.text.setPlainText(json.dumps(data, ensure_ascii=False, indent=2))

        def new(self):
            if self.text.toPlainText() and not self.confirm():
                return
            self.path = None
            self.load(example_config_text())
            self.file_label.setText("Новый config.launcher")

        def open(self):
            if not self.confirm():
                return
            path, _ = QFileDialog.getOpenFileName(
                self, "Open", "", "Launcher config (config.launcher);;All (*)"
            )
            if path:
                text = Path(path).read_text(encoding="utf-8-sig")
                self.load(text)
                self.path = Path(path)
                self.file_label.setText(str(self.path))

        def data(self):
            data = loads_jsonc(self.text.toPlainText())
            data.update({key: field.text() for key, field in self.fields.items()})
            data["language"] = self.language.currentText()
            config = parse_config(
                data, path=self.path, game_dir=self.path.parent if self.path else Path.cwd()
            )
            return data, config

        def validate(self):
            _, config = self.data()
            QMessageBox.information(self, "Validate", "\n".join(config.warnings) or "OK")

        def save(self):
            data, _ = self.data()
            path, _ = QFileDialog.getSaveFileName(
                self, "Save (comments are not preserved)", str(self.path or "config.launcher")
            )
            if not path:
                return
            target = Path(path)
            # Validate relative to the selected destination as well.
            parse_config(data, path=target, game_dir=target.parent)
            if target.exists():
                import shutil

                shutil.copy2(target, target.with_name(target.name + ".bak"))
            temporary = target.with_name(target.name + ".tmp")
            temporary.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            temporary.replace(target)
            self.path = target
            self.file_label.setText(str(target))
            QMessageBox.information(self, "Save", "OK — config.launcher.bak contains previous file")

        def closeEvent(self, event):
            if self.confirm():
                event.accept()
            else:
                event.ignore()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(stylesheet())
    window = Editor()
    window.show()
    return app.exec()
