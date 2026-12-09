#!/usr/bin/env python3
"""Check GitHub Releases and fetch the installer for this operating system.

The launcher calls this in a background thread on startup. It never downloads
anything until the player clicks Update, and it only accepts the asset built
for the current OS and CPU.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

try:
    import certifi
except ImportError:  # pragma: no cover - source runs may not install it
    certifi = None

REPO = "idevslop/mass-attack-recomp"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
USER_AGENT = "MassAttackRecomp"
TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    html_url: str
    asset_name: str
    download_url: str
    digest: str
    size: int


class UpdateError(RuntimeError):
    """A user-visible update failure."""


def version_parts(value: str) -> tuple[int, int, int] | None:
    text = value.strip().lower().lstrip("v")
    core = text.split("-", 1)[0].split("+", 1)[0]
    parts = core.split(".")
    if not parts or not parts[0].isdigit():
        return None
    try:
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
        patch = int(parts[2]) if len(parts) > 2 else 0
    except ValueError:
        return None
    return major, minor, patch


def is_newer(latest: str, current: str) -> bool:
    latest_parts = version_parts(latest)
    current_parts = version_parts(current)
    if latest_parts is None or current_parts is None:
        return False
    return latest_parts > current_parts


def _asset_score(name: str, system: str, machine: str) -> int:
    lower = name.lower()
    if system == "windows":
        if lower.endswith(".exe") and "windows" in lower:
            return 100
        if lower.endswith(".exe"):
            return 60
    elif system == "linux":
        if lower.endswith(".run") and "linux" in lower:
            return 100
        if lower.endswith(".run"):
            return 60
    elif system == "darwin":
        if not lower.endswith(".pkg"):
            return -1
        if "universal" in lower:
            return 140
        if "macos" not in lower:
            return 50
        if machine in ("arm64", "aarch64"):
            return 120 if "arm64" in lower else 80
        return 120 if ("x64" in lower or "x86_64" in lower) else 80
    return -1


def select_asset(
    assets: Iterable[dict],
    system: str | None = None,
    machine: str | None = None,
) -> tuple[str, str, str, int] | None:
    """Return (name, download_url, digest, size) for this platform."""
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    best: tuple[str, str, str, int] | None = None
    best_score = -1
    for asset in assets:
        name = str(asset.get("name", "")).strip()
        url = str(asset.get("browser_download_url", "")).strip()
        if not name or not url:
            continue
        score = _asset_score(name, system, machine)
        if score <= best_score:
            continue
        best_score = score
        best = (
            name,
            url,
            str(asset.get("digest", "")).strip(),
            int(asset.get("size", 0) or 0),
        )
    return best


def _ssl_context() -> ssl.SSLContext:
    """A CA bundle that works inside a frozen launcher.

    The macOS .app does not inherit the host Python's OpenSSL CA paths, so the
    default context can fail every HTTPS check with CERTIFICATE_VERIFY_FAILED.
    certifi ships its own bundle and PyInstaller includes it.
    """
    if certifi is not None:
        try:
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:  # pragma: no cover - fall back to the platform store
            pass
    return ssl.create_default_context()


def check_latest(current_version: str) -> ReleaseInfo | None:
    """Return the latest release if it is newer and has an OS asset."""
    request = urllib.request.Request(
        RELEASE_API,
        headers={
            "User-Agent": f"{USER_AGENT}/{current_version.lstrip('v')}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(
            request, timeout=TIMEOUT_SECONDS, context=_ssl_context()
        ) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise UpdateError(f"Could not check for updates: HTTP {error.code}") from error
    except Exception as error:
        raise UpdateError(f"Could not check for updates: {error}") from error

    tag = str(payload.get("tag_name", "")).strip()
    version = tag.lstrip("v")
    if not version or not is_newer(version, current_version):
        return None

    asset = select_asset(payload.get("assets", []))
    if asset is None:
        raise UpdateError("The latest release has no installer for this platform.")
    html_url = str(payload.get("html_url", "")).strip()
    if not html_url:
        html_url = f"https://github.com/{REPO}/releases"
    name, url, digest, size = asset
    return ReleaseInfo(version, html_url, name, url, digest, size)


def download(
    release: ReleaseInfo,
    directory: Path,
    progress: Callable[[float, int, int], None],
    cancel: threading.Event | None = None,
) -> Path:
    """Download the release asset and verify its GitHub digest."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / release.asset_name
    partial = target.with_name(target.name + ".part")
    expected = (
        release.digest.split(":", 1)[1].lower()
        if release.digest.lower().startswith("sha256:")
        else ""
    )
    hasher = hashlib.sha256()
    request = urllib.request.Request(
        release.download_url,
        headers={"User-Agent": f"{USER_AGENT}/{release.version}"},
    )
    try:
        with urllib.request.urlopen(
            request, timeout=60, context=_ssl_context()
        ) as response:
            total = release.size or int(response.headers.get("Content-Length", 0) or 0)
            read = 0
            with partial.open("wb") as output:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise UpdateError("Update download cancelled.")
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    hasher.update(chunk)
                    read += len(chunk)
                    progress(read / total if total else 0.0, read, total)
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    except Exception as error:
        partial.unlink(missing_ok=True)
        raise UpdateError(f"Could not download the update: {error}") from error

    if expected and hasher.hexdigest().lower() != expected:
        partial.unlink(missing_ok=True)
        raise UpdateError("The downloaded update failed its SHA-256 check.")
    partial.replace(target)
    return target


def install(path: Path) -> None:
    """Launch the downloaded installer and let it replace the app."""
    if sys.platform == "darwin":
        subprocess.run(
            ["xattr", "-dr", "com.apple.quarantine", str(path)],
            check=False,
        )
        subprocess.Popen(["open", str(path)])
    elif os.name == "nt":
        subprocess.Popen([str(path)])
    else:
        path.chmod(path.stat().st_mode | 0o111)
        subprocess.Popen([str(path)], start_new_session=True)
