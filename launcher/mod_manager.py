"""Safe, local JSGME-style add-on deployment and ZIP package helpers.

Add-ons live as folders under ``<game>/MODS``. Enabling an add-on overlays its
files into the game directory; originals are backed up and restored when the
last active add-on using a path is disabled. This is intentionally not a VFS.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
import zipfile
from bisect import bisect_left
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from .config import slugify

MODS_DIRNAME = "MODS"
MANAGER_DIRNAME = ".launcher-mod-manager"
METADATA_FILENAME = "mod_data.launcher"
PACKAGE_FORMAT = "launcher-addon"
PACKAGE_SCHEMA = 1
STATE_SCHEMA = 1
MAX_METADATA_BYTES = 1024 * 1024
MAX_ARCHIVE_FILES = 50_000
MAX_ARCHIVE_BYTES = 8 * 1024**3

_RESERVED_ROOTS = {
    MODS_DIRNAME.casefold(),
    MANAGER_DIRNAME.casefold(),
    ".launcher-cache",
    "launcher-backups",
}
_RESERVED_ROOT_FILES = {
    METADATA_FILENAME.casefold(),
    "config.launcher",
    "launcher.log",
    "launcher-coc.exe",
    "launcher.exe",
    "launcher-config-editor.exe",
}
_WINDOWS_DEVICES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class AddonInfo:
    id: str
    name: str
    version: str = ""
    author: str = ""
    description: str = ""
    path: Path | None = None
    enabled: bool = False
    error: str | None = None


@dataclass(frozen=True)
class ModConflict:
    path: str
    active_mods: tuple[str, ...]
    incoming_mod: str
    structural: bool = False


@dataclass(frozen=True)
class _ModFile:
    relative: str
    source: Path
    owner: str


class AddonManager:
    """Manage installed add-ons and reversible file overlays for one game folder."""

    def __init__(self, game_dir: Path):
        self.game_dir = Path(game_dir).expanduser().resolve()
        if not self.game_dir.is_dir():
            raise OSError(f"Папка игры не найдена: {self.game_dir}")
        self.mods_dir = self.game_dir / MODS_DIRNAME
        self.state_dir = self.game_dir / MANAGER_DIRNAME
        self.state_path = self.state_dir / "state.json"

    def list_addons(self) -> list[AddonInfo]:
        """List local MODS folders, including legacy folders without metadata."""
        state = self._load_state()
        self._check_managed_directory(self.mods_dir, create=False)
        addons: list[AddonInfo] = []
        found: set[str] = set()
        if self.mods_dir.is_dir():
            for path in sorted(self.mods_dir.iterdir(), key=lambda item: item.name.casefold()):
                if path.name.startswith(".installing-"):
                    continue
                if path.is_symlink():
                    addons.append(
                        AddonInfo(path.name, path.name, error="Папка аддона является ссылкой")
                    )
                    continue
                if not path.is_dir():
                    continue
                try:
                    addon_id = _validate_addon_id(path.name)
                    metadata = _read_metadata(path / METADATA_FILENAME, required=False)
                    if metadata is not None and metadata["id"] != addon_id:
                        raise ValueError("ID в mod_data.launcher не совпадает с именем папки")
                    info = AddonInfo(
                        id=addon_id,
                        name=metadata["name"] if metadata else path.name,
                        version=metadata["version"] if metadata else "",
                        author=metadata["author"] if metadata else "",
                        description=metadata["description"] if metadata else "",
                        path=path,
                        enabled=addon_id in state["active"],
                    )
                except (OSError, ValueError) as exc:
                    info = AddonInfo(
                        id=path.name,
                        name=path.name,
                        path=path,
                        enabled=path.name in state["active"],
                        error=str(exc),
                    )
                addons.append(info)
                found.add(info.id)

        for addon_id in state["active"]:
            if addon_id not in found:
                addons.append(
                    AddonInfo(
                        id=addon_id,
                        name=f"{addon_id} (не найдена папка)",
                        enabled=True,
                        error="Активная папка аддона отсутствует в MODS",
                    )
                )
        return sorted(addons, key=lambda item: (not item.enabled, item.name.casefold()))

    def active_order(self) -> list[str]:
        """Return active add-ons in overlay order; the last one wins conflicts."""
        return list(self._load_state()["active"])

    def ensure_mods_directory(self) -> Path:
        """Create and return the safe local add-on directory."""
        self._check_managed_directory(self.mods_dir, create=True)
        return self.mods_dir

    def conflicts_for_enable(self, addon_id: str) -> list[ModConflict]:
        """Describe files that the add-on would override before enabling it."""
        addon_id = _validate_addon_id(addon_id)
        active = self._load_state()["active"]
        if addon_id in active:
            return []
        owners: dict[str, list[str]] = {}
        for active_id in active:
            for key in self._scan_mod(active_id):
                owners.setdefault(key, []).append(active_id)
        active_keys = sorted(owners)
        active_order = {active_id: index for index, active_id in enumerate(active)}
        conflicts: list[ModConflict] = []
        for key, item in sorted(self._scan_mod(addon_id).items()):
            conflicting_ids: set[str] = set()
            structural = False
            for ancestor in (*_parent_keys(key), key):
                matches = owners.get(ancestor, ())
                conflicting_ids.update(matches)
                if ancestor != key and matches:
                    structural = True
            prefix = key + "/"
            index = bisect_left(active_keys, prefix)
            while index < len(active_keys) and active_keys[index].startswith(prefix):
                conflicting_ids.update(owners[active_keys[index]])
                structural = True
                index += 1
            if conflicting_ids:
                conflicts.append(
                    ModConflict(
                        item.relative,
                        tuple(sorted(conflicting_ids, key=active_order.__getitem__)),
                        addon_id,
                        structural=structural,
                    )
                )
        return conflicts

    def enable(self, addon_id: str) -> list[ModConflict]:
        """Enable an add-on. Existing active add-ons retain their priority."""
        addon_id = _validate_addon_id(addon_id)
        state = self._load_state()
        if addon_id in state["active"]:
            return []
        conflicts = self.conflicts_for_enable(addon_id)
        self._apply_order([*state["active"], addon_id], state)
        return conflicts

    def disable(self, addon_id: str) -> None:
        """Disable an add-on and restore the next layer or original game files."""
        addon_id = _validate_addon_id(addon_id)
        state = self._load_state()
        if addon_id not in state["active"]:
            return
        active = [item for item in state["active"] if item != addon_id]
        self._apply_order(active, state)

    def remove(self, addon_id: str) -> None:
        """Permanently remove an installed, inactive add-on folder."""
        addon_id = _validate_addon_id(addon_id)
        if addon_id in self._load_state()["active"]:
            raise ValueError("Сначала отключите аддон")
        folder = self._addon_directory(addon_id)
        self._scan_mod(addon_id)  # Reject links and unsafe files before deleting anything.
        shutil.rmtree(folder)

    def install_archive(self, archive_path: Path) -> AddonInfo:
        """Safely install a ZIP created by :func:`package_addon`."""
        archive_path = Path(archive_path).expanduser().resolve()
        if not archive_path.is_file():
            raise OSError(f"ZIP-файл не найден: {archive_path}")
        self._check_managed_directory(self.mods_dir, create=True)
        staging = self.mods_dir / f".installing-{uuid.uuid4().hex}"
        staging.mkdir()
        try:
            metadata: dict[str, Any] | None = None
            seen: set[str] = set()
            file_keys: set[str] = set()
            total_size = 0
            file_count = 0
            with zipfile.ZipFile(archive_path) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_ARCHIVE_FILES:
                    raise ValueError("В архиве слишком много файлов")
                for entry in entries:
                    mode = (entry.external_attr >> 16) & 0xFFFF
                    kind = stat.S_IFMT(mode)
                    if kind == stat.S_IFLNK or kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                        raise ValueError(f"Ссылки и специальные файлы запрещены: {entry.filename}")
                    trailing_slash = entry.filename.endswith("/")
                    if trailing_slash and kind not in (0, stat.S_IFDIR):
                        raise ValueError(f"Некорректный тип файла в ZIP: {entry.filename}")
                    is_directory = trailing_slash or kind == stat.S_IFDIR
                    raw = entry.filename[:-1] if trailing_slash else entry.filename
                    relative = _validate_relative_path(raw, allow_metadata=True)
                    key = relative.casefold()
                    if key in seen:
                        raise ValueError(f"Повторяется путь в ZIP: {relative}")
                    seen.add(key)

                    is_metadata = key == METADATA_FILENAME.casefold()
                    if is_metadata and relative != METADATA_FILENAME:
                        raise ValueError(f"Имя манифеста должно быть {METADATA_FILENAME}")
                    if is_metadata and is_directory:
                        raise ValueError("mod_data.launcher должен быть файлом")
                    if is_directory and entry.file_size:
                        raise ValueError(f"У каталога в ZIP есть содержимое: {relative}")
                    if is_metadata and entry.file_size > MAX_METADATA_BYTES:
                        raise ValueError("mod_data.launcher слишком большой")
                    if not is_directory:
                        if any(parent in file_keys for parent in _parent_keys(key)):
                            raise ValueError(f"Путь внутри файла в ZIP: {relative}")
                        if any(existing.startswith(key + "/") for existing in file_keys):
                            raise ValueError(f"Файл конфликтует с каталогом в ZIP: {relative}")
                        file_keys.add(key)
                        total_size += entry.file_size
                        if total_size > MAX_ARCHIVE_BYTES:
                            raise ValueError("Распакованный ZIP слишком велик")
                        if not is_metadata:
                            file_count += 1

                    target = staging.joinpath(*PurePosixPath(relative).parts)
                    if is_directory:
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, target.open("xb") as destination:
                        shutil.copyfileobj(source, destination, length=1024 * 1024)
                    if target.stat().st_size != entry.file_size:
                        raise ValueError(f"Размер файла не совпал: {relative}")
                    if is_metadata:
                        if entry.file_size > MAX_METADATA_BYTES:
                            raise ValueError("mod_data.launcher слишком большой")
                        metadata = _read_metadata(target, required=True)

            _validate_file_tree(file_keys)
            if metadata is None:
                raise ValueError(f"В ZIP нет {METADATA_FILENAME} в корне")
            if file_count == 0:
                raise ValueError("В ZIP нет файлов аддона")
            addon_id = _validate_addon_id(metadata["id"])
            destination = self.mods_dir / addon_id
            existing = next(
                (
                    item
                    for item in self.mods_dir.iterdir()
                    if item.name.casefold() == addon_id.casefold()
                ),
                None,
            )
            if existing is not None:
                raise FileExistsError(f"Аддон уже установлен: {existing.name}")
            staging.replace(destination)
            return AddonInfo(
                id=addon_id,
                name=metadata["name"],
                version=metadata["version"],
                author=metadata["author"],
                description=metadata["description"],
                path=destination,
            )
        except Exception:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            raise

    def _apply_order(self, active: list[str], old_state: dict[str, Any]) -> None:
        if len(active) != len({addon_id.casefold() for addon_id in active}):
            raise ValueError("Список активных аддонов содержит дубликаты")
        for addon_id in active:
            _validate_addon_id(addon_id)

        winners: dict[str, _ModFile] = {}
        for addon_id in active:
            files = self._scan_mod(addon_id)
            if not files:
                raise ValueError(f"В аддоне нет файлов для установки: {addon_id}")
            winners.update(files)

        _validate_file_tree(winners)
        old_originals = old_state["originals"]
        old_deployed = old_state["deployed"]
        keys = sorted(set(old_originals) | set(winners))
        target_paths: dict[str, Path] = {}
        current_hashes: dict[str, str | None] = {}
        for key in keys:
            previous = old_originals.get(key)
            relative = previous["path"] if previous else winners[key].relative
            target = self._game_target(relative)
            target_paths[key] = target
            current_hash = (
                _file_hash(target) if target.is_file() and not target.is_symlink() else None
            )
            if target.exists() and current_hash is None:
                raise ValueError(f"Путь игры не является обычным файлом: {relative}")
            current_hashes[key] = current_hash
            if previous is not None:
                expected = old_deployed.get(key, {}).get("sha256")
                if expected is None or current_hash != expected:
                    raise ValueError(
                        f"Файл изменён вне менеджера аддонов: {relative}. "
                        "Операция отменена, чтобы не потерять изменения."
                    )

        self._check_managed_directory(self.state_dir, create=True)
        originals_dir = self.state_dir / "originals"
        self._check_child_directory(originals_dir, create=True)
        transaction_dir = self.state_dir / "transactions" / uuid.uuid4().hex
        self._check_child_directory(transaction_dir.parent, create=True)
        transaction_dir.mkdir()

        new_backup_paths: list[Path] = []
        created_directories: list[Path] = []
        old_snapshots: dict[str, Path | None] = {}
        staged: dict[str, Path | None] = {}
        new_originals: dict[str, dict[str, Any]] = {}
        new_deployed: dict[str, dict[str, str]] = {}

        try:
            # Save originals before touching the game files.
            for key in sorted(winners):
                previous = old_originals.get(key)
                if previous is not None:
                    baseline = previous
                else:
                    target = target_paths[key]
                    if current_hashes[key] is None:
                        baseline = {
                            "path": winners[key].relative,
                            "existed": False,
                            "backup": None,
                            "sha256": None,
                        }
                    else:
                        backup_rel = f"originals/{uuid.uuid4().hex}.bak"
                        backup_path = self.state_dir / PurePosixPath(backup_rel)
                        shutil.copy2(target, backup_path)
                        copied_hash = _file_hash(backup_path)
                        if copied_hash != current_hashes[key]:
                            raise ValueError(
                                f"Файл изменился во время резервирования: {winners[key].relative}"
                            )
                        new_backup_paths.append(backup_path)
                        baseline = {
                            "path": target.relative_to(self.game_dir).as_posix(),
                            "existed": True,
                            "backup": backup_rel,
                            "sha256": copied_hash,
                        }
                new_originals[key] = baseline
                new_deployed[key] = {
                    "path": baseline["path"],
                    "sha256": _file_hash(winners[key].source),
                }

            # Snapshot every current destination for rollback and stage all outputs.
            for index, key in enumerate(keys):
                target = target_paths[key]
                snapshot = None
                if current_hashes[key] is not None:
                    snapshot = transaction_dir / f"old-{index:06d}.bak"
                    shutil.copy2(target, snapshot)
                    if _file_hash(snapshot) != current_hashes[key]:
                        raise ValueError(f"Файл изменился во время резервирования: {target}")
                old_snapshots[key] = snapshot

                if key in winners:
                    source = winners[key].source
                    stage = transaction_dir / f"new-{index:06d}.tmp"
                    shutil.copy2(source, stage)
                    if _file_hash(stage) != new_deployed[key]["sha256"]:
                        raise ValueError(
                            f"Аддон изменился во время установки: {winners[key].relative}"
                        )
                    staged[key] = stage
                else:
                    baseline = old_originals[key]
                    if baseline["existed"]:
                        backup = self._backup_path(baseline)
                        if _file_hash(backup) != baseline["sha256"]:
                            raise ValueError(f"Резервная копия повреждена: {baseline['path']}")
                        stage = transaction_dir / f"new-{index:06d}.tmp"
                        shutil.copy2(backup, stage)
                        staged[key] = stage
                    else:
                        staged[key] = None

            for target in target_paths.values():
                self._ensure_target_parent(target, created_directories)

            # Recheck immediately before replacement to avoid overwriting a concurrent edit.
            for key, target in target_paths.items():
                current = (
                    _file_hash(target) if target.is_file() and not target.is_symlink() else None
                )
                if target.exists() and current is None:
                    raise ValueError(f"Путь игры изменился во время установки: {target}")
                if current != current_hashes[key]:
                    raise ValueError(f"Файл изменился во время установки: {target}")

            for key in keys:
                target = target_paths[key]
                stage = staged[key]
                if stage is None:
                    if target.exists():
                        target.unlink()
                else:
                    os.replace(stage, target)

            new_state = {
                "schema": STATE_SCHEMA,
                "active": active,
                "originals": new_originals,
                "deployed": new_deployed,
            }
            self._save_state(new_state)
        except Exception as operation_error:
            # Best-effort rollback. The state file is written only after all files apply.
            rollback_errors: list[str] = []
            for key in reversed(keys):
                target = target_paths[key]
                snapshot = old_snapshots.get(key)
                try:
                    if snapshot is None:
                        if target.is_file() and not target.is_symlink():
                            target.unlink()
                    elif snapshot.exists():
                        rollback = transaction_dir / f"rollback-{uuid.uuid4().hex}.tmp"
                        shutil.copy2(snapshot, rollback)
                        os.replace(rollback, target)
                except OSError as rollback_error:
                    rollback_errors.append(f"{target}: {rollback_error}")
            for directory in reversed(created_directories):
                with suppress(OSError):
                    directory.rmdir()
            for backup in new_backup_paths:
                backup.unlink(missing_ok=True)
            shutil.rmtree(transaction_dir, ignore_errors=True)
            if rollback_errors:
                raise OSError(
                    "Операция не завершилась, и откат прошёл не полностью: "
                    + "; ".join(rollback_errors)
                ) from operation_error
            raise

        # Remove originals no longer used only after the new state is safely saved.
        used_backups = {
            record["backup"] for record in new_originals.values() if record["backup"] is not None
        }
        for record in old_originals.values():
            backup_rel = record.get("backup")
            if backup_rel and backup_rel not in used_backups:
                with suppress(OSError):
                    self._backup_path(record).unlink(missing_ok=True)
        shutil.rmtree(transaction_dir, ignore_errors=True)

    def _scan_mod(self, addon_id: str) -> dict[str, _ModFile]:
        folder = self._addon_directory(addon_id)
        root = folder.resolve()
        found: dict[str, _ModFile] = {}
        for current, directories, filenames in os.walk(folder, followlinks=False):
            directory = Path(current)
            for child in directories:
                path = directory / child
                if path.is_symlink() or not path.resolve().is_relative_to(root):
                    raise ValueError(f"Ссылки в аддонах запрещены: {path}")
            for filename in filenames:
                source = directory / filename
                if source.is_symlink() or not source.resolve().is_relative_to(root):
                    raise ValueError(f"Ссылки в аддонах запрещены: {source}")
                if not source.is_file():
                    raise ValueError(f"Специальные файлы в аддонах запрещены: {source}")
                relative = source.relative_to(folder).as_posix()
                _validate_relative_path(relative, allow_metadata=True)
                if relative.casefold() == METADATA_FILENAME.casefold():
                    if relative != METADATA_FILENAME:
                        raise ValueError(f"Имя манифеста должно быть {METADATA_FILENAME}")
                    continue
                key = relative.casefold()
                if key in found:
                    raise ValueError(f"Повторяется путь без учёта регистра: {relative}")
                found[key] = _ModFile(relative=relative, source=source, owner=addon_id)
        _validate_file_tree(found)
        return found

    def _addon_directory(self, addon_id: str) -> Path:
        addon_id = _validate_addon_id(addon_id)
        self._check_managed_directory(self.mods_dir, create=False)
        folder = self.mods_dir / addon_id
        if folder.is_symlink() or not folder.is_dir():
            raise OSError(f"Папка аддона не найдена: {folder}")
        if not folder.resolve().is_relative_to(self.mods_dir.resolve()):
            raise ValueError("Папка аддона находится вне MODS")
        return folder

    def _game_target(self, relative: str) -> Path:
        relative = _validate_relative_path(relative)
        cursor = self.game_dir
        parts = PurePosixPath(relative).parts
        for index, part in enumerate(parts):
            if cursor.is_symlink():
                raise ValueError(f"Символические ссылки в папке игры запрещены: {cursor}")
            if cursor.exists() and not cursor.is_dir():
                raise ValueError(f"Файл мешает пути аддона: {cursor}")
            if cursor.is_dir():
                matches = [
                    item for item in cursor.iterdir() if item.name.casefold() == part.casefold()
                ]
                if len(matches) > 1:
                    raise ValueError(f"Несколько путей отличаются только регистром: {relative}")
                cursor = matches[0] if matches else cursor / part
            else:
                cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError(f"Символические ссылки в папке игры запрещены: {cursor}")
            if not cursor.resolve(strict=False).is_relative_to(self.game_dir):
                raise ValueError(f"Путь выходит из папки игры: {relative}")
            if index < len(parts) - 1 and cursor.exists() and not cursor.is_dir():
                raise ValueError(f"Файл мешает пути аддона: {cursor}")
            if index == len(parts) - 1 and cursor.exists() and cursor.is_dir():
                raise ValueError(f"Каталог мешает файлу аддона: {cursor}")
        return cursor

    def _ensure_target_parent(self, target: Path, created: list[Path]) -> None:
        missing: list[Path] = []
        cursor = target.parent
        while cursor != self.game_dir and not cursor.exists():
            missing.append(cursor)
            cursor = cursor.parent
        if cursor != self.game_dir and (cursor.is_symlink() or not cursor.is_dir()):
            raise ValueError(f"Невозможно создать каталог: {cursor}")
        for directory in reversed(missing):
            directory.mkdir()
            created.append(directory)

    def _backup_path(self, record: dict[str, Any]) -> Path:
        backup_rel = record.get("backup")
        if not isinstance(backup_rel, str):
            raise ValueError("В состоянии менеджера нет пути резервной копии")
        parts = PurePosixPath(backup_rel).parts
        if len(parts) != 2 or parts[0] != "originals" or not parts[1].endswith(".bak"):
            raise ValueError("Некорректный путь резервной копии в состоянии менеджера")
        path = self.state_dir.joinpath(*parts)
        if (
            path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(self.state_dir.resolve())
        ):
            raise OSError(f"Резервная копия не найдена: {path}")
        return path

    def _load_state(self) -> dict[str, Any]:
        self._check_managed_directory(self.state_dir, create=False)
        if self.state_path.is_symlink():
            raise ValueError("Файл состояния менеджера не может быть ссылкой")
        if not self.state_path.exists():
            return {"schema": STATE_SCHEMA, "active": [], "originals": {}, "deployed": {}}
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Не удалось прочитать состояние менеджера: {exc}") from exc
        if (
            not isinstance(payload, dict)
            or type(payload.get("schema")) is not int
            or payload["schema"] != STATE_SCHEMA
        ):
            raise ValueError("Неизвестный формат состояния менеджера аддонов")
        active = payload.get("active")
        originals = payload.get("originals")
        deployed = payload.get("deployed")
        if (
            not isinstance(active, list)
            or not isinstance(originals, dict)
            or not isinstance(deployed, dict)
        ):
            raise ValueError("Повреждено состояние менеджера аддонов")
        try:
            active = [_validate_addon_id(item) for item in active]
            if len(active) != len({item.casefold() for item in active}):
                raise ValueError("В состоянии повторяется активный аддон")
            checked_originals = {}
            checked_deployed = {}
            for key, record in originals.items():
                if not isinstance(record, dict):
                    raise ValueError("Повреждена запись резервной копии")
                relative = _validate_relative_path(record["path"])
                if key != relative.casefold() or not isinstance(record.get("existed"), bool):
                    raise ValueError("Повреждена запись резервной копии")
                backup = record.get("backup")
                digest = record.get("sha256")
                if record["existed"]:
                    if (
                        not isinstance(backup, str)
                        or not isinstance(digest, str)
                        or not _SHA256.fullmatch(digest)
                    ):
                        raise ValueError("Повреждена контрольная сумма резервной копии")
                    checked = {
                        "path": relative,
                        "existed": True,
                        "backup": backup,
                        "sha256": digest,
                    }
                    self._backup_path(checked)
                else:
                    if backup is not None or digest is not None:
                        raise ValueError("Некорректная запись отсутствовавшего файла")
                    checked = {"path": relative, "existed": False, "backup": None, "sha256": None}
                checked_originals[key] = checked
            for key, record in deployed.items():
                if not isinstance(record, dict):
                    raise ValueError("Повреждена запись установленного файла")
                relative = _validate_relative_path(record["path"])
                digest = record.get("sha256")
                if (
                    key != relative.casefold()
                    or not isinstance(digest, str)
                    or not _SHA256.fullmatch(digest)
                ):
                    raise ValueError("Повреждена запись установленного файла")
                checked_deployed[key] = {"path": relative, "sha256": digest}
            if set(checked_originals) != set(checked_deployed):
                raise ValueError("Состояние резервных копий не совпадает с установленными файлами")
        except (KeyError, TypeError, OSError) as exc:
            raise ValueError(f"Повреждено состояние менеджера аддонов: {exc}") from exc
        return {
            "schema": STATE_SCHEMA,
            "active": active,
            "originals": checked_originals,
            "deployed": checked_deployed,
        }

    def _save_state(self, state: dict[str, Any]) -> None:
        self._check_managed_directory(self.state_dir, create=True)
        temporary = self.state_dir / f"state-{uuid.uuid4().hex}.tmp"
        try:
            temporary.write_text(
                json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            os.replace(temporary, self.state_path)
        finally:
            temporary.unlink(missing_ok=True)

    def _check_managed_directory(self, path: Path, *, create: bool) -> None:
        if path.is_symlink():
            raise ValueError(f"Каталог менеджера не может быть ссылкой: {path}")
        if create:
            path.mkdir(parents=True, exist_ok=True)
        if path.exists() and (
            not path.is_dir() or not path.resolve().is_relative_to(self.game_dir)
        ):
            raise ValueError(f"Некорректный каталог: {path}")

    def _check_child_directory(self, path: Path, *, create: bool) -> None:
        if path.is_symlink():
            raise ValueError(f"Каталог менеджера не может быть ссылкой: {path}")
        if create:
            path.mkdir(parents=True, exist_ok=True)
        if path.exists() and (
            not path.is_dir() or not path.resolve().is_relative_to(self.state_dir.resolve())
        ):
            raise ValueError(f"Некорректный каталог менеджера: {path}")


def package_addon(
    source: Path,
    output: Path | None = None,
    *,
    addon_id: str | None = None,
    name: str | None = None,
    version: str | None = None,
    author: str | None = None,
    description: str | None = None,
    overwrite: bool = False,
) -> Path:
    """Create a JSGME-style ZIP with a root ``mod_data.launcher`` manifest."""
    source = Path(source).expanduser().resolve()
    if not source.is_dir():
        raise OSError(f"Папка аддона не найдена: {source}")
    metadata_path = source / METADATA_FILENAME
    existing = _read_metadata(metadata_path, required=False) if metadata_path.exists() else None
    base_name = name or (existing["name"] if existing else source.name)
    base_id = addon_id or (existing["id"] if existing else slugify(base_name, "addon"))
    metadata = _validate_metadata(
        {
            "format": PACKAGE_FORMAT,
            "schema": PACKAGE_SCHEMA,
            "id": base_id,
            "name": base_name,
            "version": version or (existing["version"] if existing else "1.0.0"),
            "author": author if author is not None else (existing["author"] if existing else ""),
            "description": description
            if description is not None
            else (existing["description"] if existing else ""),
        }
    )
    if output is None:
        safe_version = slugify(metadata["version"], "1.0.0")
        output = source.parent / f"{metadata['id']}-{safe_version}.zip"
    output = Path(output).expanduser().resolve()
    if output.is_relative_to(source):
        raise ValueError("ZIP нельзя сохранять внутри исходной папки аддона")
    if output.exists() and not overwrite:
        raise FileExistsError(f"Файл уже существует: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    files: list[tuple[str, Path]] = []
    file_keys: set[str] = set()
    for path in source.rglob("*"):
        if path.is_symlink() or not path.resolve().is_relative_to(source):
            raise ValueError(f"Ссылки в аддонах запрещены: {path}")
        if not path.is_file():
            continue
        relative = path.relative_to(source).as_posix()
        _validate_relative_path(relative, allow_metadata=True)
        key = relative.casefold()
        if key == METADATA_FILENAME.casefold():
            if relative != METADATA_FILENAME:
                raise ValueError(f"Имя манифеста должно быть {METADATA_FILENAME}")
            continue
        if key in file_keys:
            raise ValueError(f"Повторяется путь без учёта регистра: {relative}")
        file_keys.add(key)
        files.append((relative, path))
    _validate_file_tree(file_keys)
    if not files:
        raise ValueError("В папке нет файлов аддона")

    temporary = output.with_name(f".{output.name}.{uuid.uuid4().hex}.tmp")
    manifest = json.dumps(metadata, ensure_ascii=False, indent=2) + "\n"
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            archive.writestr(METADATA_FILENAME, manifest)
            for relative, path in sorted(files, key=lambda item: item[0].casefold()):
                archive.write(path, relative)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def _validate_addon_id(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("ID аддона должен быть строкой")
    addon_id = value.strip()
    invalid = '<>:"/\\|?*'
    if (
        not addon_id
        or addon_id != value
        or addon_id in {".", ".."}
        or len(addon_id) > 120
        or addon_id[-1:] in {".", " "}
        or any(ord(char) < 32 or char in invalid for char in addon_id)
        or addon_id.split(".", 1)[0].casefold() in _WINDOWS_DEVICES
        or addon_id.casefold().startswith(".installing-")
    ):
        raise ValueError(f"Некорректный ID/имя папки аддона: {value!r}")
    return addon_id


def _validate_relative_path(value: Any, *, allow_metadata: bool = False) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ValueError(f"Некорректный путь аддона: {value!r}")
    if value.startswith("/") or ":" in value:
        raise ValueError(f"Абсолютный путь в аддоне запрещён: {value}")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Путь выходит за папку игры: {value}")
    lowered = [part.casefold() for part in parts]
    if lowered[0] in _RESERVED_ROOTS:
        raise ValueError(f"Аддон не может менять служебную папку: {parts[0]}")
    if (
        len(parts) == 1
        and lowered[0] in _RESERVED_ROOT_FILES
        and not (allow_metadata and lowered[0] == METADATA_FILENAME.casefold())
    ):
        raise ValueError(f"Аддон не может менять файл лаунчера: {parts[0]}")
    if any(part[-1:] in {".", " "} for part in parts):
        raise ValueError(f"Недопустимое имя файла в аддоне: {value}")
    if any(part.split(".", 1)[0] in _WINDOWS_DEVICES for part in lowered):
        raise ValueError(f"Недопустимое системное имя файла в аддоне: {value}")
    return "/".join(parts)


def _parent_keys(key: str) -> list[str]:
    parts = key.split("/")
    return ["/".join(parts[:index]) for index in range(1, len(parts))]


def _validate_file_tree(files: dict[str, Any] | set[str]) -> None:
    """Reject a file that would also need to be a directory for another path."""
    keys = set(files if isinstance(files, set) else files.keys())
    for key in sorted(keys):
        for ancestor in _parent_keys(key):
            if ancestor not in keys:
                continue
            path = files[key].relative if isinstance(files, dict) else key
            parent = files[ancestor].relative if isinstance(files, dict) else ancestor
            raise ValueError(f"Файл «{parent}» конфликтует с каталогом для пути «{path}»")


def _read_metadata(path: Path, *, required: bool) -> dict[str, Any] | None:
    if not path.exists():
        if required:
            raise ValueError(f"Нет {METADATA_FILENAME}")
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Некорректный файл метаданных: {path}")
    if path.stat().st_size > MAX_METADATA_BYTES:
        raise ValueError(f"{METADATA_FILENAME} слишком большой")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Не удалось прочитать {METADATA_FILENAME}: {exc}") from exc
    return _validate_metadata(payload)


def _validate_metadata(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Метаданные аддона должны быть JSON-объектом")
    if (
        payload.get("format") != PACKAGE_FORMAT
        or type(payload.get("schema")) is not int
        or payload["schema"] != PACKAGE_SCHEMA
    ):
        raise ValueError("Неизвестный формат mod_data.launcher")
    addon_id = _validate_addon_id(payload.get("id"))

    def field(name: str, *, required: bool = False, maximum: int = 2000) -> str:
        value = payload.get(name, "")
        if not isinstance(value, str):
            raise ValueError(f"Поле {name} в mod_data.launcher должно быть строкой")
        value = value.strip()
        if required and not value:
            raise ValueError(f"В mod_data.launcher не заполнено поле {name}")
        if len(value) > maximum:
            raise ValueError(f"Поле {name} в mod_data.launcher слишком длинное")
        return value

    return {
        "format": PACKAGE_FORMAT,
        "schema": PACKAGE_SCHEMA,
        "id": addon_id,
        "name": field("name", required=True, maximum=200),
        "version": field("version", maximum=100) or "1.0.0",
        "author": field("author", maximum=200),
        "description": field("description", maximum=4000),
    }


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
