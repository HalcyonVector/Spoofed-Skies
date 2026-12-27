"""Stream one day of adsb.lol globe history straight off GitHub releases.

The archive for a day is a plain tar, split into parts (.tar.aa, .tar.ab,
sometimes .tar.ac) from 2024 on and published as one .tar in 2023. `DayStream` presents the parts as one forward-only file object, so the
tar can be read in `r|` mode without writing anything to disk. If a connection
drops mid-part it reopens the part with an HTTP Range header and carries on from
the same byte.
"""

from __future__ import annotations

import datetime as dt
import io
import logging
import time

import requests

log = logging.getLogger(__name__)

BASE = "https://github.com/adsblol/globe_history_{year}/releases/download/{tag}/{tag}.tar{suffix}"
SUFFIXES = [".aa", ".ab", ".ac", ".ad", ".ae"]
CHUNK = 1 << 20
MAX_RETRIES = 6


# Tag variants of the main (prod) feed, preferred first. Checked against every tag
# in the four repos on 2026-12-11: 1,350 days have prod-0, 14 only prod-0tmp,
# prod-1 only ever appears next to prod-0, and 2026-05-06 has staging only (left
# out on purpose: staging is a different feed).
VARIANTS = ("prod-0", "prod-0tmp")


def tag_for(day: dt.date, variant: str = "prod-0") -> str:
    return f"v{day:%Y.%m.%d}-planes-readsb-{variant}"


def part_urls(day: dt.date, repo_year: int | None = None, variant: str = "prod-0") -> list[str]:
    """Split parts in order."""
    tag = tag_for(day, variant)
    return [BASE.format(year=repo_year or day.year, tag=tag, suffix=s) for s in SUFFIXES]


def single_url(day: dt.date, repo_year: int | None = None, variant: str = "prod-0") -> str:
    return BASE.format(year=repo_year or day.year, tag=tag_for(day, variant), suffix="")


def candidate_layouts(day: dt.date) -> list[list[str]]:
    """Every place a day's archive may live, most likely first.

    Releases are usually in the repo of their own year, split or (2023) single,
    but days at a year boundary can sit in the neighbouring year's repo
    (2023-12-31 is in globe_history_2024).
    """
    out = []
    for variant in VARIANTS:
        for year in (day.year, day.year + 1, day.year - 1):
            out.append(part_urls(day, year, variant))
            out.append([single_url(day, year, variant)])
    return out


def _backoff(attempt: int) -> None:
    time.sleep(min(60, 2**attempt))


class _Part:
    """One release asset, read sequentially with resume on failure."""

    def __init__(self, session: requests.Session, url: str):
        self.session, self.url = session, url
        self.pos = 0
        self.resp = None
        self.iter = None
        self.exists = self._open()

    def _open(self) -> bool:
        headers = {"Range": f"bytes={self.pos}-"} if self.pos else {}
        for attempt in range(MAX_RETRIES):
            try:
                r = self.session.get(self.url, headers=headers, stream=True, timeout=60)
                if r.status_code == 404:
                    return False
                if self.pos and r.status_code != 206:
                    raise OSError(f"server ignored Range for {self.url}")
                r.raise_for_status()
                self.resp, self.iter = r, r.iter_content(CHUNK)
                return True
            except (OSError, requests.RequestException) as e:
                log.warning("open %s failed (%s), retry %d", self.url, e, attempt + 1)
                _backoff(attempt)
        raise OSError(f"could not open {self.url}")

    def next_chunk(self) -> bytes:
        for attempt in range(MAX_RETRIES):
            try:
                chunk = next(self.iter, b"")
                self.pos += len(chunk)
                return chunk
            except (OSError, requests.RequestException) as e:
                log.warning("read %s failed at %d (%s), resuming", self.url, self.pos, e)
                _backoff(attempt)
                self.resp.close()
                if not self._open():
                    raise OSError(f"{self.url} vanished mid-download") from e
        raise OSError(f"too many failures reading {self.url}")


class DayStream(io.RawIOBase):
    """Forward-only file object over all parts of one day's tar."""

    def __init__(self, day: dt.date, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.part: _Part | None = None
        self.buf = memoryview(b"")
        self.bytes_read = 0
        self.parts_seen = 0
        for urls in candidate_layouts(day):
            self.urls, self.idx = urls, 0
            self._advance()
            if self.part is not None:
                break
        else:
            raise FileNotFoundError(f"no prod release for {day} in any globe_history repo")

    def _advance(self) -> None:
        self.part = None
        while self.idx < len(self.urls):
            p = _Part(self.session, self.urls[self.idx])
            self.idx += 1
            if p.exists:
                self.part = p
                self.parts_seen += 1
                log.info("streaming %s", p.url.rsplit("/", 1)[-1])
                return
            # first missing suffix ends the sequence (parts are contiguous)
            self.idx = len(self.urls)

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not len(self.buf):
            if self.part is None:
                return 0
            chunk = self.part.next_chunk()
            if chunk:
                self.buf = memoryview(chunk)
            else:
                self._advance()
        n = min(len(b), len(self.buf))
        b[:n] = self.buf[:n]
        self.buf = self.buf[n:]
        self.bytes_read += n
        return n
