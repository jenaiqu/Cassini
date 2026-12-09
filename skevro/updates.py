"""Owner-approved Windows updates from the official GitHub Releases channel."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
from time import monotonic
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cassini import __version__

REPOSITORY = "jenaiqu/Cassini"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
MAX_PACKAGE = 256 * 1024 * 1024


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    size: int
    digest: str
    notes: str

    @property
    def filename(self) -> str:
        return f"SKEVRO-{self.version}-Setup.exe"

    @property
    def url(self) -> str:
        return f"{RELEASES}/download/skevro-v{self.version}/{self.filename}"


class _ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (req.full_url == API or target.scheme != "https" or target.username is not None
                or target.netloc not in ("release-assets.githubusercontent.com", "objects.githubusercontent.com")):
            raise UpdateError("The update server returned an unexpected redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str):
    return build_opener(_ReleaseRedirect()).open(
        Request(url, headers={"User-Agent": "SKEVRO", "Accept": "application/vnd.github+json"}), timeout=12)


def _version(value: str) -> tuple[int, ...]:
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", value):
        raise UpdateError("The release version has an invalid format.")
    numbers = tuple(map(int, value.split(".")))
    if any(part > 65535 for part in numbers):
        raise UpdateError("The release version cannot be installed on Windows.")
    return numbers


def release_info(document: dict) -> Release | None:
    if not isinstance(document, dict) or document.get("draft") is not False or document.get("prerelease") is not False:
        raise UpdateError("The channel did not return a published stable release.")
    tag = document.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("skevro-v"):
        raise UpdateError("The latest release does not have a SKEVRO version tag.")
    version = tag.removeprefix("skevro-v")
    if _version(version) <= _version(__version__):
        return None
    filename = f"SKEVRO-{version}-Setup.exe"
    assets = document.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("The release has no verified installer.")
    for asset in assets:
        if not isinstance(asset, dict) or asset.get("name") != filename:
            continue
        size, digest = asset.get("size"), asset.get("digest")
        if (type(size) is int and 0 < size <= MAX_PACKAGE and asset.get("state") == "uploaded"
                and isinstance(digest, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
            notes = document.get("body")
            return Release(version, size, digest[7:], notes[:16000] if isinstance(notes, str) else "")
    raise UpdateError("The release has no verified Windows installer.")


def check() -> Release | None:
    from urllib.error import HTTPError

    try:
        with _open(API) as response:
            body = response.read(256 * 1024 + 1)
        if len(body) > 256 * 1024:
            raise UpdateError("The release description is too large.")
        return release_info(json.loads(body))
    except HTTPError as error:
        if error.code == 404:
            return None
        raise UpdateError(f"The update service returned HTTP {error.code}.") from None
    except (OSError, ValueError, RecursionError):
        raise UpdateError("Could not read the official update channel.") from None


def _digest(path: Path, expected: Release) -> None:
    if path.stat().st_size != expected.size:
        raise UpdateError("The installer size does not match the official release.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected.digest:
            raise UpdateError("The installer checksum does not match the official release.")


def _signature(path: Path, release: Release) -> None:
    env = dict(os.environ, SKEVRO_VERIFY_INSTALLER=str(path))
    command = (
        "$item = Get-Item -LiteralPath $env:SKEVRO_VERIFY_INSTALLER; "
        "$sig = Get-AuthenticodeSignature -LiteralPath $item.FullName; "
        "if ($sig.Status -ne 'Valid') { exit 3 }; "
        "[Console]::WriteLine($item.VersionInfo.ProductName); "
        "$v = $item.VersionInfo; "
        "[Console]::WriteLine(('{0}.{1}.{2}.{3}' -f $v.FileMajorPart,$v.FileMinorPart,$v.FileBuildPart,$v.FilePrivatePart))"
    )
    shell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    result = subprocess.run([str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
                            env=env, capture_output=True, text=True, timeout=30,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or result.stdout.splitlines() != ["SKEVRO", f"{release.version}.0"]:
        raise UpdateError("Windows could not verify the SKEVRO installer signature and version.")


def stage(release: Release, path: Path) -> None:
    deadline = monotonic() + 180
    try:
        with _open(release.url) as response, path.open("xb") as stream:
            remaining = release.size
            while chunk := response.read1(min(remaining + 1, 512 * 1024)):
                if monotonic() > deadline:
                    raise UpdateError("The installer download timed out.")
                if len(chunk) > remaining:
                    raise UpdateError("The download exceeded its declared size.")
                remaining -= len(chunk)
                stream.write(chunk)
        _digest(path, release)
        _signature(path, release)
    except (OSError, subprocess.SubprocessError):
        raise UpdateError("Downloading or verifying the installer failed.") from None


class PreparedUpdate:
    def __init__(self, release: Release):
        self.release = release
        self.directory = tempfile.TemporaryDirectory(prefix="skevro-update-")
        self.path = Path(self.directory.name) / release.filename
        try:
            stage(release, self.path)
        except Exception:
            self.directory.cleanup()
            raise

    def cancel(self) -> None:
        self.directory.cleanup()

    def install(self) -> None:
        try:
            _digest(self.path, self.release)
            _signature(self.path, self.release)
            result = subprocess.run([str(self.path), "/NOCLOSEAPPLICATIONS", "/NORESTART"])
            if result.returncode not in (0, 2, 5):
                raise UpdateError(f"Windows Setup exited with code {result.returncode}.")
        except (OSError, subprocess.SubprocessError):
            raise UpdateError("Windows could not start the verified installer.") from None
        finally:
            self.cancel()
