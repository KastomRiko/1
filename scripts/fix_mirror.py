#!/usr/bin/env python3
"""One-shot fix for the static mirror of ipkorotkov.online (gh-pages branch).

Fixes:
1. Inserts a "Портфолио" item into BOTH navigation blocks (desktop + mobile
   overlay) of every page, right after the "Блог" item (idempotent: skips
   pages where the item is already present).
2. Removes dead <link> endpoints that only work on a live WordPress host:
   wp-json (REST/oembed/EditURI) and xmlrpc.php?rsd.
3. Removes siteleads and google-site-kit script/style tags (lead popup and
   analytics providers are backend-only and reference 404 files).
4. Restores missing assets referenced by pages:
   - Twenty Twenty-Five theme fonts (Manrope, Fira Code);
   - WordPress core JS dist files (hooks, i18n, dom-ready, interactivity,
     navigation view) needed for the menu/submenus.
5. Creates sitemap_index.xml (referenced by robots.txt but 404) and rebuilds
   sitemap.xml from the current sub-sitemaps (drops stale SPA-era URLs).
6. Regenerates missing WordPress image sizes (the -WxH thumbnails referenced
   by srcset attributes) from the largest available file of the same image.
   This fills the 404s that make portfolio/blog cards render without images.
7. Audits remaining local asset references and prints any still-missing files.
8. Cleans up the temporary main-repo checkout so it is never committed into
   gh-pages (a gitlink without .gitmodules breaks the Pages build).
9. Removes the Jetpack stats inline code that some scraped pages carried
   WITHOUT a <script> wrapper (rendered as visible text at the page bottom).
10. Anchors blog posts to the services section: redirects old (now-dead)
    /uslugi/<slug>/ links inside posts to the closest live services page,
    and appends a small CTA block to posts whose <main> has no live services
    link (matched by post slug, idempotent).
11. Publishes images (covers) listed in scripts/covers.json: downloads each
    one from its public Yandex Disk link and commits it into gh-pages, so
    new artwork never has to be uploaded to GitHub manually.
12. Adds an "Реклама" label to the blog "Новые материалы" teasers block
    (idempotent: pages that already carry the label are skipped).
13. Runs scripts/reopen_services.py from main-repo first: restores the
    closed service sections (1C, app publishing, 3D by photo, 3D fixes),
    rebuilds the /uslugi/ catalog cards 05-08 and restores the 4 missing
    page-sitemap URLs. Aborts before committing if that script reports
    failures, so a broken mirror is never pushed.
14. Publishes a "source code on GitHub" section on /portfolio/ linking
    to the open repositories (idempotent; older version replaced).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

BASE = "https://ipkorotkov.online"

BLOG_ANCHOR = (
    '<a class="wp-block-navigation-item__content"  href="%s/blog/">'
    '<span class="wp-block-navigation-item__label">Блог</span></a></li>' % BASE
)
PORTFOLIO_LI = (
    '<li class="wp-block-navigation-item wp-block-navigation-link">'
    '<a class="wp-block-navigation-item__content"  href="%s/portfolio/">'
    '<span class="wp-block-navigation-item__label">Портфолио</span></a></li>' % BASE
)

RE_DEAD_LINK = re.compile(r"<link\b[^>]*\b(?:wp-json|xmlrpc)[^>]*>\s*", re.I)
RE_SCRIPT_PLUGIN = re.compile(
    r"<script\b[^>]*\b(?:siteleads|google-site-kit|googlesitekit)[^>]*>.*?</script>\s*", re.I | re.S
)
RE_LINK_PLUGIN = re.compile(
    r"<link\b[^>]*\b(?:siteleads|google-site-kit|googlesitekit)[^>]*>\s*", re.I
)
RE_STYLE_PLUGIN = re.compile(
    r"<style\b[^>]*\bsiteleads[^>]*>.*?</style>\s*", re.I | re.S
)
RE_CSS_URL = re.compile(
    r"url\(\s*[\"']?(https://ipkorotkov\.online/[^)\"']+)[\"']?\s*\)"
)

# Jetpack contact form is backend-only: on the static mirror POST returns 405.
# The live static FormSubmit form on /contacts/ is installed separately by
# install_contact_form.py and must NOT be replaced. Jetpack form markup is no
# longer replaced with the contacts note (the dead Jetpack forms were removed
# from the mirror earlier; new Jetpack forms do not exist on gh-pages).
RE_JP_TAG = re.compile(
    r"<(?:script|link)\b[^>]*(?:jetpack-forms|grunion|jetpack-stats)[^>]*>\s*", re.I
)
RE_JP_SCRIPT = re.compile(
    r"<script\b[^>]*jetpack-stats-js-before[^>]*>.*?</script>\s*", re.I | re.S
)
# Some scraped pages carried the Jetpack stats inline code WITHOUT a <script>
# wrapper, so browsers rendered it as visible text at the bottom of the page.
# It is matched and removed only AFTER the tagged variants are gone, so a
# well-formed inline script is never damaged by this pattern.
RE_JP_STATS_BARE = re.compile(
    r"[ \t]*_stq = window\._stq \|\| \[\];.*?//#\s*sourceURL=jetpack-stats-js-before[ \t\r\n]*",
    re.S,
)

# (source URL, destination path inside gh-pages)
DOWNLOADS = [
    ("https://core.svn.wordpress.org/trunk/wp-includes/js/dist/hooks.min.js",
     "wp-includes/js/dist/hooks.min.js"),
    ("https://core.svn.wordpress.org/trunk/wp-includes/js/dist/i18n.min.js",
     "wp-includes/js/dist/i18n.min.js"),
    ("https://core.svn.wordpress.org/trunk/wp-includes/js/dist/dom-ready.min.js",
     "wp-includes/js/dist/dom-ready.min.js"),
    ("https://core.svn.wordpress.org/trunk/wp-includes/js/dist/script-modules/interactivity/index.min.js",
     "wp-includes/js/dist/script-modules/interactivity/index.min.js"),
    ("https://core.svn.wordpress.org/trunk/wp-includes/js/dist/script-modules/block-library/navigation/view.min.js",
     "wp-includes/js/dist/script-modules/block-library/navigation/view.min.js"),
    ("https://raw.githubusercontent.com/WordPress/twentytwentyfive/trunk/assets/fonts/manrope/Manrope-VariableFont_wght.woff2",
     "wp-content/themes/twentytwentyfive/assets/fonts/manrope/Manrope-VariableFont_wght.woff2"),
    ("https://raw.githubusercontent.com/WordPress/twentytwentyfive/trunk/assets/fonts/fira-code/FiraCode-VariableFont_wght.woff2",
     "wp-content/themes/twentytwentyfive/assets/fonts/fira-code/FiraCode-VariableFont_wght.woff2"),
]

SUB_SITEMAPS = [
    "page-sitemap.xml",
    "post-sitemap.xml",
    "category-sitemap.xml",
    "author-sitemap.xml",
    "post_tag-sitemap.xml",
]

# --- reopen closed service sections (one-shot) ---------------------------
# scripts/reopen_services.py (in main) restores the closed service pages
# (1C, app publishing, 3D by photo, 3D fixes), rebuilds the /uslugi/
# catalog cards 05-08 and restores the missing page-sitemap URLs.
# Aborts before committing if the script reports failures, so a broken
# mirror is never pushed.
_r = subprocess.run(
    [sys.executable, os.path.join("main-repo", "scripts", "reopen_services.py"), "."],
    capture_output=True, text=True,
)
print(_r.stdout)
if _r.stderr:
    print(_r.stderr)
if _r.returncode != 0:
    print("REOPEN FAILED - aborting so the mirror is not committed broken")
    sys.exit(1)

html_files = sorted(
    f for f in set(glob.glob("**/*.html", recursive=True))
    if not f.startswith("main-repo/") and os.path.isfile(f)
)

nav_stats = {}
link_removed = 0
script_removed = 0
jp_tag_removed = 0
for f in html_files:
    with open(f, encoding="utf-8", errors="replace") as fh:
        s = fh.read()
    orig = s
    n_nav = s.count(BLOG_ANCHOR)
    already = (BLOG_ANCHOR + PORTFOLIO_LI) in s
    if n_nav and not already:
        s = s.replace(BLOG_ANCHOR, BLOG_ANCHOR + PORTFOLIO_LI)
        nav_stats[f] = n_nav
    s, n1 = RE_DEAD_LINK.subn("", s)
    s, n2 = RE_SCRIPT_PLUGIN.subn("", s)
    s, n3 = RE_STYLE_PLUGIN.subn("", s)
    s, n4 = RE_LINK_PLUGIN.subn("", s)
    link_removed += n1 + n4
    script_removed += n2 + n3
    s, n6 = RE_JP_TAG.subn("", s)
    s, n7 = RE_JP_SCRIPT.subn("", s)
    s, n8 = RE_JP_STATS_BARE.subn("", s)
    jp_tag_removed += n6 + n7 + n8
    if s != orig:
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(s)

print("HTML files total: %d" % len(html_files))
print("Pages with nav patched: %d (skipped, already have portfolio item: %d)"
      % (len(nav_stats), len(html_files) - len(nav_stats)))
no_nav = [f for f in html_files if f not in nav_stats]
for f in no_nav[:20]:
    print("  untouched: %s" % f)
print("Dead <link> tags removed: %d" % link_removed)
print("Plugin script/style tags removed: %d" % script_removed)
print("Jetpack form tags removed: %d" % jp_tag_removed)

# --- ad label on the "Новые материалы" block ------------------------------
# The two service teasers inside the blog "Новые материалы" section are
# labelled as advertising. Idempotent: pages that already carry the label
# are skipped.
AD_LABEL = (
    '<p class="new-articles-label" '
    'style="font-size:12px;color:#6b7280;margin:-2px 0 6px;letter-spacing:.04em">'
    'Реклама</p>'
)
NEW_ART_H2 = '<h2>Новые материалы</h2>'
ad_labelled = 0
for f in html_files:
    if not os.path.isfile(f):
        continue
    with open(f, encoding="utf-8", errors="replace") as fh:
        s = fh.read()
    if NEW_ART_H2 in s and AD_LABEL not in s:
        s = s.replace(NEW_ART_H2, NEW_ART_H2 + AD_LABEL, 1)
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(s)
        ad_labelled += 1
print('Ad label added to "Новые материалы": %d pages' % ad_labelled)

# --- portfolio: source code on GitHub block --------------------------------
# Adds a small section to /portfolio/ linking to the open GitHub
# repositories: the site pipeline, the Python MP3 player, the Unreal game
# sources, the Wordstat parser and the boiler manual generator.
# Idempotent: if an older version of the block is already present it is
# replaced with the current one.
PORTFOLIO_MARK = "<!-- github-source-code-block -->"
PORTFOLIO_CODE = (
    PORTFOLIO_MARK + "\n"
    '<h2 class="wp-block-heading">Исходный код — GitHub</h2>\n\n'
    '<p class="wp-block-paragraph">Ключевые проекты открыты в репозиториях '
    'GitHub — можно посмотреть, как всё устроено изнутри:</p>\n\n'
    '<ul class="wp-block-list">\n'
    '<li><a href="https://github.com/Korotkow/1">Korotkow/1</a> — сайт '
    'ipkorotkov.online и скрипты конвейера на Python (GitHub Actions): '
    'автоматическая публикация страниц и статей, восстановление услуг, '
    'обложки и форма заявки.</li>\n'
    '<li><a href="https://github.com/Korotkow/1/blob/main/mp3_player.py">'
    'MP3-плеер на Python</a> — десктопный плеер: библиотека треков, '
    'воспроизведение, сканирование папок.</li>\n'
    '<li><a href="https://github.com/Korotkow/1/tree/main/Source">'
    'NetShooter — игра на Unreal Engine</a> — исходники игрового проекта '
    'в открытом доступе.</li>\n'
    '<li><a href="https://github.com/Korotkow/Parser">Korotkow/Parser</a> — '
    'парсер частотности поисковых запросов через Yandex Cloud API: '
    'лимиты запросов, повторные попытки, выгрузка в CSV и JSON.</li>\n'
    '<li><a href="https://github.com/Korotkow/oshibkikotla">'
    'Korotkow/oshibkikotla</a> — генератор справочника «Ошибки газовых '
    'котлов»: статический сайт собирается скриптом из таблиц данных.</li>\n'
    '<li>Полный список открытых проектов: '
    '<a href="https://github.com/Korotkow">github.com/Korotkow</a>.</li>\n'
    '</ul>\n'
)
PORTFOLIO_BLOCK_RE = re.compile(re.escape(PORTFOLIO_MARK) + r".*?</ul>", re.S)
_p_done = 0
if os.path.isfile("portfolio/index.html"):
    with open("portfolio/index.html", encoding="utf-8", errors="replace") as _fh:
        _ps = _fh.read()
    if PORTFOLIO_MARK in _ps:
        _ps = PORTFOLIO_BLOCK_RE.sub(lambda _m: PORTFOLIO_CODE, _ps, count=1)
        with open("portfolio/index.html", "w", encoding="utf-8") as _fh:
            _fh.write(_ps)
        _p_done = 1
    elif "</main>" in _ps:
        _ps = _ps.replace("\n</main>", "\n\n" + PORTFOLIO_CODE + "\n</main>", 1)
        with open("portfolio/index.html", "w", encoding="utf-8") as _fh:
            _fh.write(_ps)
        _p_done = 1
print('Portfolio "source code on GitHub" block updated/added: %d' % _p_done)

# --- posts without services links: add a CTA block -----------------------
# Anchors each blog post to the matching services page, so readers can go
# straight from an article to ordering the related work. Skips posts that
# already reference /uslugi/ inside <main> (idempotent).
USLUG_SERVICES = [
    (r"vps|vpn", "servery-vps-vpn", "серверы, VPS и VPN"),
    (r"sozdanie-sajta|wordpress", "sozdanie-sajtov", "создание сайтов и WordPress"),
    (r"(?:^|/)1s|sverka|bankovskih", "1s-avtomatizaciya-ucheta", "услуги по 1С"),
    (r"prilozhenie|google-play", "publikaciya-prilozhenij", "публикация приложений"),
    (r"pars|monitoring|dannyh|prajs|excel|pochtu|fajlov|marketplejs|zayavok|otchet|skladsk",
     "parsing-obrabotka-dannyh", "парсинг и обработка данных"),
]
USLUG_DEFAULT = ("programmirovanie-avtomatizaciya", "программирование и автоматизация")
USLUG_VALID = {
    "1s-avtomatizaciya-ucheta", "3d-modelirovanie", "parsing-obrabotka-dannyh",
    "programmirovanie-avtomatizaciya", "publikaciya-prilozhenij",
    "servery-vps-vpn", "sozdanie-sajtov",
}
# Old service slugs referenced by scraped posts no longer exist on the live
# site; redirect them to the closest current services page.
BROKEN_USLUG_MAP = {
    "udalyonnoe-upravlenie-bpla": "programmirovanie-avtomatizaciya",
}
RE_MAIN_BLOCK = re.compile(r"<main\b.*?</main>", re.S)
RE_USLUG_REF = re.compile(r"/uslugi/([a-z0-9-]+)/")
# CTA services block appended by this fixer: matched so a block is never
# added twice (older runs without the guard stacked several identical
# blocks in the same post; the dedupe below collapses them back to one).
RE_CTA_BLOCK = re.compile(
    r'<section style="margin-top:2rem;padding:1rem 1\.25rem;'
    r'border:1px solid #cfd8dc;border-radius:12px;">\s*'
    r'<p style="margin:0;"><strong>Нужна помощь по теме статьи\?</strong>'
    r'.*?</section>\s*',
    re.S,
)

def uslug_match(slug):
    for pat, uslug_slug, title in USLUG_SERVICES:
        if re.search(pat, slug):
            return uslug_slug, title
    return USLUG_DEFAULT

cta_added = cta_skipped = cta_deduped = 0
broken_fixed = 0
if os.path.exists("post-sitemap.xml"):
    post_urls = [
        u.strip() for u in re.findall(r"<loc>([^<]+)</loc>", open("post-sitemap.xml", encoding="utf-8").read())
        if "/wp-content/" not in u and "/blog" not in u
    ]
    for u in post_urls:
        path = urllib.parse.unquote(u[len(BASE):].lstrip("/"))
        if not os.path.isfile(path):
            path = path.rstrip("/") + "/index.html"
            if not os.path.isfile(path):
                continue
        slug = path.rsplit("/", 1)[-1].replace("index.html", "").strip("/")
        with open(path, encoding="utf-8", errors="replace") as fh:
            s = fh.read()
        orig_s = s
        n_broken = 0
        for old_slug, target in BROKEN_USLUG_MAP.items():
            n_broken += s.count("/uslugi/%s/" % old_slug)
            s = s.replace("/uslugi/%s/" % old_slug, "/uslugi/%s/" % target)
        broken_fixed += n_broken
        # Collapse repeated CTA blocks stacked by earlier runs into one.
        cta_blocks = RE_CTA_BLOCK.findall(s)
        if len(cta_blocks) > 1:
            s = RE_CTA_BLOCK.sub("", s)
            _i = s.rfind("</main>")
            if _i != -1:
                s = s[:_i] + cta_blocks[0] + s[_i:]
            else:
                s = s + cta_blocks[0]
            cta_deduped += 1
        m = RE_MAIN_BLOCK.search(s)
        ref_slugs = set(RE_USLUG_REF.findall(m.group(0))) if m else set()
        if not m or not (ref_slugs & USLUG_VALID):
            cta_skipped += 1
            if s != orig_s:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(s)
            continue
        if cta_blocks:
            # block already present (possibly deduped above) — never add again
            cta_skipped += 1
            if s != orig_s:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(s)
            continue
        uslug_slug, title = uslug_match(slug)
        cta = (
            '<section style="margin-top:2rem;padding:1rem 1.25rem;border:1px solid #cfd8dc;border-radius:12px;">'
            '<p style="margin:0;"><strong>Нужна помощь по теме статьи?</strong> '
            'Посмотрите услугу <a href="https://ipkorotkov.online/uslugi/%s/">%s</a> — '
            'или <a href="https://t.me/+79641519362">напишите в Telegram</a>.</p>'
            "</section>\n"
        ) % (uslug_slug, title)
        i = s.rfind("</main>")
        if i == -1:
            cta_skipped += 1
            continue
        s = s[:i] + cta + s[i:]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(s)
        cta_added += 1
print("Posts CTA services blocks added: %d (skipped: %d, deduped: %d)"
      % (cta_added, cta_skipped, cta_deduped))
print("Broken /uslugi/ links redirected: %d" % broken_fixed)

# --- sitemap_index.xml + rebuilt sitemap.xml -----------------------------
pairs = []
for name in SUB_SITEMAPS:
    if not os.path.exists(name):
        print("WARN: missing sub-sitemap %s" % name)
        continue
    with open(name, encoding="utf-8") as fh:
        txt = fh.read()
    for loc, lastmod in re.findall(
        r"<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]*)</lastmod>)?", txt
    ):
        pairs.append((loc.strip(), (lastmod or "").strip()))

union = {}
for loc, lastmod in pairs:
    if loc in union:
        if lastmod > union[loc]:
            union[loc] = lastmod
    else:
        union[loc] = lastmod

# make sure portfolio is present in page-sitemap.xml
if os.path.exists("page-sitemap.xml") and "/portfolio/" not in open("page-sitemap.xml", encoding="utf-8").read():
    ps = open("page-sitemap.xml", encoding="utf-8").read()
    ps = ps.replace("</urlset>", "\t<url><loc>%s/portfolio/</loc><lastmod>2026-12-03T04:12:00+00:00</lastmod></url>\n</urlset>" % BASE)
    open("page-sitemap.xml", "w", encoding="utf-8").write(ps)
    union[BASE + "/portfolio/"] = "2026-12-03T04:12:00+00:00"
    print("Added /portfolio/ to page-sitemap.xml")

index_xml = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(
        "\t<sitemap><loc>%s/%s</loc></sitemap>\n" % (BASE, name) for name in SUB_SITEMAPS if os.path.exists(name)
    )
    + "</sitemapindex>\n"
)
open("sitemap_index.xml", "w", encoding="utf-8").write(index_xml)
print("sitemap_index.xml written")

def order_key(loc):
    return (loc != BASE + "/", loc)

sorted_locs = sorted(union.keys(), key=order_key)
url_xml = []
for loc in sorted_locs:
    lm = union.get(loc) or "2026-12-03T04:12:00+00:00"
    url_xml.append("\t<url>\n\t\t<loc>%s</loc>\n\t\t<lastmod>%s</lastmod>\n\t\t<changefreq>weekly</changefreq>\n\t</url>\n" % (loc, lm))
sitemap_xml = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(url_xml)
    + "</urlset>\n"
)
open("sitemap.xml", "w", encoding="utf-8").write(sitemap_xml)
print("sitemap.xml rewritten: %d urls" % len(sorted_locs))

# --- download missing assets ---------------------------------------------
for url, rel in DOWNLOADS:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "mirror-fix/1.0 (+https://ipkorotkov.online)"})
        data = urllib.request.urlopen(req, timeout=60).read()
        os.makedirs(os.path.dirname(rel), exist_ok=True)
        with open(rel, "wb") as fh:
            fh.write(data)
        print("FETCHED %s (%d bytes)" % (rel, len(data)))
    except Exception as e:  # noqa: BLE001
        print("FETCH FAIL %s -> %s" % (url, e))

# --- regenerate missing WP image sizes (srcset variants) -----------------
try:
    from PIL import Image
except ImportError:
    Image = None
    for args in (["pillow"], ["--break-system-packages", "pillow"]):
        p = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet"] + args,
                           capture_output=True, text=True)
        if p.returncode == 0:
            try:
                from PIL import Image
                break
            except ImportError:
                continue
        print("PIP FAIL %s: %s" % (" ".join(args),
                                    (p.stderr or p.stdout).strip().splitlines()[:2]))
    if Image is None:
        a = subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "python3-pil"],
                           capture_output=True, text=True)
        print("APT python3-pil rc=%s" % a.returncode)
        try:
            from PIL import Image
        except ImportError:
            pass
    if Image is None:
        print("NO IMAGE TOOLKIT: PIL unavailable, convert=%s" % shutil.which("convert"))

UP_RE = re.compile(
    r"https://ipkorotkov\.online/wp-content/uploads/[^\s\"'<>\)<]+\.(?:jpe?g|png|webp|gif)",
    re.I,
)
SIZE_RE = re.compile(r"^(.+)-(\d+)x(\d+)\.(\w{3,4})$")


def _gen_image(src_p, dst_p, w, h, crop=False):
    """Resize src to (w, h); Pillow first, ImageMagick fallback."""
    if Image is not None:
        try:
            img = Image.open(src_p)
            if dst_p.lower().endswith((".jpg", ".jpeg")):
                img = img.convert("RGB")
            if crop:
                sw, sh = img.size
                tr = w / h
                if sw / sh > tr:
                    nw = int(sh * tr)
                    left = (sw - nw) // 2
                    img = img.crop((left, 0, left + nw, sh))
                else:
                    nh = int(sw / tr)
                    top = (sh - nh) // 2
                    img = img.crop((0, top, sw, top + nh))
            img = img.resize((w, h), Image.LANCZOS)
            os.makedirs(os.path.dirname(dst_p), exist_ok=True)
            if dst_p.lower().endswith((".jpg", ".jpeg")):
                img.save(dst_p, "JPEG", quality=82, optimize=True)
            elif dst_p.lower().endswith(".png"):
                img.save(dst_p, "PNG", optimize=True)
            else:
                img.save(dst_p)
            return True
        except Exception as e:  # noqa: BLE001
            print("IMG PIL FAIL %s: %s" % (dst_p, e))
    magick = shutil.which("magick") or shutil.which("convert")
    if not magick:
        return False
    os.makedirs(os.path.dirname(dst_p), exist_ok=True)
    cmd = [magick, src_p]
    if crop:
        cmd += ["-resize", "%dx%d^" % (w, h), "-gravity", "center",
                "-extent", "%dx%d" % (w, h)]
    else:
        cmd += ["-resize", "%dx%d!" % (w, h)]
    if dst_p.lower().endswith((".jpg", ".jpeg")):
        cmd += ["-quality", "82"]
    cmd += [dst_p]
    try:
        subprocess.run(cmd, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:  # noqa: BLE001
        print("IMG IM FAIL %s: %s" % (dst_p, e))
        return False


up_urls = set()
for f in html_files:
    if not os.path.isfile(f):
        continue
    with open(f, encoding="utf-8", errors="replace") as fh:
        up_urls.update(UP_RE.findall(fh.read()))


def _img_area(pth):
    if Image is None:
        return 0
    try:
        with Image.open(pth) as im:
            return im.width * im.height
    except Exception:
        return 0


gen_images = skipped_images = 0
for u in sorted(up_urls):
    path = urllib.parse.unquote(u.split("ipkorotkov.online/")[1])
    if os.path.isfile(path):
        continue
    m = SIZE_RE.match(path)
    if not m:
        print("IMG NO SOURCE %s" % path)
        skipped_images += 1
        continue
    stem, w, h, ext = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
    cands = []
    if os.path.isfile(stem + "." + ext):
        cands.append(stem + "." + ext)
    dirname = os.path.dirname(path)
    if os.path.isdir(dirname):
        prefix = os.path.basename(stem) + "-"
        for f2 in os.listdir(dirname):
            if f2.startswith(prefix) and f2.endswith("." + ext) and f2 != os.path.basename(path):
                m2 = SIZE_RE.match(f2)
                if m2 and (int(m2.group(2)), int(m2.group(3))) != (w, h):
                    cands.append(os.path.join(dirname, f2))
    if not cands:
        print("IMG NO SOURCE %s" % path)
        skipped_images += 1
        continue
    best = max(cands, key=_img_area)
    if _gen_image(best, path, w, h):
        gen_images += 1
    else:
        skipped_images += 1
print("Image sizes generated: %d (unresolved: %d)" % (gen_images, skipped_images))

# --- targeted rebuilds for originals whose source file is lost -----------
# (source path, destination path, width, height) — rebuild og:image files
# from the closest available version of the same image.
FALLBACK_REBUILDS = [
    ("wp-content/uploads/2026/11/browser_1217683-300x300.png",
     "wp-content/uploads/2026/11/browser_1217683.png", 512, 512),
    ("wp-content/uploads/2026/11/Разработка-сайтов-на-WordPress.jpg",
     "wp-content/uploads/2026/11/Иллюстрация-разработки-сайтов-и-WordPress.jpg", 1200, 675),
]
for src_p, dst_p, fw, fh_ in FALLBACK_REBUILDS:
    if os.path.isfile(dst_p) or not os.path.isfile(src_p):
        continue
    if _gen_image(src_p, dst_p, fw, fh_, crop=True):
        print("FALLBACK REBUILD %s" % dst_p)
    else:
        print("FALLBACK FAIL %s" % dst_p)

# --- publish covers and images from Yandex Disk ---------------------------
# main-repo/scripts/covers.json lists entries:
#   {"public_url": "https://yadi.sk/i/...", "target": "covers/cover.webp"}
# Each file is downloaded from the public Yandex Disk link (public API, no
# auth needed) and written into gh-pages; the commit step below picks it up.
# Adding a new image = upload it to the Disk, append one line to covers.json,
# run the "Fix static mirror (one-shot)" workflow. No manual GitHub UI work.
MANIFEST = os.path.join("main-repo", "scripts", "covers.json")
covers_done = covers_fail = 0
if os.path.isfile(MANIFEST):
    try:
        entries = json.load(open(MANIFEST, encoding="utf-8")).get("covers", [])
    except Exception as e:  # noqa: BLE001
        entries = []
        print("COVERS manifest parse fail: %s" % e)
    for entry in entries:
        url, rel = entry.get("public_url"), entry.get("target")
        if not url or not rel:
            print("COVERS bad entry: %r" % (entry,))
            continue
        try:
            api = (
                "https://cloud-api.yandex.net/v1/disk/public/resources/download"
                "?public_key=" + urllib.parse.quote(url, safe="")
            )
            req = urllib.request.Request(api, headers={"User-Agent": "mirror-fix/1.0 (+https://ipkorotkov.online)"})
            href = json.load(urllib.request.urlopen(req, timeout=60))["href"]
            req2 = urllib.request.Request(href, headers={"User-Agent": "mirror-fix/1.0 (+https://ipkorotkov.online)"})
            data = urllib.request.urlopen(req2, timeout=180).read()
            if len(data) < 100:
                raise ValueError("downloaded too small: %d bytes" % len(data))
            os.makedirs(os.path.dirname(rel) or ".", exist_ok=True)
            with open(rel, "wb") as fh:
                fh.write(data)
            covers_done += 1
            print("COVER FETCHED %s (%d bytes)" % (rel, len(data)))
        except Exception as e:  # noqa: BLE001
            covers_fail += 1
            print("COVER FETCH FAIL %s -> %s: %s" % (url, rel, e))
else:
    print("COVERS manifest not found: %s" % MANIFEST)
print("Covers published from Yandex Disk: %d (failed: %d)" % (covers_done, covers_fail))

# --- run the contact-form installer ---------------------------------------
# install_contact_form.py puts the static FormSubmit form on /contacts/
# (replacing the dead-Jetpack contacts note), links the note on other pages
# to the live form and publishes thanks.html. Kept in a separate file so
# this fixer stays focused on the mirror itself. Runs BEFORE the cleanup
# below removes the main-repo checkout it is read from.
try:
    _installer = os.path.join("main-repo", "scripts", "install_contact_form.py")
    exec(compile(open(_installer, encoding="utf-8").read(), _installer, "exec"),
         {"__name__": "__main__"})
except Exception as e:  # noqa: BLE001
    print("CONTACT FORM INSTALL FAIL: %s" % e)

# --- portfolio cards for open-source projects ------------------------------
# portfolio_cards.py adds the NetShooter (Unreal game) and Wordstat parser
# cards to the "Программы и интерфейсы" section of /portfolio/. The card
# images are published from the Yandex Disk via covers.json above, so this
# runs AFTER the covers step. Idempotent, guarded by an HTML comment marker.
try:
    _cards = os.path.join("main-repo", "scripts", "portfolio_cards.py")
    exec(compile(open(_cards, encoding="utf-8").read(), _cards, "exec"),
         {"__name__": "__main__"})
except Exception as e:  # noqa: BLE001
    print("PORTFOLIO CARDS FAIL: %s" % e)

# --- cleanup: keep main-repo checkout out of the pushed tree -------------
subprocess.run(["rm", "-rf", "main-repo"], check=False)
subprocess.run(["git", "rm", "-r", "--cached", "main-repo"], check=False,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("main-repo cleanup done")

# --- final asset audit ----------------------------------------------------
missing = set()
for f in html_files:
    if not os.path.isfile(f):
        continue
    with open(f, encoding="utf-8", errors="replace") as fh:
        s = fh.read()
    refs = re.findall(r'(?:src|href)=[\"\']([^\"\']+)[\"\']', s)
    refs += RE_CSS_URL.findall(s)
    for u in refs:
        u = urllib.parse.unquote(u)
        if not u.startswith(BASE):
            continue
        path = u[len(BASE):].split("#")[0].split("?")[0]
        if not path or path.endswith("/") or path.endswith((".html", ".htm")):
            continue
        local = path.lstrip("/")
        if not (
            os.path.isfile(local)
            or os.path.isfile(os.path.join(local, "index.html"))
        ):
            missing.add(path)

print("=== REMAINING MISSING LOCAL ASSETS (%d) ===" % len(missing))
for p in sorted(missing):
    print("  %s" % p)
print("done.")
