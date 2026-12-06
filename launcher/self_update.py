"""Verified launcher-only download and bounded Windows replacement helper."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import asdict
from pathlib import Path

from .maintenance import require_space
from .updates import DEFAULT_REPO, ReleaseInfo, fetch_latest_release


def network_open(request, timeout=15):
    proxy = os.environ.get("COC_GITHUB_PROXY")
    opener = (
        urllib.request.build_opener(urllib.request.ProxyHandler({"https": proxy}))
        if proxy
        else urllib.request.build_opener()
    )
    return opener.open(request, timeout=timeout)


def cached_release(cache: Path, repo: str = DEFAULT_REPO, timeout: float = 6) -> ReleaseInfo | None:
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data["repo"] == repo and 0 <= time.time() - data["time"] < 3600:
            return ReleaseInfo(**data["release"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    release = fetch_latest_release(repo=repo, timeout=timeout, opener=network_open)
    if release:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(
                json.dumps({"repo": repo, "time": time.time(), "release": asdict(release)}),
                encoding="utf-8",
            )
        except OSError:
            pass
    return release


def download_verified(release: ReleaseInfo, directory: Path, name: str) -> Path:
    asset = next((a for a in release.assets if a.get("name") == name), None)
    if not asset:
        raise ValueError(f"В релизе нет {name}")
    digest = str(asset.get("digest") or "").removeprefix("sha256:")
    if not re.fullmatch("[a-fA-F0-9]{64}", digest):
        sums = next((a for a in release.assets if a.get("name") == "SHA256SUMS.txt"), None)
        if not sums:
            raise ValueError("Нет SHA-256: автоматическая установка запрещена")
        with network_open(secure_url(sums["browser_download_url"])) as response:
            lines = response.read(65536).decode("utf-8").splitlines()
        digest = next(
            (
                line.split()[0]
                for line in lines
                if len(line.split()) == 2 and line.split()[1].lstrip("*") == name
            ),
            "",
        )
    if not re.fullmatch("[a-fA-F0-9]{64}", digest):
        raise ValueError("Некорректная контрольная сумма")
    directory.mkdir(parents=True, exist_ok=True)
    size = int(asset.get("size", 0))
    if size <= 0:
        raise ValueError("Неизвестен размер обновления")
    require_space(directory, size * 2)
    target = directory / (name + ".part")
    hasher = hashlib.sha256()
    try:
        with (
            network_open(secure_url(asset["browser_download_url"])) as response,
            target.open("wb") as out,
        ):
            received = 0
            while block := response.read(1024 * 1024):
                received += len(block)
                if received > size:
                    raise ValueError("Размер обновления не совпадает")
                out.write(block)
                hasher.update(block)
        if received != size or hasher.hexdigest().lower() != digest.lower():
            raise ValueError("SHA-256 или размер не совпадает")
        return target
    except Exception:
        target.unlink(missing_ok=True)
        raise


def secure_url(url: str) -> str:
    from urllib.parse import urlsplit

    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.username:
        raise ValueError("Update asset must be an HTTPS GitHub URL")
    return url


def replacement_script(download: Path, target: Path, arguments: list[str]) -> str:
    """Build a literal-quoted helper, preserving Windows argv including spaces."""

    def quote(value):
        return "'" + str(value).replace("'", "''") + "'"

    commandline = subprocess.list2cmdline(arguments)
    launch = "Start-Process -FilePath $dst -WorkingDirectory (Split-Path $dst)"
    if arguments:
        launch += " -ArgumentList $arguments"
    return (
        '$ErrorActionPreference="Stop"\n'
        f'$src={quote(download)}; $dst={quote(target)}; $bak=$dst+".bak"\n'
        f"$arguments={quote(commandline)}\n"
        "$ok=$false\nfor($i=0;$i -lt 60;$i++){\n"
        "try { [System.IO.File]::Replace($src,$dst,$bak); $ok=$true; break } "
        "catch { Start-Sleep -Seconds 1 }\n}\n"
        'if(-not $ok){ Add-Content -LiteralPath ($dst+".update-error.log") '
        '-Value "Update replacement timed out; original executable retained"; exit 1 }\n'
        "try {" + launch + "} catch {\n"
        "Copy-Item -LiteralPath $bak -Destination $dst -Force\n"
        'Add-Content -LiteralPath ($dst+".update-error.log") -Value $_.Exception.Message\n'
        "exit 1\n}\n"
    )


def schedule_replace(download: Path, arguments: list[str] | None = None) -> None:
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise ValueError("Самообновление доступно только в Windows exe")
    target = Path(sys.executable).resolve()
    helper = download.parent / "install-update.ps1"
    helper.write_text(
        replacement_script(
            download, target, list(sys.argv[1:] if arguments is None else arguments)
        ),
        encoding="utf-8-sig",
    )
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(helper)],
        env=env,
        creationflags=0x08000000,
    )
