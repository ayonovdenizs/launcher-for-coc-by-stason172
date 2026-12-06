"""Safe, Qt-independent maintenance operations. No automatic deletion of game files."""

from __future__ import annotations

import json
import platform
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from . import app_version


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def tail_log(path: Path, limit: int = 256 * 1024) -> str:
    with path.open("rb") as stream:
        stream.seek(0, 2)
        stream.seek(max(0, stream.tell() - limit))
        data = stream.read(limit)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1251", errors="replace")


def require_space(directory: Path, size: int) -> None:
    if shutil.disk_usage(directory).free < size + 16 * 1024 * 1024:
        raise OSError("Недостаточно свободного места / Not enough disk space")


def backup_saves(source: Path, destination: Path) -> Path:
    source, destination = source.resolve(), destination.resolve()
    if not source.is_dir():
        raise OSError(f"Папка сохранений не найдена: {source}")
    if destination == source or source in destination.parents:
        raise ValueError("Backup directory must be outside saves")
    destination.mkdir(parents=True, exist_ok=True)
    files = [p for p in source.rglob("*") if p.is_file() and not p.is_symlink()]
    require_space(destination, sum(p.stat().st_size for p in files))
    archive = destination / f"saves-{stamp()}.zip"
    try:
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as out:
            for path in files:
                if source not in path.resolve().parents:
                    raise ValueError("Save path escapes source")
                out.write(path, path.relative_to(source))
    except Exception:
        archive.unlink(missing_ok=True)
        raise
    return archive


def restore_saves(archive: Path, target: Path, backups: Path) -> None:
    """Validate first; make a safety backup before overwriting. Never delete saves."""
    target = target.resolve()
    with zipfile.ZipFile(archive) as src:
        members = src.infolist()
        total = 0
        for item in members:
            name = item.filename
            path = target / name
            if (
                "\\" in name
                or ":" in name
                or target not in path.resolve().parents
                or (item.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError(f"Unsafe archive entry: {name}")
            total += item.file_size
        target.parent.mkdir(parents=True, exist_ok=True)
        require_space(target.parent, total)
        if src.testzip() is not None:
            raise ValueError("Damaged archive")
        if target.exists():
            backup_saves(target, backups)
        target.mkdir(parents=True, exist_ok=True)
        src.extractall(target)


def diagnostics(config, output: Path) -> Path:
    from .fsgame import filesystem_file, resolve_game_folder
    from .runner import missing_required_files

    report = {
        "launcher": app_version(),
        "platform": platform.platform(),
        "python": sys.version,
        "game_dir": str(config.game_dir),
        "config": str(config.path),
        "saves_path": str(
            resolve_game_folder(
                config.saves_path, config.game_dir, "saves", filename=filesystem_file(config)
            )
        ),
        "logs_path": str(
            resolve_game_folder(
                config.logs_path, config.game_dir, "logs", filename=filesystem_file(config)
            )
        ),
        "warnings": config.warnings,
        "free_bytes": shutil.disk_usage(config.game_dir).free,
        "missing_files": missing_required_files(config.game_dir, config.game.required_files),
        "note": "No environment variables, proxy credentials or save contents included.",
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def cleanup(game_dir: Path) -> int:
    """Only our downloaded .part files and update cache, not logs/saves/game data."""
    directory = game_dir / ".launcher-cache"
    count = 0
    if directory.is_symlink():
        raise ValueError("Cache is a symlink")
    if directory.is_dir():
        for path in directory.iterdir():
            if path.is_file() and (path.suffix == ".part" or path.name == "releases.json"):
                path.unlink()
                count += 1
    return count
