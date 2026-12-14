"""Simulate saved CMS entries in an isolated build, never in live admin."""
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
NAME = "controle-publication-eurojackys"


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
        article = {"category": "recaps", "title": "Récap FR contrôle", "title_en": "Recap EN check",
                   "date": "2026-12-15", "body_en": "Texte témoin anglais distinct."}
        calendar = {"order": 0, "date_display": "15.12.2026", "title_fr": "Concert témoin FR",
                    "title_en": "Concert check EN"}
        gallery = {"order": 0, "title": "Photo témoin", "subtitle_fr": "Galerie témoin FR",
                   "subtitle_en": "Gallery check EN", "image": "/images/brand/icon-512.png"}
        for key, fields in (("articles", article), ("calendar", calendar), ("gallery", gallery)):
            folder = collections[key]["folder"]
            filename = f"2026-12-15-{NAME}.md" if key == "articles" else NAME + ".yml"
            fields_text = yaml.safe_dump(fields, allow_unicode=True, sort_keys=False)
            if key == "articles":
                fields_text = f"---\n{fields_text}---\nTexte témoin français distinct.\n"
            (draft / folder / filename).write_text(fields_text, encoding="utf-8")
        run([sys.executable, "build.py"], cwd=draft, check=True, stdout=-1)
        sitemap = (draft / "sitemap.xml").read_text()
        for lang, calendar_file, gallery_file, expected in (
            ("fr", "calendrier", "galerie", ("français", "Concert témoin FR", "Galerie témoin FR")),
            ("en", "calendar", "gallery", ("anglais", "Concert check EN", "Gallery check EN")),
        ):
            base = draft / lang
            current = base / "articles" / NAME / "index.html"
            assert expected[0] in current.read_text(), current
            assert expected[1] in (base / calendar_file / "index.html").read_text(), calendar_file
            assert expected[2] in (base / gallery_file / "index.html").read_text(), gallery_file
            assert f"/{lang}/articles/{NAME}/" in sitemap
            listing = (base / "articles" / "index.html").read_text()
            assert re.search(f'href="/{lang}/articles/{NAME}/" data-category="recaps"', listing)
            assert f"/{lang}/articles/?category=recaps" in listing
        run([sys.executable, "tests/navigation_smoke.py"], cwd=draft, check=True, stdout=-1)
    print("Admin : champs et collections vérifiés ; exemple de récap, calendrier et galerie reconstruit en FR/EN.")


if __name__ == "__main__":
    main()
