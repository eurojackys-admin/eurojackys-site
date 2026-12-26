#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EuroJackys — generateur de pages statiques SEO.
Lance automatiquement par Netlify a chaque deploiement (voir netlify.toml).

Ce script :
  1. lit les articles (articles/*.md) publies via l'admin Decap CMS ;
  2. genere une vraie page HTML par article, en FR (/fr/articles/<slug>/)
     et en EN (/en/articles/<slug>/), avec canonical, hreflang, Open Graph
     et donnees structurees Article + BreadcrumbList ;
  3. genere les pages listes /fr/articles/ et /en/articles/ ;
  4. genere sitemap.xml ;
  5. insere le contenu du CMS (articles, calendrier, projets, galerie,
     carte, textes "A propos") directement dans index.html entre les
     marqueurs <!-- BUILD:xxx --> pour que Google voie tout sans JavaScript.

Aucune dependance externe : Python 3.6+ standard uniquement.
"""

import os
import re
import html
import json
import sys
from community_map import render_community_map
from navigation import MUSIC_ROUTES, SPOTIFY_ARTIST, THROWBACK_ROUTES, Navigation
from datetime import date
import weekly_recap
import jackyroscope

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = "https://eurojackys.com"
TODAY = date.today().isoformat()

OG_IMAGE = SITE + "/images/brand/og-image.jpg"
LOGO_512 = SITE + "/images/brand/icon-512.png"

SOCIALS = [
    ("Instagram", "https://instagram.com/eurojackys"),
    ("TikTok", "https://tiktok.com/@eurojackys"),
    ("Facebook", "https://www.facebook.com/share/14k1TZ9hEmq/"),
    ("Threads", "https://threads.net/@eurojackys"),
    ("X", "https://x.com/eurojackys"),
    ("YouTube", "https://www.youtube.com/@eurojackys"),
]

ORG_DESCRIPTION = ("Independent European fanbase for Jackson Wang. Verified news, "
                   "French-English translations, fan projects and community events "
                   "for Jackys across Europe.")

MONTHS_FR = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
             "aout", "septembre", "octobre", "novembre", "decembre"]
MONTHS_FR = ["janvier", "f\u00e9vrier", "mars", "avril", "mai", "juin", "juillet",
             "ao\u00fbt", "septembre", "octobre", "novembre", "d\u00e9cembre"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]


# ---------------------------------------------------------------- parsing ---

def parse_yaml(block):
    """Flat YAML parser handling block scalars (| >) and folded continuation
    lines, matching what Decap CMS writes."""
    data = {}
    lines = block.split("\n")
    i = 0
    last_key = None
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.strip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_\-]+):\s*(.*)$", line)
        if m:
            key, value = m.group(1), m.group(2).strip()
            if value in ("|", ">", "|-", ">-"):
                buf = []
                i += 1
                while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                    buf.append(lines[i][2:] if lines[i].startswith("  ") else "")
                    i += 1
                data[key] = "\n".join(buf).strip("\n")
                last_key = None
                continue
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            data[key] = value
            last_key = key
            i += 1
        elif line.startswith("  ") and last_key:
            # continuation of a plain scalar written on several lines
            data[last_key] = (data[last_key] + " " + line.strip()).strip()
            i += 1
        else:
            i += 1
    return data


def parse_front_matter(raw):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", raw, re.S)
    if not m:
        return {}, raw.strip()
    return parse_yaml(m.group(1)), m.group(2).strip()


def load_folder(folder):
    """Returns a list of dicts for every .yml/.md file of a content folder."""
    path = os.path.join(ROOT, folder)
    items = []
    if not os.path.isdir(path):
        return items
    for name in sorted(os.listdir(path)):
        if not (name.endswith(".yml") or name.endswith(".md")):
            continue
        try:
            with open(os.path.join(path, name), "r", encoding="utf-8") as f:
                raw = f.read()
            if raw.lstrip().startswith("---"):
                data, body = parse_front_matter(raw)
                data["_body"] = body
            else:
                data = parse_yaml(raw)
            data["_file"] = name
            items.append(data)
        except Exception as e:  # one broken file must never break the build
            print("[build] skipping %s/%s: %s" % (folder, name, e))
    return items


def by_order(item):
    try:
        return int(item.get("order", 99))
    except (ValueError, TypeError):
        return 99


# ------------------------------------------------------------- micro utils ---

def esc(s):
    return html.escape(s or "", quote=False)


def esca(s):
    return html.escape(s or "", quote=True)


def bi(fr, en, tag="span"):
    return ('<{t} data-lang="fr">{f}</{t}><{t} data-lang="en">{e}</{t}>'
            .format(t=tag, f=esc(fr), e=esc(en or fr)))


def fix_url(u):
    u = (u or "").strip()
    if u and not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u


def abs_url(u):
    u = (u or "").strip()
    if not u:
        return ""
    if re.match(r"^https?://", u, re.I):
        return u
    if not u.startswith("/"):
        u = "/" + u
    return SITE + u


def slug_of(filename):
    s = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", filename)
    s = re.sub(r"\.md$", "", s)
    s = re.sub(r"[^a-zA-Z0-9\-]+", "-", s).strip("-").lower()
    return s or "article"


def date_parts(iso):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def date_fr(iso):
    p = date_parts(iso)
    if not p:
        return ""
    y, mo, d = p
    return "%d %s %d" % (d, MONTHS_FR[mo - 1], y)


def date_en(iso):
    p = date_parts(iso)
    if not p:
        return ""
    y, mo, d = p
    return "%s %d, %d" % (MONTHS_EN[mo - 1], d, y)


# ------------------------------------------------------- markdown -> html ---

def md_inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\\#", "#", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
                  r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    return text


def md_to_html(md, external_link=None):
    out = []
    # Isolate ATX headings even when the editor omits blank lines around them.
    source = re.sub(r"(?m)^( {0,3}#{1,6}[ \t]+[^\n]*)$",
                    r"\n\n\1\n\n", (md or "").replace("\r\n", "\n"))
    for block in re.split(r"\n\s*\n", source.strip()):
        s = block.strip()
        if not s:
            continue
        heading = re.fullmatch(r"(#{1,6})[ \t]+(.+)", s)
        if heading:
            level = max(2, len(heading.group(1)))
            title = re.sub(r"[ \t]+#+[ \t]*$", "", heading.group(2)).strip()
            out.append("<h%d>%s</h%d>" % (level, md_inline(title), level))
        elif s.startswith(">"):
            rows = []
            for ln in s.split("\n"):
                ln = re.sub(r"^>\s?", "", ln).strip()
                if ln:
                    rows.append(md_inline(ln))
            out.append("<blockquote>%s</blockquote>" % "<br><br>".join(rows))
        elif re.match(r"^[-*] ", s):
            items = [md_inline(re.sub(r"^[-*] ", "", ln.strip()))
                     for ln in s.split("\n") if ln.strip()]
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % it for it in items))
        elif (s.startswith("\u25b6") or s.lower().startswith("regarder ") or
              s.lower().startswith("watch ")) and external_link:
            label = md_inline(s.lstrip("\u25b6\u2192 ").strip())
            out.append('<p><a class="ext-link" href="%s" target="_blank" '
                       'rel="noopener">\u25b6 %s</a></p>'
                       % (esca(external_link), label))
        else:
            out.append("<p>%s</p>" % md_inline(s).replace("\n", "<br>"))
    return "\n".join(out)


# ---------------------------------------------------------- page template ---

PAGE_CSS = """
:root{--bg:#0b0b0d;--bg-soft:#141417;--gold:#d4af37;--gold-soft:#e8c766;--cream:#f2ede2;--ink:#c9c3b6;--muted:#9a958a;--line:rgba(212,175,55,0.18);--radius:2px;}
*{box-sizing:border-box;}html{scroll-behavior:smooth;}
body{margin:0;background:var(--bg);color:var(--cream);font-family:Georgia,'Times New Roman',serif;line-height:1.7;}
h1,h2,h3,.brand{font-family:'Helvetica Neue',Arial,sans-serif;letter-spacing:0.03em;}
a{color:inherit;}img{max-width:100%;display:block;}
header{position:sticky;top:0;z-index:50;display:flex;align-items:center;justify-content:space-between;gap:14px;padding:16px 24px;background:rgba(11,11,13,0.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);}
.brand{font-size:18px;font-weight:700;color:var(--gold-soft);text-decoration:none;text-transform:uppercase;display:inline-flex;align-items:center;gap:9px;}
.brand-logo{height:30px;width:auto;display:block;}
.footer-logo{height:56px;width:auto;display:block;margin:0 auto 12px;}
.brand span{color:var(--cream);}
nav{display:flex;gap:18px;font-size:12px;letter-spacing:0.08em;text-transform:uppercase;font-family:'Helvetica Neue',Arial,sans-serif;}
nav a{text-decoration:none;color:var(--muted);transition:color .2s;}
nav a:hover,nav a.active{color:var(--gold-soft);}
.lang-switch{display:flex;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;font-size:12px;font-family:'Helvetica Neue',Arial,sans-serif;flex-shrink:0;}
.lang-switch a{padding:5px 12px;text-decoration:none;color:var(--muted);}
.lang-switch a.active{background:var(--gold);color:#000;}
main{max-width:760px;margin:0 auto;padding:56px 24px 80px;}
.breadcrumb{font-family:'Helvetica Neue',Arial,sans-serif;font-size:12px;letter-spacing:0.06em;text-transform:uppercase;color:var(--muted);margin-bottom:26px;}
.breadcrumb a{color:var(--muted);text-decoration:none;}
.breadcrumb a:hover{color:var(--gold-soft);}
.eyebrow{font-family:'Helvetica Neue',Arial,sans-serif;font-size:12px;letter-spacing:0.15em;text-transform:uppercase;color:var(--gold-soft);margin-bottom:14px;}
h1{font-size:clamp(30px,5vw,42px);margin:0 0 24px;color:var(--cream);line-height:1.18;}
.lead{color:var(--muted);font-size:17px;margin:0 0 28px;}
.cover{width:100%;border:1px solid var(--line);margin:6px 0 32px;}
.article-body{color:var(--ink);font-size:17px;}
.article-body p{margin:0 0 20px;}
.article-body h2{font-size:21px;color:var(--gold-soft);margin:44px 0 16px;letter-spacing:0.02em;}
.article-body h3{font-size:17px;color:var(--cream);margin:32px 0 12px;}
.article-body strong{color:var(--cream);}
.article-body a{color:var(--gold-soft);}
.article-body blockquote{border-left:2px solid var(--gold);margin:26px 0;padding:16px 20px;background:var(--bg-soft);}
.article-body ul{margin:0 0 20px;padding-left:22px;}
.ext-link{display:inline-block;margin-top:4px;color:var(--gold-soft);text-decoration:none;border-bottom:1px solid var(--gold-soft);font-family:'Helvetica Neue',Arial,sans-serif;font-size:14px;letter-spacing:0.04em;}
.postnav{margin-top:56px;padding-top:28px;border-top:1px solid var(--line);display:flex;flex-wrap:wrap;gap:10px 24px;font-family:'Helvetica Neue',Arial,sans-serif;font-size:13px;letter-spacing:0.05em;text-transform:uppercase;}
.postnav a{color:var(--gold-soft);text-decoration:none;}
.article-listing a.item{display:block;padding:24px 0;border-bottom:1px solid var(--line);text-decoration:none;}
.item .t{color:var(--cream);font-size:19px;font-family:'Helvetica Neue',Arial,sans-serif;transition:color .2s;}
.item:hover .t{color:var(--gold-soft);}
.item .s{color:var(--muted);font-size:14px;margin-top:6px;line-height:1.6;}
.item .d{color:var(--gold-soft);font-family:'Helvetica Neue',Arial,sans-serif;font-size:12px;letter-spacing:0.08em;text-transform:uppercase;margin-top:10px;}
.fact-list{border:1px solid var(--line);padding:26px;margin:36px 0;}
.fact{margin-bottom:20px;}.fact:last-child{margin-bottom:0;}
.fact-label{font-family:'Helvetica Neue',Arial,sans-serif;font-size:11px;letter-spacing:0.12em;text-transform:uppercase;color:var(--gold-soft);margin-bottom:5px;}
.fact-value{color:var(--cream);}
.btn{display:inline-block;padding:13px 26px;border-radius:var(--radius);font-family:'Helvetica Neue',Arial,sans-serif;font-size:13px;letter-spacing:0.06em;text-transform:uppercase;text-decoration:none;border:1px solid var(--gold);background:var(--gold);color:#000;}
footer{border-top:1px solid var(--line);padding:44px 24px;text-align:center;color:var(--muted);font-size:13px;}
footer .brand{margin-bottom:12px;display:inline-block;}
footer .social{display:flex;gap:18px;justify-content:center;margin-top:16px;font-family:'Helvetica Neue',Arial,sans-serif;font-size:12px;text-transform:uppercase;letter-spacing:0.06em;flex-wrap:wrap;}
footer .social a{text-decoration:none;color:var(--gold-soft);}
footer .footer-nav{margin-top:16px;font-family:'Helvetica Neue',Arial,sans-serif;font-size:12px;text-transform:uppercase;letter-spacing:0.06em;}
footer .footer-nav a{text-decoration:none;color:var(--muted);}
footer .footer-nav a:hover{color:var(--gold-soft);}
@media(max-width:700px){nav{display:none;}}
"""

PORTAL_ROUTES = {
    "calendar": {"fr": "/fr/calendrier/", "en": "/en/calendar/"},
    "projects": {"fr": "/fr/projets/", "en": "/en/projects/"},
    "fun": {"fr": "/fr/fun/", "en": "/en/fun/"},
    "gallery": {"fr": "/fr/galerie/", "en": "/en/gallery/"},
    "community": {"fr": "/fr/communaute/", "en": "/en/community/"},
}
CATEGORIES = {
    "news": {"fr": "Actualités", "en": "News"},
    "recaps": {"fr": "Weekly Recap", "en": "Weekly Recap"},
    "analysis": {"fr": "Analyses", "en": "Analysis"},
    "guides": {"fr": "Guides", "en": "Guides"},
    "archives": {"fr": "Archives", "en": "Archives"},
    "throwback": {"fr": "Throwback Friday", "en": "Throwback Friday"},
}
FOOTER_TAGLINE = {
    "fr": "EuroJackys est une fanbase ind\u00e9pendante, g\u00e9r\u00e9e par des fans. Nous ne sommes affili\u00e9s ni \u00e0 Jackson Wang, ni \u00e0 Team Wang, ni \u00e0 aucun de leurs partenaires.",
    "en": "EuroJackys is an independent, fan-run fanbase. We are not affiliated with Jackson Wang, Team Wang, or any of their partners.",
}


def social_links_html():
    return "".join('<a href="%s" target="_blank" rel="noopener">%s</a>'
                   % (esca(u), esc(n)) for n, u in SOCIALS)


def kofi_support_html(lang=None, about=None):
    """Link chosen in the admin; an empty address hides the button."""
    if about is None:
        about = next((item for item in load_folder("content")
                      if item.get("_file") == "about.yml"), {})
    url = str(about.get("kofi_url", "https://ko-fi.com/eurojackys")).strip()
    if not url:
        return ""
    # Accept the public Ko-fi page format and keep the attribute safe.
    if not re.fullmatch(r"https://ko-fi\.com/[A-Za-z0-9_/-]+", url):
        print("[build] WARNING: invalid Ko-fi page address; button hidden")
        return ""
    text_fr = str(about.get("kofi_text_fr", "Ton café paie l'hébergement du site et prépare nos futurs projets communs, le jour où Jackson viendra enfin en Europe.")).strip()
    text_en = str(about.get("kofi_text_en", "Your coffee covers the site's hosting and funds our future group projects, the day Jackson finally comes to Europe.")).strip()
    description = (bi(text_fr, text_en) if lang is None and (text_fr or text_en)
                   else esc(text_fr if lang == "fr" else text_en))
    description_html = ('<p class="kofi-description" style="line-height:1.6">%s</p>'
                        % description) if description else ""
    label = (bi("Soutenir EuroJackys", "Support EuroJackys") if lang is None
             else ("Soutenir EuroJackys" if lang == "fr" else "Support EuroJackys"))
    return ('<div class="kofi-support" style="margin-top:22px">'
            '<a class="btn kofi-link" href="%s" target="_blank" rel="noopener noreferrer">'
            '<span aria-hidden="true">☕</span> %s</a>%s</div>'
            % (esca(url), label, description_html))


def page_shell(lang, head_extra, active_path, body_html, alt_url):
    nav_html = site_navigation.menu(lang, active_path)
    switch = ('<div class="lang-switch">'
              '<a href="%s"%s>FR</a><a href="%s"%s>EN</a></div>'
              % (esca(alt_url if lang == "en" else active_path),
                 ' class="active"' if lang == "fr" else "",
                 esca(alt_url if lang == "fr" else active_path),
                 ' class="active"' if lang == "en" else ""))
    about = "/fr/a-propos/" if lang == "fr" else "/en/about/"
    foot_nav = " · ".join('<a href="%s">%s</a>' % (esca(url), esc(label)) for url, label in (
        ("/?lang=" + lang, "Accueil" if lang == "fr" else "Home"),
        ("/%s/articles/" % lang, "Articles & Guides"),
        (about, "À propos" if lang == "fr" else "About"),
    ))
    return """<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{head_extra}
<link rel="icon" href="/images/brand/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/images/brand/favicon-32.png">
<link rel="apple-touch-icon" href="/images/brand/apple-touch-icon.png">
<style>{css}</style>
<link rel="stylesheet" href="/assets/portal.css">
<script src="/assets/portal.js" defer></script>
</head>
<body class="lang-{lang}">
<a class="skip-link" href="#content">{skip}</a>
<header>
  <a href="{home_href}" class="brand"><img class="brand-logo" src="/images/brand/logo-header.png" alt="">EURO<span>JACKYS</span></a>
  <button class="menu-toggle" aria-controls="site-nav" aria-expanded="false">Menu</button>
  <nav id="site-nav" class="ej-nav" aria-label="{nav_label}">{nav}</nav>
  {switch}
</header>
<main id="content">
{body}
</main>
<footer>
  <img class="footer-logo" src="/images/brand/logo-header.png" alt="">
  <a href="{home_href}" class="brand">EURO<span style="color:var(--cream)">JACKYS</span></a>
  <p>{tagline}</p>
  <div class="social">{socials}</div>
  <div class="footer-nav">{footnav}</div>
  {kofi}
</footer>
</body>
</html>
""".format(lang=lang, head_extra=head_extra, css=PAGE_CSS, nav=nav_html,
           switch=switch, body=body_html, tagline=esc(FOOTER_TAGLINE[lang]),
           socials=social_links_html(), footnav=foot_nav,
           kofi=kofi_support_html(lang),
           skip="Aller au contenu" if lang == "fr" else "Skip to content",
           nav_label="Navigation principale" if lang == "fr" else "Main navigation",
           home_href="/?lang=en" if lang == "en" else "/")


def head_block(lang, title, description, url, alt_fr, alt_en, og_type="website",
               og_image=OG_IMAGE, jsonld=None, published=None):
    parts = [
        "<title>%s</title>" % esc(title),
        '<meta name="description" content="%s">' % esca(description),
        '<link rel="canonical" href="%s">' % esca(url),
        '<link rel="alternate" hreflang="fr" href="%s">' % esca(alt_fr),
        '<link rel="alternate" hreflang="en" href="%s">' % esca(alt_en),
        '<link rel="alternate" hreflang="x-default" href="%s">' % esca(alt_en),
        '<meta property="og:type" content="%s">' % og_type,
        '<meta property="og:site_name" content="EuroJackys">',
        '<meta property="og:title" content="%s">' % esca(title),
        '<meta property="og:description" content="%s">' % esca(description),
        '<meta property="og:url" content="%s">' % esca(url),
        '<meta property="og:image" content="%s">' % esca(og_image),
        '<meta property="og:locale" content="%s">' % ("fr_FR" if lang == "fr" else "en_GB"),
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="twitter:site" content="@eurojackys">',
        '<meta name="twitter:image" content="%s">' % esca(og_image),
    ]
    if published:
        parts.append('<meta property="article:published_time" content="%s">' % esca(published))
    if jsonld:
        parts.append('<script type="application/ld+json">%s</script>'
                     % json.dumps(jsonld, ensure_ascii=False))
    return "\n".join(parts)


def org_jsonld():
    return {
        "@type": "Organization",
        "@id": SITE + "/#org",
        "name": "EuroJackys",
        "url": SITE + "/",
        "logo": {"@type": "ImageObject", "url": LOGO_512, "width": 512, "height": 512},
        "description": ORG_DESCRIPTION,
        "foundingDate": "2025-08-14",
        "areaServed": "Europe",
        "sameAs": [u for _, u in SOCIALS],
    }


def breadcrumb_jsonld(items):
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": url}
            for i, (name, url) in enumerate(items)
        ],
    }


# ------------------------------------------------------------ generation ---

def write_page(path, html_text):
    full = os.path.join(ROOT, path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(html_text)
    print("[build] wrote %s" % path)


def load_articles():
    arts = []
    for data in load_folder("articles"):
        slug = slug_of(data.get("_file", ""))
        iso = data.get("date", "")
        art = {
            "slug": slug,
            "category": data.get("category") if data.get("category") in CATEGORIES else "news",
            "iso": iso,
            "title_fr": data.get("title", "(sans titre)"),
            "title_en": data.get("title_en") or data.get("title", "(untitled)"),
            "summary_fr": data.get("summary", ""),
            "summary_en": data.get("summary_en") or data.get("summary", ""),
            "body_fr": data.get("_body", ""),
            "body_en": data.get("body_en") or data.get("_body", ""),
            "cover": data.get("cover", ""),
            "external": fix_url(data.get("external_link", "")),
            "url_fr": SITE + "/fr/articles/%s/" % slug,
            "url_en": SITE + "/en/articles/%s/" % slug,
        }
        arts.append(art)
    arts.sort(key=lambda a: a["iso"] or "", reverse=True)
    return arts


def gen_article_pages(articles):
    for art in articles:
        for lang in ("fr", "en"):
            title = art["title_fr"] if lang == "fr" else art["title_en"]
            summary = art["summary_fr"] if lang == "fr" else art["summary_en"]
            body_md = art["body_fr"] if lang == "fr" else art["body_en"]
            url = art["url_fr"] if lang == "fr" else art["url_en"]
            date_disp = date_fr(art["iso"]) if lang == "fr" else date_en(art["iso"])
            is_recap = art["category"] == "recaps"
            listing = "/%s/articles/" % lang
            listing_label = "Articles & R\u00e9caps" if lang == "fr" else "Articles & Recaps"
            is_throwback = art["category"] == "throwback"
            if is_throwback:
                listing, listing_label = THROWBACK_ROUTES[lang], "Throwback Friday"
            if is_recap:
                listing, listing_label = weekly_recap.ROUTES[lang], "Weekly Recap"
                date_disp = weekly_recap.period(art["iso"], lang, {"fr": date_fr, "en": date_en})
            home_label = "Accueil" if lang == "fr" else "Home"
            cover_abs = abs_url(art["cover"]) if art["cover"] else ""

            jsonld = {"@context": "https://schema.org", "@graph": [
                {
                    "@type": "Article",
                    "@id": url + "#article",
                    "mainEntityOfPage": url,
                    "headline": title,
                    "description": summary,
                    "inLanguage": lang,
                    "datePublished": art["iso"] or None,
                    "dateModified": art["iso"] or None,
                    "image": [cover_abs or OG_IMAGE],
                    "author": {"@type": "Organization", "name": "EuroJackys", "url": SITE + "/"},
                    "publisher": {"@type": "Organization", "name": "EuroJackys",
                                  "url": SITE + "/",
                                  "logo": {"@type": "ImageObject", "url": LOGO_512}},
                },
                breadcrumb_jsonld([
                    (home_label, SITE + "/"),
                    (listing_label, SITE + listing),
                    (title, url),
                ]),
            ]}

            head = head_block(
                lang,
                "%s | EuroJackys" % title,
                summary or ORG_DESCRIPTION,
                url,
                art["url_fr"], art["url_en"],
                og_type="article",
                og_image=cover_abs or OG_IMAGE,
                jsonld=jsonld,
                published=art["iso"] or None,
            )

            cover_html = ('<img class="cover" src="%s" alt="%s">'
                          % (esca(art["cover"]), esca(title))) if art["cover"] and not is_recap else ""
            ext_html = ""
            if art["external"] and "\u25b6" not in body_md:
                label = ("Voir la publication d'origine" if lang == "fr"
                         else "See the original post")
                ext_html = ('<p><a class="ext-link" href="%s" target="_blank" '
                            'rel="noopener">\u2192 %s</a></p>'
                            % (esca(art["external"]), esc(label)))

            back = "\u2190 Tous les articles" if lang == "fr" else "\u2190 All articles"
            if is_throwback:
                back = "← Archives Throwback Friday" if lang == "fr" else "← Throwback Friday archive"
                if not cover_html:
                    cover_html = '<div class="eyebrow" style="border-block:1px solid var(--line);padding:12px 0">EUROJACKYS · THROWBACK FRIDAY</div>'
            about_href = "/fr/a-propos/" if lang == "fr" else "/en/about/"
            about_label = ("\u00c0 propos d'EuroJackys" if lang == "fr"
                           else "About EuroJackys")

            body_html = """<div class="breadcrumb"><a href="/">{home}</a> \u2192 <a href="{listing}">{listing_label}</a></div>
<div class="eyebrow">{date}</div>
<h1>{title}</h1>
{cover}
<div class="article-body">
{body}
{ext}
</div>
<div class="postnav">
  <a href="{listing}">{back}</a>
  <a href="{about_href}">{about_label}</a>
</div>""".format(home=esc(home_label), listing=esca(listing),
                 listing_label=esc(listing_label), date=esc(date_disp),
                 title=esc(title), cover=cover_html,
                 body=md_to_html(body_md, art["external"]), ext=ext_html,
                 back=esc(back), about_href=about_href, about_label=esc(about_label))

            if is_recap:
                back = "← Archives du Weekly Recap" if lang == "fr" else "← Weekly Recap archive"
                stories = weekly_recap.story_html(
                    body_md, lambda md: md_to_html(md, art["external"]), md_inline)
                visible_title = title.split(" | ", 1)[0]
                body_html = (
                    '<article class="recap-edition"><div class="breadcrumb">'
                    f'<a href="/?lang={lang}">{home_label}</a> → '
                    f'<a href="{listing}">{listing_label}</a></div>'
                    '<div class="recap-intro"><div class="eyebrow">EUROJACKYS • WEEKLY RECAP</div>'
                    f'<h1>{esc(visible_title)}</h1><p class="recap-period">{esc(date_disp)}</p>'
                    f'<p class="lead">{esc(summary)}</p></div>{stories}{ext_html}'
                    f'<div class="postnav"><a href="{listing}">{esc(back)}</a></div></article>'
                )

            write_page("/%s/articles/%s/index.html" % (lang, art["slug"]),
                       page_shell(lang, head, "/%s/articles/%s/" % (lang, art["slug"]), body_html,
                                  alt_url=("/en/articles/%s/" % art["slug"]) if lang == "fr"
                                  else ("/fr/articles/%s/" % art["slug"])))


def archive_card(art, lang):
    title, summary = art["title_" + lang], art["summary_" + lang]
    image = ('<img class="article-thumb" src="%s" alt="" loading="lazy">' % esca(art["cover"])) if art["cover"] else ""
    date_label = (weekly_recap.period(art["iso"], lang, {"fr": date_fr, "en": date_en})
                  if art["category"] == "recaps"
                  else (date_fr(art["iso"]) if lang == "fr" else date_en(art["iso"])))
    return ('<a class="item" href="/%s/articles/%s/" data-category="%s">%s'
            '<div class="category">%s</div><div class="t">%s</div>'
            '<div class="s">%s</div><div class="d">%s</div></a>' %
            (lang, esca(art["slug"]), esca(art["category"]), image,
             esc(CATEGORIES[art["category"]][lang]), esc(title), esc(summary), esc(date_label)))


def gen_listing_pages(articles):
    meta = {
        "fr": {
            "title": "Articles & R\u00e9caps | EuroJackys \u2014 Actus Jackson Wang en Europe",
            "desc": ("Tous les articles et r\u00e9caps d'EuroJackys : actualit\u00e9s "
                     "v\u00e9rifi\u00e9es de Jackson Wang, traductions et projets de fans "
                     "europ\u00e9ens, en fran\u00e7ais et en anglais."),
            "h1": "Articles & Guides",
            "lead": ("Actualit\u00e9s v\u00e9rifi\u00e9es, analyses et r\u00e9caps de "
                     "l'univers Jackson Wang, c\u00f4t\u00e9 Europe."),
            "path": "/fr/articles/",
        },
        "en": {
            "title": "Articles & Recaps | EuroJackys \u2014 Jackson Wang News in Europe",
            "desc": ("All EuroJackys articles and recaps: verified Jackson Wang news, "
                     "translations and European fan projects, in French and English."),
            "h1": "Articles & Guides",
            "lead": "Verified news, deep dives and recaps from the Jackson Wang universe, European side.",
            "path": "/en/articles/",
        },
    }
    for lang in ("fr", "en"):
        m = meta[lang]
        url = SITE + m["path"]
        rows = [archive_card(art, lang) for art in articles]
        if not rows:
            rows.append('<p class="lead">%s</p>'
                        % ("Les premiers articles arrivent bient\u00f4t."
                           if lang == "fr" else "First articles coming soon."))
        jsonld = {"@context": "https://schema.org", "@graph": [
            {"@type": "CollectionPage", "@id": url, "name": m["h1"],
             "url": url, "inLanguage": lang, "isPartOf": {"@id": SITE + "/#website"}},
            breadcrumb_jsonld([("Accueil" if lang == "fr" else "Home", SITE + "/"),
                               (m["h1"], url)]),
        ]}
        head = head_block(lang, m["title"], m["desc"], url,
                          SITE + "/fr/articles/", SITE + "/en/articles/",
                          jsonld=jsonld)
        options = '<option value="">%s</option>' % ("Toutes les catégories" if lang == "fr" else "All categories")
        options += "".join('<option value="%s">%s</option>' % (key, esc(labels[lang])) for key, labels in CATEGORIES.items())
        body = ('<div class="breadcrumb"><a href="/">%s</a></div><div class="eyebrow">EuroJackys</div>'
                '<h1>%s</h1><p class="lead">%s</p><div class="filter-bar">'
                '<div class="filter-field"><label for="article-search">%s</label>'
                '<input id="article-search" type="search" placeholder="%s" autocomplete="off"></div>'
                '<div class="filter-field"><label for="article-category">%s</label>'
                '<select id="article-category">%s</select></div></div>'
                '<p class="result-count" id="result-count" role="status" aria-live="polite"></p>'
                '<div class="article-listing">%s</div><p id="no-results" class="no-results" hidden>%s</p>' %
                ("Accueil" if lang == "fr" else "Home", esc(m["h1"]), esc(m["lead"]),
                 "Rechercher un article" if lang == "fr" else "Search articles",
                 "Un titre, un sujet…" if lang == "fr" else "A title, a topic…",
                 "Catégorie" if lang == "fr" else "Category", options, "\n".join(rows),
                 "Aucun article trouvé. Essaie un autre mot ou une autre catégorie." if lang == "fr" else "No articles found. Try another word or category."))
        write_page(m["path"] + "index.html",
                   page_shell(lang, head, m["path"], body,
                              alt_url="/en/articles/" if lang == "fr" else "/fr/articles/"))


def gen_recap_archives(articles):
    recaps = weekly_recap.editions(articles)
    if not recaps:
        return
    for lang, path in weekly_recap.ROUTES.items():
        fr = lang == "fr"
        home = "Accueil" if fr else "Home"
        label = "Archives du Weekly Recap" if fr else "Weekly Recap archive"
        desc = ("Les actualités de Jackson Wang, récapitulées chaque semaine par EuroJackys."
                if fr else "Jackson Wang’s news, recapped every week by EuroJackys.")
        url = SITE + path
        head = head_block(lang, label + " | EuroJackys", desc, url,
                          SITE + weekly_recap.ROUTES["fr"], SITE + weekly_recap.ROUTES["en"],
                          jsonld={"@context": "https://schema.org", "@type": "CollectionPage",
                                  "name": label, "url": url, "inLanguage": lang})
        body = (f'<div class="breadcrumb"><a href="/?lang={lang}">{home}</a></div>'
                '<div class="eyebrow">EUROJACKYS</div>'
                f'<h1>{label}</h1><p class="lead">{desc}</p>'
                '<div class="article-listing recap-archive">'
                + "".join(archive_card(a, lang) for a in recaps) + "</div>")
        write_page(path + "index.html", page_shell(
            lang, head, path, body, weekly_recap.ROUTES["en" if fr else "fr"]))


def gen_throwback_archives(articles):
    editions = [a for a in articles if a["category"] == "throwback"]
    if not editions:
        return
    for lang, path in THROWBACK_ROUTES.items():
        other = "en" if lang == "fr" else "fr"
        label = "Throwback Friday"
        desc = ("Les histoires derrière les moments marquants de Jackson Wang."
                if lang == "fr" else "The stories behind memorable Jackson Wang moments.")
        head = head_block(lang, label + " | EuroJackys", desc, SITE + path,
                          SITE + THROWBACK_ROUTES["fr"], SITE + THROWBACK_ROUTES["en"])
        body = (f'<div class="eyebrow">EUROJACKYS</div><h1>{label}</h1>'
                f'<p class="lead">{desc}</p><div class="article-listing recap-archive">'
                + "".join(archive_card(a, lang) for a in editions) + "</div>")
        write_page(path + "index.html", page_shell(lang, head, path, body, THROWBACK_ROUTES[other]))


def latest_recap_html(articles):
    recaps = weekly_recap.editions(articles)
    if not recaps:
        return ""
    latest = recaps[0]
    blocks = []
    for lang, archive in weekly_recap.ROUTES.items():
        fr = lang == "fr"
        slug = esca(latest["slug"])
        title = esc(latest["title_" + lang].split(" | ", 1)[0])
        summary = esc(latest["summary_" + lang])
        period = esc(weekly_recap.period(latest["iso"], lang, {"fr": date_fr, "en": date_en}))
        eyebrow = "Dernier Weekly Recap" if fr else "Latest Weekly Recap"
        read = "Lire le récap" if fr else "Read the recap"
        older = "Toutes les éditions" if fr else "All editions"
        cover = (f'<img class="recap-home-cover" src="{esca(latest["cover"])}" alt="" '
                 'loading="lazy" decoding="async">') if latest["cover"] else ""
        cover_class = " recap-home-with-cover" if cover else ""
        blocks.append(f'<div class="recap-home-card{cover_class}" data-lang="{lang}">'
                      f'<div class="recap-home-copy"><div class="section-label">{eyebrow}</div>'
                      f'<h2>{title}</h2><p class="recap-period">{period}</p><p>{summary}</p>'
                      f'<a class="btn btn-fill" href="/{lang}/articles/{slug}/">{read}</a> '
                      f'<a class="recap-home-archive" href="{archive}">{older}</a></div>{cover}</div>')
    return '<section class="recap-home" id="weekly-recap">' + "".join(blocks) + "</section>"


def gen_sitemap(articles, jacky_editions=()):
    entries = [
        (SITE + "/", TODAY, "1.0"),
        (SITE + "/fr/a-propos/", TODAY, "0.8"),
        (SITE + "/en/about/", TODAY, "0.8"),
        (SITE + "/fr/articles/", TODAY, "0.8"),
        (SITE + "/en/articles/", TODAY, "0.8"),
        (SITE + "/fr/inscription/", TODAY, "0.6"),
        (SITE + "/en/signup/", TODAY, "0.6"),
    ]
    for routes in list(PORTAL_ROUTES.values()) + [MUSIC_ROUTES]:
        for path in routes.values():
            entries.append((SITE + path, TODAY, "0.7"))
    entries.append((SITE + "/quizz/", TODAY, "0.6"))
    recaps = weekly_recap.editions(articles)
    if recaps:
        updated = (recaps[0]["iso"] or TODAY)[:10]
        entries.extend((SITE + path, updated, "0.7") for path in weekly_recap.ROUTES.values())
    latest_throwback = next((a for a in articles if a["category"] == "throwback"), None)
    if latest_throwback:
        entries.extend((SITE + path, (latest_throwback["iso"] or TODAY)[:10], "0.7")
                       for path in THROWBACK_ROUTES.values())
    for art in articles:
        lastmod = (art["iso"] or TODAY)[:10]
        entries.append((art["url_fr"], lastmod, "0.7"))
        entries.append((art["url_en"], lastmod, "0.7"))
    if jacky_editions:
        entries.extend((SITE + path, jacky_editions[0]["end"], "0.7")
                       for path in jackyroscope.ROUTES.values())
        entries.extend((SITE + jackyroscope.issue_url(lang, issue), issue["end"], "0.7")
                       for issue in jacky_editions for lang in jackyroscope.ROUTES)
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, prio in entries:
        xml.append("  <url><loc>%s</loc><lastmod>%s</lastmod>"
                   "<priority>%s</priority></url>" % (esc(loc), lastmod, prio))
    xml.append("</urlset>\n")
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(xml))
    print("[build] wrote /sitemap.xml (%d URLs)" % len(entries))


# -------------------------------------------- inscription & remerciement ---

SIGNUP_PATHS = {"fr": "/fr/inscription/", "en": "/en/signup/"}
THANKS_PATHS = {"fr": "/fr/merci/", "en": "/en/thanks/"}
CONTACT_THANKS_PATHS = {"fr": "/fr/contact/merci/", "en": "/en/contact/thanks/"}

FORM_CSS = """
.ej-form{margin:8px 0 0;}
.ej-hp{position:absolute;left:-9999px;}
.ej-row{margin-bottom:18px;display:flex;flex-direction:column;}
.ej-row label{font-family:'Helvetica Neue',Arial,sans-serif;font-size:11px;letter-spacing:0.12em;text-transform:uppercase;color:var(--gold-soft);margin-bottom:7px;}
.ej-row input,.ej-row select,.ej-row textarea{padding:12px 14px;background:var(--bg-soft);border:1px solid var(--line);border-radius:var(--radius);color:var(--cream);font-family:Georgia,'Times New Roman',serif;font-size:16px;}
.ej-row input:focus-visible,.ej-row select:focus-visible,.ej-row textarea:focus-visible,.ej-submit:focus-visible,.ej-check input:focus-visible{outline:2px solid var(--gold);outline-offset:2px;}
.ej-row textarea{min-height:144px;resize:vertical;width:100%;box-sizing:border-box;}
.ej-row input{min-width:0;}
.ej-grid{display:grid;grid-template-columns:1fr 2fr;gap:18px;}
.ej-help{margin-top:6px;font-size:13px;color:var(--muted);}
.ej-check{display:flex;gap:11px;align-items:flex-start;margin-bottom:14px;}
.ej-check input{margin-top:4px;flex-shrink:0;accent-color:var(--gold);}
.ej-check label{font-size:14px;line-height:1.5;color:var(--ink);}
.ej-privacy{font-size:13px;color:var(--muted);line-height:1.6;margin:24px 0;}
.ej-submit{border:0;cursor:pointer;font-size:13px;}
@media(max-width:560px){.ej-grid{grid-template-columns:1fr;}}
"""

COUNTRIES = {
    "fr": ["Suisse", "France", "Belgique", "Luxembourg", "Allemagne", "Italie",
           "Espagne", "Portugal", "Pays-Bas", "Autriche", "Pologne",
           "Royaume-Uni", "Irlande", "Su\u00e8de", "Norv\u00e8ge", "Danemark",
           "Finlande", "Autre pays"],
    "en": ["Switzerland", "France", "Belgium", "Luxembourg", "Germany", "Italy",
           "Spain", "Portugal", "Netherlands", "Austria", "Poland",
           "United Kingdom", "Ireland", "Sweden", "Norway", "Denmark",
           "Finland", "Other country"],
}

SIGNUP_TEXT = {
    "fr": {
        "title": "Inscription autocollants | EuroJackys",
        "desc": ("Laisse ton adresse et re\u00e7ois une planche d'autocollants "
                 "EuroJackys. Envoi gratuit partout en Europe."),
        "eyebrow": "Autocollants",
        "h1": "Re\u00e7ois tes autocollants",
        "lead": ("Laisse-moi ton adresse et je t'envoie une planche d'autocollants "
                 "EuroJackys. Un envoi par personne, pendant que le stock tient."),
        "prenom": "Pr\u00e9nom", "nom": "Nom", "rue": "Rue et num\u00e9ro",
        "complement": "Compl\u00e9ment (facultatif)", "npa": "Code postal",
        "ville": "Ville", "pays": "Pays", "pays_ph": "Choisis ton pays",
        "insta": "Instagram ou e-mail (optionnel)",
        "insta_help": "Uniquement si tu veux qu'on puisse te recontacter.",
        "minor": ("Si j'ai moins de 18 ans, j'ai l'accord d'un parent pour "
                  "donner mon adresse."),
        "consent": ("J'accepte que mon adresse soit conserv\u00e9e uniquement "
                    "pour cet envoi."),
        "privacy": ("Ton adresse sert seulement \u00e0 t'envoyer les autocollants. "
                    "Elle n'est jamais partag\u00e9e, ni revendue, ni utilis\u00e9e "
                    "pour autre chose. Tu peux demander sa suppression \u00e0 tout "
                    "moment en DM sur Instagram."),
        "submit": "Envoyer mon adresse",
        "home": "Accueil",
    },
    "en": {
        "title": "Sticker sign-up | EuroJackys",
        "desc": ("Drop your address and get a sheet of EuroJackys stickers. "
                 "Free shipping anywhere in Europe."),
        "eyebrow": "Stickers",
        "h1": "Get your stickers",
        "lead": ("Drop your address and I'll send you a sheet of EuroJackys "
                 "stickers. One per person, while stock lasts."),
        "prenom": "First name", "nom": "Last name", "rue": "Street and number",
        "complement": "Address line 2 (optional)", "npa": "Postal code",
        "ville": "City", "pays": "Country", "pays_ph": "Pick your country",
        "insta": "Instagram or email (optional)",
        "insta_help": "Only if you want us to be able to reach you.",
        "minor": ("If I'm under 18, I have a parent's permission to share "
                  "my address."),
        "consent": "I agree my address is kept only for this mailing.",
        "privacy": ("Your address is used only to send you the stickers. It's "
                    "never shared, never sold, never used for anything else. "
                    "Ask me to delete it any time via Instagram DM."),
        "submit": "Send my address",
        "home": "Home",
    },
}

THANKS_TEXT = {
    "fr": {
        "title": "Merci | EuroJackys",
        "desc": "Ton adresse est bien enregistr\u00e9e.",
        "eyebrow": "Inscription",
        "h1": "C'est not\u00e9 !",
        "p1": ("Ton adresse est bien arriv\u00e9e. Les autocollants partent par la "
               "poste dans les prochaines semaines \u2014 laisse-moi le temps de "
               "pr\u00e9parer les enveloppes, je fais \u00e7a \u00e0 la main."),
        "p2": ("Un souci, une adresse \u00e0 corriger, une question ? \u00c9cris-moi "
               "en DM sur Instagram, je r\u00e9ponds."),
        "back": "\u2190 Retour au site",
        "home": "Accueil",
    },
    "en": {
        "title": "Thanks | EuroJackys",
        "desc": "Your address is safely recorded.",
        "eyebrow": "Sign-up",
        "h1": "You're on the list",
        "p1": ("Your address came through. Stickers go out by post over the next "
               "few weeks \u2014 give me time to prep the envelopes, I'm doing "
               "this by hand."),
        "p2": ("Something wrong, an address to fix, a question? DM me on "
               "Instagram and I'll get back to you."),
        "back": "\u2190 Back to the site",
        "home": "Home",
    },
}


def signup_form_html(lang):
    """Formulaire Netlify Forms. Les attributs data-netlify et le champ cache
    form-name sont indispensables : sans eux Netlify ignore l'envoi."""
    t = SIGNUP_TEXT[lang]
    form_name = "inscription-%s" % lang
    options = "".join("<option>%s</option>" % esc(c) for c in COUNTRIES[lang])
    return """<form name="{fname}" method="POST" action="{thanks}" data-netlify="true" data-netlify-honeypot="bot-field" class="ej-form">
<input type="hidden" name="form-name" value="{fname}">
<p class="ej-hp"><label>Leave empty <input name="bot-field" tabindex="-1" autocomplete="off"></label></p>

<div class="ej-row"><label for="f-prenom">{prenom}</label>
<input id="f-prenom" name="prenom" type="text" autocomplete="given-name" required></div>

<div class="ej-row"><label for="f-nom">{nom}</label>
<input id="f-nom" name="nom" type="text" autocomplete="family-name" required></div>

<div class="ej-row"><label for="f-rue">{rue}</label>
<input id="f-rue" name="rue" type="text" autocomplete="street-address" required></div>

<div class="ej-row"><label for="f-comp">{complement}</label>
<input id="f-comp" name="complement" type="text" autocomplete="address-line2"></div>

<div class="ej-grid">
<div class="ej-row"><label for="f-npa">{npa}</label>
<input id="f-npa" name="code_postal" type="text" autocomplete="postal-code" required></div>
<div class="ej-row"><label for="f-ville">{ville}</label>
<input id="f-ville" name="ville" type="text" autocomplete="address-level2" required></div>
</div>

<div class="ej-row"><label for="f-pays">{pays}</label>
<select id="f-pays" name="pays" autocomplete="country-name" required>
<option value="">{pays_ph}</option>{options}</select></div>

<div class="ej-row"><label for="f-insta">{insta}</label>
<input id="f-insta" name="instagram" type="text" placeholder="@... / e-mail">
<small class="ej-help">{insta_help}</small></div>

<div class="ej-check"><input id="f-minor" name="accord_parental" type="checkbox" value="oui">
<label for="f-minor">{minor}</label></div>

<div class="ej-check"><input id="f-consent" name="consentement" type="checkbox" value="oui" required>
<label for="f-consent">{consent}</label></div>

<p class="ej-privacy">{privacy}</p>

<button type="submit" class="btn ej-submit">{submit}</button>
</form>""".format(
        fname=form_name, thanks=THANKS_PATHS[lang], options=options,
        prenom=esc(t["prenom"]), nom=esc(t["nom"]), rue=esc(t["rue"]),
        complement=esc(t["complement"]), npa=esc(t["npa"]), ville=esc(t["ville"]),
        pays=esc(t["pays"]), pays_ph=esc(t["pays_ph"]), insta=esc(t["insta"]),
        insta_help=esc(t["insta_help"]), minor=esc(t["minor"]),
        consent=esc(t["consent"]), privacy=esc(t["privacy"]),
        submit=esc(t["submit"]))


def gen_signup_pages():
    """Page d'inscription aux autocollants, une par langue."""
    for lang in ("fr", "en"):
        t = SIGNUP_TEXT[lang]
        path = SIGNUP_PATHS[lang]
        url = SITE + path
        head = head_block(
            lang, t["title"], t["desc"], url,
            SITE + SIGNUP_PATHS["fr"], SITE + SIGNUP_PATHS["en"],
        ) + "\n<style>%s</style>" % FORM_CSS
        body = """<div class="breadcrumb"><a href="/">{home}</a></div>
<div class="eyebrow">{eyebrow}</div>
<h1>{h1}</h1>
<p class="lead">{lead}</p>
{form}""".format(home=esc(t["home"]), eyebrow=esc(t["eyebrow"]),
                 h1=esc(t["h1"]), lead=esc(t["lead"]),
                 form=signup_form_html(lang))
        write_page(path + "index.html",
                   page_shell(lang, head, path, body,
                              alt_url=SIGNUP_PATHS["en" if lang == "fr" else "fr"]))


def gen_thanks_pages():
    """Page de confirmation apres envoi du formulaire. Noindex, hors sitemap."""
    for lang in ("fr", "en"):
        t = THANKS_TEXT[lang]
        path = THANKS_PATHS[lang]
        url = SITE + path
        head = head_block(
            lang, t["title"], t["desc"], url,
            SITE + THANKS_PATHS["fr"], SITE + THANKS_PATHS["en"],
        ) + '\n<meta name="robots" content="noindex, follow">'
        body = """<div class="breadcrumb"><a href="/">{home}</a></div>
<div class="eyebrow">{eyebrow}</div>
<h1>{h1}</h1>
<div class="article-body">
<p>{p1}</p>
<p>{p2}</p>
</div>
<div class="postnav"><a href="/">{back}</a></div>""".format(
            home=esc(t["home"]), eyebrow=esc(t["eyebrow"]), h1=esc(t["h1"]),
            p1=esc(t["p1"]), p2=esc(t["p2"]), back=esc(t["back"]))
        write_page(path + "index.html",
                   page_shell(lang, head, path, body,
                              alt_url=THANKS_PATHS["en" if lang == "fr" else "fr"]))


CONTACT_TEXT = {
    "fr": {
        "title": "Nous contacter",
        "intro": "Une question, une idée de projet ou une suggestion ? Écris-nous directement ici.",
        "name": "Prénom ou pseudo (facultatif)",
        "email": "Ton adresse e-mail",
        "message": "Ton message",
        "privacy": "Ton adresse e-mail et ton message sont utilisés uniquement pour traiter ta demande. Évite d’y indiquer des informations sensibles.",
        "submit": "Envoyer mon message",
        "social": "Retrouve-nous aussi sur les réseaux sociaux.",
        "honeypot": "Laisse ce champ vide",
        "thanks": "Merci pour ton message !",
        "confirmation": "Ton message a bien été transmis à EuroJackys. Nous te répondrons dès que possible.",
        "back": "Retour à la communauté",
    },
    "en": {
        "title": "Contact us",
        "intro": "A question, a project idea or a suggestion? Send us a message right here.",
        "name": "First name or nickname (optional)",
        "email": "Your email address",
        "message": "Your message",
        "privacy": "Your email address and message are only used to handle your enquiry. Please avoid including sensitive information.",
        "submit": "Send my message",
        "social": "You can also find us on social media.",
        "honeypot": "Leave this field empty",
        "thanks": "Thank you for your message!",
        "confirmation": "Your message has been sent to EuroJackys. We’ll get back to you as soon as possible.",
        "back": "Back to the community",
    },
}


def contact_form_html(lang):
    """A separate static Netlify form for each language, compatible with all-form notifications."""
    text = CONTACT_TEXT[lang]
    return """<form name="contact-{lang}" method="POST" action="{action}" data-netlify="true" data-netlify-honeypot="bot-field" class="ej-form">
<input type="hidden" name="form-name" value="contact-{lang}">
<p class="ej-hp" aria-hidden="true"><label>{honeypot} <input name="bot-field" tabindex="-1" autocomplete="off"></label></p>
<div class="ej-row"><label for="contact-name">{name}</label>
<input id="contact-name" name="name" type="text" autocomplete="nickname" maxlength="120"></div>
<div class="ej-row"><label for="contact-email">{email}</label>
<input id="contact-email" name="email" type="email" autocomplete="email" maxlength="254" required></div>
<div class="ej-row"><label for="contact-message">{message}</label>
<textarea id="contact-message" name="message" rows="6" maxlength="4000" required></textarea></div>
<p class="ej-privacy">{privacy}</p>
<button type="submit" class="btn ej-submit">{submit}</button>
</form>""".format(lang=lang, action=CONTACT_THANKS_PATHS[lang],
                  **{key: esc(value) for key, value in text.items()})


def gen_contact_thanks_pages():
    """Keep contact acknowledgements separate from sticker sign-ups and out of the sitemap."""
    for lang, path in CONTACT_THANKS_PATHS.items():
        text = CONTACT_TEXT[lang]
        other = "en" if lang == "fr" else "fr"
        head = head_block(lang, text["thanks"] + " | EuroJackys", text["confirmation"], SITE + path,
                          SITE + CONTACT_THANKS_PATHS["fr"], SITE + CONTACT_THANKS_PATHS["en"])
        head += '\n<meta name="robots" content="noindex, follow">'
        back = PORTAL_ROUTES["community"][lang] + "#contact"
        body = ('<div class="eyebrow">EuroJackys</div><h1>%s</h1><p class="lead">%s</p>'
                '<div class="postnav"><a href="%s">%s</a></div>') % (
                    esc(text["thanks"]), esc(text["confirmation"]), esca(back), esc(text["back"]))
        write_page(path + "index.html", page_shell(lang, head, path, body, CONTACT_THANKS_PATHS[other]))


# ------------------------------------------------- index.html injection ---

def inject(content, marker, inner):
    start = "<!-- BUILD:%s -->" % marker
    end = "<!-- /BUILD:%s -->" % marker
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(content):
        print("[build] WARNING: marker %s not found in index.html" % marker)
        return content
    return pattern.sub(start + inner + end, content)


def build_index(articles, jacky_editions=()):
    idx_path = os.path.join(ROOT, "index.html")
    with open(idx_path, "r", encoding="utf-8") as f:
        content = f.read()
    content = site_navigation.replace(content, ("fr", "en"), "/")
    keys = ["about", "calendar", "projects", "gallery", "map", "join"]
    for key in keys:
        with open(os.path.join(ROOT, "templates", key + ".html"), encoding="utf-8") as f:
            content += "<!-- PORTAL_SPLIT:" + key + " -->" + f.read()

    # --- textes A propos / accueil (content/about.yml) ---
    about = {}
    for item in load_folder("content"):
        if item.get("_file") == "about.yml":
            about = item
    # Couverture modifiable dans Réglages du site > Accueil & À propos.
    hero_image = str(about.get("hero_image") or "/images/brand/jackson-paris-cover.jpg").strip()
    hero_image = hero_image or "/images/brand/jackson-paris-cover.jpg"
    hero_alt = str(about.get("hero_image_alt") or "Jackson Wang").strip() or "Jackson Wang"
    hero_html = ('<img class="hero-image" src="%s" alt="%s" '
                 'width="1536" height="832" fetchpriority="high">'
                 % (esca(hero_image), esca(hero_alt)))
    content = re.sub(r'<img\b[^>]*\bclass="hero-image"[^>]*>', lambda _: hero_html, content, count=1)

    pairs = [
        ("FOUNDED", about.get("founded", "14.08.2025")),
        ("PLATFORMS", about.get("platforms", "Instagram \u00b7 TikTok \u00b7 Facebook \u00b7 Threads \u00b7 X \u00b7 YouTube")),
        ("STATUS_FR", about.get("status_fr", "")),
        ("STATUS_EN", about.get("status_en", "")),
        ("HERO_FR", about.get("hero_fr", "")),
        ("HERO_EN", about.get("hero_en", "")),
        ("ABOUT_FR", about.get("text_fr", "")),
        ("ABOUT_EN", about.get("text_en", "")),
        ("BANNER_FR", about.get("banner_fr", "")),
        ("BANNER_EN", about.get("banner_en", "")),
    ]
    for marker, value in pairs:
        if value:
            content = inject(content, marker, md_inline(value))

    if "<!-- BUILD:KOFI -->" not in content:
        content = content.replace("</footer>",
                                  "<!-- BUILD:KOFI --><!-- /BUILD:KOFI -->\n</footer>", 1)
    content = inject(content, "KOFI", kofi_support_html(about=about))

    # --- calendrier ---
    cal = sorted(load_folder("content/calendar"), key=by_order)
    cal_html = "".join(
        '<div class="cal-item"><div class="cal-date">{d}</div>'
        '<div><div class="cal-title">{t}</div><div class="cal-desc">{de}</div></div>'
        '<div class="cal-tag">{tag}</div></div>'.format(
            d=esc(ev.get("date_display", "")),
            t=bi(ev.get("title_fr", ""), ev.get("title_en", "")),
            de=bi(ev.get("desc_fr", ""), ev.get("desc_en", "")),
            tag=bi(ev.get("tag_fr", ""), ev.get("tag_en", "")))
        for ev in cal)
    content = inject(content, "CALENDAR", cal_html)

    # --- projets ---
    projs = sorted(load_folder("content/projects"), key=by_order)
    cards = []
    for p in projs:
        link = fix_url(p.get("link", ""))
        inner = ('<div class="project-icon">{i}</div><h3>{t}</h3>'
                 '<div class="project-freq">{f}</div>'
                 '<p data-lang="fr">{dfr}</p><p data-lang="en">{den}</p>'.format(
                     i=esc(p.get("icon", "")), t=esc(p.get("title", "")),
                     f=bi(p.get("freq_fr", ""), p.get("freq_en", "")),
                     dfr=esc(p.get("desc_fr", "")),
                     den=esc(p.get("desc_en") or p.get("desc_fr", ""))))
        if p["_file"] == "jackyroscope.yml" and jacky_editions:
            links = "".join(
                '<a class="ext-link" data-lang="%s" href="%s">%s</a>' %
                (lang, jackyroscope.issue_url(lang, jacky_editions[0]), label)
                for lang, label in (("fr", "Lire l’édition"), ("en", "Read the edition")))
            cards.append('<div class="project-card">%s%s</div>' % (inner, links))
        elif p["_file"] == "throwback-friday.yml":
            if "throwback" in site_navigation.categories:
                more = "".join(
                    '<a class="ext-link" data-lang="%s" href="%s">%s</a>' %
                    (lang, THROWBACK_ROUTES[lang], label)
                    for lang, label in (("fr", "Voir les éditions"), ("en", "Browse the editions")))
            else:
                title = bi("Voir sur Instagram", "View on Instagram")
                more = ('<a class="ext-link" href="%s" target="_blank" rel="noopener">%s</a>'
                        % (esca(link), title)) if link else ""
            cards.append('<div class="project-card" id="throwback-friday">%s%s</div>' % (inner, more))
        elif link:
            cards.append('<a class="project-card" href="%s" target="_blank" rel="noopener" '
                         'style="text-decoration:none;display:block;">%s</a>' % (esca(link), inner))
        else:
            cards.append('<div class="project-card">%s</div>' % inner)
    content = inject(content, "PROJECTS", "".join(cards))

    # --- galerie ---
    gal = sorted(load_folder("content/gallery"), key=by_order)
    tiles = []
    for g in gal:
        img = g.get("image", "")
        tiles.append(
            '<div class="gallery-tile" data-gtitle="{t}" data-gsubfr="{sf}" '
            'data-gsuben="{se}" data-gimg="{img}" data-glink="{link}" '
            'style="background-image:url(\'{imgcss}\');cursor:pointer;">'
            '<small>{t}</small><span>{sub}</span></div>'.format(
                t=esca(g.get("title", "")),
                sf=esca(g.get("subtitle_fr", "")),
                se=esca(g.get("subtitle_en", "")),
                img=esca(img), link=esca(fix_url(g.get("link", ""))),
                imgcss=esca(img).replace("'", "%27"),
                sub=bi(g.get("subtitle_fr", ""), g.get("subtitle_en", ""))))
    if not tiles:
        tiles.append('<p class="empty-state" data-lang="fr">Photos \u00e0 venir.</p>'
                     '<p class="empty-state" data-lang="en">Photos coming soon.</p>')
    content = inject(content, "GALLERY", "".join(tiles))

    # --- carte et compteurs : une seule source, la collection existante ---
    rows = sorted(load_folder("content/map"), key=by_order)
    map_html, jackys_total, country_total = render_community_map(rows)
    content = inject(content, "COMMUNITY_MAP", map_html)
    counter = '<strong>%s</strong> Jackys · <strong>%s</strong> %s' % (jackys_total, country_total, bi('pays représentés', 'countries represented'))
    content = inject(content, "COMMUNITY_COUNTER", counter)

    # --- articles (liste statique de vrais liens) ---
    art_rows = []
    for art in [a for a in articles if a["category"] != "recaps"][:3]:
        d = ('<span data-lang="fr">%s</span><span data-lang="en">%s</span>'
             % (esc(date_fr(art["iso"])), esc(date_en(art["iso"]))))
        summary = ""
        if art["summary_fr"] or art["summary_en"]:
            summary = ('<div class="article-summary">%s</div>'
                       % bi(art["summary_fr"], art["summary_en"]))
        art_rows.append(
            '<a class="article-row" data-slug="{slug}" href="/fr/articles/{slug}/">'
            '{image}<div><div class="article-title">{t}</div>{s}</div>'
            '<div class="article-date">{d}</div></a>'.format(
                slug=esca(art["slug"]), t=bi(art["title_fr"], art["title_en"]),
                s=summary, d=d, image=('<img class="article-thumb" src="%s" alt="" loading="lazy">' % esca(art["cover"])) if art["cover"] else ""))
    if not art_rows:
        art_rows.append('<p class="empty-state" data-lang="fr">Les premiers articles arrivent bient\u00f4t.</p>'
                        '<p class="empty-state" data-lang="en">First articles coming soon.</p>')
    content = inject(content, "ARTICLES", "".join(art_rows))
    content = inject(content, "LATEST_RECAP", latest_recap_html(articles))

    parts = re.split(r"<!-- PORTAL_SPLIT:([a-z]+) -->", content)
    sections = dict(zip(parts[1::2], parts[2::2]))
    gen_portal_pages(sections, jacky_editions)
    with open(idx_path, "w", encoding="utf-8") as f:
        f.write(parts[0])
    print("[build] index.html updated")


def gen_portal_pages(sections, jacky_editions=()):
    names = {
        "calendar": ("Calendrier", "Calendar"), "projects": ("Projets de fans", "Fan projects"),
        "fun": ("Fun Zone", "Fun Zone"), "gallery": ("Galerie", "Gallery"),
        "community": ("Les Jackys dans le monde", "Jackys around the world"),
    }
    for key, routes in PORTAL_ROUTES.items():
        for lang in ("fr", "en"):
            title = names[key][0 if lang == "fr" else 1]
            if key == "community":
                body = sections["map"] + sections["join"]
                contact = CONTACT_TEXT[lang]
                body += ('<div id="contact" class="fun-feature"><h2>%s</h2><p>%s</p>%s'
                         '<p>%s</p><div class="section-links">%s</div></div>') % (
                            esc(contact["title"]), esc(contact["intro"]), contact_form_html(lang),
                            esc(contact["social"]), social_links_html())
            elif key == "fun":
                label = "Quel Jacky es-tu ?" if lang == "fr" else "What kind of Jacky are you?"
                detail = "Sept questions pour découvrir ton profil de fan. Sois honnête, on ne juge pas (si)." if lang == "fr" else "Seven questions to discover your fan profile. Be honest, no judgment (yes there is)."
                action = "Faire le quiz →" if lang == "fr" else "Take the quiz →"
                body = ('<div class="fun-feature"><div class="eyebrow">THE JACKY QUIZ</div><h2>%s</h2><p>%s</p>'
                        '<a class="btn" href="/quizz/?lang=%s">%s</a></div>' % (label, detail, lang, action))
                if jacky_editions:
                    issue = jacky_editions[0]
                    body += jackyroscope.feature_html(issue, lang, jackyroscope.period(issue, lang, date_fr, date_en))
                # Preserve the existing card when no editions have been added yet.
                for project in ([] if jacky_editions else load_folder("content/projects")):
                    if project["_file"] == "jackyroscope.yml":
                        link = fix_url(project.get("link", ""))
                        desc = project.get("desc_fr" if lang == "fr" else "desc_en") or project.get("desc_fr", "")
                        anchor = ' id="jackyroscope"' if project["_file"] == "jackyroscope.yml" else ""
                        body += '<div class="fun-feature"%s><h2>%s</h2><p>%s</p>%s</div>' % (
                            anchor, esc(project.get("title", "")), esc(desc),
                            ('<a class="ext-link" href="%s" target="_blank" rel="noopener">%s</a>' % (esca(link), "Voir sur les réseaux →" if lang == "fr" else "View on socials →")) if link else "")
            else:
                body = sections[key]
            # Strip old section headers: each page has its own descriptive H1.
            body = re.sub(r'<div class="section-label">.*?</div>', '', body, flags=re.S)
            body = re.sub(r'<h2 class="section-title">.*?</h2>', '', body, count=1, flags=re.S)
            if key == "gallery":
                # Make full-resolution images accessible with native keyboard-friendly links.
                body = re.sub(r'<div class="gallery-tile"([^>]*data-gimg="([^"]+)"[^>]*)>(.*?)</div>',
                              lambda m: '<a class="gallery-tile" href="%s" target="_blank" rel="noopener"%s>%s</a>' % (m.group(2), m.group(1), m.group(3)), body, flags=re.S)
                label = "Vidéos" if lang == "fr" else "Videos"
                channel = next(url for name, url in SOCIALS if name == "YouTube")
                action = "EuroJackys sur YouTube" if lang == "fr" else "EuroJackys on YouTube"
                body += ('<div id="videos" class="fun-feature"><h2>%s</h2>'
                         '<a class="ext-link" href="%s" target="_blank" rel="noopener">%s</a></div>') % (
                             esc(label), esca(channel), esc(action))
            head = head_block(lang, title + " | EuroJackys", title + " — EuroJackys, Jackson Wang.",
                              SITE + routes[lang], SITE + routes["fr"], SITE + routes["en"])
            if key == "community":
                head += '<script src="/assets/community-map.js" defer></script>\n<style>%s</style>' % FORM_CSS
            body = '<div class="breadcrumb"><a href="/%s">%s</a></div><div class="eyebrow">EuroJackys</div><h1>%s</h1>%s' % (
                "?lang=en" if lang == "en" else "", "Accueil" if lang == "fr" else "Home", esc(title), body)
            write_page(routes[lang] + "index.html", page_shell(lang, head, routes[lang], body, routes["en" if lang == "fr" else "fr"]))


def gen_music_pages(articles):
    """Bilingual Music page and its existing editorial links."""
    related = {
        "mirrors-sept-ans-apres-les-huit-reflets-de-jackson-wang",
        "papillon-f-te-ses-9-ans-retour-sur-le-premier-single-solo-de-jackson-wang",
        "thank-you-que-nous-disent-vraiment-les-chiffres",
    }
    from music import music_body
    releases = load_folder("content/music")
    playlists = load_folder("content/music-playlists")
    with open(os.path.join(ROOT, "content/music-settings.yml"), encoding="utf-8") as handle:
        settings = parse_yaml(handle.read())
    for lang, path in MUSIC_ROUTES.items():
        fr = lang == "fr"
        title = "Musique de Jackson Wang" if fr else "Jackson Wang’s music"
        intro = ("Trois albums pour découvrir le parcours solo de Jackson Wang, et les articles d’EuroJackys pour aller plus loin."
                 if fr else "Three albums to get to know Jackson Wang’s solo career, with EuroJackys articles to explore further.")
        head = head_block(lang, title + " | EuroJackys", intro, SITE + path,
                          SITE + MUSIC_ROUTES["fr"], SITE + MUSIC_ROUTES["en"])
        body = music_body(releases, settings, lang, SPOTIFY_ARTIST, playlists)
        rows = "".join(archive_card(art, lang) for art in articles if art["slug"] in related)
        if rows:
            body += '<h2>%s</h2><div class="article-listing">%s</div>' % ("À lire" if fr else "Further reading", rows)
        write_page(path + "index.html", page_shell(lang, head, path, body,
                   MUSIC_ROUTES["en" if fr else "fr"]))


def update_about_navigation():
    for lang, path in (("fr", "/fr/a-propos/"), ("en", "/en/about/")):
        with open(os.path.join(ROOT, path.lstrip("/"), "index.html"), encoding="utf-8") as page:
            source = page.read()
        write_page(path + "index.html", site_navigation.replace(source, (lang,), path))


def gen_jackyroscope(jacky_editions):
    if not jacky_editions:
        return
    for lang, archive in jackyroscope.ROUTES.items():
        other = "en" if lang == "fr" else "fr"
        label = "Archives du Jackyroscope" if lang == "fr" else "Jackyroscope archive"
        format_period = lambda issue: jackyroscope.period(issue, lang, date_fr, date_en)
        head = head_block(lang, label + " | EuroJackys", label + " · EuroJackys.",
                          SITE + archive, SITE + jackyroscope.ROUTES["fr"],
                          SITE + jackyroscope.ROUTES["en"])
        body = jackyroscope.archive_body(jacky_editions, lang, format_period)
        write_page(archive + "index.html", page_shell(lang, head, archive, body, jackyroscope.ROUTES[other]))
        for issue in jacky_editions:
            dates = format_period(issue)
            path = jackyroscope.issue_url(lang, issue)
            fr = jackyroscope.issue_url("fr", issue)
            en = jackyroscope.issue_url("en", issue)
            head = head_block(lang, f"Jackyroscope · {dates} | EuroJackys",
                              issue["intro"][lang], SITE + path, SITE + fr, SITE + en)
            body = jackyroscope.issue_body(issue, lang, dates)
            write_page(path + "index.html", page_shell(lang, head, path, body, en if lang == "fr" else fr))


def main():
    global site_navigation
    articles = load_articles()
    jacky_editions = jackyroscope.load_editions(os.path.join(ROOT, "content", "jackyroscope"))
    projects = {p["_file"][:-4] for p in load_folder("content/projects") if p["_file"].endswith(".yml")}
    site_navigation = Navigation(articles, PORTAL_ROUTES, projects)
    print("[build] %d article(s) found" % len(articles))
    gen_article_pages(articles)
    gen_listing_pages(articles)
    gen_recap_archives(articles)
    gen_throwback_archives(articles)
    gen_signup_pages()
    gen_thanks_pages()
    gen_contact_thanks_pages()
    gen_music_pages(articles)
    gen_jackyroscope(jacky_editions)
    gen_sitemap(articles, jacky_editions)
    build_index(articles, jacky_editions)
    update_about_navigation()
    print("[build] done.")


if __name__ == "__main__":
    main()
