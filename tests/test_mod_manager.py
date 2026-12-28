"""Functional and safety tests for the beta JSGME-style add-on manager."""

from __future__ import annotations

import json
import stat
import zipfile
from pathlib import Path

import pytest

from launcher.mod_manager import (
    METADATA_FILENAME,
    PACKAGE_FORMAT,
    PACKAGE_SCHEMA,
    AddonManager,
    package_addon,
)


def write_addon(game_dir: Path, addon_id: str, files: dict[str, str]) -> Path:
    folder = game_dir / "MODS" / addon_id
    for relative, content in files.items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return folder


def manifest(*, addon_id: str = "test-addon", name: str = "Test Add-on") -> str:
    return json.dumps(
        {
            "format": PACKAGE_FORMAT,
            "schema": PACKAGE_SCHEMA,
            "id": addon_id,
            "name": name,
            "version": "1.2.3",
            "author": "Tester",
            "description": "A test package",
        }
    )


def make_zip(path: Path, entries: list[tuple[str, str]]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(METADATA_FILENAME, manifest())
        for filename, content in entries:
            archive.writestr(filename, content)
    return path


def test_package_writes_root_manifest_and_installs(tmp_path: Path) -> None:
    source = tmp_path / "Cool Add-on"
    (source / "gamedata" / "configs").mkdir(parents=True)
    (source / "gamedata" / "configs" / "test.ltx").write_text("patch", encoding="utf-8")
    output = tmp_path / "cool-addon.zip"

    result = package_addon(
        source,
        output,
        addon_id="cool-addon",
        name="Cool Add-on",
        version="2.0",
        author="Author",
        description="A useful patch",
    )

    with zipfile.ZipFile(result) as archive:
        assert archive.namelist()[0] == METADATA_FILENAME
        metadata = json.loads(archive.read(METADATA_FILENAME))
        assert metadata == {
            "format": PACKAGE_FORMAT,
            "schema": PACKAGE_SCHEMA,
            "id": "cool-addon",
            "name": "Cool Add-on",
            "version": "2.0",
            "author": "Author",
            "description": "A useful patch",
        }
        assert archive.read("gamedata/configs/test.ltx") == b"patch"

    game_dir = tmp_path / "game"
    game_dir.mkdir()
    info = AddonManager(game_dir).install_archive(result)
    assert (game_dir / "MODS" / "cool-addon" / "gamedata/configs/test.ltx").read_text(
        encoding="utf-8"
    ) == "patch"
    assert info.name == "Cool Add-on"
    assert info.version == "2.0"
    assert info.author == "Author"


def test_enable_disable_restores_original_game_file(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    (game_dir / "gamedata").mkdir(parents=True)
    target = game_dir / "gamedata" / "config.ltx"
    target.write_text("vanilla", encoding="utf-8")
    write_addon(game_dir, "patch", {"gamedata/config.ltx": "modified"})
    manager = AddonManager(game_dir)

    assert manager.enable("patch") == []
    assert target.read_text(encoding="utf-8") == "modified"
    assert manager.active_order() == ["patch"]
    assert manager.list_addons()[0].enabled

    manager.disable("patch")
    assert target.read_text(encoding="utf-8") == "vanilla"
    assert manager.active_order() == []


def test_disabling_removes_files_that_did_not_exist_before(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    write_addon(game_dir, "patch", {"gamedata/new/file.ltx": "added"})
    manager = AddonManager(game_dir)

    manager.enable("patch")
    installed = game_dir / "gamedata" / "new" / "file.ltx"
    assert installed.read_text(encoding="utf-8") == "added"

    manager.disable("patch")
    assert not installed.exists()
    assert list(installed.parent.iterdir()) == []
    assert (game_dir / "gamedata").is_dir()


def test_conflicts_are_reported_and_layers_restore_in_reverse(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    target = game_dir / "gamedata" / "shared.ltx"
    target.parent.mkdir(parents=True)
    target.write_text("vanilla", encoding="utf-8")
    write_addon(game_dir, "first", {"gamedata/shared.ltx": "first"})
    write_addon(game_dir, "second", {"gamedata/shared.ltx": "second"})
    manager = AddonManager(game_dir)

    assert manager.enable("first") == []
    conflicts = manager.conflicts_for_enable("second")
    assert len(conflicts) == 1
    assert conflicts[0].path == "gamedata/shared.ltx"
    assert conflicts[0].active_mods == ("first",)
    assert conflicts[0].incoming_mod == "second"
    assert not conflicts[0].structural

    assert manager.enable("second") == conflicts
    assert target.read_text(encoding="utf-8") == "second"
    assert manager.active_order() == ["first", "second"]
    manager.disable("second")
    assert target.read_text(encoding="utf-8") == "first"
    manager.disable("first")
    assert target.read_text(encoding="utf-8") == "vanilla"


def test_failed_state_save_rolls_back_deployed_files(tmp_path: Path, monkeypatch) -> None:
    game_dir = tmp_path / "game"
    target = game_dir / "gamedata" / "shared.ltx"
    target.parent.mkdir(parents=True)
    target.write_text("original", encoding="utf-8")
    write_addon(game_dir, "patch", {"gamedata/shared.ltx": "patched"})
    manager = AddonManager(game_dir)

    def fail_save(_state):
        raise OSError("simulated state write error")

    monkeypatch.setattr(manager, "_save_state", fail_save)
    with pytest.raises(OSError, match="simulated state write error"):
        manager.enable("patch")

    assert target.read_text(encoding="utf-8") == "original"
    assert not manager.state_path.exists()


def test_external_file_changes_are_not_overwritten_on_disable(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    write_addon(game_dir, "patch", {"gamedata/shared.ltx": "modded"})
    manager = AddonManager(game_dir)
    manager.enable("patch")
    target = game_dir / "gamedata" / "shared.ltx"
    target.write_text("external change", encoding="utf-8")

    with pytest.raises(ValueError, match="изменён вне менеджера"):
        manager.disable("patch")

    assert target.read_text(encoding="utf-8") == "external change"
    assert manager.active_order() == ["patch"]


def test_file_directory_conflicts_are_blocked_before_writes(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    write_addon(game_dir, "file-mod", {"gamedata/shared": "file"})
    write_addon(game_dir, "directory-mod", {"gamedata/shared/child.ltx": "child"})
    manager = AddonManager(game_dir)
    manager.enable("file-mod")

    conflicts = manager.conflicts_for_enable("directory-mod")
    assert len(conflicts) == 1
    assert conflicts[0].structural
    with pytest.raises(ValueError, match="конфликтует с каталогом"):
        manager.enable("directory-mod")

    assert (game_dir / "gamedata" / "shared").read_text(encoding="utf-8") == "file"
    assert manager.active_order() == ["file-mod"]


def test_case_only_path_differences_restore_the_existing_game_path(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    target = game_dir / "Data" / "FILE.ltx"
    target.parent.mkdir(parents=True)
    target.write_text("original", encoding="utf-8")
    write_addon(game_dir, "patch", {"data/file.LTX": "patched"})
    manager = AddonManager(game_dir)

    manager.enable("patch")
    assert target.read_text(encoding="utf-8") == "patched"
    assert not (game_dir / "data" / "file.LTX").exists()
    manager.disable("patch")
    assert target.read_text(encoding="utf-8") == "original"
    assert not (game_dir / "data" / "file.LTX").exists()


def test_install_rejects_traversal_without_leaving_staging_files(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    archive = make_zip(tmp_path / "unsafe.zip", [("../../outside.txt", "bad")])
    manager = AddonManager(game_dir)

    with pytest.raises(ValueError, match="Путь выходит"):
        manager.install_archive(archive)

    assert not (tmp_path.parent / "outside.txt").exists()
    assert list((game_dir / "MODS").iterdir()) == []


@pytest.mark.parametrize(
    "entries",
    [
        [("gamedata/shared", "file"), ("gamedata/shared/child", "child")],
        [("gamedata/shared/child", "child"), ("gamedata/shared", "file")],
    ],
)
def test_install_rejects_file_directory_paths_in_either_zip_order(
    tmp_path: Path, entries: list[tuple[str, str]]
) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    archive = make_zip(tmp_path / "bad-tree.zip", entries)
    manager = AddonManager(game_dir)

    with pytest.raises(ValueError, match=r"конфликтует с каталогом|Путь внутри файла"):
        manager.install_archive(archive)

    assert list((game_dir / "MODS").iterdir()) == []


def test_install_rejects_symlink_entries(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    archive_path = tmp_path / "symlink.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(METADATA_FILENAME, manifest())
        entry = zipfile.ZipInfo("gamedata/link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(entry, "../../outside")
    manager = AddonManager(game_dir)

    with pytest.raises(ValueError, match="Ссылки и специальные файлы"):
        manager.install_archive(archive_path)

    assert list((game_dir / "MODS").iterdir()) == []


def test_install_requires_manifest_at_zip_root(tmp_path: Path) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    archive_path = tmp_path / "missing-manifest.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("nested/mod_data.launcher", manifest())
        archive.writestr("gamedata/file.ltx", "patch")
    manager = AddonManager(game_dir)

    with pytest.raises(ValueError, match=r"mod_data\.launcher"):
        manager.install_archive(archive_path)

    assert list((game_dir / "MODS").iterdir()) == []


@pytest.mark.parametrize("addon_id", ["../escape", "CON", " name ", ".installing-staged"])
def test_unsafe_addon_ids_are_rejected(tmp_path: Path, addon_id: str) -> None:
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    with pytest.raises(ValueError, match="ID/имя папки аддона"):
        AddonManager(game_dir).enable(addon_id)


def test_default_package_filename_sanitizes_version(tmp_path: Path) -> None:
    source = tmp_path / "addon"
    source.mkdir()
    (source / "file.ltx").write_text("patch", encoding="utf-8")

    output = package_addon(
        source,
        addon_id="safe-addon",
        name="Safe Add-on",
        version="../../outside",
    )

    assert output.parent == tmp_path
    assert output.name == "safe-addon-outside.zip"


def test_packaging_rejects_output_inside_source_and_empty_folder(tmp_path: Path) -> None:
    source = tmp_path / "empty-addon"
    source.mkdir()
    with pytest.raises(ValueError, match="внутри исходной папки"):
        package_addon(source, source / "addon.zip")
    with pytest.raises(ValueError, match="нет файлов аддона"):
        package_addon(source, tmp_path / "empty-addon.zip")
