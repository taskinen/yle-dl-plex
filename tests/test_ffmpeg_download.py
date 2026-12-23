"""Download a local HLS stream with the installed yle-dl and ffmpeg.

The other tests don't run ffmpeg, so they can't notice when yle-dl builds a
command that the installed ffmpeg rejects.
"""

from __future__ import annotations

import functools
import json
import shutil
import subprocess
import threading
from collections.abc import Iterator
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest
from yledl import RD_SUCCESS
from yledl.clip import Clip
from yledl.streamprobe import probe_flavors

from yle_dl_plex.yledl import _build_wiring

pytestmark = [
    pytest.mark.ffmpeg,
    pytest.mark.skipif(
        not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg is not installed"
    ),
]

SUBTITLES = "1\n00:00:00,500 --> 00:00:02,000\nHei\n"


class _QuietHandler(SimpleHTTPRequestHandler):
    forwarded_for: ClassVar[list[str | None]] = []

    def do_GET(self) -> None:
        self.forwarded_for.append(self.headers.get("X-Forwarded-For"))
        super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def stream_url(tmp_path: Path) -> Iterator[str]:
    """Serve a short stream with video, audio and subtitles, like Areena's."""
    root = tmp_path / "hls"
    root.mkdir()
    (root / "sub.srt").write_text(SUBTITLES)
    command = (
        "ffmpeg -v error -f lavfi -i testsrc=s=320x180:r=25:d=4 -f lavfi -i sine=d=4 -i sub.srt "
        "-map 0:v -map 1:a -map 2:s -c:v libx264 -preset ultrafast -pix_fmt yuv420p "
        "-c:a aac -c:s webvtt -f hls -hls_time 2 -hls_playlist_type vod "
        "-master_pl_name master.m3u8 -var_stream_map v:0,a:0,s:0,sgroup:subs stream.m3u8"
    )
    subprocess.run(command.split(), cwd=root, check=True, timeout=60)

    handler = functools.partial(_QuietHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/master.m3u8"
        server.shutdown()


def test_download(stream_url: str, tmp_path: Path) -> None:
    io = _build_wiring(tmp_path).io
    flavors = [f for f in probe_flavors(stream_url, False, io.ffprobe()) if f.height]
    assert [flavor.height for flavor in flavors] == [180]

    video = tmp_path / "video.mkv"
    clip = Clip(webpage="https://areena.yle.fi/1-1", flavors=flavors, duration_seconds=4)
    assert flavors[0].streams[0].save_stream(str(video), clip, io) == RD_SUCCESS

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
        capture_output=True,
        check=True,
        timeout=20,
    )
    result = json.loads(probe.stdout)
    assert [s["codec_type"] for s in result["streams"]] == ["video", "audio", "subtitle"]
    assert float(result["format"]["duration"]) == pytest.approx(4, abs=0.5)

    # Neither ffprobe nor ffmpeg sent an X-Forwarded-For header.
    assert set(_QuietHandler.forwarded_for) == {None}
