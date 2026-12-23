# yle-dl-plex

[![CI][ci-badge]][ci-link]
[![Coverage][coverage-badge]][coverage-link]
[![Python 3.14+][python-badge]][python-link]
[![License: MIT][license-badge]][license-link]
[![Ruff][ruff-badge]][ruff-link]
[![Checked with mypy][mypy-badge]][mypy-link]
[![uv][uv-badge]][uv-link]

[ci-badge]: https://github.com/taskinen/yle-dl-plex/actions/workflows/ci.yml/badge.svg
[ci-link]: https://github.com/taskinen/yle-dl-plex/actions/workflows/ci.yml
[coverage-badge]: https://raw.githubusercontent.com/taskinen/yle-dl-plex/python-coverage-comment-action-data/badge.svg
[coverage-link]: https://github.com/taskinen/yle-dl-plex/tree/python-coverage-comment-action-data
[python-badge]: https://img.shields.io/badge/python-3.14%2B-blue?logo=python&logoColor=white
[python-link]: https://www.python.org/downloads/
[license-badge]: https://img.shields.io/github/license/taskinen/yle-dl-plex
[license-link]: LICENSE
[ruff-badge]: https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json
[ruff-link]: https://github.com/astral-sh/ruff
[mypy-badge]: https://www.mypy-lang.org/static/mypy_badge.svg
[mypy-link]: https://mypy-lang.org/
[uv-badge]: https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json
[uv-link]: https://github.com/astral-sh/uv

