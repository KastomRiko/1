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
6. Audits remaining local asset references and prints any still-missing files.
7. Cleans up the temporary main-repo checkout so it is never committed into
   gh-pages (a gitlink without .gitmodules breaks the Pages build).
"""
import glob
import os
import re
import subprocess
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
    r"<script\b[^>]*\b(?:siteleads|google-site-kit)[^>]*>.*?</script>\s*", re.I | re.S
)
RE_LINK_PLUGIN = re.compile(
    r"<link\b[^>]*\b(?:siteleads|google-site-kit)[^>]*>\s*", re.I
)
RE_STYLE_PLUGIN = re.compile(
    r"<style\b[^>]*\bsiteleads[^>]*>.*?</style>\s*", re.I | re.S
)
RE_CSS_URL = re.compile(
    r"url\(\s*[\"']?(https://ipkorotkov\.online/[^)\"']+)[\"']?\s*\)"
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

html_files = sorted(
    f for f in set(glob.glob("**/*.html", recursive=True))
    if not f.startswith("main-repo/") and os.path.isfile(f)
)

nav_stats = {}
link_removed = 0
script_removed = 0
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
    refs = re.findall(r'(?:src|href)=["\']([^"\']+)["\']', s)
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
