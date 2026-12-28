"""Maintenance dialog, independent from the separately shipped config editor."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import AUTHOR, REPO_URL, app_version
from ..fsgame import filesystem_file, resolve_game_folder
from ..i18n import tr
from ..maintenance import backup_saves, cleanup, diagnostics, restore_saves, stamp, tail_log
from ..paths import find_asset
from ..self_update import cached_release, download_verified, schedule_replace
from ..updates import is_newer
from .editor_style import EditorBackdrop, stylesheet
from .messages import QMessageBox
from .widgets import TitleBarButton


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
        self.resize(820, 680)
        self.setMinimumSize(680, 560)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(stylesheet() + "QDialog#toolsWindow {background:transparent;}")
        self.setObjectName("toolsWindow")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = EditorBackdrop()
        asset = find_asset(config.assets.background, config.game_dir, "background.jpg")
        if asset:
            from PySide6.QtGui import QPixmap

            panel.backdrop = QPixmap(str(asset))
        outer.addWidget(panel)
        self.layout = QVBoxLayout(panel)
        self.layout.setContentsMargins(22, 12, 22, 18)
        self.layout.setSpacing(12)
        # Reuse the launcher drag strip and custom title buttons.
        from .main_window import _TitleBar

        titlebar = _TitleBar(self)
        titlebar.layout().addWidget(QLabel("LAUNCHER  /  TOOLS"))
        titlebar.layout().addStretch()
        close = TitleBarButton("close")
        close.clicked.connect(self.close)
        titlebar.layout().addWidget(close)
        self.layout.addWidget(titlebar)
        heading = QLabel("Инструменты / Tools")
        heading.setObjectName("heroTitle")
        self.layout.addWidget(heading)
        subtitle = QLabel("Логи, диагностика и обслуживание сборки / Game maintenance")
        subtitle.setObjectName("heroSubtitle")
        self.layout.addWidget(subtitle)
        self.language = QComboBox()
        self.language.addItems(["Русский", "English"])
        self.language.setCurrentIndex(
            1 if os.environ.get("COC_LANGUAGE", config.language) == "en" else 0
        )
        self.layout.addWidget(self.language)
        self.controls = []
        actions = QWidget()
        grid = QGridLayout(actions)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.layout.addWidget(actions)
        for ru, en, callback in [
            ("Обновить лог движка", "Refresh engine log", self.logs),
            ("Диагностика", "Diagnostics", self.report),
            ("Резервная копия сохранений", "Back up saves", self.backup),
            ("Восстановить сохранения", "Restore saves", self.restore),
            ("Очистить кэш загрузок", "Clean download cache", self.clean),
            ("Обновить сам лаунчер", "Update launcher itself", self.update_launcher),
            ("Упаковать ZIP аддона", "Package add-on ZIP", self.package_addon),
            ("О программе", "About", self.about),
        ]:
            button = QPushButton()
            button.clicked.connect(lambda checked=False, cb=callback: self.guarded(cb))
            button.setMinimumHeight(42)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            grid.addWidget(button, len(self.controls) // 2, len(self.controls) % 2)
            self.controls.append((button, ru, en))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText(
            "Здесь появится лог или результат операции / Operation output"
        )
        self.layout.addWidget(self.output, 1)
        footer = QLabel(f"Launcher CoC {app_version()}  ·  {AUTHOR}")
        footer.setObjectName("footer")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout.addWidget(footer)
        self.language.currentIndexChanged.connect(self.translate)
        self.translate()

    def translate(self):
        from .localization import apply_language

        apply_language(self, "en" if self.language.currentIndex() else "ru")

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

        self.output.setPlainText(tr("Выполняется… / Working…"))
        self.task = Task(callback, self)
        self.task.completed.connect(
            done or (lambda result: self.output.setPlainText(tr(str(result))))
        )
        self.task.failed.connect(lambda message: self.output.setPlainText(tr(message)))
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
        return resolve_game_folder(
            self.config.saves_path,
            self.config.game_dir,
            "saves",
            filename=filesystem_file(self.config),
        )

    @property
    def backups(self):
        return self.config.game_dir / "launcher-backups"

    def logs(self):
        directory = resolve_game_folder(
            self.config.logs_path,
            self.config.game_dir,
            "logs",
            filename=filesystem_file(self.config),
        )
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

    def package_addon(self):
        from .mod_manager import AddonPackageDialog

        dialog = AddonPackageDialog(self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        values = dialog.package_values.copy() if dialog.package_values else None
        dialog.deleteLater()
        if not accepted or not values:
            return
        from ..mod_manager import package_addon

        self.work(
            lambda: package_addon(**values),
            self.package_created,
        )

    def package_created(self, path):
        self.output.setPlainText(str(path))
        QMessageBox.information(self, "Аддон упакован / Add-on packaged", str(path))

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
            self.output.setPlainText(tr("Нет новой версии / No new version"))
            return
        try:
            schedule_replace(path)
        except Exception as exc:
            self.output.setPlainText(tr(str(exc)))
            return
        from PySide6.QtWidgets import QApplication

        QApplication.instance().quit()
