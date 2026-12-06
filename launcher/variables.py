"""Explicit substitutions only: unknown braces stay untouched, never shell evaluation."""

from datetime import date
from pathlib import Path

from . import app_version


def expand_variables(value: str, game_dir: Path) -> str:
    values = {
        "game_dir": str(game_dir.resolve()),
        "date": date.today().isoformat(),
        "version": app_version(),
    }
    for key, replacement in values.items():
        value = value.replace("{" + key + "}", replacement)
    return value
