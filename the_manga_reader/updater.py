"""GitHub Releases update checks for The Manga Reader.

This module intentionally uses only the Python standard library so update
checks do not add runtime dependencies to the Windows application.
"""

from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .version import APP_VERSION

REPOSITORY_OWNER = "L1ghtB0ss"
REPOSITORY_NAME = "The-Manga-Reader"
LATEST_RELEASE_API = (
    f"https://api.github.com/repos/{REPOSITORY_OWNER}/"
    f"{REPOSITORY_NAME}/releases/latest"
)
RELEASES_PAGE = (
    f"https://github.com/{REPOSITORY_OWNER}/"
    f"{REPOSITORY_NAME}/releases"
)
REQUEST_TIMEOUT_SECONDS = 6

_VERSION_PATTERN = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:[-+][0-9A-Za-z.-]+)?$"
)


class UpdateCheckError(RuntimeError):
    """Raised when the latest GitHub release cannot be checked safely."""


def parse_version(value: str) -> tuple[int, int, int]:
    """Parse a three-part version such as 0.2.0 or v1.4.3-beta.1."""
    text = str(value or "").strip()
    match = _VERSION_PATTERN.fullmatch(text)
    if not match:
        raise ValueError(f"Formato de versión no válido: {text!r}")
    return tuple(int(part) for part in match.groups())


def is_newer_version(candidate: str, current: str = APP_VERSION) -> bool:
    """Return True only when candidate has a greater numeric version."""
    return parse_version(candidate) > parse_version(current)


def check_latest_release(current_version: str = APP_VERSION, opener=None) -> dict:
    """Fetch the latest stable public release and compare it to current_version.

    Returns a small result dictionary with status values: available,
    up_to_date, no_releases, or invalid_version. Network/HTTP failures raise
    UpdateCheckError so the UI can report them without crashing.
    """
    request = Request(
        LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "TheMangaReader-UpdateChecker",
            "X-GitHub-Api-Version": "2026-03-10",
        },
        method="GET",
    )
    open_request = opener or urlopen

    try:
        with open_request(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            # GitHub returns 404 when the public repository has no published
            # non-draft, non-prerelease Release yet.
            return {"status": "no_releases"}
        raise UpdateCheckError(
            f"GitHub respondió con HTTP {exc.code}: {exc.reason}"
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None) or str(exc)
        raise UpdateCheckError(f"No se pudo conectar con GitHub: {reason}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateCheckError("GitHub devolvió una respuesta no válida.") from exc

    if not isinstance(payload, dict):
        raise UpdateCheckError("La respuesta de GitHub no tiene el formato esperado.")

    tag_name = str(payload.get("tag_name") or "").strip()
    if not tag_name:
        raise UpdateCheckError("La Release de GitHub no contiene una etiqueta de versión.")

    try:
        update_available = is_newer_version(tag_name, current_version)
    except ValueError as exc:
        return {
            "status": "invalid_version",
            "tag_name": tag_name,
            "error": str(exc),
        }

    release_url = str(payload.get("html_url") or "").strip()
    expected_prefix = RELEASES_PAGE + "/"
    if not release_url.startswith(expected_prefix):
        release_url = RELEASES_PAGE

    return {
        "status": "available" if update_available else "up_to_date",
        "tag_name": tag_name,
        "name": str(payload.get("name") or tag_name),
        "url": release_url,
        "published_at": str(payload.get("published_at") or ""),
        "body": str(payload.get("body") or ""),
    }
