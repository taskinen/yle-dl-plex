"""Tests for episodes whose title contains dots, such as a date."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest
import respx

from yle_dl_plex.cli import _process_episode, _relocate_orphan_episode
from yle_dl_plex.yledl import Episode

THUMBNAIL = "https://images.cdn.yle.fi/thumb.jpg"


@respx.mock
def test_metadata_files_match_the_video(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    respx.get(THUMBNAIL).mock(return_value=httpx.Response(200, content=b"jpg"))
    video = tmp_path / "Show" / "Season 01" / "Show - S01E02 - su 26.6.2022.mkv"
    video.parent.mkdir(parents=True)
    video.touch()
    episode = Episode.from_metadata({"filename": str(video), "thumbnail": THUMBNAIL})

    with httpx.Client() as http, caplog.at_level(logging.WARNING):
        _process_episode(episode, tmp_path, tmp_path / "Show", "Show", http, seasoned=True)

    assert sorted(path.name for path in video.parent.iterdir()) == [
        "Show - S01E02 - su 26.6.2022.jpg",
        "Show - S01E02 - su 26.6.2022.mkv",
        "Show - S01E02 - su 26.6.2022.nfo",
    ]
    assert not caplog.records


def test_special_is_moved_to_season_00(tmp_path: Path) -> None:
    video = tmp_path / "Show" / "Show - 2022-06-26 - su 26.6.2022.mkv"
    video.parent.mkdir()
    video.touch()
    episode = Episode.from_metadata({"filename": str(video)})

    _relocate_orphan_episode(episode, video.parent, tmp_path, seasoned=True)

    assert (video.parent / "Season 00" / video.name).is_file()
    assert not video.exists()
