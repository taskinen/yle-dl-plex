"""Tests for skipping episodes that are already downloaded."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from yle_dl_plex import cli
from yle_dl_plex.yledl import Episode


def episode(number: int) -> Episode:
    return Episode.from_metadata(
        {
            "filename": f"Show/Season 01/Show - S01E{number:02d} - Title.mkv",
            "duration_seconds": 100,
            "webpage": f"https://areena.yle.fi/1-10{number}",
        }
    )


EPISODES = [episode(1), episode(2), episode(3)]


class TestVideoDuration:
    @pytest.mark.parametrize(
        ("info", "expected"),
        [
            # Matroska: the subtitles are longer than the video.
            (
                {
                    "streams": [
                        {"codec_type": "video", "tags": {"DURATION": "00:01:20.500000000"}},
                        {"codec_type": "audio", "tags": {"DURATION": "00:01:21.000000000"}},
                        {"codec_type": "subtitle", "tags": {"DURATION": "01:00:00.000000000"}},
                    ],
                    "format": {"duration": "3600.0"},
                },
                80.5,
            ),
            # MP4
            (
                {
                    "streams": [{"codec_type": "video", "duration": "80.5"}],
                    "format": {"duration": "90"},
                },
                80.5,
            ),
            # Radio programs have no video.
            (
                {
                    "streams": [{"codec_type": "audio", "duration": "80.5"}],
                    "format": {"duration": "80.5"},
                },
                80.5,
            ),
            # No track duration
            ({"streams": [{"codec_type": "video"}], "format": {"duration": "80.5"}}, 80.5),
            # Interrupted download
            ({"streams": [{"codec_type": "video"}], "format": {}}, 0),
            ({"streams": [], "format": {}}, 0),
        ],
    )
    def test_reads_ffprobe_output(
        self, monkeypatch: pytest.MonkeyPatch, info: dict[str, object], expected: float
    ) -> None:
        run = Mock(return_value=Mock(stdout=json.dumps(info)))
        monkeypatch.setattr(subprocess, "run", run)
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
