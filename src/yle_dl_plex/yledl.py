"""In-process wrapper around the `yledl` Python API.

We use the upstream Python package rather than shelling out to its CLI. The
public surface in `yledl.__all__` is enough to drive a download, but
constructing the downloader requires helpers that live in submodules
(`yledl.http.HttpClient`, `yledl.titleformatter.TitleFormatter`,
`yledl.geolocation.AreenaGeoLocation`, `yledl.io.random_elisa_ipv4`) — the upstream CLI entry point
(`yledl/yledl.py:main`) uses these same imports, so we accept the same
internal-API surface yle-dl itself depends on.
"""

from __future__ import annotations

import functools
import logging
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from yledl import RD_FAILED, RD_INCOMPLETE, RD_SUCCESS, IOContext, StreamFilters, YleDlDownloader
from yledl.geolocation import AreenaGeoLocation
from yledl.http import HttpClient
from yledl.io import random_elisa_ipv4
from yledl.titleformatter import TitleFormatter

log = logging.getLogger("yle_dl_plex")

# How many times to try a yle-dl call when an ffprobe call inside it times out.
PROBE_ATTEMPTS = 3

# Mirrors the Bash OUTPUT_TEMPLATE — yle-dl interpolates these tokens.
OUTPUT_TEMPLATE = "${series}/${season}/${series} - ${episode_or_date} - ${title}"


@dataclass(frozen=True, slots=True)
class Episode:
    """Subset of the yle-dl metadata schema (docs/metadata.md upstream) we use."""

    filename: str
    title: str
    description: str
    thumbnail: str
    duration_seconds: int
    publish_timestamp: str
    webpage: str
    program_id: str

    @classmethod
    def from_metadata(cls, item: dict[str, Any]) -> Episode:
        return cls(
            filename=item.get("filename", ""),
            title=item.get("title", ""),
            description=item.get("description", ""),
            thumbnail=item.get("thumbnail", ""),
            duration_seconds=int(item.get("duration_seconds") or 0),
            publish_timestamp=item.get("publish_timestamp", ""),
            webpage=item.get("webpage", ""),
            program_id=item.get("program_id", ""),
        )


class SeriesTitleFormatter(TitleFormatter):  # type: ignore[misc]
    """Use the program's title as the series name when yle-dl leaves it empty.

    That happens for standalone programs (films, single documentaries). It
    can also happen for an episode that has the same title as its series and
    no subheading. Without a series name the path would have no series
    directory.
    """

    def _substitute(self, values: Mapping[str, str | None]) -> str:
        if not values.get("series"):
            values = {**values, "series": values.get("title")}
        return str(super()._substitute(values))


@dataclass(frozen=True, slots=True)
class _Wiring:
    downloader: YleDlDownloader
    io: IOContext
    filters: StreamFilters


def _build_wiring(destdir: Path) -> _Wiring:
    # `preferred_format` and `resume` are left at None/False by IOContext
    # but the yle-dl CLI always sets them (defaults: 'mkv', True). Without
    # `preferred_format`, `Downloader.file_extension()` crashes during a
    # real download. With `resume=True`, re-runs skip already-downloaded
    # files instead of refusing to overwrite. Without `x_forwarded_for`,
    # ffprobe requests carry the header `X-Forwarded-For: None`.
    io = IOContext(
        destdir=str(destdir),
        create_dirs=True,
        preferred_format="mkv",
        resume=True,
        x_forwarded_for=random_elisa_ipv4(),
    )
    httpclient = HttpClient(io)
    title_formatter = SeriesTitleFormatter(OUTPUT_TEMPLATE)
    geolocation = AreenaGeoLocation(httpclient)
    downloader = YleDlDownloader(geolocation, title_formatter, httpclient)
    filters = StreamFilters()
    return _Wiring(downloader=downloader, io=io, filters=filters)


class ProbeTimeout(RuntimeError):
    """ffprobe or ffmpeg kept timing out while yle-dl was checking a stream."""


def _retry_probe_timeout[**P, T](func: Callable[P, T]) -> Callable[P, T]:
    """Retry `func` when a subprocess timeout escapes from yle-dl.

    yle-dl limits each ffprobe call to 20 seconds and doesn't catch the
    timeout, so one slow response would otherwise end the whole run.
    """

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        for attempt in range(1, PROBE_ATTEMPTS + 1):
            try:
                return func(*args, **kwargs)
            except subprocess.TimeoutExpired:
                # Don't log the exception: it contains the signed stream URL.
                log.warning(
                    "Checking a stream timed out (attempt %d of %d).", attempt, PROBE_ATTEMPTS
                )
        raise ProbeTimeout(f"Checking a stream timed out {PROBE_ATTEMPTS} times; try again later.")

    return wrapper


@_retry_probe_timeout
def fetch_episode_metadata(url: str, destdir: Path) -> list[Episode]:
    """Return one Episode per stream detected at `url`.

    Mirrors `yle-dl --showmetadata` but skips the JSON-on-stdout round trip.
    """
    w = _build_wiring(destdir)
    raw = w.downloader.get_metadata(url, w.io, w.filters)
    return [Episode.from_metadata(item) for item in raw]


class DownloadFailed(RuntimeError):
    """yle-dl returned RD_FAILED."""


@_retry_probe_timeout
def download_clips(url: str, destdir: Path) -> int:
    """Download every clip discovered at `url`. Returns the yle-dl exit code.

    Raises DownloadFailed when the result is RD_FAILED. RD_INCOMPLETE is
    returned as-is so the caller can warn instead of aborting.
    """
    w = _build_wiring(destdir)
    code: int = int(w.downloader.download_clips(url, w.io, w.filters))
    if code == RD_FAILED:
        raise DownloadFailed(f"yle-dl reported a failure downloading {url!r}")
    return code


__all__ = [
    "OUTPUT_TEMPLATE",
    "RD_INCOMPLETE",
    "RD_SUCCESS",
    "DownloadFailed",
    "Episode",
    "ProbeTimeout",
    "download_clips",
    "fetch_episode_metadata",
]
