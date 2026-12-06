"""Apply the UI catalog to widgets; never rewrite user-authored values."""

from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTabWidget,
)

from ..i18n import set_language, tr


def apply_language(window, language):
    set_language(language)
    widgets = [
        window,
        *window.findChildren(QLabel),
        *window.findChildren(QAbstractButton),
        *window.findChildren(QComboBox),
        *window.findChildren(QTabWidget),
        *window.findChildren(QLineEdit),
        *window.findChildren(QPlainTextEdit),
    ]
    for widget in widgets:
        if widget.property("authorText"):
            continue
        # Native input contents are configuration data, not UI labels.
        if isinstance(widget, (QLabel, QAbstractButton)) and not hasattr(widget, "option"):
            text = widget.text()
            previous = widget.property("i18nLast")
            original = widget.property("i18nSource")
            if original is None or text != previous:
                original = text
                widget.setProperty("i18nSource", original)
            result = tr(original, language)
            widget.setText(result)
            widget.setProperty("i18nLast", result)
        if isinstance(widget, QTabWidget):
            for i in range(widget.count()):
                page = widget.widget(i)
                original = page.property("i18nTab") or widget.tabText(i)
                page.setProperty("i18nTab", original)
                widget.setTabText(i, tr(original, language))
        if isinstance(widget, QComboBox):
            for i in range(widget.count()):
                original = widget.itemData(i, 257) or widget.itemText(i)
                widget.setItemData(i, original, 257)
                widget.setItemText(i, tr(original, language))
        if isinstance(widget, (QLineEdit, QPlainTextEdit)):
            original = widget.property("i18nPlaceholder") or widget.placeholderText()
            widget.setProperty("i18nPlaceholder", original)
            widget.setPlaceholderText(tr(original, language))
        tip = widget.property("i18nTip") or widget.toolTip()
        widget.setProperty("i18nTip", tip)
        widget.setToolTip(tr(tip, language))
