"""Safe, static preview of a launcher configuration for the authoring editor."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from ..config import LauncherConfig
from ..i18n import language, set_language, tr
from . import theme
from .editor_style import stylesheet as editor_stylesheet
from .localization import apply_language
from .main_window import LauncherWindow


class LauncherPreviewDialog(QDialog):
    """Show a rendered launcher window without allowing actions to run."""

    def __init__(self, refresh_callback, parent=None):
        super().__init__(parent)
        self.setStyleSheet(editor_stylesheet())
        self.setWindowTitle(tr("Предпросмотр лаунчера", language()))
        self.setModal(False)
        self.resize(560, 720)
        self.setMinimumSize(380, 320)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.note = QLabel(
            "Показаны текущие настройки, включая несохранённые. Кнопки лаунчера не запускают действия."
        )
        self.note.setWordWrap(True)
        self.note.setObjectName("heroSubtitle")
        layout.addWidget(self.note)

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background: transparent;")
        self.image_scroll = QScrollArea()
        self.image_scroll.setWidget(self.image_label)
        self.image_scroll.setWidgetResizable(False)
        self.image_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.image_scroll, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.refresh_button = QPushButton("Обновить предпросмотр / Refresh preview")
        self.refresh_button.clicked.connect(lambda checked=False: refresh_callback())
        actions.addWidget(self.refresh_button)
        self.close_button = QPushButton("Закрыть / Close")
        self.close_button.clicked.connect(self.close)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)

        self._source_pixmap = QPixmap()
        apply_language(self, language())

    def set_preview(self, pixmap: QPixmap) -> None:
        """Display the full render, scaling it down only when the screen requires it."""
        self._source_pixmap = QPixmap(pixmap)
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry().size() if screen is not None else QSize(1280, 900)
        max_image = QSize(max(280, available.width() - 100), max(200, available.height() - 210))
        if (
            self._source_pixmap.width() > max_image.width()
            or self._source_pixmap.height() > max_image.height()
        ):
            shown = self._source_pixmap.scaled(
                max_image,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        else:
            shown = QPixmap(self._source_pixmap)
        self.image_label.setPixmap(shown)
        self.image_label.setFixedSize(shown.size())

        max_window = QSize(max(320, available.width() - 40), max(280, available.height() - 40))
        self.setMaximumSize(max_window)
        self.setMinimumSize(min(380, max_window.width()), min(320, max_window.height()))
        width = min(max_window.width(), max(380, shown.width() + 48))
        height = min(max_window.height(), max(320, shown.height() + 150))
        self.resize(width, height)


def render_launcher_preview(config: LauncherConfig) -> QPixmap:
    """Render the real launcher UI off-screen, restoring editor globals afterward."""
    app = QApplication.instance()
    if app is None:
        raise RuntimeError("QApplication is required to render a launcher preview")

    previous_accent = theme.ACCENT
    previous_language = language()
    window = None
    try:
        theme.set_accent(config.accent)
        window = LauncherWindow(config, preview=True)
        # The editor uses an additional authoring stylesheet. Give the preview
        # the same base palette as a regular launcher instead.
        window.setStyleSheet(theme.stylesheet())
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        window.show()
        app.processEvents()
        pixmap = window.grab()
        if pixmap.isNull():
            raise RuntimeError("Не удалось отрисовать предпросмотр лаунчера")
        return pixmap
    finally:
        try:
            if window is not None:
                window.close()
                window.deleteLater()
                app.processEvents()
        finally:
            theme.set_accent(previous_accent)
            set_language(previous_language)
