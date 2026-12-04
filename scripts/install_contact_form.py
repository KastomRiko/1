#!/usr/bin/env python3
"""Install the static contact form into the static mirror (gh-pages).

The Jetpack contact form is backend-only: on the static mirror its POST
handler returns 405, so fix_mirror.py used to replace it with a plain
contacts note. The site owner keeps a static FormSubmit form in
main-repo/site-files/contacts; this script installs it on /contacts/
(with its CSS) instead of the note, rewrites the note on other pages to
link to the live form, and publishes thanks.html (the form redirect
target). Editing the form in main and re-running the
"Fix static mirror (one-shot)" workflow updates it everywhere.

fix_mirror.py removes the temporary main-repo checkout before this
script runs, so the sources fall back to raw.githubusercontent.com.
"""
import glob
import os
import re
import shutil
import urllib.request

BASE = "https://ipkorotkov.online"
UA = {"User-Agent": "mirror-fix/1.0 (+https://ipkorotkov.online)"}

CONTACT_FORM_SRC = os.path.join("main-repo", "site-files", "contacts", "index.html")
THANKS_SRC = os.path.join("main-repo", "site-files", "thanks.html")
REMOTE_CONTACT_SRC = "https://raw.githubusercontent.com/KastomRiko/1/main/site-files/contacts/index.html"
REMOTE_THANKS_SRC = "https://raw.githubusercontent.com/KastomRiko/1/main/site-files/thanks.html"

# Must match CONTACT_NOTE in fix_mirror.py: the note that replaced the
# (dead) Jetpack form.
CONTACT_NOTE = (
    '<section class="kc-card"><h2>Заявка</h2>'
    '<p class="kc-note">Форма отправки временно недоступна — напишите напрямую, отвечу быстро:</p>'
    '<div class="kc-item"><span class="kc-label">Telegram</span>'
    '<a href="https://t.me/+79641519362" target="_blank" rel="noopener noreferrer">Написать в Telegram</a></div>'
    '<div class="kc-item"><span class="kc-label">Электронная почта</span>'
    '<a href="mailto:tochka_rosta24@list.ru">tochka_rosta24@list.ru</a></div>'
    '<div class="kc-item"><span class="kc-label">MAX</span>'
    '<a href="https://max.ru/u/f9LHodD0cOLDCVk4BwdKehW1RsW5hzz6v6N22YWoCYZJZyfWY8FRM7XEB7U" target="_blank" rel="noopener noreferrer">Написать в MAX</a></div>'
    '</section>'
)

CONTACT_NOTE_LINKED = (
    '<section class="kc-card"><h2>Заявка</h2>'
    '<p class="kc-note"><a href="' + BASE + '/contacts/">Отправить заявку с сайта</a> — форма на странице контактов, либо напишите напрямую:</p>'
    '<div class="kc-item"><span class="kc-label">Telegram</span>'
    '<a href="https://t.me/+79641519362" target="_blank" rel="noopener noreferrer">Написать в Telegram</a></div>'
    '<div class="kc-item"><span class="kc-label">Электронная почта</span>'
    '<a href="mailto:tochka_rosta24@list.ru">tochka_rosta24@list.ru</a></div>'
    '<div class="kc-item"><span class="kc-label">MAX</span>'
    '<a href="https://max.ru/u/f9LHodD0cOLDCVk4BwdKehW1RsW5hzz6v6N22YWoCYZJZyfWY8FRM7XEB7U" target="_blank" rel="noopener noreferrer">Написать в MAX</a></div>'
    '</section>'
)


def _load_local_or_remote(local_path, remote_url):
    try:
        with open(local_path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        pass
    req = urllib.request.Request(remote_url, headers=UA)
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")


def load_contact_form():
    """Return (style_block, form_html) from the main contacts source."""
    src = _load_local_or_remote(CONTACT_FORM_SRC, REMOTE_CONTACT_SRC)
    style = None
    for m in re.finditer(r"<style[^>]*>.*?</style>", src, re.S):
        if ".contact-form-modern" in m.group(0):
            style = m.group(0)
            break
    i = src.find('<form class="contact-form-modern"')
    if i == -1 or style is None:
        return None, None
    j = src.find("</form>", i)
    if j == -1:
        return None, None
    return style, src[i:j + len("</form>")]


def main():
    html_files = sorted(
        f for f in set(glob.glob("**/*.html", recursive=True))
        if not f.startswith("main-repo/") and os.path.isfile(f)
    )

    # thanks.html: the FormSubmit _next redirect target, must live in gh-pages.
    if not os.path.isfile("thanks.html"):
        try:
            src = _load_local_or_remote(THANKS_SRC, REMOTE_THANKS_SRC)
            with open("thanks.html", "w", encoding="utf-8") as fh:
                fh.write(src)
            print("thanks.html published (source: %s)" % (
                "main-repo" if os.path.isfile(THANKS_SRC) else "remote"))
        except Exception as e:  # noqa: BLE001
            print("THANKS PUBLISH FAIL: %s" % e)

    style, form = load_contact_form()
    if not (style and form):
        print("WARN: contact form source not found or incomplete, notes kept")
        return

    form_installed = form_updated = notes_linked = 0
    for f in html_files:
        rel = f.replace(os.sep, "/")
        with open(f, encoding="utf-8", errors="replace") as fh:
            s = fh.read()
        orig = s
        if rel == "contacts/index.html":
            if CONTACT_NOTE in s:
                s = s.replace(CONTACT_NOTE, style + form)
                form_installed += 1
            elif "contact-form-modern" in s:
                style_old = None
                for mm in re.finditer(r"<style[^>]*>.*?</style>", s, re.S):
                    if ".contact-form-modern" in mm.group(0):
                        style_old = mm.group(0)
                        break
                m_old = re.search(r'<form class="contact-form-modern".*?</form>', s, re.S)
                if (style_old and m_old
                        and (style_old != style or m_old.group(0) != form)):
                    s = s.replace(style_old, style)
                    s = s.replace(m_old.group(0), form)
                    form_updated += 1
        elif CONTACT_NOTE in s:
            s = s.replace(CONTACT_NOTE, CONTACT_NOTE_LINKED)
            notes_linked += 1
        if s != orig:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(s)

    print("Contact form installed on /contacts/: %d" % form_installed)
    print("Contact form updated from main: %d" % form_updated)
    print("Contact notes linked to the form page: %d" % notes_linked)


if __name__ == "__main__":
    main()
