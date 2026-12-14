"""Check the generated site; optionally probe the Netlify preview and external URLs."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener, Request, urlopen
import tomllib
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://eurojackys.com"
SITE_HOSTS = {"eurojackys.com", "www.eurojackys.com"}
SUPPORT = ["/admin/", "/fr/merci/", "/en/thanks/"]
NOT_FOUND = "/__verification-eurojackys-page-inexistante__/"
NON_NAVIGABLE = {"preconnect", "dns-prefetch"}


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links, self.ids, self.canonical = [], set(), []
        self.alternates = {}
        self.lang = None
        self.noindex = False
        self.feed(source)

    def handle_starttag(self, tag, pairs):
        a = dict(pairs)
        rel = set((a.get("rel") or "").split())
        if tag == "html":
            self.lang = a.get("lang")
        if a.get("id") or (tag == "a" and a.get("name")):
            self.ids.add(a.get("id") or a["name"])
        if tag == "meta" and (a.get("name") or "").lower() == "robots":
            self.noindex |= "noindex" in (a.get("content") or "").lower()
        if tag == "link" and "canonical" in rel:
            self.canonical.append(a.get("href"))
        if tag == "link" and "alternate" in rel and "hreflang" in a:
            self.alternates[a["hreflang"]] = a.get("href")
        if not rel.intersection(NON_NAVIGABLE):
            for key in ("href", "src", "poster", "action"):
                if a.get(key):
                    self.links.append((tag, a[key]))
            if a.get("srcset") and not a["srcset"].startswith("data:"):
                self.links.extend((tag, part.strip().split()[0])
                                  for part in a["srcset"].split(",") if part.strip())


def locations(xml):
    return [el.text for el in ET.fromstring(xml).findall(".//{*}loc")]


def relative_file(path):
    entry = ROOT / unquote(path).lstrip("/")
    if entry.is_dir():
        entry /= "index.html"
    return entry


@lru_cache
def page_at(path):
    return Page(relative_file(path).read_text(encoding="utf-8"))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, follow=True, method="GET", read=False):
    try:
        parts = urlsplit(url)
        # Match browser UTF-8 encoding for filenames from the CMS without
        # double-encoding URLs that already contain percent escapes.
        escaped = parts._replace(path=quote(parts.path, safe="/%:@!$&'()*+,;=-._~"),
                                 query=quote(parts.query, safe="%/:?@!$&'()*+,;=-._~"),
                                 fragment="").geturl()
        req = Request(escaped, method=method, headers={"User-Agent": "Mozilla/5.0 EuroJackys QA"})
        opener = urlopen if follow else build_opener(NoRedirect()).open
        with opener(req, timeout=15) as response:
            return response.status, response.geturl(), response.headers, response.read() if read else b""
    except HTTPError as exc:
        return exc.code, exc.geturl(), exc.headers, b""
    except (ValueError, OSError, URLError) as exc:
        return 0, str(exc), {}, b""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", help="Netlify deploy preview base URL (read-only)")
    parser.add_argument("--external", action="store_true", help="Check external URLs")
    args = parser.parse_args()
    errors, warnings = [], []
    internal, external = defaultdict(set), defaultdict(set)
    sitemap = locations((ROOT / "sitemap.xml").read_bytes())
    paths = {urlsplit(url).path for url in sitemap}
    legacy = {line for line in (ROOT / "tests/legacy_urls.txt").read_text().splitlines()
              if line.startswith("/")}
    if legacy - paths:
        errors.append(f"URLs historiques sorties du sitemap : {sorted(legacy - paths)}")
    if len(sitemap) != len(paths) or set(sitemap) != {SITE + path for path in paths}:
        errors.append("Sitemap : doublon, URL hors domaine ou paramètre.")
    for path in sorted(paths | set(SUPPORT)):
        if not relative_file(path).is_file():
            errors.append(f"Page absente : {path}")
            continue
        page = page_at(path)
        if path in paths and (page.canonical != [SITE + path] or page.noindex):
            errors.append(f"Canonical/indexation invalide : {path}")
        if path in SUPPORT and not page.noindex:
            errors.append(f"Noindex manquant : {path}")
        if path in paths and path.startswith(("/fr/", "/en/")):
            if page.lang != path.split("/")[1] or not {"fr", "en", "x-default"} <= page.alternates.keys():
                errors.append(f"Métadonnées bilingues absentes : {path}")
            for lang in ("fr", "en"):
                alt = page.alternates.get(lang, "")
                dest = urlsplit(alt).path
                if (dest not in paths or alt != SITE + dest or not relative_file(dest).is_file()
                        or page_at(dest).lang != lang
                        or page_at(dest).alternates != page.alternates):
                    errors.append(f"Alternance non réciproque : {path} ({lang}: {alt})")
        for tag, href in page.links:
            if href.startswith(("mailto:", "tel:", "data:", "javascript:")):
                continue
            if any(char.isspace() for char in href):
                errors.append(f"Lien mal formé : {path} → {href}")
                continue
            link = urlsplit(urljoin(SITE + path, href))
            if link.scheme not in ("http", "https"):
                continue
            if link.netloc not in SITE_HOSTS:
                external[link._replace(fragment="").geturl()].add(path)
                continue
            internal[link.path].add(path)
            target = relative_file(link.path)
            if not target.is_file():
                errors.append(f"Cible interne absente : {path} → {href}")
            elif tag == "a" and link.fragment and target.suffix == ".html":
                if unquote(link.fragment) not in page_at(link.path).ids:
                    errors.append(f"Ancre absente : {path} → {href}")
    redirects = tomllib.loads((ROOT / "netlify.toml").read_text()).get("redirects", [])
    expected_redirect = {"from": "/articles/", "to": "/fr/articles/", "status": 301}
    if not any(all(r.get(k) == v for k, v in expected_redirect.items()) for r in redirects):
        errors.append("Redirection historique /articles/ manquante.")
    if args.preview:
        host = args.preview.rstrip("/")
        status, _, headers, body = request(host + "/sitemap.xml", read=True)
        if status != 200 or set(locations(body)) != set(sitemap):
            errors.append(f"Sitemap de l’aperçu différent du build local (HTTP {status}).")
        if "noindex" not in headers.get("X-Robots-Tag", "").lower():
            errors.append("L’aperçu n’annonce pas noindex sur le sitemap.")
        for old in ("/articles", "/articles/"):
            code, _, hdr, _ = request(host + old, follow=False)
            if code != 301 or urlsplit(hdr.get("Location", "")).path != "/fr/articles/":
                errors.append(f"Redirection de l’aperçu incorrecte : {old} ({code}).")
        if request(host + NOT_FOUND)[0] != 404:
            errors.append("Une URL inexistante ne renvoie pas 404.")
        check = sorted(paths | set(internal) | set(SUPPORT) |
                       {"/admin/config.yml", "/.netlify/identity/settings"})
        with ThreadPoolExecutor(max_workers=12) as pool:
            def check_path(path):
                return request(host + path, method="GET" if path in paths else "HEAD",
                               read=path in paths)
            for path, (code, final, hdr, data) in zip(check, pool.map(check_path, check)):
                if code != 200:
                    errors.append(f"Lien de l’aperçu : {path} HTTP {code}.")
                elif path in paths:
                    if urlsplit(final).path != path or Page(data.decode("utf-8")).canonical != [SITE + path]:
                        errors.append(f"URL ou canonical servi différent : {path}.")
                    if "noindex" not in hdr.get("X-Robots-Tag", "").lower():
                        errors.append(f"Aperçu indexable : {path}")
        print(f"{len(check)} chemins vérifiés sur l’aperçu, plus les redirections et la 404.")
    if args.external:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for url, (code, final, _, _) in zip(external, pool.map(request, external)):
                if code in (404, 410) and request(url)[0] in (404, 410):
                    errors.append(f"Lien externe indisponible : HTTP {code} {url}")
                elif code != 200 or "/accounts/login" in final:
                    warnings.append(f"Lien externe non vérifiable sans réserve : HTTP {code} {url}")
        print(f"{len(external)} URLs externes testées.")
    print(f"{len(paths)} URLs du sitemap, dont {len(legacy)} historiques ; "
          f"{len(internal)} cibles internes et {len(external)} externes distinctes.")
    for warning in warnings:
        print("AVERTISSEMENT", warning)
    for error in errors:
        print("ERREUR", error)
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
