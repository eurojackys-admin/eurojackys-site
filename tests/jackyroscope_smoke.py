"""Check the weekly page, exact bilingual JSON, stable links, and replacement."""
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
from html import escape
import json
import re
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import jackyroscope


def check(root, current):
    issue = jackyroscope.load_editions(root / "content/jackyroscope")[0]
    assert issue["start"] == current
    for lang, native_sign in (("fr", "Bélier"), ("en", "Aries")):
        other = "en" if lang == "fr" else "fr"
        base = root / lang
        page = (base / "jackyroscope/index.html").read_text()
        assert page.count('class="jacky-sign"') == 12 and native_sign in page
        assert not any(marker in page for marker in ("Signe de la semaine", "Sign of the week",
            "Verdict cosmique", "Cosmic verdict", "Toutes les éditions", "All editions",
            "Archives du Jackyroscope", "Jackyroscope archive"))
        for value in (issue["signature"], issue["intro"][lang], *(row[lang] for row in issue["signs"].values())):
            for line in value.splitlines():
                if line.strip():
                    assert f"<p>{escape(line)}</p>" in page
        assert f'href="/{other}/jackyroscope/"' in page
        assert f'rel="canonical" href="https://eurojackys.com/{lang}/jackyroscope/"' in page
        assert not list((base / "jackyroscope").glob("????-??-??/index.html"))
        fun = (base / "fun/index.html").read_text()
        assert "THE JACKY QUIZ" in fun and fun.count('id="jackyroscope"') == 1
        for html in (fun, (base / ("projets" if lang == "fr" else "projects") / "index.html").read_text()):
            assert f'href="/{lang}/jackyroscope/"' in html
            assert not re.search(r'href="/(?:fr|en)/jackyroscope/\d{4}-', html)
        assert "Voir les archives" not in fun and "Browse the archive" not in fun
    sitemap = (root / "sitemap.xml").read_text()
    assert set(re.findall(r"<loc>([^<]*jackyroscope[^<]*)</loc>", sitemap)) == {
        "https://eurojackys.com/fr/jackyroscope/", "https://eurojackys.com/en/jackyroscope/"}
    redirects = tomllib.loads((root / "netlify.toml").read_text())["redirects"]
    for lang in ("fr", "en"):
        assert {"from": f"/{lang}/jackyroscope/:edition/", "to": f"/{lang}/jackyroscope/",
                "status": 301, "force": True} in redirects


def main():
    original = ROOT / "content/jackyroscope/current.json"
    assert list(original.parent.glob("*.json")) == [original]
    payload = json.loads(original.read_text(encoding="utf-8-sig"))
    check(ROOT, payload["debut"])
    with TemporaryDirectory(prefix="eurojackys-jackyroscope-") as t:
        draft = Path(t) / "preview"
        copytree(ROOT, draft, ignore=lambda _, names: set(names) & {".git", "__pycache__"})
        source = draft / "content/jackyroscope/current.json"
        old_intro = payload["intro"]["fr"]
        payload.update(debut="2099-12-16", fin="2099-12-22")
        payload["intro"] = {"fr": "Nouvelle édition de test.", "en": "New test edition."}
        source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        run([sys.executable, "build.py"], cwd=draft, check=True, stdout=-1)
        check(draft, payload["debut"])
        assert escape(old_intro) not in (draft / "fr/jackyroscope/index.html").read_text()
        assert escape(old_intro) not in (draft / "fr/fun/index.html").read_text()
        payload["signs"][1] = payload["signs"][0]
        source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        try:
            jackyroscope.load_editions(source.parent)
        except ValueError as e:
            assert "duplicate sign" in str(e)
        else:
            raise AssertionError("An invalid edition would replace the weekly page")
    print("Jackyroscope FR/EN : 12 signes, URL permanentes, remplacement et redirections vérifiés.")


if __name__ == "__main__":
    main()
