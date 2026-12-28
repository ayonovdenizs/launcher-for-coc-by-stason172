"""Standalone authoring application. Not imported by the launcher UI."""

from __future__ import annotations

import sys
from pathlib import Path

from .config import loads_jsonc, parse_config
from .editor_document import new_document, patch_document


def create_editor():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import (
        QComboBox,
        QFileDialog,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QPlainTextEdit,
        QPushButton,
        QTabWidget,
        QVBoxLayout,
    )

    from . import AUTHOR, app_version
    from .paths import resource_path
    from .ui.config_form import ConfigForm
    from .ui.editor_style import EditorBackdrop
    from .ui.main_window import _TitleBar
    from .ui.messages import QMessageBox
    from .ui.preview import LauncherPreviewDialog
    from .ui.widgets import TitleBarButton

    class Editor(QMainWindow):
        def __init__(self):
            super().__init__()
            self.path = None
            self.preview_dialog = None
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
            self.file_label.setProperty("authorText", True)
            self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.file_label.setWordWrap(True)
            body.addWidget(self.file_label)
            self.ui_language = QComboBox()
            self.ui_language.addItem("Русский", "ru")
            self.ui_language.addItem("English", "en")
            from .i18n import language

            self.ui_language.setCurrentIndex(1 if language() == "en" else 0)
            self.ui_language.currentIndexChanged.connect(self.translate)
            body.addWidget(self.ui_language)
            bar = QHBoxLayout()
            bar.setSpacing(8)
            body.addLayout(bar)
            for title, callback in [
                ("Новый / New", self.new),
                ("Открыть / Open", self.open),
                ("Проверить / Validate", self.validate),
                ("Предпросмотр / Preview", self.open_preview),
                ("Сохранить как / Save as", self.save),
            ]:
                button = QPushButton(title)
                if callback == self.save:
                    button.setObjectName("primaryAction")
                elif callback == self.open_preview:
                    button.setObjectName("previewAction")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda checked=False, cb=callback: self.guard(cb))
                bar.addWidget(button)
            self.mode = QTabWidget()
            self.form = ConfigForm(lambda: self.path.parent if self.path else Path.cwd())
            self.mode.addTab(self.form, "Конструктор")
            self.text = QPlainTextEdit()
            self.text.setPlaceholderText("Дополнительный режим редактирования исходного JSONC")
            self.mode.addTab(self.text, "Исходный JSONC")
            self.mode.currentChanged.connect(self.switch_mode)
            self.previous_mode = 0
            body.addWidget(self.mode, 1)
            note = QLabel(
                "Настройте поля и кнопки во вкладках конструктора. Комментарии сохраняются; предыдущий файл копируется в .bak."
            )
            note.setObjectName("heroSubtitle")
            note.setWordWrap(True)
            body.addWidget(note)
            footer = QLabel(f"Launcher Config Editor  ·  {app_version()}  ·  {AUTHOR}")
            footer.setObjectName("footer")
            footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            body.addWidget(footer)
            self.new()
            self.translate()

        def translate(self):
            from .i18n import tr
            from .ui.localization import apply_language

            selected_language = self.ui_language.currentData()
            apply_language(self, selected_language)
            if self.preview_dialog is not None:
                self.preview_dialog.setWindowTitle(tr("Предпросмотр лаунчера", selected_language))

        def guard(self, callback):
            try:
                callback()
            except Exception as exc:
                QMessageBox.warning(
                    self, "Error", exc.summary() if hasattr(exc, "summary") else str(exc)
                )

        def confirm(self):
            if not hasattr(self, "source"):
                return True
            try:
                if self.data()[0] == self.saved_data and self.document() == self.saved_source:
                    return True
            except Exception:
                pass
            return (
                QMessageBox.question(
                    self, "Editor", "Отбросить несохранённые изменения? / Discard unsaved changes?"
                )
                == QMessageBox.StandardButton.Yes
            )

        def load(self, text):
            data = loads_jsonc(text)
            parse_config(
                data, path=self.path, game_dir=self.path.parent if self.path else Path.cwd()
            )
            self.form.load(data)
            self.source = text
            self.text.setPlainText(text)
            self.saved_data = data
            self.saved_source = text

        def switch_mode(self, index):
            try:
                if index == 1:
                    self.source = patch_document(
                        self.source, self.form.data(), option_order=self.form.option_ids
                    )
                    self.text.setPlainText(self.source)
                else:
                    data = loads_jsonc(self.text.toPlainText())
                    parse_config(
                        data, path=self.path, game_dir=self.path.parent if self.path else Path.cwd()
                    )
                    self.source = self.text.toPlainText()
                    self.form.load(data)
                self.previous_mode = index
            except Exception as exc:
                self.mode.blockSignals(True)
                self.mode.setCurrentIndex(self.previous_mode)
                self.mode.blockSignals(False)
                QMessageBox.warning(self, "Ошибка JSONC", str(exc))

        def document(self):
            if self.mode.currentIndex() == 1:
                return self.text.toPlainText()
            return patch_document(self.source, self.form.data(), option_order=self.form.option_ids)

        def new(self):
            if hasattr(self, "source") and not self.confirm():
                return
            self.path = None
            self.load(new_document())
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
            data = loads_jsonc(self.document())
            config = parse_config(
                data, path=self.path, game_dir=self.path.parent if self.path else Path.cwd()
            )
            return data, config

        def validate(self):
            _, config = self.data()
            QMessageBox.information(self, "Validate", "\n".join(config.warnings) or "OK")

        def open_preview(self):
            if self.preview_dialog is None:
                self.preview_dialog = LauncherPreviewDialog(
                    lambda: self.guard(self.refresh_preview), self
                )
            self.refresh_preview()
            self.preview_dialog.show()
            self.preview_dialog.raise_()
            self.preview_dialog.activateWindow()

        def refresh_preview(self):
            from .ui.preview import render_launcher_preview

            _, config = self.data()
            self.preview_dialog.set_preview(render_launcher_preview(config))

        def save(self):
            data, _ = self.data()
            path, _ = QFileDialog.getSaveFileName(
                self, "Сохранить config.launcher", str(self.path or "config.launcher")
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
            temporary.write_text(self.document(), encoding="utf-8")
            temporary.replace(target)
            self.path = target
            self.load(self.document())
            self.file_label.setText(str(target))
            QMessageBox.information(self, "Save", "OK — config.launcher.bak contains previous file")

        def closeEvent(self, event):
            if self.confirm():
                event.accept()
            else:
                event.ignore()

    return Editor()


def main():
    from PySide6.QtWidgets import QApplication

    from .ui.editor_style import stylesheet

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(stylesheet())
    window = create_editor()
    window.show()
    if "--smoke-test" in sys.argv:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(100, lambda: app.exit(1 if window.grab().isNull() else 0))
    return app.exec()
