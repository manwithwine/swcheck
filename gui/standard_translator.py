"""Use Qt's bundled Russian strings for standard dialog buttons."""
from PySide6.QtCore import QLibraryInfo, QTranslator

from classes.i18n import get_language


class _StandardTranslator(QTranslator):
    def translate(self, context, sourceText, disambiguation=None, n=-1):
        if get_language() == "ru":
            return super().translate(context, sourceText, disambiguation, n)
        return None


def install_standard_translator(app):
    translator = _StandardTranslator(app)
    if translator.load("qtbase_ru", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
        app.standard_translator = translator
