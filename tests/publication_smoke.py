"""Simulate saved CMS entries in an isolated build, never in live admin."""
from html.parser import HTMLParser
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
NAME = "controle-publication-eurojackys"
SOURCE = "https://example.org/notice"



class FormParser(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.forms = {}
        self.active = None
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.active = {"attrs": attrs, "fields": {}, "labels": set()}
            self.forms[attrs.get("name")] = self.active
        elif self.active is not None:
            if tag in {"input", "textarea", "select"}:
                self.active["fields"][attrs.get("name")] = (tag, attrs)
            elif tag == "label":
                self.active["labels"].add(attrs.get("for"))

    def handle_endtag(self, tag):
        if tag == "form":
            self.active = None


def check_contact(draft, lang, sitemap):
    community = "communaute" if lang == "fr" else "community"
    signup = "inscription" if lang == "fr" else "signup"
    thanks = "merci" if lang == "fr" else "thanks"
    action = f"/{lang}/contact/{thanks}/"
    base = draft / lang
    page = (base / community / "index.html").read_text()
    assert 'id="contact"' in page
    assert ("Envoyer mon message" if lang == "fr" else "Send my message") in page
    expected = f"contact-{lang}"
    form = FormParser(page).forms[expected]
    assert form["attrs"]["method"] == "POST"
    assert form["attrs"]["action"] == action
    assert form["attrs"]["data-netlify"] == "true"
    assert form["attrs"]["data-netlify-honeypot"] == "bot-field"
    fields = form["fields"]
    assert fields["form-name"][1]["value"] == expected
    assert fields["bot-field"][1]["tabindex"] == "-1"
    assert fields["email"][1]["type"] == "email" and "required" in fields["email"][1]
    assert fields["message"][0] == "textarea" and "required" in fields["message"][1]
    for name in ("name", "email", "message"):
        assert fields[name][1]["id"] in form["labels"]
    confirmation = (draft / action.lstrip("/") / "index.html").read_text()
    assert 'name="robots" content="noindex, follow"' in confirmation
    assert f'href="/{lang}/{community}/#contact"' in confirmation
    assert action not in sitemap
    original = FormParser((base / signup / "index.html").read_text()).forms[f"inscription-{lang}"]
    assert original["attrs"]["action"] == f"/{lang}/{thanks}/"
    assert original["attrs"]["data-netlify"] == "true"
    assert "consentement" in original["fields"]


def main():
    config = yaml.safe_load((ROOT / "admin/config.yml").read_text())
    assert config["backend"] == {"name": "git-gateway", "branch": "main"}
    collections = {collection["name"]: collection for collection in config["collections"]}
    fields = {field["name"]: field for field in collections["articles"]["fields"]}
    assert "recaps" in {option["value"] for option in fields["category"]["options"]}
    assert {"title", "title_en", "body", "body_en", "cover"} <= fields.keys()

    with TemporaryDirectory(prefix="eurojackys-publication-") as temp:
        draft = Path(temp) / "site"
        copytree(ROOT, draft, ignore=lambda _, names: set(names) & {".git", "__pycache__"})
        for path in (draft / "articles").glob("*.md"):
            if re.search(r"(?m)^category:\s*recaps\s*$", path.read_text()):
                path.unlink()
        older_slug = NAME + "-precedent"
        (draft / "articles" / f"2026-12-14-{older_slug}.md").write_text(
            "---\ncategory: recaps\ntitle: Récap précédent\ntitle_en: Previous recap\n"
            "date: 2026-12-14\n---\n## Archive\n\nAncienne édition.\n")
        article = {"category": "recaps", "title": "Récap FR contrôle", "title_en": "Recap EN check",
                   "date": "2026-12-21", "body_en": ("## News\n\nTexte témoin anglais distinct.\n\n"
                       f"Source: [Official notice]({SOURCE})\n\n![Alt EN](/images/uploads/test-recap.png)")}
        calendar = {"order": 0, "date_display": "15.12.2026", "title_fr": "Concert témoin FR",
                    "title_en": "Concert check EN"}
        gallery = {"order": 0, "title": "Photo témoin", "subtitle_fr": "Galerie témoin FR",
                   "subtitle_en": "Gallery check EN", "image": "/images/brand/icon-512.png"}
        media = draft / "images/uploads/test-recap.png"
        media.write_bytes((draft / "images/brand/icon-512.png").read_bytes())
        for key, fields in (("articles", article), ("calendar", calendar), ("gallery", gallery)):
            folder = collections[key]["folder"]
            filename = f"2026-12-21-{NAME}.md" if key == "articles" else NAME + ".yml"
            if key == "articles":
                fields_without_body = {k: v for k, v in fields.items() if k != "body_en"}
                fields_text = yaml.safe_dump(fields_without_body, allow_unicode=True, sort_keys=False)
                fields_text += "body_en: |-\n" + "".join("  " + line + "\n" for line in fields["body_en"].splitlines())
            else:
                fields_text = yaml.safe_dump(fields, allow_unicode=True, sort_keys=False)
            if key == "articles":
                fields_text = (f"---\n{fields_text}---\n## Actualité\n\nTexte témoin français distinct.\n"
                               f"\nSource : [Avis officiel]({SOURCE})\n\n![Alt FR](/images/uploads/test-recap.png)\n")
            (draft / folder / filename).write_text(fields_text, encoding="utf-8")
        run([sys.executable, "build.py"], cwd=draft, check=True, stdout=-1)
        sitemap = (draft / "sitemap.xml").read_text()
        for lang, calendar_file, gallery_file, expected in (
            ("fr", "calendrier", "galerie", ("français", "Concert témoin FR", "Galerie témoin FR")),
            ("en", "calendar", "gallery", ("anglais", "Concert check EN", "Gallery check EN")),
        ):
            check_contact(draft, lang, sitemap)
            base = draft / lang
            current = base / "articles" / NAME / "index.html"
            assert expected[0] in current.read_text(), current
            assert expected[1] in (base / calendar_file / "index.html").read_text(), calendar_file
            assert expected[2] in (base / gallery_file / "index.html").read_text(), gallery_file
            assert f"/{lang}/articles/{NAME}/" in sitemap
            listing = (base / "articles" / "index.html").read_text()
            assert re.search(f'href="/{lang}/articles/{NAME}/" data-category="recaps"', listing)
            archive = (base / "weekly-recap" / "index.html").read_text()
            new_href = f'/{lang}/articles/{NAME}/'
            old_href = f'/{lang}/articles/{older_slug}/'
            assert archive.index(new_href) < archive.index(old_href), lang
            assert f"/{lang}/weekly-recap/" in sitemap
            assert 'src="/images/uploads/test-recap.png"' in current.read_text()
            assert f'alt="Alt {lang.upper()}"' in current.read_text()
            source_label = "Avis officiel" if lang == "fr" else "Official notice"
            assert f'<a href="{SOURCE}" target="_blank" rel="noopener">{source_label}</a>' in current.read_text()
            older = base / "articles" / older_slug / "index.html"
            assert SOURCE not in older.read_text(), lang
            home = (draft / "index.html").read_text().split("<!-- BUILD:LATEST_RECAP -->", 1)[1].split("<!-- /BUILD:LATEST_RECAP -->", 1)[0]
            assert new_href in home and old_href not in home, lang
            assert f'href="/{lang}/weekly-recap/"' in home
        run([sys.executable, "tests/navigation_smoke.py"], cwd=draft, check=True, stdout=-1)
    print("Admin : champs et collections vérifiés ; exemple de récap, calendrier, galerie et formulaires vérifiés en FR/EN.")


if __name__ == "__main__":
    main()
