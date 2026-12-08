"""Launcher visual language for the standalone editor."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from ..paths import resource_path
from . import theme


class EditorBackdrop(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.backdrop = QPixmap(str(resource_path("assets", "background.jpg")))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, theme.WINDOW_RADIUS, theme.WINDOW_RADIUS)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), theme.c("#0a0c10"))
        if not self.backdrop.isNull():
            scaled = self.backdrop.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(
                (self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2, scaled
            )
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, theme.c("#080a0d", 180))
        gradient.setColorAt(0.45, theme.c("#080a0d", 228))
        gradient.setColorAt(1, theme.c("#05070a", 245))
        painter.fillPath(path, QBrush(gradient))
        painter.setClipping(False)
        painter.setPen(theme.c("#ffffff", 26))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


def stylesheet():
    return (
        theme.stylesheet()
        + f"""
QMainWindow {{ background: transparent; }}
QDialog, QMessageBox {{ background: #15181e; }}
QFrame#editorCard {{
    background: rgba(21, 24, 30, 220);
    border: 1px solid rgba(255,255,255,30); border-radius: 10px;
}}
QLabel#sectionTitle {{ color: {theme.ACCENT_LIGHT}; font-size: 11px; font-weight: 700; }}
QLineEdit, QComboBox, QPlainTextEdit {{
    background: #10131a; color: {theme.TEXT};
    border: 1px solid #363b44; border-radius: 6px;
    padding: 8px; selection-background-color: {theme.ACCENT_DARK};
}}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {theme.ACCENT_LIGHT}; }}
QPlainTextEdit {{ font-family: "Cascadia Code", "Consolas", monospace; font-size: 12px; }}
QTabWidget::pane {{ background: rgba(16,19,26,210); border: 1px solid #363b44; border-radius: 8px; padding: 10px; }}
QTabBar::tab {{ background: #20252d; color: {theme.TEXT_MUTED}; padding: 10px 14px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {theme.ACCENT_LIGHT}; border-bottom-color: {theme.ACCENT_LIGHT}; background: #15181e; }}
QTabBar::tab:hover {{ color: {theme.TEXT}; background: #2b313c; }}
QListWidget {{ background: #10131a; border: 1px solid #363b44; border-radius: 6px; padding: 4px; }}
QListWidget::item {{ padding: 10px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {theme.ACCENT_DARK}; color: #fff7ea; }}
QSplitter::handle {{ background: #363b44; width: 2px; }}
/* Чекбоксы рисуются классом CheckField: системный индикатор в тёмной теме
   оказывается белым на белом. Здесь — только общая типографика и отступы. */
QCheckBox {{ spacing: 8px; color: {theme.TEXT}; }}
QCheckBox::indicator {{ width: 0px; height: 0px; border: none; background: transparent; }}
QCheckBox:disabled {{ color: {theme.TEXT_DIM}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: #15181e; color: {theme.TEXT}; selection-background-color: {theme.ACCENT_DARK}; }}
QPushButton {{
    background: #20252d; border: 1px solid #424750; border-radius: 7px;
    padding: 10px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: #2b313c; border-color: {theme.ACCENT_LIGHT}; }}
QPushButton:focus {{ border-color: {theme.ACCENT_LIGHT}; }}
QPushButton:pressed {{ background: #10131a; }}
QPushButton#primaryAction {{ background: {theme.ACCENT_DARK}; border-color: {theme.ACCENT}; color: #fff7ea; }}
QPushButton#primaryAction:hover {{ background: {theme.ACCENT}; }}
"""
    )
