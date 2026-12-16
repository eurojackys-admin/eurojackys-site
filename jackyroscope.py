"""Render editions directly from unchanged Magic Jackyroscope JSON exports."""
from datetime import date
from html import escape
import json
from pathlib import Path
import unicodedata

SIGNS = (
    ("Bélier", "Aries", "♈"), ("Taureau", "Taurus", "♉"),
    ("Gémeaux", "Gemini", "♊"), ("Cancer", "Cancer", "♋"),
    ("Lion", "Leo", "♌"), ("Vierge", "Virgo", "♍"),
    ("Balance", "Libra", "♎"), ("Scorpion", "Scorpio", "♏"),
    ("Sagittaire", "Sagittarius", "♐"), ("Capricorne", "Capricorn", "♑"),
    ("Verseau", "Aquarius", "♒"), ("Poissons", "Pisces", "♓"),
)
ROUTES = {lang: f"/{lang}/jackyroscope/" for lang in ("fr", "en")}


def normalized(label):
    return "".join(c for c in unicodedata.normalize("NFKD", label.casefold()) if c.isalpha())


def load_editions(folder):
    """Only accepted files land in this folder; refuse incomplete or duplicate editions."""
    editions = {}
    for file in sorted(Path(folder).glob("*.json")):
        try:
            raw = json.loads(file.read_text(encoding="utf-8-sig"))
            start, end = [date.fromisoformat(raw[key]).isoformat() for key in ("debut", "fin")]
            if end < start or start in editions:
                raise ValueError("reversed dates or duplicate edition start")
            intro, rows = raw["intro"], raw["signs"]
            if not isinstance(rows, list) or len(rows) != 12:
                raise ValueError("expected 12 signs")
            parsed = {}
            for row in rows:
                label = normalized(row["sign"])
                key = next((i for i,(fr,en,_) in enumerate(SIGNS)
                            if label in {normalized(fr),normalized(en),normalized(fr+en),
                                         normalized(en+fr)}), None)
                if key is None or key in parsed:
                    raise ValueError("unrecognized or duplicate sign")
                parsed[key] = row
            for text in [intro, *parsed.values()]:
                if any(not isinstance(text[lang], str) or not text[lang].strip() for lang in ROUTES):
                    raise ValueError("missing French or English text")
            outro = raw.get("outro", {})
            signature = outro.get("text", "")
            if not isinstance(signature,str):
                raise ValueError("invalid outro.text")
            # Older exports put retired editorial sections ahead of the end card.
            # Display only the branded signature, without touching the source JSON.
            lines = signature.splitlines()
            marker = next((i for i, line in enumerate(lines)
                           if line.startswith("✨ JACKYROSCOPE")), None)
            signature = "\n".join(lines[marker:]) if marker is not None else ""
            editions[start] = dict(start=start, end=end, intro=intro, signs=parsed, signature=signature)
        except (KeyError, TypeError, AttributeError, ValueError, StopIteration) as error:
            raise ValueError(f"{file.name}: {error}") from error
    return [editions[key] for key in sorted(editions, reverse=True)]


def issue_url(lang, issue):
    return ROUTES[lang] + issue["start"] + "/"


def period(issue, lang, date_fr, date_en):
    start, end = issue["start"], issue["end"]
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    fmt = date_fr if lang == "fr" else date_en
    if start == end:
        return fmt(start)
    if (a.year,a.month) == (b.year,b.month):
        if lang == "fr":
            return f"{a.day}–{fmt(end)}"
        month = fmt(end).split(" ",1)[0]
        return f"{month} {a.day}–{b.day}, {b.year}"
    first, last = fmt(start), fmt(end)
    if lang == "fr":
        first = ("1er" + first[1:]) if a.day == 1 else first
        last = ("1er" + last[1:]) if b.day == 1 else last
    if a.year == b.year:
        first = first.rsplit(" " if lang == "fr" else ", ", 1)[0]
    return f"{first} – {last}"


def paras(text):
    return "".join(f"<p>{escape(p)}</p>" for p in text.splitlines() if p.strip())


def issue_body(issue, lang, dates):
    cards = []
    for index, (fr,en,emoji) in enumerate(SIGNS):
        name = fr if lang == "fr" else en
        cards.append(f'<section class="jacky-sign"><h2><span aria-hidden="true">{emoji}</span> '
                     f'{name}</h2>{paras(issue["signs"][index][lang])}</section>')
    archive = "Toutes les éditions" if lang == "fr" else "All editions"
    signature = (f'<div class="jacky-outro" lang="en">{paras(issue["signature"])}</div>' if issue["signature"] else "")
    return (f'<div class="jacky-edition"><a class="ext-link" href="{ROUTES[lang]}">{archive}</a>'
            f'<h1>Jackyroscope</h1><p class="jacky-dates">{escape(dates)}</p>'
            f'<div class="jacky-intro">{paras(issue["intro"][lang])}</div>'
            f'<div class="jacky-grid">{"".join(cards)}</div>'
            f'{signature}</div>')


def archive_body(editions, lang, format_date):
    heading = "Archives du Jackyroscope" if lang == "fr" else "Jackyroscope archive"
    items = []
    for i, issue in enumerate(editions):
        label = ("Dernière édition" if lang == "fr" else "Latest edition") if i == 0 else ""
        badge = f'<span class="jacky-dates">{label}</span>' if label else ""
        items.append(f'<li><a href="{issue_url(lang,issue)}">{escape(format_date(issue))}</a>{badge}</li>')
    return f'<div class="jacky-edition"><h1>{heading}</h1><ul class="jacky-list">{"".join(items)}</ul></div>'


def feature_html(issue, lang, dates):
    read, archive = (("Lire l’édition", "Voir les archives") if lang == "fr" else
                     ("Read the edition", "Browse the archive"))
    return (f'<div class="fun-feature" id="jackyroscope"><h2>Jackyroscope</h2>'
            f'<p class="jacky-dates">{escape(dates)}</p>'
            f'<div class="jacky-intro">{paras(issue["intro"][lang])}</div>'
            f'<div class="section-links"><a class="btn" href="{issue_url(lang,issue)}">{read}</a>'
            f'<a class="ext-link" href="{ROUTES[lang]}">{archive}</a></div></div>')
