"""Static bilingual Music section. No platform token or client-side server calls."""
from html import escape
from urllib.parse import urlsplit
import re

DISCOVERY = (
    ("100 Ways", "87VRaM5_bAE", "Porte d’entrée : sa voix, sa danse et tout un univers visuel.", "Start here for his voice, choreography and visual storytelling."),
    ("Not For Me", "y9GT1JruYn4", "Un morceau plus intime de MAGICMAN 2.", "A more intimate track from MAGICMAN 2."),
    ("Thank You", "KzM1arYmO4w", "Le morceau à écouter pour comprendre son lien avec les fans.", "Listen to this one to hear what his fans mean to him."),
)
VIDEOS = (
    ("100 Ways", "87VRaM5_bAE", "Clip officiel · Jackson Wang", "Official video · Jackson Wang"),
    ("Blow", "r4dx6K18uSc", "Live · Head in the Clouds Jakarta · 88rising", "Live · Head in the Clouds Jakarta · 88rising"),
    ("Thank You", "KzM1arYmO4w", "Clip officiel · Jackson Wang", "Official video · Jackson Wang"),
)
NFC = {"/go/100-ways": "https://www.youtube.com/watch?v=" + DISCOVERY[0][1]}
SOURCES = {"spotify": ("Spotify", {"open.spotify.com"}), "apple": ("Apple Music", {"music.apple.com"}), "youtube": ("YouTube", {"www.youtube.com", "youtu.be"})}
GROUPS = (("albums", "Albums", "Albums"), ("singles", "Singles", "Singles"), ("collabs", "Collaborations", "Collaborations"))

def link(raw, hosts=None):
    if not isinstance(raw, str):
        return ""
    try:
        url = urlsplit(raw)
    except ValueError:
        return ""
    return raw if url.scheme == "https" and url.hostname and not url.username and not url.password and (hosts is None or url.hostname in hosts) else ""

def h(value):
    return escape(str(value), quote=True)

def a(url, label):
    return f'<a class="music-link" href="{h(url)}">{h(label)}</a>'

def release_cards(items, lang):
    fr = lang == "fr"
    result = []
    for key, title_fr, title_en in GROUPS:
        cards = []
        releases = sorted((i for i in items if i.get("category") == key), key=lambda i: (str(i.get("year", "")), str(i.get("title", ""))), reverse=True)
        for i in releases:
            title = i.get("title")
            if not title:
                continue
            urls = {k: link(i.get(k), v[1]) for k,v in SOURCES.items()}
            cover = link(i.get("cover")) or (str(i["cover"]) if str(i.get("cover","")).startswith("/images/uploads/") else "")
            cover_img = f'<img width="400" height="400" loading="lazy" src="{h(cover)}" alt="">' if cover else ""
            if cover_img and (urls["apple"] or urls["spotify"]):
                cover_img = f'<a class="music-cover" href="{h(urls["apple"] or urls["spotify"])}" aria-label="{h(title)}">{cover_img}</a>'
            buttons = "".join(a(url, SOURCES[key][0]) for key,url in urls.items() if url)
            cards.append(f'<article class="music-card">{cover_img}<div><span class="music-meta">{h(i.get("year",""))}</span><h4>{h(title)}</h4><p>{h(i.get("artist",""))}</p><div class="music-actions">{buttons}</div></div></article>')
        if cards:
            result.append(f'<h3>{title_fr if fr else title_en}</h3><div class="music-grid">{"".join(cards)}</div>')
    return "".join(result)

def video_card(row, fr):
    title,id,descr_fr,descr_en = row
    watch = "https://www.youtube.com/watch?v=" + id
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", id):
        raise ValueError("Invalid YouTube ID")
    src = f"https://www.youtube-nocookie.com/embed/{id}?autoplay=1"
    play = "Lire ici" if fr else "Play here"
    fallback = "Voir sur YouTube" if fr else "Watch on YouTube"
    return (f'<article class="music-card music-video"><div><span class="music-meta">{h(descr_fr if fr else descr_en)}</span><h3>{h(title)}</h3>'
            f'<div class="music-player-slot"><button type="button" class="music-load" data-player="{h(src)}" data-title="{h(title)}">{play}</button></div>{a(watch,fallback)}</div></article>')

