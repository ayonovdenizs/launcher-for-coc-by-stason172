"""Фоновая проверка обновлений, чтобы не подвешивать интерфейс."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QThread, Signal

from ..updates import DEFAULT_REPO, ReleaseInfo

LOGGER = logging.getLogger(__name__)


class UpdateChecker(QThread):
    """Спрашивает у GitHub последний релиз в отдельном потоке.

    Ошибки сети наружу не выходят: поток просто ничего не сообщает.
    """

    release_found = Signal(object)

    def __init__(
        self,
        current_version: str,
        parent=None,
        *,
        repo: str | None = None,
        timeout: float = 6.0,
        checker: Callable[[str], ReleaseInfo | None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._current_version = current_version
        self._repo = repo or DEFAULT_REPO
        self._timeout = timeout
        self._checker = checker or self._default_checker

    def _default_checker(self, version: str) -> ReleaseInfo | None:
        from pathlib import Path

        from ..self_update import cached_release
        from ..updates import is_newer

        directory = getattr(self.parent(), "game_dir", Path.home())
        release = cached_release(
            directory / ".launcher-cache" / "releases.json", self._repo, self._timeout
        )
        return release if release and is_newer(release.version, version) else None

    def run(self) -> None:
        try:
            release = self._checker(self._current_version)
        except Exception:  # pragma: no cover - страховка от любых сбоев сети
            LOGGER.exception("Проверка обновлений не удалась")
            return
        if release is not None:
            self.release_found.emit(release)
