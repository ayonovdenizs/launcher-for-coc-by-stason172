import subprocess
import sys
from pathlib import Path

import pytest

from launcher.self_update import replacement_script


def test_restart_script_preserves_argv_and_literal_paths(tmp_path):
    source = tmp_path / "new's file.part"
    target = tmp_path / "Launcher.exe"
    args = ["--config", r"C:\My Mod\config.launcher", "--language", "en"]
    script = replacement_script(source, target, args)
    assert "new''s file.part" in script
    assert subprocess.list2cmdline(args).replace("'", "''") in script
    assert "-ArgumentList $arguments" in script
    assert '$ErrorActionPreference="Stop"' in script
    assert "Copy-Item -LiteralPath $bak" in script


@pytest.mark.skipif(sys.platform != "win32", reason="Windows replacement integration")
def test_windows_helper_replaces_and_keeps_backup(tmp_path):
    import os
    import shutil

    folder = tmp_path / "update's папка"
    folder.mkdir()
    source = folder / "launcher.part"
    target = folder / "launcher.exe"
    target.write_bytes(b"previous executable")
    where = Path(os.environ["SYSTEMROOT"]) / "System32" / "where.exe"
    shutil.copy2(where, source)
    script = folder / "install.ps1"
    script.write_text(replacement_script(source, target, ["/q", "cmd.exe"]), encoding="utf-8-sig")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
        capture_output=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert target.read_bytes() == where.read_bytes()
    assert target.with_name("launcher.exe.bak").read_bytes() == b"previous executable"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows replacement integration")
def test_windows_helper_rolls_back_failed_start(tmp_path):
    source, target = tmp_path / "bad.part", tmp_path / "launcher.exe"
    source.write_bytes(b"not a Windows executable")
    target.write_bytes(b"previous executable")
    script = tmp_path / "install.ps1"
    script.write_text(replacement_script(source, target, []), encoding="utf-8-sig")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
        capture_output=True,
        timeout=90,
    )
    assert result.returncode == 1
    assert target.read_bytes() == b"previous executable"
    assert target.with_name("launcher.exe.update-error.log").exists()
