"""Check that our calls match the signatures of the installed yle-dl."""

from __future__ import annotations

from ipaddress import ip_address, ip_network
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest
from yledl import RD_SUCCESS, YleDlDownloader

from yle_dl_plex import yledl

URL = "https://areena.yle.fi/1-1"


@pytest.fixture
def downloader(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    # An autospec raises TypeError when a call doesn't fit the real signature.
    spec = create_autospec(YleDlDownloader)
    monkeypatch.setattr(yledl, "YleDlDownloader", spec)
    instance: MagicMock = spec.return_value
    return instance


def test_fetch_episode_metadata(downloader: MagicMock, tmp_path: Path) -> None:
    downloader.get_metadata.return_value = [{"title": "Pilot"}]
    episodes = yledl.fetch_episode_metadata(URL, tmp_path)
    assert [ep.title for ep in episodes] == ["Pilot"]


def test_download_clips(downloader: MagicMock, tmp_path: Path) -> None:
    downloader.download_clips.return_value = RD_SUCCESS
    assert yledl.download_clips(URL, tmp_path) == RD_SUCCESS


def test_download_clips_raises_on_failure(downloader: MagicMock, tmp_path: Path) -> None:
    downloader.download_clips.return_value = yledl.RD_FAILED
    with pytest.raises(yledl.DownloadFailed):
        yledl.download_clips(URL, tmp_path)


def test_wiring_sets_forwarded_for_address(tmp_path: Path) -> None:
    # Without a value, yle-dl's ffprobe requests carry "X-Forwarded-For: None".
    address = yledl._build_wiring(tmp_path).io.x_forwarded_for
    assert ip_address(address) in ip_network("91.152.0.0/13")
