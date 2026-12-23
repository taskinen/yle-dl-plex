"""Tests for skipping episodes that are already downloaded."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import Mock, call

import pytest

from yle_dl_plex import cli, yledl
from yle_dl_plex.yledl import DownloadFailed, Episode

URL = "https://areena.yle.fi/1-1"


def episode(number: int) -> Episode:
    return Episode.from_metadata(
        {
            "filename": f"Show/Season 01/Show - S01E{number:02d} - Title.mkv",
            "duration_seconds": 100,
            "webpage": f"https://areena.yle.fi/1-10{number}",
        }
    )


EPISODES = [episode(1), episode(2), episode(3)]


@pytest.fixture
def download(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock = Mock(return_value=yledl.RD_SUCCESS)
    monkeypatch.setattr(cli.yledl, "download_clips", mock)
    return mock


class TestVideoDuration:
    @pytest.mark.parametrize(("stdout", "expected"), [("100.5\n", 100.5), ("N/A\n", 0), ("", 0)])
    def test_reads_ffprobe_output(
        self, monkeypatch: pytest.MonkeyPatch, stdout: str, expected: float
    ) -> None:
        monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(stdout=stdout)))
        assert cli._video_duration(Path("video.mkv")) == expected

    @pytest.mark.parametrize(
        "error",
        [
            FileNotFoundError(),
            subprocess.TimeoutExpired("ffprobe", 20),
            subprocess.CalledProcessError(1, "ffprobe"),
        ],
    )
    def test_errors_count_as_unfinished(
        self, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        monkeypatch.setattr(subprocess, "run", Mock(side_effect=error))
        assert cli._video_duration(Path("video.mkv")) == 0


class TestIsDownloaded:
    @pytest.mark.parametrize(("duration", "expected"), [(100, True), (98, True), (97, False)])
    def test_compares_durations(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, duration: float, expected: bool
    ) -> None:
        video = tmp_path / EPISODES[0].filename
        video.parent.mkdir(parents=True)
        video.touch()
        monkeypatch.setattr(cli, "_video_duration", Mock(return_value=duration))
        assert cli._is_downloaded(EPISODES[0], tmp_path / "Show", tmp_path, True) is expected

    def test_missing_file(self, tmp_path: Path) -> None:
        assert not cli._is_downloaded(EPISODES[0], tmp_path / "Show", tmp_path, True)

    def test_finds_special_in_season_00(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        special = Episode.from_metadata(
            {"filename": "Show/Show - 2025-01-01 - Special.mkv", "duration_seconds": 100}
        )
        video = tmp_path / "Show" / "Season 00" / "Show - 2025-01-01 - Special.mkv"
        video.parent.mkdir(parents=True)
        video.touch()
        monkeypatch.setattr(cli, "_video_duration", Mock(return_value=100))
        assert cli._is_downloaded(special, tmp_path / "Show", tmp_path, True)


class TestDownloadEpisodes:
    def test_nothing_downloaded_uses_original_url(self, download: Mock, tmp_path: Path) -> None:
        cli._download_episodes(URL, EPISODES, EPISODES, tmp_path)
        assert download.call_args_list == [call(URL, tmp_path)]

    def test_everything_downloaded_skips_yle_dl(self, download: Mock, tmp_path: Path) -> None:
        assert cli._download_episodes(URL, EPISODES, [], tmp_path) == yledl.RD_SUCCESS
        download.assert_not_called()

    def test_downloads_only_missing_episodes(self, download: Mock, tmp_path: Path) -> None:
        cli._download_episodes(URL, EPISODES, EPISODES[1:], tmp_path)
        assert download.call_args_list == [call(ep.webpage, tmp_path) for ep in EPISODES[1:]]

    def test_failure_does_not_stop_the_others(self, download: Mock, tmp_path: Path) -> None:
        download.side_effect = [DownloadFailed("failed"), yledl.RD_SUCCESS]
        with pytest.raises(DownloadFailed):
            cli._download_episodes(URL, EPISODES, EPISODES[1:], tmp_path)
        assert download.call_count == 2
