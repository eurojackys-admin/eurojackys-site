"""Exercise real Magic exports and deterministic rebuilds; never writes to production."""
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
from html import escape
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import jackyroscope


def check(root, first, older, expected):
    sources = {e["start"]: e for e in jackyroscope.load_editions(root / "content/jackyroscope")}
    for lang, native_sign in (("fr", "Bélier"), ("en", "Aries")):
        other = "en" if lang == "fr" else "fr"
        base = root / lang
        issue = (base / "jackyroscope" / first / "index.html").read_text()
        assert issue.count('class="jacky-sign"') == 12
        assert native_sign in issue
        for p in (issue, (base / "jackyroscope" / older / "index.html").read_text()):
            assert not any(marker in p for marker in ("Signe de la semaine", "Sign of the week", "Verdict cosmique", "Cosmic verdict", "Saturne reprend le contrôle", "Saturn takes control"))
        for line in sources[first]["signature"].splitlines():
            assert f"<p>{escape(line)}</p>" in issue
        for value in (sources[first]["intro"][lang], *(row[lang] for row in sources[first]["signs"].values())):
            for line in value.splitlines():
                if line.strip():
                    assert f"<p>{escape(line)}</p>" in issue
        assert f'href="/{other}/jackyroscope/{first}/"' in issue
        archive = (base / "jackyroscope/index.html").read_text()
        new_href, old_href = [f'href="/{lang}/jackyroscope/{key}/"' for key in (first, older)]
        assert archive.index(new_href) < archive.index(old_href)
        assert len(re.findall(r'<li><a href="/(?:fr|en)/jackyroscope/\d{4}-\d{2}-\d{2}/"',archive)) == expected
        fun = (base / "fun/index.html").read_text()
        assert "THE JACKY QUIZ" in fun and fun.count('id="jackyroscope"') == 1
        assert new_href in fun and old_href not in fun
        assert "Star of the week" not in fun and "Signe de la semaine" not in fun
        project_dir = "projets" if lang == "fr" else "projects"
        assert new_href in (base / project_dir / "index.html").read_text()
    sitemap = (root / "sitemap.xml").read_text()
    assert f"https://eurojackys.com/fr/jackyroscope/{first}/" in sitemap


def main():
    original = ROOT / "content/jackyroscope"
    editions = jackyroscope.load_editions(original)
    latest, prior = (i["start"] for i in editions[:2])
    check(ROOT, latest, prior, len(editions))
    with TemporaryDirectory(prefix="eurojackys-jackyroscope-") as t:
        draft = Path(t) / "preview"
        copytree(ROOT, draft, ignore=lambda _, names: set(names) & {".git", "__pycache__"})
        sources = draft / "content/jackyroscope"
        payload = json.loads(next(sources.glob(latest + ".json")).read_text())
        payload.update(debut="2099-12-16", fin="2099-12-22")
        added = sources / "test.json"
        added.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        run([sys.executable,"build.py"], cwd=draft, check=True, stdout=-1)
        check(draft, payload["debut"], latest, len(editions)+1)
        payload["signs"][1] = payload["signs"][0]
        added.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        try:
            jackyroscope.load_editions(sources)
        except ValueError as e:
            assert "duplicate sign" in str(e)
        else:
            raise AssertionError("An invalid edition would replace the latest issue")
    print("Jackyroscope FR/EN : 12 signes, archives, liens, nouvelle édition et rejet des doublons vérifiés.")


if __name__ == "__main__":
    main()
