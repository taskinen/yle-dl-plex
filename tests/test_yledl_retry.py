"""Tests for retrying yle-dl calls when ffprobe times out."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from yle_dl_plex import cli
from yle_dl_plex.yledl import (
    PROBE_ATTEMPTS,
    DownloadFailed,
    Episode,
    ProbeTimeout,
    _retry_probe_timeout,
)

TIMEOUT = subprocess.TimeoutExpired(["ffprobe", "https://example.com/?hmac=secret"], 20)


def test_retries_after_timeout(caplog: pytest.LogCaptureFixture) -> None:
    func = Mock(side_effect=[TIMEOUT, "ok"])
    with caplog.at_level(logging.WARNING):
        assert _retry_probe_timeout(func)("url") == "ok"
    assert func.call_count == 2
    assert "secret" not in caplog.text


def test_gives_up_after_last_attempt() -> None:
    func = Mock(side_effect=TIMEOUT)
    with pytest.raises(ProbeTimeout):
        _retry_probe_timeout(func)()
    assert func.call_count == PROBE_ATTEMPTS


def test_other_errors_are_not_retried() -> None:
    func = Mock(side_effect=ValueError)
    with pytest.raises(ValueError):
        _retry_probe_timeout(func)()
    assert func.call_count == 1


def test_main_exits_with_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cli, "_setup_logging", Mock())
    monkeypatch.setattr(cli.yledl, "fetch_episode_metadata", Mock(side_effect=ProbeTimeout("slow")))
    assert cli.main(["--destdir", str(tmp_path), "https://areena.yle.fi/1-1"]) == 1


@pytest.mark.parametrize("error", [ProbeTimeout("slow"), DownloadFailed("failed")])
def test_main_exits_with_error_when_download_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: Exception
) -> None:
    episode = Episode.from_metadata({"filename": "Show/Season 01/Show - S01E01 - Pilot.mkv"})
    monkeypatch.setattr(cli, "_setup_logging", Mock())
    monkeypatch.setattr(cli, "fetch_series_page", Mock(return_value=None))
    monkeypatch.setattr(cli.yledl, "fetch_episode_metadata", Mock(return_value=[episode]))
    monkeypatch.setattr(cli.yledl, "download_clips", Mock(side_effect=error))
    assert cli.main(["--destdir", str(tmp_path), "https://areena.yle.fi/1-1"]) == 1
