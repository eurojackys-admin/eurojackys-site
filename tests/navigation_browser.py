"""Browser checks locally or against a Netlify preview. Never submits forms."""
import os
import shlex
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = (320, 390, 768, 1024, 1050, 1051, 1280, 1440)
MUSIC = {"fr": ("Musique", "/fr/musique/"), "en": ("Music", "/en/music/")}
PAGES = (("/", "/"), ("/fr/articles/", "/en/articles/"),
         ("/fr/calendrier/", "/en/calendar/"), ("/fr/projets/", "/en/projects/"),
         ("/fr/galerie/", "/en/gallery/"), ("/fr/communaute/", "/en/community/"),
         ("/fr/a-propos/", "/en/about/"), ("/fr/fun/", "/en/fun/"),
         ("/fr/inscription/", "/en/signup/"), ("/fr/musique/", "/en/music/"))


class QuietHTTP(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def no_overflow(page, context):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), context


def go(page, url):
    response = page.goto(url, wait_until="domcontentloaded")
    assert response and response.ok, url
    page.evaluate("document.fonts.ready")


def menus(page, host):
    pages_seen = 0
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 850})
        for paths in PAGES:
            for i, lang in enumerate(("fr", "en")):
                path = paths[i]
                go(page, host + path + ("?lang=" + lang if path == "/" else ""))
                expect(page.locator("html")).to_have_attribute("lang", lang)
                toggle = page.locator(".menu-toggle")
                if width <= 1050:
                    expect(toggle).to_be_visible()
                    toggle.click()
                    expect(toggle).to_have_attribute("aria-expanded", "true")
                else:
                    expect(toggle).to_be_hidden()
                nav = page.locator(f'#site-nav [data-menu-lang="{lang}"]')
                expect(nav.locator("summary:visible")).to_have_count(6)
                expect(nav.locator(".ej-nav-home")).to_be_visible()
                no_overflow(page, (width, lang, path, "menu"))
                summary = nav.get_by_text(MUSIC[lang][0], exact=True).first
                summary.click()
                link = nav.locator(f'a[href="{MUSIC[lang][1]}"]')
                expect(link).to_be_visible()
                no_overflow(page, (width, lang, path, "submenu"))
                rect = link.bounding_box()
                assert rect and rect["x"] >= -1 and rect["x"] + rect["width"] <= width + 1, (width, lang, path, rect)
                summary.press("Escape")
                expect(link).to_be_hidden()
                if width <= 1050:
                    summary.press("Escape")
                    expect(toggle).to_have_attribute("aria-expanded", "false")
                pages_seen += 1
        go(page, host + "/?lang=fr")
        page.locator("#btn-en").click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
        if width <= 1050:
            page.locator(".menu-toggle").click()
        page.locator('[data-menu-lang="en"] summary').filter(has_text="Music").click()
        page.locator('#site-nav a[href="/en/music/"]').last.click()
        expect(page).to_have_url(host + "/en/music/")
        page.locator('.lang-switch').get_by_role("link", name="FR").click()
        expect(page).to_have_url(host + "/fr/musique/")
        print(f"Largeur {width} px : FR et EN OK.", flush=True)
    print(f"{pages_seen} vues FR/EN, {len(WIDTHS)} largeurs, navigation, bascule et Échap vérifiés.")


