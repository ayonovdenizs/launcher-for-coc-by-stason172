"""Maintenance dialog, independent from the separately shipped config editor."""

import sys
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import AUTHOR, REPO_URL, app_version
from ..config import expand_path
from ..maintenance import backup_saves, cleanup, diagnostics, restore_saves, stamp, tail_log
from ..self_update import cached_release, download_verified, schedule_replace
from ..updates import is_newer


class Task(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, callback, parent):
        super().__init__(parent)
        self.callback = callback

    def run(self):
        try:
            self.completed.emit(self.callback())
        except Exception as exc:
            self.failed.emit(str(exc))


class ToolsDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.task = None
        self.setWindowTitle("Инструменты / Tools")
        self.resize(720, 520)
        self.setStyleSheet(
            "QDialog {background:#171b21} QPushButton,QComboBox,QPlainTextEdit {background:#272e38;padding:6px}"
        )
        self.layout = QVBoxLayout(self)
        self.language = QComboBox()
        self.language.addItems(["Русский", "English"])
        self.language.setCurrentIndex(1 if config.language == "en" else 0)
        self.layout.addWidget(self.language)
        self.controls = []
        for ru, en, callback in [
            ("Обновить лог движка", "Refresh engine log", self.logs),
            ("Диагностика", "Diagnostics", self.report),
            ("Резервная копия сохранений", "Back up saves", self.backup),
            ("Восстановить сохранения", "Restore saves", self.restore),
            ("Очистить кэш загрузок", "Clean download cache", self.clean),
            ("Обновить сам лаунчер", "Update launcher itself", self.update_launcher),
            ("О программе", "About", self.about),
        ]:
            button = QPushButton()
            button.clicked.connect(lambda checked=False, cb=callback: self.guarded(cb))
            self.layout.addWidget(button)
            self.controls.append((button, ru, en))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.layout.addWidget(self.output)
        self.language.currentIndexChanged.connect(self.translate)
        self.translate()

    def translate(self):
        from .localization import apply_language

        if self.parent():
            apply_language(self.parent(), "en" if self.language.currentIndex() else "ru")
        for button, ru, en in self.controls:
            button.setText(en if self.language.currentIndex() else ru)

    def guarded(self, callback):
        try:
            callback()
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка / Error", str(exc))

    def work(self, callback, done=None):
        if self.task and self.task.isRunning():
            return
        for button, _, _ in self.controls:
            button.setEnabled(False)
        self.output.setPlainText("Выполняется… / Working…")
        self.task = Task(callback, self)
        self.task.completed.connect(done or (lambda result: self.output.setPlainText(str(result))))
        self.task.failed.connect(lambda message: self.output.setPlainText(message))
        self.task.finished.connect(self.enable_controls)
        self.task.start()

    def enable_controls(self):
        for button, _, _ in self.controls:
            button.setEnabled(True)

    def reject(self):
        if self.task and self.task.isRunning():
            return
        super().reject()

    def closeEvent(self, event):
        if self.task and self.task.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)

    @property
    def saves(self):
        return expand_path(self.config.saves_path, self.config.game_dir)

    @property
    def backups(self):
        return self.config.game_dir / "launcher-backups"

    def logs(self):
        directory = expand_path(self.config.logs_path, self.config.game_dir)
        files = list(directory.glob("*.log"))
        if not files:
            raise OSError(f"Логи не найдены / No logs: {directory}")
        path = max(files, key=lambda p: p.stat().st_mtime)
        self.output.setPlainText(str(path) + "\n\n" + tail_log(path))
        self.output.verticalScrollBar().setValue(self.output.verticalScrollBar().maximum())

    def report(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Diagnostics", str(self.config.game_dir / f"diagnostics-{stamp()}.json"), "*.json"
        )
        if path:
            self.output.setPlainText(
                str(diagnostics(self.config, Path(path)))
                + "\nПроверьте отчёт перед отправкой / Review before sharing"
            )

    def backup(self):
        self.work(lambda: backup_saves(self.saves, self.backups))

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore saves", str(self.backups), "*.zip")
        if (
            path
            and QMessageBox.question(
                self,
                "Restore",
                "Закройте игру. Совпадающие файлы будут перезаписаны. Сначала будет создана копия текущих сохранений.\nClose game. Overwrite matching saves after safety backup?",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.work(
                lambda: restore_saves(Path(path), self.saves, self.backups) or "Готово / Done"
            )

    def clean(self):
        if (
            QMessageBox.question(
                self,
                "Cleanup",
                "Удалить только кэш проверки и незавершённые загрузки?\nDelete update cache and partial downloads only?",
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.output.setPlainText(str(cleanup(self.config.game_dir)))

    def about(self):
        QMessageBox.about(self, "About", f"Launcher CoC {app_version()}\n{AUTHOR}\nMIT\n{REPO_URL}")

    def update_launcher(self):
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            raise ValueError("Только Windows exe / Windows exe only")
        if (
            QMessageBox.question(
                self,
                "Update launcher",
                "Скачать проверенное обновление лаунчера из официального репозитория и перезапустить?\nDownload verified launcher update and restart?",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return

        def install():
            cache = self.config.game_dir / ".launcher-cache"
            release = cached_release(cache / "launcher-release.json")
            if not release or not is_newer(release.version, app_version()):
                return None
            return download_verified(release, cache, Path(sys.executable).name)

        self.work(install, self.downloaded)

    def downloaded(self, path):
        if path is None:
            self.output.setPlainText("Нет новой версии / No new version")
            return
        try:
            schedule_replace(path)
        except Exception as exc:
            self.output.setPlainText(str(exc))
            return
        from PySide6.QtWidgets import QApplication

        QApplication.instance().quit()
