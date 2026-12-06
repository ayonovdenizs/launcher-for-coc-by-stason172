import pytest

from launcher.fsgame import read_aliases, resolve_alias, resolve_game_folder


@pytest.fixture()
def fs(tmp_path):
    text = r"""; X-Ray filesystem
$app_data_root$ = true | false | $fs_root$ | profiles\
$logs$ = true | false | $app_data_root$ | logs\ ; comment
$game_saves$ = true | false | $app_data_root$ | savedgames\ | *.sav
"""
    (tmp_path / "fsgame.ltx").write_text(text, encoding="utf-8-sig")
    return tmp_path


def test_nested_aliases_and_windows_separators(fs):
    assert resolve_alias(fs, "$game_saves$") == fs / "profiles" / "savedgames"
    assert resolve_game_folder("auto", fs, "logs") == fs / "profiles" / "logs"
    assert resolve_game_folder("$game_saves$", fs, "saves") == fs / "profiles" / "savedgames"


def test_explicit_override_has_priority(fs):
    assert resolve_game_folder("custom", fs, "saves") == fs / "custom"


def test_missing_file_fallback(tmp_path):
    assert resolve_game_folder("auto", tmp_path, "logs") == tmp_path / "_appdata_" / "logs"


def test_appdata_only_and_cp1251(tmp_path):
    (tmp_path / "fsgame.ltx").write_bytes(
        "$app_data_root$ = true|false|$fs_root$|данные\\\n".encode("cp1251")
    )
    assert resolve_game_folder("auto", tmp_path, "saves") == tmp_path / "данные" / "savedgames"


def test_cycle_and_unknown_aliases(fs):
    (fs / "fsgame.ltx").write_text("$a$ = true|false|$b$|\n$b$ = true|false|$a$|\n")
    with pytest.raises(ValueError, match="Cyclic"):
        resolve_alias(fs, "$a$")
    with pytest.raises(ValueError, match="Unknown"):
        resolve_alias(fs, "$unknown$")
    assert resolve_game_folder("auto", fs, "saves") == fs / "_appdata_" / "savedgames"


def test_literal_root_and_ignored_lines(tmp_path):
    (tmp_path / "fsgame.ltx").write_text(
        "// ignored\ninvalid = value\n$bad$ = value\n$APP_DATA_ROOT$ = true|false|./data/\n"
    )
    assert resolve_alias(tmp_path, "$app_data_root$") == tmp_path / "data"
    assert "$bad$" not in read_aliases(tmp_path / "fsgame.ltx")


def test_absolute_root(tmp_path):
    destination = tmp_path / "external"
    (tmp_path / "fsgame.ltx").write_text(f"$app_data_root$ = true|false|{destination}|\n")
    assert resolve_game_folder("auto", tmp_path, "logs") == destination / "logs"


def test_user_mod_fsgame(tmp_path):
    from pathlib import Path

    source = Path(__file__).parent / "fixtures" / "fsgame.ltx"
    content = source.read_bytes()
    target = tmp_path / "fsgame.ltx"
    target.write_bytes(content)
    expected = {
        "$app_data_root$": "userdata",
        "$logs$": "userdata/logs",
        "$game_saves$": "userdata/savedgames",
        "$screenshots$": "userdata/screenshots",
        "$downloads$": "userdata",
        "$arch_dir$": ".",
        "$game_meshes$": "gamedata/meshes",
        "$level$": "gamedata/levels",
        "$game_weathers$": "gamedata/configs/environment/weathers",
    }
    for alias, relative in expected.items():
        assert resolve_alias(tmp_path, alias) == (tmp_path / relative).resolve()
    assert resolve_game_folder("auto", tmp_path, "saves") == tmp_path / "userdata/savedgames"
    assert resolve_game_folder("auto", tmp_path, "logs") == tmp_path / "userdata/logs"
    assert target.read_bytes() == content


def test_aliases_in_launcher_action_paths(fs):
    from launcher.config import expand_path

    assert expand_path("$logs$/engine.log", fs) == fs / "profiles/logs/engine.log"
    assert expand_path("$game_saves$", fs) == fs / "profiles/savedgames"


def test_fsltx_from_options_and_override(tmp_path):
    from dataclasses import replace

    from launcher.config import parse_config
    from launcher.fsgame import filesystem_file

    config = parse_config(
        {"options": [{"title": "Play", "target": "g.exe", "args": ["-fsltx", "custom.ltx"]}]},
        game_dir=tmp_path,
    )
    assert filesystem_file(config) == tmp_path / "custom.ltx"
    assert filesystem_file(replace(config, fsgame_path="explicit.ltx")) == tmp_path / "explicit.ltx"
    (tmp_path / "custom.ltx").write_text("$app_data_root$ = true|false|$fs_root$|profiles\\\n")
    assert (
        resolve_game_folder("auto", tmp_path, "saves", filename=filesystem_file(config))
        == tmp_path / "profiles/savedgames"
    )


def test_ambiguous_fsltx_requires_selection(tmp_path):
    from launcher.config import parse_config
    from launcher.fsgame import filesystem_file

    config = parse_config(
        {
            "options": [
                {"title": "A", "target": "g.exe", "args": ["-fsltx=a.ltx"]},
                {"title": "B", "target": "g.exe", "args": ["-fsltx", "b.ltx"]},
            ]
        },
        game_dir=tmp_path,
    )
    with pytest.raises(ValueError, match="fsgame_path"):
        filesystem_file(config)
