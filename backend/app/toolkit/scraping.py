"""Web scraping: collect venue information for an event from permitted sources.

Rules this scraper follows:
1. Only hosts in ALLOWED_HOSTS (Wikipedia) are scraped. Other sites are refused.
2. robots.txt of the site is read and respected (urllib.robotparser).
3. At most one request per second (@rate_limited) with a clear User-Agent.
4. Pages are cached (@memoize) so the same page is never downloaded twice.

Example:  python -m app.toolkit venue "Çırağan Sarayı"
"""
import logging
import re
from dataclasses import asdict, dataclass
from urllib.parse import quote, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from app.toolkit.decorators import logged, memoize, rate_limited

log = logging.getLogger("app.toolkit")

ALLOWED_HOSTS = {"tr.wikipedia.org", "en.wikipedia.org"}
USER_AGENT = "QeverAI-StudentProject/1.0 (COMP303 course project; educational use)"
TIMEOUT = 10


class ScrapeNotAllowed(Exception):
    """The URL is not on the allow-list or robots.txt forbids it."""


@dataclass
class VenueInfo:
    name: str
    summary: str | None
    location: str | None
    latitude: float | None
    longitude: float | None
    source_url: str

    def to_dict(self) -> dict:
        return asdict(self)


def wikipedia_url(name: str, lang: str = "tr") -> str:
    host = f"{lang}.wikipedia.org"
    if host not in ALLOWED_HOSTS:
        raise ScrapeNotAllowed(f"Language {lang!r} is not allowed")
    return f"https://{host}/wiki/{quote(name.strip().replace(' ', '_'))}"


@memoize(maxsize=32)
def _robots_for(host: str) -> RobotFileParser:
    parser = RobotFileParser()
    resp = requests.get(f"https://{host}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    parser.parse(resp.text.splitlines() if resp.ok else [])
    return parser


def check_allowed(url: str, robots: RobotFileParser | None = None) -> None:
    """Raise ScrapeNotAllowed unless the host is allowed and robots.txt permits the URL."""
    host = urlparse(url).hostname or ""
    if urlparse(url).scheme != "https" or host not in ALLOWED_HOSTS:
        raise ScrapeNotAllowed(f"{host or url} is not an allowed source")
    robots = robots or _robots_for(host)
    if not robots.can_fetch(USER_AGENT, url):
        raise ScrapeNotAllowed(f"robots.txt of {host} does not allow {url}")


@memoize(maxsize=64)
@rate_limited(1.0)
@logged
def fetch_html(url: str) -> str:
    """Download a page (after the checks above). Cached and rate limited."""
    check_allowed(url)
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    resp.encoding = resp.encoding or "utf-8"
    return resp.text


_LOCATION_LABELS = ("konum", "adres", "yer", "location", "address")
_SPACES = re.compile(r"\s+")
_REFS = re.compile(r"\[\d+\]")  # footnote markers like [1]


def _clean(text: str) -> str:
    return _SPACES.sub(" ", _REFS.sub("", text)).strip()


def parse_venue(html: str, source_url: str) -> VenueInfo:
    """Extract name, first paragraph, location and coordinates from a Wikipedia page."""
    soup = BeautifulSoup(html, "html.parser")

    heading = soup.find(id="firstHeading") or soup.find("h1")
    name = _clean(heading.get_text()) if heading else ""

    summary = None
    content = soup.find(class_="mw-parser-output") or soup
    for p in content.find_all("p"):
        text = _clean(p.get_text())
        if len(text) > 40:  # skip empty and coordinate-only paragraphs
            summary = text
            break

    location = None
    infobox = soup.find("table", class_="infobox")
    if infobox:
        for row in infobox.find_all("tr"):
            th, td = row.find("th"), row.find("td")
            if th and td and _clean(th.get_text()).lower() in _LOCATION_LABELS:
                location = _clean(td.get_text(" "))
                break

    lat = lon = None
    geo = soup.find(class_="geo")
    if geo:
        parts = re.split(r"[;,\s]+", geo.get_text().strip())
        try:
            lat, lon = float(parts[0]), float(parts[1])
        except (ValueError, IndexError):
            lat = lon = None

    return VenueInfo(name, summary, location, lat, lon, source_url)


def scrape_venue(name: str, lang: str = "tr") -> VenueInfo:
    """Look up a venue on Wikipedia and return what was found."""
    url = wikipedia_url(name, lang)
    return parse_venue(fetch_html(url), url)
