"""Tests for failed and interrupted downloads."""

from __future__ import annotations

import os
import signal
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from yledl import RD_FAILED

from yle_dl_plex import cli, yledl
from yle_dl_plex.yledl import DownloadFailed, Episode, ProbeTimeout

URL = "https://areena.yle.fi/1-1"
COMPLETE = "complete"
PARTIAL = "partial"


def episode(number: int) -> Episode:
    return Episode.from_metadata(
        {
            "program_id": f"1-10{number}",
            "filename": f"Show/Season 01/Show - S01E{number:02d} - su 26.6.2022.mkv",
            "duration_seconds": 100,
            "webpage": f"https://areena.yle.fi/1-10{number}",
        }
    )


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., int]:
    """Run main() for two episodes. Each result is what one download leaves behind."""

    def _run(*results: str | Exception | None, options: tuple[str, ...] = ()) -> int:
        remaining = iter(results)

        def download(url: str, workdir: Path) -> None:
            # Nothing unfinished may have a final name at any time.
            assert workdir.is_relative_to(tmp_path / cli.WORK_DIRNAME)
            assert not workdir.exists()
            result = next(remaining)
            if result is not None:
                video = workdir / "Show" / "video.mkv"
                video.parent.mkdir(parents=True)
                video.write_text(result if isinstance(result, str) else PARTIAL)
            if isinstance(result, Exception):
                raise result

        monkeypatch.setattr(cli, "_setup_logging", Mock())
        monkeypatch.setattr(cli, "fetch_series_page", Mock(return_value=None))
        monkeypatch.setattr(cli.time, "sleep", Mock())
        monkeypatch.setattr(
            cli, "_video_duration", lambda path: 100 if path.read_text() == COMPLETE else 48
        )
        monkeypatch.setattr(
            cli.yledl, "fetch_episode_metadata", Mock(return_value=[episode(1), episode(2)])
        )
        monkeypatch.setattr(cli.yledl, "download_clips", download)
        code = cli.main(["--destdir", str(tmp_path), *options, URL])
        assert next(remaining, None) is None, "fewer downloads than expected"
        assert not (tmp_path / cli.WORK_DIRNAME).exists()
        return code

    return _run


def files(tmp_path: Path) -> list[str]:
    return sorted(path.name for path in tmp_path.rglob("*") if path.is_file())


BOTH = [
    "Show - S01E01 - su 26.6.2022.mkv",
    "Show - S01E01 - su 26.6.2022.nfo",
    "Show - S01E02 - su 26.6.2022.mkv",
    "Show - S01E02 - su 26.6.2022.nfo",
    "tvshow.nfo",
]


def test_success(run: Callable[..., int], tmp_path: Path) -> None:
    assert run(COMPLETE, COMPLETE) == 0
    assert files(tmp_path) == BOTH


@pytest.mark.parametrize(
    "failure", [DownloadFailed("failed"), ProbeTimeout("slow"), OSError("disk"), PARTIAL, None]
)
def test_failed_download_is_tried_again(
    run: Callable[..., int], tmp_path: Path, failure: str | Exception | None
) -> None:
    assert run(failure, failure, COMPLETE, COMPLETE) == 0
    assert files(tmp_path) == BOTH


def test_other_episodes_get_metadata_when_one_fails(
    run: Callable[..., int], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert run(PARTIAL, PARTIAL, PARTIAL, COMPLETE) == 1
    assert files(tmp_path) == BOTH[2:]
    assert "Show - S01E01 - su 26.6.2022" in caplog.text


def test_exit_code_without_metadata(run: Callable[..., int], tmp_path: Path) -> None:
    assert run(PARTIAL, PARTIAL, PARTIAL, COMPLETE, options=("--skip-metadata",)) == 1
    assert files(tmp_path) == BOTH[2:3]


def test_failure_keeps_the_existing_file(run: Callable[..., int], tmp_path: Path) -> None:
    old = tmp_path / "Show" / "Season 01" / BOTH[0]
    old.parent.mkdir(parents=True)
    old.write_text("old")
    assert run(PARTIAL, PARTIAL, PARTIAL, COMPLETE) == 1
    assert old.read_text() == "old"
    assert run(COMPLETE) == 0
    assert old.read_text() == COMPLETE


def test_leftovers_of_a_killed_run_are_removed(run: Callable[..., int], tmp_path: Path) -> None:
    leftover = tmp_path / cli.WORK_DIRNAME / "1-101" / "video.mkv"
    leftover.parent.mkdir(parents=True)
    leftover.touch()
    assert run(COMPLETE, COMPLETE) == 0
    assert files(tmp_path) == BOTH


def test_episode_without_a_web_page_fails(tmp_path: Path) -> None:
    ep = Episode.from_metadata({"filename": "Show/Show - Title.mkv"})
    with pytest.raises(DownloadFailed):
        cli._try_download(ep, tmp_path / "video.mkv", tmp_path / "work")


def test_ctrl_c_stops_without_retrying(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Callable[..., int]
) -> None:
    real_download = yledl.download_clips
    calls = []

    def interrupted(url: str, *args: object) -> int:
        # Like yle-dl: swallow Ctrl-C and report a failure.
        calls.append(url)
        try:
            os.kill(os.getpid(), signal.SIGINT)
            signal.pause()
        except KeyboardInterrupt:
            pass
        return RD_FAILED

    wiring = MagicMock()
    wiring.downloader.download_clips = interrupted
    monkeypatch.setattr(yledl, "_build_wiring", Mock(return_value=wiring))
    assert run(COMPLETE, COMPLETE) == 0  # sets up the mocks
    for video in tmp_path.rglob("*.mkv"):
        video.unlink()
    monkeypatch.setattr(cli.yledl, "download_clips", real_download)
    before = signal.getsignal(signal.SIGINT)
    assert cli.main(["--destdir", str(tmp_path), URL]) == 130
    assert len(calls) == 1
    assert signal.getsignal(signal.SIGINT) is before
    assert not (tmp_path / cli.WORK_DIRNAME).exists()
