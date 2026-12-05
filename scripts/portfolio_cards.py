#!/usr/bin/env python3
"""Add cards for the open-source projects (NetShooter game and the Wordstat
parser) to the "Программы и интерфейсы" section of /portfolio/.

Idempotent: guarded by an HTML comment marker, repeated runs are no-ops.
Card images (cover-netshooter.webp, cover-parser-wordstat.webp) are published
from the Yandex Disk via scripts/covers.json BEFORE this step, so the final
asset audit sees them on disk.
"""
import os

MARK = "<!-- github-projects-cards -->"

CARD_NETSHOOTER = (
    '<div class="wp-block-column is-layout-flow wp-block-column-is-layout-flow">\n'
    '<figure class="wp-block-image size-large">'
    '<img loading="lazy" decoding="async" width="1280" height="768" '
    'src="https://ipkorotkov.online/wp-content/uploads/2026/12/cover-netshooter.webp" '
    'alt="NetShooter: игра на Unreal Engine" /></figure>\n'
    '<h4 class="wp-block-heading">NetShooter — игра на Unreal Engine</h4>\n'
    '<p class="wp-block-paragraph">Игровой проект на Unreal Engine: архитектура '
    'сцены, логика персонажа и стрельбы. '
    '<a href="https://github.com/Korotkow/1/tree/main/Source">Исходный код на GitHub</a>.</p>\n'
    '</div>'
)

CARD_PARSER = (
    '<div class="wp-block-column is-layout-flow wp-block-column-is-layout-flow">\n'
    '<figure class="wp-block-image size-large">'
    '<img loading="lazy" decoding="async" width="1280" height="768" '
    'src="https://ipkorotkov.online/wp-content/uploads/2026/12/cover-parser-wordstat.webp" '
    'alt="Парсер частотности поисковых запросов Wordstat" /></figure>\n'
    '<h4 class="wp-block-heading">Парсер частотности запросов</h4>\n'
    '<p class="wp-block-paragraph">Сбор частотности поисковых запросов через API: '
    'учёт лимитов, повторные попытки, выгрузка в CSV и JSON. '
    '<a href="https://github.com/Korotkow/Parser">Исходный код на GitHub</a>.</p>\n'
    '</div>'
)

BLOCK = (
    '<div class="wp-block-columns is-layout-flex '
    'wp-container-core-columns-is-layout-794e3cfa wp-block-columns-is-layout-flex">\n'
    + CARD_NETSHOOTER + "\n"
    + CARD_PARSER + "\n"
    '</div>'
)

ANCHOR = '<h2 class="wp-block-heading">Дизайн и иллюстрации</h2>'

PAGES = ("portfolio/index.html",)

for p in PAGES:
    if not os.path.isfile(p):
        print("PORTFOLIO CARDS: missing page %s" % p)
        continue
    with open(p, encoding="utf-8", errors="replace") as fh:
        html = fh.read()
    if MARK in html:
        print("PORTFOLIO CARDS: already present in %s, skip" % p)
        continue
    i = html.find(ANCHOR)
    if i < 0:
        print("PORTFOLIO CARDS: anchor not found in %s" % p)
        continue
    new = html[:i] + MARK + "\n\n" + BLOCK + "\n\n" + html[i:]
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(new)
    print("PORTFOLIO CARDS: 2 cards added to %s" % p)
print("portfolio cards done")
