"""Tests for probing streams without an X-Forwarded-For header."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from yledl import StreamFilters
from yledl.errors import FfmpegNotFoundError

from yle_dl_plex.yledl import _build_wiring, _PlainFfprobe

URL = "https://example.com/master.m3u8"


def test_yle_dl_uses_our_ffprobe(tmp_path: Path) -> None:
    wiring = _build_wiring(tmp_path)
    assert isinstance(wiring.downloader.create_prober(wiring.io, StreamFilters()), _PlainFfprobe)


def test_no_forwarded_for_header(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    check_output = Mock(return_value=b'{"programs": []}')
    monkeypatch.setattr(subprocess, "check_output", check_output)
    io = _build_wiring(tmp_path).io
    assert io.ffprobe().show_programs_for_url(URL) == {"programs": []}
    args = check_output.call_args.args[0]
    assert args[-1] == URL
    assert "-headers" not in args
    # Without an address, yle-dl leaves the header out of downloads.
    assert io.x_forwarded_for is None


def test_missing_ffprobe(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(subprocess, "check_output", Mock(side_effect=FileNotFoundError))
    with pytest.raises(FfmpegNotFoundError):
        _build_wiring(tmp_path).io.ffprobe().show_programs_for_url(URL)
