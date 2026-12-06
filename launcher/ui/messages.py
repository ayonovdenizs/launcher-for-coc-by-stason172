"""Localized standard dialogs. Error details and paths stay available."""

from PySide6.QtWidgets import QMessageBox as QtMessageBox

from ..i18n import tr


class QMessageBox(QtMessageBox):
    def setWindowTitle(self, text):
        super().setWindowTitle(tr(text))

    def setText(self, text):
        super().setText(tr(text))

    def setInformativeText(self, text):
        super().setInformativeText(tr(text))

    def setDetailedText(self, text):
        super().setDetailedText(tr(text))

    def addButton(self, button, *args):
        return super().addButton(tr(button) if isinstance(button, str) else button, *args)

    @staticmethod
    def warning(parent, title, text, *args, **kwargs):
        return QtMessageBox.warning(parent, tr(title), tr(text), *args, **kwargs)

    @staticmethod
    def critical(parent, title, text, *args, **kwargs):
        return QtMessageBox.critical(parent, tr(title), tr(text), *args, **kwargs)

    @staticmethod
    def information(parent, title, text, *args, **kwargs):
        return QtMessageBox.information(parent, tr(title), tr(text), *args, **kwargs)

    @staticmethod
    def question(parent, title, text, *args, **kwargs):
        return QtMessageBox.question(parent, tr(title), tr(text), *args, **kwargs)

    @staticmethod
    def about(parent, title, text):
        return QtMessageBox.about(parent, tr(title), tr(text))
