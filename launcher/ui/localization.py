"""Launcher-owned UI labels. Mod titles/descriptions remain author-controlled."""

from PySide6.QtWidgets import QAbstractButton, QLabel

TEXTS = {
    "Выберите режим запуска": "Choose a launch mode",
    "Нет доступных кнопок — проверьте config.launcher": "No available actions — check config.launcher",
    "Свернуть": "Minimize",
    "Закрыть": "Close",
    "Инструменты / Tools": "Tools",
}


def apply_language(window, language):
    for widget in window.findChildren(QLabel) + window.findChildren(QAbstractButton):
        if not widget.property("originalText"):
            widget.setProperty("originalText", widget.text())
        original = widget.property("originalText")
        widget.setText(TEXTS.get(original, original) if language == "en" else original)
        tip = widget.toolTip()
        reverse = {value: key for key, value in TEXTS.items()}
        widget.setToolTip(TEXTS.get(tip, tip) if language == "en" else reverse.get(tip, tip))
