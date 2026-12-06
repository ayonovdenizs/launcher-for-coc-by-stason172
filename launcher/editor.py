"""Standalone authoring application. Not imported by the launcher UI."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .config import example_config_text, loads_jsonc, parse_config


def main():
    from PySide6.QtWidgets import (
        QApplication,
        QComboBox,
        QFileDialog,
        QFormLayout,
        QHBoxLayout,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    class Editor(QMainWindow):
        def __init__(self):
            super().__init__()
            self.path = None
            self.setWindowTitle("Launcher Config Editor — отдельное приложение")
            self.resize(900, 740)
            panel = QWidget()
            self.setCentralWidget(panel)
            layout = QVBoxLayout(panel)
            bar = QHBoxLayout()
            layout.addLayout(bar)
            for title, callback in [
                ("Новый / New", self.new),
                ("Открыть / Open", self.open),
                ("Проверить / Validate", self.validate),
                ("Сохранить как / Save as", self.save),
            ]:
                button = QPushButton(title)
                button.clicked.connect(lambda checked=False, cb=callback: self.guard(cb))
                bar.addWidget(button)
            form = QFormLayout()
            layout.addLayout(form)
            self.fields = {}
            for key in ["name", "saves_path", "logs_path"]:
                field = QLineEdit()
                self.fields[key] = field
                form.addRow(key, field)
            self.language = QComboBox()
            self.language.addItems(["ru", "en"])
            form.addRow("language", self.language)
            self.text = QPlainTextEdit()
            self.text.setPlaceholderText("JSONC: options, game, assets, update…")
            layout.addWidget(self.text)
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
            QMessageBox.information(self, "Save", "OK — config.launcher.bak contains previous file")

        def closeEvent(self, event):
            if self.confirm():
                event.accept()
            else:
                event.ignore()

    app = QApplication(sys.argv)
    window = Editor()
    window.show()
    return app.exec()
