"""Qt adapter for the shared EN/SR catalogs and live text bindings."""
from collections.abc import Iterable
from PySide6.QtWidgets import QApplication
from app.i18n import Message, STRINGS, joined, translate
from app.ui.qt.localization import current_language, language_manager

SR = STRINGS['sr_Latn']


class QtMessage(Message):
    """Use compiled Qt catalogs, retaining the shared non-Qt fallback/grammar."""

    @staticmethod
    def _translate(key: str, args: tuple[object, ...], language: str) -> str:
        return translate(key, args, language,
                         lookup=language_manager().lookup if QApplication.instance() else None)


def tr(key: str, *args: object) -> Message:
    return QtMessage(key, args, current_language())


def join_text(parts: Iterable[str], separator: str = '\n') -> Message:
    return joined(parts, current_language(), separator)


def error_text(detail: str) -> Message:
    key = detail.removeprefix('SafetyError: ').split(':', 1)[0]
    return tr(key if key in STRINGS['en'] else 'error')


def rejection_key(detail: str) -> str:
    key = detail.removeprefix('SafetyError: ')
    if key in ('multiframe_review_required.independent_images',
               'multiframe_review_required.invalid_structure', 'mpf_inspection_limit'):
        return key
    return ''


def scan_error_text(row: str) -> str:
    # Split at the final diagnostic marker so colons in paths stay literal.
    _, marker, reason = row.rpartition(': SafetyError: ')
    if marker and (key := rejection_key(reason)):
        return join_text((row, tr(key)), ' | ')
    return row
