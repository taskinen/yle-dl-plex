"""Tests for `_fetch_series_metadata`."""

from __future__ import annotations

import httpx
import respx

from yle_dl_plex.cli import _fetch_series_metadata

EPISODE_PAGE = """
<html><head><script type="application/ld+json">
{"@graph": [{"@type": "TVEpisode", "@id": "https://areena.yle.fi/1-100",
 "partOfSeries": {"@type": "TVSeries", "@id": "https://areena.yle.fi/1-99", "name": "Show"}}]}
</script></head></html>
"""
SERIES_PAGE = """
<html><head>
<link rel="preload" as="image" href="https://img.img-cdn.yle.fi/crop_limit,w_400/13-1-99-123">
<script type="application/ld+json">
{"@graph": [{"@type": "TVSeries", "@id": "https://areena.yle.fi/1-99", "name": "Show"}]}
</script></head></html>
"""
LOGO = "https://img.img-cdn.yle.fi/13-1-99-123"


@respx.mock
def test_episode_url_takes_logo_from_series_page() -> None:
    respx.get("https://areena.yle.fi/1-100").respond(text=EPISODE_PAGE)
    respx.get("https://areena.yle.fi/1-99").respond(text=SERIES_PAGE)
    with httpx.Client() as http:
        soup, series = _fetch_series_metadata(http, "1-100", "dir")
    assert (series.series_id, series.title, series.logo_url) == ("1-99", "Show", LOGO)
    # The season check needs the page the URL points to, not the series page.
    assert soup is not None
    assert "TVEpisode" in str(soup)


@respx.mock
def test_episode_url_without_series_page_has_no_logo() -> None:
    respx.get("https://areena.yle.fi/1-100").respond(text=EPISODE_PAGE)
    respx.get("https://areena.yle.fi/1-99").respond(status_code=500)
    with httpx.Client() as http:
        _, series = _fetch_series_metadata(http, "1-100", "dir")
    assert (series.series_id, series.title, series.logo_url) == ("1-99", "Show", "")


@respx.mock
def test_series_url_fetches_one_page() -> None:
    route = respx.get("https://areena.yle.fi/1-99").respond(text=SERIES_PAGE)
    with httpx.Client() as http:
        _, series = _fetch_series_metadata(http, "1-99", "dir")
    assert series.logo_url == LOGO
    assert route.call_count == 1
