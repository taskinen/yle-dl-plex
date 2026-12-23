"""Tests for the output paths built by `SeriesTitleFormatter`."""

from __future__ import annotations

import inspect
from datetime import datetime
from pathlib import Path

from yledl.extractors import AreenaExtractor

from yle_dl_plex.cli import _series_dir
from yle_dl_plex.yledl import OUTPUT_TEMPLATE, SeriesTitleFormatter

PUBLISHED = datetime(2026, 12, 20, 0, 1)
FORMATTER = SeriesTitleFormatter(OUTPUT_TEMPLATE)


def test_episode_in_series() -> None:
    path = FORMATTER.format("Pilot", PUBLISHED, series_title="Show", season=1, episode=2)
    assert path == "Show/Season 01/Show - S01E02 - Pilot"


def test_standalone_program_gets_its_own_directory() -> None:
    path = FORMATTER.format("Film", PUBLISHED)
    assert path == "Film//Film - 2026-12-20 - Film"
    destdir = Path("/library")
    assert _series_dir(destdir / f"{path}.mkv", destdir) == destdir / "Film"


def test_episode_with_same_title_as_series() -> None:
    path = FORMATTER.format("Show", PUBLISHED, series_title="Show", season=1, episode=1)
    assert path == "Show/Season 01/Show - S01E01 - Show"


def test_slash_in_title_does_not_add_a_directory() -> None:
    path = FORMATTER.format("Either/Or", PUBLISHED)
    assert path == "Either_Or//Either_Or - 2026-12-20 - Either_Or"


def test_numbered_episode_without_season_is_in_season_1() -> None:
    path = FORMATTER.format("Pilot", PUBLISHED, series_title="Show", episode=2)
    assert path == "Show/Season 01/Show - S01E02 - Pilot"


def test_unnumbered_episode_gets_no_season() -> None:
    path = FORMATTER.format("News", PUBLISHED, series_title="Show")
    assert path == "Show//Show - 2026-12-20 - News"


def test_yle_dl_passes_season_and_episode_by_name() -> None:
    # SeriesTitleFormatter.format() only sees them as keyword arguments.
    source = inspect.getsource(AreenaExtractor.program_info_for_pid)
    assert "title_formatter.format(**title_params)" in source