def spotify_id(value, resource):
    """Accept Spotify share URLs, discarding tracking and locale prefixes."""
    url = link(value, {"open.spotify.com"})
    if not url:
        return None
    size = "{22}" if resource == "playlist" else "+"
    path = urlsplit(url).path
    match = re.fullmatch(r"/(?:intl-[A-Za-z]{2,5}/)?" + resource + r"/([A-Za-z0-9]" + size + r")/?", path)
    return match[1] if match else None

def playlist_cards(playlists, fr):
    def order(item):
        try:
            return max(1, int(item.get("order", 99)))
        except (ValueError, TypeError):
            return 99
    result, seen = [], set()
    for item in sorted(playlists, key=lambda row: (order(row), str(row.get("title", "")).casefold())):
        title = str(item.get("title", "")).strip()
        pid = spotify_id(item.get("url"), "playlist")
        if not title or not pid or pid in seen:
            continue
        seen.add(pid)
        src = "https://open.spotify.com/embed/playlist/" + pid
        button = "Afficher le lecteur Spotify" if fr else "Load Spotify player"
        label = "Ouvrir la playlist" if fr else "Open playlist"
        result.append(f'<article class="music-card"><div><h3>{h(title)}</h3><div class="music-player-slot"><button type="button" class="music-load" data-player="{src}" data-title="{h("Spotify · " + title)}">{button}</button></div>{a("https://open.spotify.com/playlist/" + pid, label)}</div></article>')
    return "".join(result)

def music_body(items, settings, lang, spotify_artist, playlists=()):
    fr = lang == "fr"
    labels = (("Découvrir Jackson","Discographie","Écouter ensemble","Clips et performances") if fr else
              ("Discover Jackson","Discography","Listen together","Videos and performances"))
    ids = ("decouvrir", "discographie", "ecouter", "videos")
    title = "Musique de Jackson Wang" if fr else "Jackson Wang’s music"
    intro = ("Trois titres pour commencer, puis les albums, les collaborations et les prestations à retrouver." if fr else
             "Three tracks to get started, then explore the albums, collaborations and live performances.")
    pills = "".join(a(f"#{key}",label) for key,label in zip(ids,labels))
    start = "".join(f'<article class="music-card"><div><span class="music-meta">0{n}</span><h3>{h(t)}</h3><p>{h(f if fr else e)}</p>{a("https://www.youtube.com/watch?v="+vid,"Écouter" if fr else "Listen")}</div></article>' for n,(t,vid,f,e) in enumerate(DISCOVERY,1))
    profile = spotify_id(settings.get("spotify_profile"), "user")
    station = link(settings.get("stationhead"), {"stationhead.com","www.stationhead.com","app.stationhead.com","stationhead.live","share.stationhead.com"})
    spotify = a(spotify_artist, "Jackson Wang sur Spotify" if fr else "Jackson Wang on Spotify")
    if profile:
        spotify = (a("https://open.spotify.com/user/" + profile, "Profil Spotify EuroJackys" if fr else "EuroJackys Spotify profile") + spotify)
    live = ""
    if station:
        live = ('<article class="music-card"><div><h3>Stationhead</h3><p>' +
                ("Pour écouter la musique : Spotify Premium ou Apple Music." if fr else "Music playback requires Spotify Premium or Apple Music.") +
                "</p>" + a(station, "Ouvrir la station EuroJackys" if fr else "Open the EuroJackys station") + "</div></article>")
    listening = f'<div class="music-grid"><article class="music-card"><div><h3>Spotify</h3><div class="music-actions">{spotify}</div></div></article>{playlist_cards(playlists, fr)}{live}</div>'
    videos = "".join(video_card(row, fr) for row in VIDEOS)
    sections = [f'<div class="music-grid">{start}</div>', release_cards(items,lang), listening, f'<div class="music-grid">{videos}</div>']
    return (f'<div class="eyebrow">EuroJackys · {"Musique" if fr else "Music"}</div><h1>{title}</h1><p class="lead">{h(intro)}</p>'
            f'<div class="music-actions music-index">{pills}</div>' +
            "".join(f'<section class="music-section" id="{key}" aria-labelledby="music-{key}"><h2 id="music-{key}">{label}</h2>{content}</section>' for key,label,content in zip(ids,labels,sections)))
