"""One catalog for the two site menus. Only live destinations are rendered."""
from html import escape
from urllib.parse import urlsplit
from weekly_recap import ROUTES as RECAP_ROUTES

THROWBACK_ROUTES = {lang: "/%s/throwback-friday/" % lang for lang in ("fr", "en")}
MUSIC_ROUTES = {"fr": "/fr/musique/", "en": "/en/music/"}
SPOTIFY_ARTIST = "https://open.spotify.com/artist/1kfWoWgCugPkyxQP8lkRlY"

# Keys in ARTICLES identify existing CMS content; if an entry is removed,
# its menu link disappears rather than pointing at an obsolete URL.
ARTICLES = {
    "tour": "jackson-wang-en-tourn-e-2026-2027-dates-magicman-2-et-leurope",
    "bio": "qui-est-jackson-wang",
    "career": "jackson-wang-et-l-europe-bien-avant-la-musique-il-y-avait-l-escrime",
}

GROUPS = (
    ("Actualités", "News", (
        ("Tous les articles", "All articles", "articles"),
        ("Flash News", "Flash News", "category:news"),
        ("Weekly Recap", "Weekly Recap", "weekly-recap"),
    )),
    ("Concerts & Événements", "Concerts & Events", (
        ("Calendrier", "Calendar", "calendar"),
        ("Guide de la tournée MAGICMAN 2", "MAGICMAN 2 tour guide", "article:tour"),
        ("Tous les guides", "All guides", "category:guides"),
    )),
    ("Univers Jackson", "Jackson’s World", (
        ("Biographie", "Biography", "article:bio"),
        ("Parcours : de l’escrime à la scène", "Jackson’s journey: from fencing to the stage", "article:career"),
        ("Analyses", "Analysis", "category:analysis"),
        ("Throwback Friday", "Throwback Friday", "throwback"),
    )),
    ("Musique", "Music", (
        ("Discographie", "Discography", "music"),
        ("Jackson Wang sur Spotify", "Jackson Wang on Spotify", "spotify"),
    )),
    ("Jacky Zone", "Jacky Zone", (
        ("Jackyroscope", "Jackyroscope", "jackyroscope"),
        ("Quiz", "Quiz", "quiz"),
        ("Galerie", "Gallery", "gallery"),
        ("Vidéos", "Videos", "videos"),
    )),
    ("Communauté", "Community", (
        ("Projets", "Projects", "projects"),
        ("Carte des Jackys", "Jacky map", "community"),
        ("Réseaux sociaux et contact", "Socials and contact", "contact"),
        ("À propos", "About", "about"),
    )),
)


class Navigation:
    def __init__(self, articles, routes, projects):
        self.categories = {article["category"] for article in articles}
        self.slugs = {article["slug"] for article in articles}
        self.routes = routes
        self.projects = projects

    def destination(self, lang, key):
        listing = "/%s/articles/" % lang
        if key == "articles":
            return listing
        if key == "weekly-recap":
            return RECAP_ROUTES[lang] if "recaps" in self.categories else None
        if key.startswith("category:"):
            category = key.split(":", 1)[1]
            return listing + "?category=" + category if category in self.categories else None
        if key.startswith("article:"):
            slug = ARTICLES[key.split(":", 1)[1]]
            return listing + slug + "/" if slug in self.slugs else None
        if key == "throwback":
            if "throwback" in self.categories:
                return THROWBACK_ROUTES[lang]
            return self.routes["projects"][lang] + "#throwback-friday" if "throwback-friday" in self.projects else None
        if key == "jackyroscope":
            return self.routes["fun"][lang] + "#jackyroscope" if "jackyroscope" in self.projects else None
        if key == "quiz":
            return "/quizz/?lang=" + lang
        if key == "music":
            return MUSIC_ROUTES[lang]
        if key == "spotify":
            return SPOTIFY_ARTIST
        if key == "videos":
            return self.routes["gallery"][lang] + "#videos"
        about = "/fr/a-propos/" if lang == "fr" else "/en/about/"
        if key == "about":
            return about
        if key == "contact":
            return self.routes["community"][lang] + "#contact"
        return self.routes[key][lang]

    def menu(self, lang, path):
        index = 0 if lang == "fr" else 1
        home = "/?lang=" + lang
        current = ' aria-current="page"' if path == "/" else ""
        items = ['<a class="ej-nav-home" href="%s"%s>%s</a>' % (
            home, current, ("Accueil", "Home")[index])]
        for fr, en, children in GROUPS:
            links = []
            matches = False
            for label_fr, label_en, key in children:
                url = self.destination(lang, key)
                if not url:
                    continue
                child = urlsplit(url)
                exact = not (child.netloc or child.query or child.fragment) and child.path == path
                if exact:
                    matches = True
                links.append('<li><a href="%s"%s>%s</a></li>' % (
                    escape(url, quote=True), ' aria-current="page"' if exact else "",
                    escape((label_fr, label_en)[index])))
            if links:
                items.append('<details class="ej-nav-group%s"><summary>%s</summary><ul>%s</ul></details>' % (
                    " ej-nav-current" if matches else "", escape((fr, en)[index]), "".join(links)))
        return '<div class="ej-nav-list" data-menu-lang="%s">%s</div>' % (lang, "".join(items))

    def replace(self, source, languages, path):
        """Use the same menu in the old hand-authored home and About pages."""
        import re
        menu = "".join(self.menu(lang, path) for lang in languages)
        label = "Main navigation" if languages == ("en",) else "Navigation principale"
        markup = '<nav id="site-nav" class="ej-nav" aria-label="%s">%s</nav>' % (label, menu)
        source, count = re.subn(r'<nav id="site-nav"[^>]*>.*?</nav>', lambda _: markup, source, count=1, flags=re.S)
        if count != 1:
            raise ValueError("Missing site-nav in " + path)
        return source