Download a TV series from [Yle Areena](https://areena.yle.fi/) and turn it
into a fully-furnished Plex library entry — with the proper series title,
plot, poster, fan-art background, transparent show-logo wordmark,
per-episode plots, air dates, runtimes and thumbnails — all stored as
offline NFO files that Plex picks up without ever touching the internet.

If you have a Plex server and you want a Yle series to sit on your shelf
next to your other content, this is the tool. It builds on
[`yle-dl`](https://github.com/aajanki/yle-dl) for the actual video
download and adds the Plex/Kodi metadata layer that `yle-dl` doesn't
provide.

## What it looks like in Plex

Without local metadata, Plex shows a Yle series as a generic-looking
folder with little more than the file names — no poster, no description,
no per-episode artwork.

After running `yle-dl-plex` and refreshing the library, the same series
has the correct title, plot summary, hero artwork, clearlogo wordmark,
and per-episode descriptions and thumbnails.

**Before**

![Before — Plex showing a Yle series without metadata](docs/before.webp)

**After**

![After — Plex showing the same series with title, poster, background, clearlogo and episode artwork](docs/after.webp)

## What it does

For a given Yle Areena series URL, `yle-dl-plex`:

1. Asks `yle-dl` for the list of episodes and their metadata.
2. Downloads each episode video to disk (skippable with `--metadata-only`).
3. Fetches the series' Areena page and extracts the series title, plot,
   poster, background image, and — when one is available — the
   transparent-PNG show logo (clearlogo wordmark).
4. Writes a `tvshow.nfo`, `poster.jpg`, `background.jpg` and (when
   present) `clearlogo.png` next to the season folders, plus a
   `<episode>.nfo` and `<episode>.jpg` next to every video.
5. Picks the high-resolution hero background image (the 16:9 one without
   the show title baked in) for `background.jpg`, so Plex's fan-art
   slot gets a clean image instead of one with a logo overlay.

The result is a directory tree that the Plex *Plex TV Series (NFO)* or
*Personal Media Shows* agent reads end-to-end — no Plex Pass, no online
metadata lookups, no manual entry.

The `clearlogo.png` is used by Plex's mobile and TV apps in place of a
plain text title — the typography matches the show's branding.

## Output layout

```
<destdir>/<series>/
  tvshow.nfo
  poster.jpg
  background.jpg
  clearlogo.png                  (optional — only when the show has a logo)
  Season 01/
    <series> - S01E01 - <title>.mkv
    <series> - S01E01 - <title>.nfo
    <series> - S01E01 - <title>.jpg
    ...
```

Specials that don't have a season + episode number (a one-off episode
inside an otherwise-seasoned show) are routed into a `Season 00/`
subfolder, the Plex/Kodi convention for specials:

```
<destdir>/<series>/
  Season 00/
    <series> - 2025-12-30 - SPESIAALI: Madrid.mkv
    <series> - 2025-12-30 - SPESIAALI: Madrid.nfo
    <series> - 2025-12-30 - SPESIAALI: Madrid.jpg
```

A miniseries that numbers its episodes but has no seasons uses
`Season 01/`, as Plex expects.

Date-only shows that never use season markers at all (think of a daily
news magazine) land every episode directly in `<series>/` with no season
subfolder.

## Requirements

- **Python 3.14** or newer.
- **`uv`** — see [installation
  instructions](https://docs.astral.sh/uv/getting-started/installation/).
- **`ffmpeg`** on `PATH` — `yle-dl` uses it to mux the downloaded
  streams.
- A working internet connection to Yle servers, and (for some content)
  a Finnish IP address. Yle's geo-restrictions are out of scope for this
  tool — if `yle-dl` itself can fetch the stream, so can we.

That's the full list. No Plex Pass, no API keys, no online metadata
account.

## Installing

```bash
git clone <this repo> yle-dl-plex
cd yle-dl-plex
uv sync
```

`uv sync` creates a virtual environment in `.venv/` and installs every
dependency including `yle-dl` and `ffmpeg`-aware download backends. The
console script `yle-dl-plex` is now runnable via `uv run`.

## Using it

The simplest run downloads a full series into the current directory.
The examples below use *Ihmisten Puolue*
(<https://areena.yle.fi/1-50363509>):

```bash
uv run yle-dl-plex https://areena.yle.fi/1-50363509
```

Pick an output directory — useful when you want the series to land
directly inside a Plex library:

```bash
uv run yle-dl-plex \
  --destdir "/Volumes/Media/TV Shows" \
  https://areena.yle.fi/1-50363509
```

Re-generate just the metadata for an already-downloaded series (no video
download, no risk of re-fetching gigabytes):

```bash
uv run yle-dl-plex --metadata-only \
  --destdir "/Volumes/Media/TV Shows" \
  https://areena.yle.fi/1-50363509
```

Download videos only, without NFO files (matches the behaviour of
`yle-dl` on its own):

```bash
uv run yle-dl-plex --skip-metadata \
  --destdir "/Volumes/Media/TV Shows" \
  https://areena.yle.fi/1-50363509
```

Verbose logging (shows every HTTP request and the upstream `yle-dl`
debug output):

```bash
uv run yle-dl-plex -v --destdir /tmp/test https://areena.yle.fi/1-50363509
```

You can pass either a **series URL** or an **individual episode URL**.
Both work; an episode URL still finds the parent series and downloads
the matching season's video into the right `Season XX/` subfolder.

A film or other program that doesn't belong to a series also works. It is
saved as a show with one episode, in a folder named after the program.

## Configuring Plex to pick up the NFO

This is the easy step to get wrong. The **default** Plex *TV Series*
agent ignores `.nfo` files. To get the metadata produced by
`yle-dl-plex` to actually show up in Plex:

1. In Plex, open **Settings → Manage → Libraries**.
2. Edit the library that will hold the downloaded content (or create a
   new "TV Shows" library and add the destination folder to it).
3. Click **Advanced**.
4. Set **Agent** to **Plex TV Series (NFO)** or, if you prefer no
   internet metadata at all, **Personal Media Shows** with the NFO
   scanner.
5. Save, then **Scan Library Files**.

After the scan, the show should appear with its Areena title, plot,
poster, background and clearlogo. Per-episode descriptions, air dates,
and thumbnails follow.

If the show is missing artwork or shows generic icons, double-check the
agent setting — it's almost always the cause.

## What gets written

| File | What it contains |
|------|------------------|
| `tvshow.nfo` | Series title, plot, poster URL, studio (`Yle`), Yle program ID |
| `poster.jpg` | Series poster (portrait) |
| `background.jpg` | Series fan-art background (16:9, clean, up to 4K) |
| `clearlogo.png` | Transparent-PNG show wordmark, when the page exposes one (used by Plex mobile and TV apps in place of the text title) |
| `<episode>.nfo` | Episode title, season + episode number, plot, air date, runtime, thumbnail URL, studio, Yle program ID |
| `<episode>.jpg` | Episode thumbnail |

All NFOs are valid XML, properly escaped, and writeable in a single
atomic step (no half-written files if you cancel mid-run).

## Development

Install the dev tooling (pytest, ruff, mypy, coverage) into the same
virtualenv:

```bash
uv sync --all-groups
```

Then run any of:

```bash
uv run pytest                          # unit tests
uv run pytest --cov --cov-report=term-missing
uv run ruff check .                    # lint
uv run ruff format --check .           # format check (drop --check to apply)
uv run mypy                            # strict type check
```

GitHub Actions runs all four on every PR and on pushes to `main`; see
[`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Limitations and known quirks

- **Geo-blocked content.** Yle restricts most content to Finland;
  `yle-dl-plex` does not bypass that. If `yle-dl` can fetch the video
  from your location, this tool can too.
- **No subtitles file management.** `yle-dl` muxes subtitles into the
  `.mkv` directly; we don't write external `.srt` files. Plex still
  displays them from the muxed track.
- **Plex agent.** As stated above — without an NFO-capable agent, your
  library will look unchanged.
- **Specials without episode numbers** are placed into a `Season 00/`
  folder under the series root, matching the Plex/Kodi specials
  convention. Plex treats them as season-0 specials.
- **No clearlogo on some shows.** Not every Areena page advertises a
  transparent-PNG show logo. When none is present, `clearlogo.png` is
  skipped and Plex falls back to the text title.
- **Failed downloads.** Each episode is tried up to three times. If it still
  fails, the other episodes and their metadata are written anyway, the failed
  ones are listed at the end, and the exit code is 1. Unfinished videos stay in
  the hidden folder `.yle-dl-plex-unfinished` while they are downloaded, and
  never get the name of a finished one.
- **Re-runs are cheap.** Videos that are already downloaded completely
  are skipped, and unfinished ones are downloaded again. NFO and artwork are always
  regenerated, so you can re-run after Areena updates a series'
  metadata and pick up the new description / poster.

## License

MIT — see [`LICENSE`](LICENSE). `yle-dl` itself is GPL-3-or-later; you
accept those terms by depending on it.

## Acknowledgements

- [`yle-dl`](https://github.com/aajanki/yle-dl) by Antti Ajanki — the
  workhorse that does the actual stream extraction and download.
- The Plex and Kodi/XBMC communities for defining the NFO conventions
  this tool writes against.
