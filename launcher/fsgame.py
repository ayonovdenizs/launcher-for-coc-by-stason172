"""Read X-Ray filesystem aliases without executing or modifying fsgame.ltx."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

LOGGER = logging.getLogger(__name__)
ALIAS = re.compile(r"^\$[a-z0-9_]+\$$", re.I)


def read_aliases(path: Path) -> dict[str, tuple[str, str]]:
    with path.open("rb") as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("fsgame.ltx is too large")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1251")
    result = {}
    for line in text.splitlines():
        line = line.split(";", 1)[0].strip()
        if not line or line.startswith("//") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().lower()
        parts = [part.strip() for part in value.split("|")]
        if not ALIAS.fullmatch(name) or len(parts) < 3:
            continue
        # recurse, notify, root, add, optional filter/description columns
        if parts[0].lower() not in ("true", "false") or parts[1].lower() not in ("true", "false"):
            continue
        result[name] = (parts[2], parts[3] if len(parts) > 3 else "")
    return result


def resolve_alias(game_dir: Path, alias: str, *, filename: str = "fsgame.ltx") -> Path:
    aliases = read_aliases(game_dir / filename)
    root = game_dir.resolve()

    def literal(value):
        return Path(value.strip().strip('"').replace("\\", os.sep))

    def resolve(name, seen):
        name = name.lower()
        if name == "$fs_root$":
            return root
        if name in seen or len(seen) > 32:
            raise ValueError(f"Cyclic fsgame alias: {name}")
        if name not in aliases:
            raise ValueError(f"Unknown fsgame alias: {name}")
        base, suffix = aliases[name]
        if ALIAS.fullmatch(base):
            directory = resolve(base, seen | {name})
        else:
            path = literal(base)
            directory = path if path.is_absolute() else root / path
        return directory / literal(suffix) if suffix else directory

    return resolve(alias, set()).resolve()


def resolve_game_folder(
    value: str, game_dir: Path, kind: str, *, filename: str | Path = "fsgame.ltx"
) -> Path:
    from .config import expand_path

    if value and value.lower() != "auto":
        if ALIAS.fullmatch(value):
            return resolve_alias(game_dir, value, filename=filename)
        return expand_path(value, game_dir)
    alias, subfolder = {"saves": ("$game_saves$", "savedgames"), "logs": ("$logs$", "logs")}[kind]
    for candidate in (alias, "$app_data_root$"):
        try:
            directory = resolve_alias(game_dir, candidate, filename=filename)
            return directory / subfolder if candidate == "$app_data_root$" else directory
        except (OSError, ValueError, UnicodeError) as exc:
            LOGGER.debug("Cannot resolve %s from fsgame.ltx: %s", candidate, exc)
    return game_dir / "_appdata_" / subfolder


def filesystem_file(config) -> Path:
    """Explicit config wins; otherwise use a unique -fsltx from launch options."""
    from .config import expand_path

    explicit = getattr(config, "fsgame_path", "auto")
    if explicit and explicit != "auto":
        return expand_path(explicit, config.game_dir)
    candidates = set()
    for option in config.options:
        if not option.is_run:
            continue
        args = option.args
        for index, argument in enumerate(args):
            if argument.lower() == "-fsltx":
                if index + 1 >= len(args) or not args[index + 1].strip():
                    raise ValueError("-fsltx: укажите файл в аргументах запуска")
                candidates.add(args[index + 1])
            elif argument.lower().startswith("-fsltx="):
                candidates.add(argument.split("=", 1)[1])
    if len(candidates) > 1:
        raise ValueError("Несколько -fsltx: выберите файл явно в fsgame_path")
    return expand_path(next(iter(candidates), "fsgame.ltx"), config.game_dir)
