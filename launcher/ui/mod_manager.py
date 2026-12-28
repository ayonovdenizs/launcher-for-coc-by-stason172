"""Beta UI for local add-on deployment and ZIP package authoring."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import slugify
from ..i18n import language, tr
from ..mod_manager import AddonInfo, AddonManager
from .editor_style import EditorBackdrop, stylesheet
from .localization import apply_language
from .messages import QMessageBox
from .widgets import TitleBarButton


class _FileTask(QThread):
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


class AddonManagerDialog(QDialog):
    """Install and toggle JSGME-style add-ons in the game's real file tree."""

    def __init__(self, game_dir: Path, parent=None):
        super().__init__(parent)
        self.manager = AddonManager(game_dir)
        self._addons: list[AddonInfo] = []
        self.task: _FileTask | None = None
        self.setWindowTitle(tr("Менеджер аддонов · BETA", language()))
        self.resize(900, 720)
        self.setMinimumSize(740, 580)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(stylesheet() + "QDialog#addonManagerWindow {background: transparent;}")
        self.setObjectName("addonManagerWindow")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = EditorBackdrop()
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 12, 22, 18)
        layout.setSpacing(10)

        from .main_window import _TitleBar

        titlebar = _TitleBar(self)
        titlebar.layout().addWidget(QLabel("LAUNCHER  /  ADD-ONS"))
        titlebar.layout().addStretch()
        close = TitleBarButton("close")
        close.clicked.connect(self.close)
        titlebar.layout().addWidget(close)
        layout.addWidget(titlebar)

        heading = QLabel("Менеджер аддонов · BETA")
        heading.setObjectName("heroTitle")
        layout.addWidget(heading)
        subtitle = QLabel(
            "Установка ZIP и включение файлов непосредственно в папку игры. "
            "Это не виртуальная файловая система."
        )
        subtitle.setObjectName("heroSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        beta_note = QLabel(
            "БЕТА · Перед изменениями закройте игру и сделайте резервную копию. "
            "При конфликте верхним становится последний включённый аддон."
        )
        beta_note.setObjectName("status")
        beta_note.setWordWrap(True)
        layout.addWidget(beta_note)

        top_actions = QHBoxLayout()
        self.install_button = QPushButton("Установить из ZIP / Install ZIP")
        self.install_button.setObjectName("installAddonButton")
        self.install_button.clicked.connect(self.install_archive)
        top_actions.addWidget(self.install_button)
        self.open_mods_button = QPushButton("Открыть MODS / Open MODS")
        self.open_mods_button.clicked.connect(self.open_mods_directory)
        top_actions.addWidget(self.open_mods_button)
        self.refresh_button = QPushButton("Обновить список / Refresh list")
        self.refresh_button.clicked.connect(lambda checked=False: self.refresh())
        top_actions.addWidget(self.refresh_button)
        layout.addLayout(top_actions)

        self.table = QTableWidget(0, 5)
        self.table.setObjectName("addonTable")
        self.table.setHorizontalHeaderLabels(
            [
                tr("Состояние", language()),
                tr("Аддон", language()),
                tr("Версия", language()),
                tr("Автор", language()),
                tr("ID", language()),
            ]
        )
        self.table.setColumnHidden(4, True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(100)
        self.details.setPlaceholderText("Выберите аддон, чтобы увидеть описание / Select an add-on")
        layout.addWidget(self.details)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.enable_button = QPushButton("Включить / Enable")
        self.enable_button.setObjectName("primaryAction")
        self.enable_button.clicked.connect(self.enable_selected)
        actions.addWidget(self.enable_button)
        self.disable_button = QPushButton("Отключить / Disable")
        self.disable_button.clicked.connect(self.disable_selected)
        actions.addWidget(self.disable_button)
        self.remove_button = QPushButton("Удалить / Remove")
        self.remove_button.clicked.connect(self.remove_selected)
        actions.addWidget(self.remove_button)
        layout.addLayout(actions)

        footer = QLabel(str(self.manager.game_dir))
        footer.setObjectName("footer")
        footer.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        footer.setWordWrap(True)
        layout.addWidget(footer)

        apply_language(self, language())
        self.refresh()

    def refresh(self, selected_id: str | None = None) -> None:
        if selected_id is None:
            selected_id = self.selected_id()
        try:
            self._addons = self.manager.list_addons()
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка / Error", str(exc))
            self._addons = []

        self.table.blockSignals(True)
        self.table.setRowCount(len(self._addons))
        selected_row = -1
        for row, addon in enumerate(self._addons):
            state = tr("Включён" if addon.enabled else "Выключен", language())
            values = (state, addon.name, addon.version, addon.author, addon.id)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, addon.id)
                if addon.error:
                    item.setToolTip(addon.error)
                self.table.setItem(row, column, item)
            if addon.error:
                for column in range(4):
                    self.table.item(row, column).setToolTip(addon.error)
            if addon.id == selected_id:
                selected_row = row

        if selected_row >= 0:
            self.table.selectRow(selected_row)
        elif self._addons:
            self.table.selectRow(0)
        self.table.blockSignals(False)
        self._selection_changed()

    def _start_operation(self, callback, selected_id=None, success=None) -> None:
        if self.task is not None and self.task.isRunning():
            return
        self._set_busy(True)
        self.details.setPlainText(tr("Выполняется… / Working…", language()))
        task = _FileTask(callback, self)
        task.completed.connect(
            lambda result, addon_id=selected_id, on_success=success: self._operation_completed(
                result, addon_id, on_success
            )
        )
        task.failed.connect(
            lambda message, addon_id=selected_id: self._operation_failed(message, addon_id)
        )
        task.finished.connect(self._operation_finished)
        task.finished.connect(task.deleteLater)
        self.task = task
        task.start()

    def _set_busy(self, busy: bool) -> None:
        for widget in (self.install_button, self.open_mods_button, self.refresh_button, self.table):
            widget.setEnabled(not busy)
        if busy:
            self.enable_button.setEnabled(False)
            self.disable_button.setEnabled(False)
            self.remove_button.setEnabled(False)
        else:
            self._selection_changed()

    def _operation_completed(self, result, selected_id, success) -> None:
        if success is not None:
            success(result)
        else:
            self.refresh(selected_id)

    def _operation_failed(self, message: str, selected_id) -> None:
        QMessageBox.warning(self, "Ошибка / Error", message)
        self.refresh(selected_id)

    def _operation_finished(self) -> None:
        self.task = None
        self._set_busy(False)

    def selected_id(self) -> str | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _selected_addon(self) -> AddonInfo | None:
        addon_id = self.selected_id()
        return next((addon for addon in self._addons if addon.id == addon_id), None)

    def _selection_changed(self) -> None:
        addon = self._selected_addon()
        if addon is None:
            self.details.clear()
            self.enable_button.setEnabled(False)
            self.disable_button.setEnabled(False)
            self.remove_button.setEnabled(False)
            return
        text = f"{addon.name}  ·  {addon.id}"
        if addon.version:
            text += f"  ·  {addon.version}"
        if addon.author:
            text += f"\n{addon.author}"
        if addon.description:
            text += f"\n\n{addon.description}"
        if addon.error:
            text += f"\n\n{tr('Ошибка / Error', language())}: {addon.error}"
        usable = addon.error is None
        can_enable = usable and not addon.enabled
        if can_enable:
            try:
                conflicts = self.manager.conflicts_for_enable(addon.id)
                if conflicts:
                    text += f"\n\n{tr('Конфликты файлов / File conflicts:', language())}"
                    for conflict in conflicts[:12]:
                        owners = ", ".join(conflict.active_mods)
                        marker = (
                            tr(" · несовместимый путь", language()) if conflict.structural else ""
                        )
                        text += f"\n• {conflict.path} ← {owners}{marker}"
                    if len(conflicts) > 12:
                        text += f"\n…и ещё {len(conflicts) - 12}"
                    if any(conflict.structural for conflict in conflicts):
                        text += f"\n{tr('Пути конфликтуют как файл и каталог; сначала отключите несовместимый аддон.', language())}"
                        can_enable = False
            except Exception as exc:
                text += f"\n\n{tr('Не удалось проверить конфликты / Cannot check conflicts', language())}: {exc}"
                can_enable = False
        self.details.setPlainText(text)
        self.enable_button.setEnabled(can_enable)
        self.disable_button.setEnabled(usable and addon.enabled)
        self.remove_button.setEnabled(usable and not addon.enabled)

    def install_archive(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Выберите ZIP аддона / Select add-on ZIP", language()),
            str(self.manager.game_dir),
            "ZIP archives (*.zip)",
        )
        if not path:
            return
        self._start_operation(
            lambda: self.manager.install_archive(Path(path)),
            success=self._installed,
        )

    def _installed(self, addon: AddonInfo) -> None:
        self.refresh(addon.id)
        QMessageBox.information(
            self,
            "Готово / Done",
            f"{addon.name}\n{addon.id}\n\n"
            "Аддон установлен и пока выключен. Проверьте состав перед включением.",
        )

    def open_mods_directory(self) -> None:
        try:
            path = self.manager.ensure_mods_directory()
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка / Error", str(exc))
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, "Ошибка / Error", f"Не удалось открыть папку: {path}")

    def enable_selected(self) -> None:
        addon = self._selected_addon()
        if addon is None or addon.error:
            return
        try:
            conflicts = self.manager.conflicts_for_enable(addon.id)
            structural = [conflict for conflict in conflicts if conflict.structural]
            if structural:
                details = "\n".join(
                    f"• {conflict.path} — {', '.join(conflict.active_mods)}"
                    for conflict in structural[:30]
                )
                QMessageBox.warning(
                    self,
                    "Несовместимый конфликт / Incompatible conflict",
                    "Одновременно включить эти аддоны нельзя: путь одного из них является "
                    "файлом, а другому нужен каталог с таким именем. Отключите указанный "
                    "аддон и повторите попытку.\n\n"
                    f"{details}",
                )
                return
            if conflicts:
                lines = [
                    f"• {conflict.path} ← {', '.join(conflict.active_mods)}"
                    for conflict in conflicts[:30]
                ]
                if len(conflicts) > 30:
                    lines.append(f"…и ещё {len(conflicts) - 30}")
                answer = QMessageBox.question(
                    self,
                    "Конфликты аддонов / Add-on conflicts",
                    "Эти файлы будут заменены выбранным аддоном. При его отключении "
                    "предыдущий слой восстановится. Продолжить?\n\n" + "\n".join(lines),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка / Error", str(exc))
            self.refresh(addon.id)
            return
        self._start_operation(lambda: self.manager.enable(addon.id), addon.id)

    def disable_selected(self) -> None:
        addon = self._selected_addon()
        if addon is None or addon.error:
            return
        answer = QMessageBox.question(
            self,
            "Отключить аддон / Disable add-on",
            "Отключить выбранный аддон и восстановить предыдущие файлы? "
            "Если файлы игры изменялись вне менеджера, операция будет остановлена.\n\n"
            f"{addon.name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._start_operation(lambda: self.manager.disable(addon.id), addon.id)

    def remove_selected(self) -> None:
        addon = self._selected_addon()
        if addon is None or addon.error or addon.enabled:
            return
        answer = QMessageBox.question(
            self,
            "Удалить аддон / Remove add-on",
            f"Безвозвратно удалить папку установленного аддона?\n\n{addon.name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._start_operation(lambda: self.manager.remove(addon.id))

    def reject(self) -> None:
        if self.task is not None and self.task.isRunning():
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self.task is not None and self.task.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)


class AddonPackageDialog(QDialog):
    """Collect manifest fields and paths for a ZIP with a root manifest."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.package_values: dict[str, object] | None = None
        self.setWindowTitle(tr("Упаковщик аддона · BETA", language()))
        self.resize(760, 680)
        self.setMinimumSize(640, 580)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(stylesheet() + "QDialog#addonPackageWindow {background: transparent;}")
        self.setObjectName("addonPackageWindow")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = EditorBackdrop()
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 12, 22, 18)
        layout.setSpacing(10)

        from .main_window import _TitleBar

        titlebar = _TitleBar(self)
        titlebar.layout().addWidget(QLabel("LAUNCHER  /  ADD-ON PACKAGER"))
        titlebar.layout().addStretch()
        close = TitleBarButton("close")
        close.clicked.connect(self.reject)
        titlebar.layout().addWidget(close)
        layout.addWidget(titlebar)

        heading = QLabel("Упаковщик аддона · BETA")
        heading.setObjectName("heroTitle")
        layout.addWidget(heading)
        note = QLabel(
            "Выберите папку, где файлы уже расположены относительно корня игры. "
            "В ZIP автоматически добавится mod_data.launcher в корень."
        )
        note.setObjectName("heroSubtitle")
        note.setWordWrap(True)
        layout.addWidget(note)

        form = QFormLayout()
        form.setSpacing(10)
        layout.addLayout(form, 1)

        self.source_input = QLineEdit()
        self.source_input.setReadOnly(True)
        source_row = QWidget()
        source_layout = QHBoxLayout(source_row)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_layout.addWidget(self.source_input)
        source_browse = QPushButton("Выбрать папку / Choose folder")
        source_browse.clicked.connect(self.choose_source)
        source_layout.addWidget(source_browse)
        form.addRow("Папка исходников / Source folder", source_row)

        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText("my-addon")
        form.addRow("ID аддона / Add-on ID", self.id_input)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Название аддона / Add-on name")
        form.addRow("Название / Name", self.name_input)
        self.version_input = QLineEdit("1.0.0")
        form.addRow("Версия / Version", self.version_input)
        self.author_input = QLineEdit()
        form.addRow("Автор / Author", self.author_input)
        self.description_input = QPlainTextEdit()
        self.description_input.setMaximumHeight(100)
        self.description_input.setPlaceholderText("Краткое описание / Short description")
        form.addRow("Описание / Description", self.description_input)

        self.output_input = QLineEdit()
        output_row = QWidget()
        output_layout = QHBoxLayout(output_row)
        output_layout.setContentsMargins(0, 0, 0, 0)
        output_layout.addWidget(self.output_input)
        output_browse = QPushButton("Сохранить как / Save as")
        output_browse.clicked.connect(self.choose_output)
        output_layout.addWidget(output_browse)
        form.addRow("ZIP-файл / ZIP file", output_row)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена / Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.create_button = QPushButton("Создать ZIP / Create ZIP")
        self.create_button.setObjectName("primaryAction")
        self.create_button.clicked.connect(self._submit)
        buttons.addWidget(self.create_button)
        layout.addLayout(buttons)

        apply_language(self, language())

    def choose_source(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, tr("Выберите папку / Select folder", language()), ""
        )
        if not path:
            return
        source = Path(path)
        self.source_input.setText(str(source))
        if not self.name_input.text().strip():
            self.name_input.setText(source.name)
        if not self.id_input.text().strip():
            self.id_input.setText(slugify(self.name_input.text(), "addon"))
        if not self.output_input.text().strip():
            self.output_input.setText(str(source.parent / f"{self.id_input.text()}-1.0.0.zip"))

    def choose_output(self) -> None:
        source = Path(self.source_input.text()) if self.source_input.text() else Path.cwd()
        addon_id = self.id_input.text().strip() or slugify(self.name_input.text(), "addon")
        version = self.version_input.text().strip() or "1.0.0"
        safe_version = slugify(version, "1.0.0")
        default = self.output_input.text().strip() or str(
            source.parent / f"{addon_id}-{safe_version}.zip"
        )
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Сохранить ZIP аддона / Save add-on ZIP", language()),
            default,
            "ZIP archives (*.zip)",
        )
        if path:
            if not path.casefold().endswith(".zip"):
                path += ".zip"
            self.output_input.setText(path)

    def _submit(self) -> None:
        source_text = self.source_input.text().strip()
        if not source_text:
            QMessageBox.warning(self, "Ошибка / Error", "Выберите существующую папку аддона.")
            return
        source = Path(source_text)
        if not source.is_dir():
            QMessageBox.warning(self, "Ошибка / Error", "Выберите существующую папку аддона.")
            return
        name = self.name_input.text().strip() or source.name
        if not name:
            QMessageBox.warning(self, "Ошибка / Error", "Укажите название аддона.")
            return
        output_text = self.output_input.text().strip()
        output = Path(output_text) if output_text else None
        if output is not None and output.exists():
            answer = QMessageBox.question(
                self,
                "Файл уже существует / File exists",
                f"Перезаписать файл?\n{output}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.package_values = {
            "source": source,
            "output": output,
            "addon_id": self.id_input.text().strip() or None,
            "name": name,
            "version": self.version_input.text().strip() or None,
            "author": self.author_input.text().strip(),
            "description": self.description_input.toPlainText().strip(),
            "overwrite": output is not None and output.exists(),
        }
        self.accept()
