import zipfile

import pytest

from launcher.config import expand_path, parse_config
from launcher.maintenance import backup_saves, cleanup, restore_saves, tail_log
from launcher.self_update import download_verified, secure_url
from launcher.updates import ReleaseInfo
from launcher.variables import expand_variables


def test_backup_restore(tmp_path):
    saves = tmp_path / "saves"
    saves.mkdir()
    (saves / "slot.sav").write_bytes(b"original")
    backups = tmp_path / "backups"
    archive = backup_saves(saves, backups)
    (saves / "slot.sav").write_bytes(b"changed")
    restore_saves(archive, saves, backups)
    assert (saves / "slot.sav").read_bytes() == b"original"
    assert len(list(backups.glob("*.zip"))) == 2


@pytest.mark.parametrize("name", ["../evil", "/evil", "C:/evil", "..\\evil"])
def test_restore_traversal(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr(name, "bad")
    with pytest.raises(ValueError):
        restore_saves(archive, tmp_path / "saves", tmp_path / "backups")
    assert not (tmp_path / "saves").exists()


def test_cleanup_only_owned_files(tmp_path):
    cache = tmp_path / ".launcher-cache"
    cache.mkdir()
    for name in ["test.part", "releases.json", "keep.zip"]:
        (cache / name).write_text("x")
    assert cleanup(tmp_path) == 2
    assert (cache / "keep.zip").exists()


def test_log_and_variables(tmp_path):
    log = tmp_path / "engine.log"
    log.write_bytes("Ошибка".encode("cp1251"))
    assert tail_log(log) == "Ошибка"
    assert expand_path("{game_dir}/saves", tmp_path) == tmp_path / "saves"
    assert expand_variables("{unknown}", tmp_path) == "{unknown}"


def test_config_additions(tmp_path):
    config = parse_config(
        {
            "language": "en",
            "saves_path": "saves",
            "logs_path": "logs",
            "options": [{"title": "Run", "target": "g.exe", "elevated": True}],
        },
        game_dir=tmp_path,
    )
    assert config.language == "en"
    assert config.options[0].elevated
    assert not config.warnings


@pytest.mark.parametrize("url", ["http://github.com/a", "https://evil.example/a", "file:///a"])
def test_update_urls(url):
    with pytest.raises(ValueError):
        secure_url(url)


def test_no_unverified_download(tmp_path):
    release = ReleaseInfo(
        "2", "v2", "test", "https://github.com/a", assets=({"name": "Launcher.exe", "size": 5},)
    )
    with pytest.raises(ValueError, match="SHA-256"):
        download_verified(release, tmp_path, "Launcher.exe")


def test_verified_download(tmp_path, monkeypatch):
    import hashlib
    import io

    from launcher import self_update

    data = b"new executable"
    digest = hashlib.sha256(data).hexdigest()
    asset = {
        "name": "Launcher.exe",
        "size": len(data),
        "digest": "sha256:" + digest,
        "browser_download_url": "https://github.com/owner/repo/releases/download/v2/Launcher.exe",
    }
    release = ReleaseInfo("2", "v2", "test", "https://github.com/a", assets=(asset,))
    monkeypatch.setattr(self_update, "network_open", lambda *a, **kw: io.BytesIO(data))
    assert download_verified(release, tmp_path, "Launcher.exe").read_bytes() == data
    monkeypatch.setattr(self_update, "network_open", lambda *a, **kw: io.BytesIO(b"corrupted"))
    with pytest.raises(ValueError):
        download_verified(release, tmp_path, "Launcher.exe")
    assert not list(tmp_path.glob("*.part"))


def test_cached_release(tmp_path, monkeypatch):
    from launcher import self_update

    calls = []

    def fetch(**kwargs):
        calls.append(kwargs)
        return ReleaseInfo("2", "v2", "release", "https://github.com/owner/repo")

    monkeypatch.setattr(self_update, "fetch_latest_release", fetch)
    path = tmp_path / "cache.json"
    assert self_update.cached_release(path).version == "2"
    assert self_update.cached_release(path).version == "2"
    assert len(calls) == 1
