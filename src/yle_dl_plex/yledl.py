"""In-process wrapper around the `yledl` Python API.

We use the upstream Python package rather than shelling out to its CLI. The
public surface in `yledl.__all__` is enough to drive a download, but
constructing the downloader requires three helpers that live in submodules
(`yledl.http.HttpClient`, `yledl.titleformatter.TitleFormatter`,
`yledl.geolocation.AreenaGeoLocation`) — the upstream CLI entry point
(`yledl/yledl.py:main`) uses these same imports, so we accept the same
internal-API surface yle-dl itself depends on.
"""

from __future__ import annotations

import contextlib
import functools
import json
import logging
import signal
import subprocess
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Any

from yledl import RD_SUCCESS, IOContext, StreamFilters, YleDlDownloader
from yledl.errors import FfmpegNotFoundError
from yledl.ffmpeg import Ffprobe
from yledl.geolocation import AreenaGeoLocation
from yledl.http import HttpClient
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
    """Fill in the series name and season number when yle-dl leaves them empty.

    A numbered episode without a season gets season 1, because Plex expects
    a miniseries to use "Season 01".

    The program's title is used as the series name if that is empty. That
    happens for standalone programs (films, single documentaries). It can
    also happen for an episode that has the same title as its series and no
    subheading. Without a series name the path would have no series
    directory.
    """

    def format(self, *args: Any, **kwargs: Any) -> str | None:
        if kwargs.get("episode") and not kwargs.get("season"):
            kwargs["season"] = 1
        path: str | None = super().format(*args, **kwargs)
        return path

    def _substitute(self, values: Mapping[str, str | None]) -> str:
        if not values.get("series"):
            values = {**values, "series": values.get("title")}
        return str(super()._substitute(values))


class _PlainFfprobe(Ffprobe):  # type: ignore[misc]
    """Probe streams without an `X-Forwarded-For` header.

    yle-dl always adds the header here, even without an address, and then
    sends `X-Forwarded-For: None`. Apart from the header this is the same
    call as in yle-dl.
    """

    def show_programs_for_url(self, url: str) -> Any:
        args = [self.ffprobe_binary, "-loglevel", "warning", "-show_programs"]
        args += ["-print_format", "json=c=1"]
        args += ["-analyzeduration", "10000000", "-probesize", "80000000", "-i", url]
        try:
            return json.loads(subprocess.check_output(args, timeout=20))
        except FileNotFoundError:
            raise FfmpegNotFoundError() from None


class _PlainIOContext(IOContext):  # type: ignore[misc]
    def ffprobe(self) -> _PlainFfprobe:
        return _PlainFfprobe(self.ffprobe_binary, self.ffmpeg_binary, None)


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
    # files instead of refusing to overwrite.
    io = _PlainIOContext(
        destdir=str(destdir),
        create_dirs=True,
        preferred_format="mkv",
        resume=True,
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
    """An episode could not be downloaded completely."""


@contextlib.contextmanager
def _keep_ctrl_c() -> Iterator[None]:
    """Raise KeyboardInterrupt again if yle-dl swallowed it.

    yle-dl catches Ctrl-C while ffmpeg runs and reports it like any other
    failure, so the caller would try the download again.
    """
    pressed = False

    def handler(signum: int, frame: FrameType | None) -> None:
        nonlocal pressed
        pressed = True
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGINT, handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)
        if pressed:
            raise KeyboardInterrupt


@_retry_probe_timeout
def download_clips(url: str, destdir: Path) -> None:
    """Download every clip discovered at `url`, or raise DownloadFailed."""
    w = _build_wiring(destdir)
    with _keep_ctrl_c():
        code = w.downloader.download_clips(url, w.io, w.filters)
    if code != RD_SUCCESS:
        raise DownloadFailed(f"yle-dl reported a failure downloading {url!r}")


__all__ = [
    "OUTPUT_TEMPLATE",
    "DownloadFailed",
    "Episode",
    "ProbeTimeout",
    "download_clips",
    "fetch_episode_metadata",
]
