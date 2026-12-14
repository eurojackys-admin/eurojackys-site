"""Reusable weekly-recap presentation, fed by the existing CMS article collection."""
from datetime import date, timedelta
from html import escape
import re
from urllib.parse import quote, unquote, urlsplit

ROUTES = {"fr": "/fr/weekly-recap/", "en": "/en/weekly-recap/"}
IMAGE = re.compile(r'!\[([^\]]*)\]\(([^)]+)\)\s*$')


def editions(articles):
    return sorted((a for a in articles if a["category"] == "recaps"),
                  key=lambda a: (a["iso"][:10], a["slug"]), reverse=True)


def period(iso, lang, formatters):
    if not iso:
        return ""
    try:
        end = date.fromisoformat(iso[:10])
    except ValueError:
        return formatters[lang](iso)
    start = end - timedelta(days=7)
    separator = " au " if lang == "fr" else " to "
    if start.year == end.year and start.month == end.month:
        first = str(start.day)
        if lang == "en":
            # English reads “7 to 14 December”, without duplicating the month.
            last = formatters[lang](end.isoformat()).split(" ", 1)[0]
            return f"{first}{separator}{end.day} {last} {end.year}"
    else:
        first = formatters[lang](start.isoformat())
    return first + separator + formatters[lang](end.isoformat())


def story_html(markdown, render, inline):
    """Major level-two headings become stories; standalone uploaded photos become figures."""
    text = markdown.replace("\r\n", "\n")
    parts = re.split(r"(?m)^##\s+([^\n]+)\s*$", text)
    if len(parts) == 1:
        parts = ["", "", text]
    intro = render(parts[0]) if parts[0].strip() else ""
    items = []
    for num, (title, body) in enumerate(zip(parts[1::2], parts[2::2]), 1):
        paragraphs, photos = [], []
        for row in body.splitlines():
            match = IMAGE.fullmatch(row.strip())
            if match:
                alt, path = match.groups()
                target = urlsplit(path)
                decoded = unquote(target.path)
                if (target.scheme or target.netloc or target.query or target.fragment
                        or not decoded.startswith("/images/uploads/")
                        or ".." in decoded.split("/") or "\\" in decoded):
                    raise ValueError(f"Recap images must be local CMS uploads: {path}")
                # Preserve spaces and accents Decap may include in filenames.
                href = escape(quote(decoded, safe="/"), quote=True)
                photos.append(f'<figure><img src="{href}" alt="{escape(alt, quote=True)}" '
                              f'loading="lazy" decoding="async"></figure>')
            else:
                paragraphs.append(row)
        heading = f'<h2>{inline(title.strip())}</h2>' if title.strip() else ""
        media = f'<div class="recap-media">{"".join(photos)}</div>' if photos else ""
        css = " recap-with-photos" if photos else ""
        if len(photos) > 1:
            css += " recap-multi-photo"
        items.append(f'<section class="recap-story{css}"><div class="recap-story-copy">'
                     f'<span class="recap-number" aria-hidden="true">{num:02}</span>{heading}'
                     f'{render(chr(10).join(paragraphs))}</div>{media}</section>')
    return f'<div class="recap-stories">{intro}{"".join(items)}</div>'
