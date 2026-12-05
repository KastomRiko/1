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
    to the open repositories (idempotent).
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
