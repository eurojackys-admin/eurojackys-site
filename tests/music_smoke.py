"""Check the generated bilingual music experience and the stable NFC redirect."""
from pathlib import Path
import sys
import tomllib
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from music import NFC, music_body
from build import parse_yaml

settings = parse_yaml(Path("content/music-settings.yml").read_text())
station = settings.get("stationhead")

for locale, path, other in [("fr","fr/musique","/en/music/"),("en","en/music","/fr/musique/")]:
    body = Path(path+"/index.html").read_text()
    assert f'<html lang="{locale}">' in body
    assert f'href="{other}"' in body
    assert all(f'id="{key}"' in body for key in ("decouvrir", "discographie", "ecouter", "videos"))
    assert all(key in body for key in ("MIRRORS", "MAGIC MAN", "MAGICMAN 2", "100 Ways", "Not For Me", "Thank You", "Diljit Dosanjh", "r4dx6K18uSc"))
    assert body.count('class="music-cover"') >= 3
    assert "<iframe" not in body, "Players must wait for an explicit click"
    if station:
        assert f'href="{station}"' in body
    else:
        assert "stationhead.com" not in body, "Unknown station should not generate a link"
profile = "https://open.spotify.com/user/31w7ny77wnvk5rryynpndb3j4lry"
assert all(profile in Path(path+"/index.html").read_text() for path in ("fr/musique","en/music"))
test_settings = {"spotify_profile":profile+"?si=abc", "stationhead":"https://www.stationhead.com/example"}
sample = [
    {"title":"Deuxième", "url":"https://open.spotify.com/intl-fr/playlist/Z123456789ABCDEFGHIJKL?si=second", "order":"2"},
    {"title":"Première", "url":"https://open.spotify.com/playlist/0123456789ABCDEFGHIJKL?si=first", "order":"1"},
    {"title":"Doublon", "url":"https://open.spotify.com/playlist/0123456789ABCDEFGHIJKL"},
    {"title":"Faux lien", "url":"https://evil.example/playlist/0123456789ABCDEFGHIJKL"},
    {"title":"Profil dans la liste", "url":profile},
]
for lang in ("fr", "en"):
    result = music_body([], test_settings, lang, "https://open.spotify.com", sample)
    assert result.count("open.spotify.com/embed/playlist/") == 2
    assert result.index("Première") < result.index("Deuxième")
    assert "Doublon" not in result and "evil.example" not in result
    assert "si=" not in result and "Profil dans la liste" not in result
    assert "https://www.stationhead.com/example" in result
    assert ("Spotify Premium ou Apple Music" if lang == "fr" else "Spotify Premium or Apple Music") in result
    assert "<iframe" not in result
assert "stationhead.com" not in music_body([], {}, "fr", "")
rules = tomllib.loads(Path("netlify.toml").read_text())["redirects"]
for src,url in NFC.items():
    assert {"from":src,"to":url,"status":302} in rules
print("Musique FR/EN, intégrations conditionnelles et redirection NFC vérifiées.")
