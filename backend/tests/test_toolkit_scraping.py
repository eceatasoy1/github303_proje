"""Scraper tests run offline: the HTML page and robots.txt are local test data."""
from urllib.robotparser import RobotFileParser

import pytest

from app.toolkit import scraping
from tests.conftest import FIXTURES

SAMPLE = (FIXTURES / "venue_sample.html").read_text(encoding="utf-8")


def robots(*lines):
    parser = RobotFileParser()
    parser.parse(list(lines))
    return parser


def test_parse_venue_from_sample_page():
    info = scraping.parse_venue(SAMPLE, "https://tr.wikipedia.org/wiki/Ornek")
    assert info.name == "Örnek Kır Bahçesi"
    assert info.location == "Urla, İzmir , Türkiye" or info.location == "Urla, İzmir, Türkiye"
    assert (info.latitude, info.longitude) == (38.3225, 26.765)
    assert info.summary.startswith("Örnek Kır Bahçesi, testler için")
    assert "[1]" not in info.summary and "  " not in info.summary
    assert info.to_dict()["source_url"] == "https://tr.wikipedia.org/wiki/Ornek"


def test_parse_page_without_infobox_or_coordinates():
    info = scraping.parse_venue("<h1>Boş</h1><p>kısa</p>", "https://tr.wikipedia.org/wiki/Bos")
    assert info.name == "Boş"
    assert info.summary is None and info.location is None and info.latitude is None


def test_wikipedia_url_encodes_turkish_letters():
    assert scraping.wikipedia_url("Çırağan Sarayı") == (
        "https://tr.wikipedia.org/wiki/%C3%87%C4%B1ra%C4%9Fan_Saray%C4%B1"
    )
    with pytest.raises(scraping.ScrapeNotAllowed):
        scraping.wikipedia_url("x", lang="de")


def test_only_allowed_hosts_and_https():
    allow_all = robots("User-agent: *", "Allow: /")
    scraping.check_allowed("https://tr.wikipedia.org/wiki/Ankara", allow_all)
    for url in ("https://example.com/page", "http://tr.wikipedia.org/wiki/Ankara", "https://evil.wikipedia.org.x.com/"):
        with pytest.raises(scraping.ScrapeNotAllowed, match="not an allowed source"):
            scraping.check_allowed(url, allow_all)


def test_robots_txt_is_respected():
    deny = robots("User-agent: *", "Disallow: /wiki/Special:")
    scraping.check_allowed("https://tr.wikipedia.org/wiki/Ankara", deny)
    with pytest.raises(scraping.ScrapeNotAllowed, match="robots.txt"):
        scraping.check_allowed("https://tr.wikipedia.org/wiki/Special:Random", deny)


def test_scrape_venue_uses_fetch(monkeypatch):
    seen = []

    def fake_fetch(url):
        seen.append(url)
        return SAMPLE

    monkeypatch.setattr(scraping, "fetch_html", fake_fetch)
    info = scraping.scrape_venue("Örnek Kır Bahçesi")
    assert info.latitude == 38.3225
    assert seen == [scraping.wikipedia_url("Örnek Kır Bahçesi")]