def weekly_recap(page, host):
    for width in (390, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        go(page, host + "/?lang=fr")
        for lang in ("fr", "en"):
            if lang == "en":
                page.locator("#btn-en").click()
            section = page.locator(f'#weekly-recap [data-lang="{lang}"]')
            if not section.count():
                return  # No edition saved yet.
            expect(section).to_be_visible()
            expect(section.get_by_text("JACKSONLAND RECAP.", exact=True)).to_be_visible()
            no_overflow(page, (width, lang, "recap home"))
        page.locator('#weekly-recap [data-lang="en"] a.btn').click()
        expect(page.locator('html')).to_have_attribute("lang", "en")
        expect(page.locator(".recap-story")).not_to_have_count(0)
        no_overflow(page, (width, "en", "recap issue"))
        page.locator('.lang-switch').get_by_role("link", name="FR").click()
        expect(page.locator('html')).to_have_attribute("lang", "fr")
        no_overflow(page, (width, "fr", "recap issue"))
        page.locator('.recap-edition .postnav a').click()
        expect(page).to_have_url(host + "/fr/weekly-recap/")
        expect(page.locator(".recap-archive .item")).not_to_have_count(0)
    print("Weekly Recap : carte d’accueil, édition FR/EN et archives vérifiées.")


def jackyroscope(page, host):
    for width in (390, 768, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        go(page, host + "/fr/fun/")
        page.locator('#jackyroscope a.btn').click()
        for lang in ("fr", "en"):
            expect(page).to_have_url(host + f"/{lang}/jackyroscope/")
            expect(page.locator("html")).to_have_attribute("lang", lang)
            expect(page.locator(".jacky-sign")).to_have_count(12)
            expect(page.locator(".jacky-grid")).to_be_visible()
            no_overflow(page, (width, lang, "Jackyroscope"))
            if lang == "fr":
                page.locator('.lang-switch').get_by_role("link", name="EN").click()
    print("Jackyroscope : page permanente FR/EN, 12 signes, mobile, tablette et bureau.")


def workflows(page, host):
    page.set_viewport_size({"width": 390, "height": 850})
    go(page, host + "/fr/articles/?category=news")
    cards = page.locator(".article-listing .item:visible")
    assert cards.count() > 0
    assert all(c.get_attribute("data-category") == "news" for c in cards.all())
    page.locator("#article-search").fill("Thank You")
    assert cards.count() > 0
    page.locator('.lang-switch').get_by_role("link", name="EN").click()
    expect(page.locator("#article-search")).to_have_value("Thank You")
    expect(page.locator("#article-category")).to_have_value("news")
    # Search matches summaries as well as titles. Select a title match, not
    # the newest result (a future article may mention Thank You in its summary).
    matches = cards.filter(has=page.locator(".t").filter(has_text=re.compile("Thank You", re.I)))
    assert matches.count() > 0
    target = matches.first.get_attribute("href")
    assert target.startswith("/en/articles/")
    matches.first.click()
    expect(page).to_have_url(host + target)
    expect(page.locator("main h1")).to_contain_text(re.compile("Thank You", re.I))
    page.locator('.lang-switch').get_by_role("link", name="FR").click()
    assert urlsplit(page.url).path.startswith("/fr/articles/")
    for fragment in ("map", "join"):
        for lang, path in (("fr", "/fr/communaute/"), ("en", "/en/community/")):
            page.goto(host + f"/?lang={lang}#{fragment}")
            expect(page).to_have_url(host + path + "#" + fragment)
            expect(page.locator("#" + fragment)).to_be_visible()
    for path, target in (("/fr/inscription/", "/fr/merci/"), ("/en/signup/", "/en/thanks/")):
        go(page, host + path)
        expect(page.locator(f'form[action="{target}"]')).to_be_visible()
        go(page, host + target)
        expect(page.locator("main h1")).to_be_visible()
    go(page, host + "/quizz/")
    page.locator("#btn-start").click()
    for i in range(page.evaluate("questions.length")):
        choice = page.locator(".answer-btn").first
        question = choice.inner_text()
        choice.click()
        if i < page.evaluate("questions.length") - 1:
            expect(choice).not_to_have_text(question)
    expect(page.locator("#result-title")).to_contain_text("Jacky")
    print("Articles et filtres FR/EN, anciennes ancres, formulaires sans envoi et parcours quiz vérifiés.")



def contact_forms(page, host):
    for width in (320, 390, 768, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        for lang, path, thank in (("fr", "/fr/communaute/", "/fr/contact/merci/"),
                                  ("en", "/en/community/", "/en/contact/thanks/")):
            go(page, host + path + "#contact")
            form = page.locator(f'form[name="contact-{lang}"]')
            expect(form).to_be_visible()
            expect(form).to_have_attribute("action", thank)
            expect(form.locator('[name="bot-field"]')).not_to_be_focused()
            assert not form.evaluate("(form) => form.checkValidity()")
            form.get_by_role("textbox", name="Ton adresse e-mail" if lang == "fr" else "Your email address").fill("preview@example.invalid")
            form.locator('textarea[name="message"]').fill("Bilingual contact form check, not submitted.")
            assert form.evaluate("(form) => form.checkValidity()")
            for field in (form.locator('[name="name"]'), form.locator('[name="email"]'),
                          form.locator('[name="message"]'), form.get_by_role("button", name="Envoyer mon message" if lang == "fr" else "Send my message")):
                expect(field).to_be_visible()
                rect = field.bounding_box()
                assert rect and rect["x"] >= -1 and rect["x"] + rect["width"] <= width + 1, (width, lang, rect)
            no_overflow(page, (width, lang, "contact"))
            # No submission is sent. The local/static confirmation route is checked separately.
            go(page, host + thank)
            expect(page.locator("main h1")).to_contain_text("Merci pour ton message" if lang == "fr" else "Thank you for your message")
            page.locator('main .postnav a').click()
            expect(page.locator('#contact form')).to_be_visible()
    print("Contact FR/EN : champs, validation, quatre largeurs et confirmations vérifiés, sans envoi.")


if __name__ == "__main__":
    host = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else None
    server = None
    if host is None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHTTP, directory=ROOT))
        Thread(target=server.serve_forever, daemon=True).start()
        host = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"),
                                                  args=["--no-sandbox", "--disable-dev-shm-usage"] +
                                                  shlex.split(os.getenv("CHROMIUM_ARGS", "")))
            page = browser.new_page()
            page.set_default_timeout(10000)
            # Keep tests independent of social widgets and metrics providers.
            page.route("**/*", lambda route: route.continue_() if
                       route.request.url.startswith(host + "/") else route.abort())
            menus(page, host)
            workflows(page, host)
            weekly_recap(page, host)
            jackyroscope(page, host)
            contact_forms(page, host)
            browser.close()
    finally:
        if server:
            server.shutdown()
            server.server_close()
