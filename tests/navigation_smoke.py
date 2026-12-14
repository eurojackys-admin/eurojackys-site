"""Run after python3 build.py: validate generated navigation and SEO targets."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self, file):
        super().__init__()
        self.nav = False
        self.nav_links = []
        self.ids = set()
        self.categories = set()
        self.menu_languages = set()
        self.canonical = None
        self.alternates = {}
        self.feed(file.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "nav" and attrs.get("id") == "site-nav":
            self.nav = True
        if self.nav and tag == "a":
            self.nav_links.append(attrs["href"])
        if self.nav and attrs.get("data-menu-lang"):
            self.menu_languages.add(attrs["data-menu-lang"])
        if attrs.get("data-category"):
            self.categories.add(attrs["data-category"])
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs["href"]
        if tag == "link" and attrs.get("rel") == "alternate" and "hreflang" in attrs:
            self.alternates[attrs["hreflang"]] = attrs["href"]

    def handle_endtag(self, tag):
        if tag == "nav":
            self.nav = False


def load(path, pages):
    if path not in pages:
        file = ROOT / path.lstrip("/") / "index.html"
        assert file.is_file(), str(file)
        pages[path] = Page(file)
    return pages[path]


def main():
    pages = {}
    locations = [el.text for el in ET.parse(ROOT / "sitemap.xml").findall(".//{*}loc")]
    assert len(locations) == len(set(locations)), "duplicate sitemap URLs"
    for canonical in locations:
        path = urlsplit(canonical).path
        page = load(path, pages)
        if path == "/quizz/":  # the existing standalone quiz has its own layout
            continue
        assert page.canonical == canonical, "canonical: " + path
        target_languages = {"fr", "en"} if path == "/" else {path.split("/")[1]}
        assert page.menu_languages == target_languages, "menu language: " + path
        for href in page.nav_links:
            link = urlsplit(href)
            if link.netloc:
                continue
            target = load(link.path, pages)
            assert not link.fragment or link.fragment in target.ids, "%s -> %s" % (path, href)
            category = parse_qs(link.query).get("category")
            if category:
                assert category[0] in target.categories, "%s -> %s" % (path, href)
        if path != "/":
            assert {"fr", "en"} <= page.alternates.keys(), path
            for lang in ("fr", "en"):
                alt = page.alternates[lang]
                assert load(urlsplit(alt).path, pages).canonical == alt, alt
    print("Navigation, fragments, filtres et métadonnées vérifiés pour %d URL du sitemap." % len(locations))


if __name__ == "__main__":
    main()
