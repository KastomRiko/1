#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-shot reopen script for the static mirror of ipkorotkov.online (gh-pages).

Restores service sections that were closed earlier:
  * /uslugi/1s-avtomatizaciya-ucheta/          (was "на проверке")
  * /uslugi/publikaciya-prilozhenij/           (was "на проверке")
  * /uslugi/3d-modelirovanie/3d-model-po-foto/               (was "не принимается")
  * /uslugi/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/ (was "не принимается")
Removes "не принимаются" blocks from category pages, adds links to the
individual service pages, adds catalog cards 05-08 to /uslugi/ with the
full list of services inside each card, and restores the 4 missing URLs
in page-sitemap.xml.

Additionally adds cover images (og:image/twitter:image + in-body <img>)
and a contact block (phone, MAX, link to the contact form) to the four
reopened service pages.

Contact forms are NOT touched (per Konstantin, 2026-12-05).

Idempotent: every edit is applied only when the old text is still present,
so the script can run twice without breaking anything.
"""

import os
import re
import sys

BASE = "https://ipkorotkov.online/"
FAIL = []
STATS = {"replaced": 0, "deleted": 0, "inserted": 0, "skipped": 0}


def rd(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def wr(path, s):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(s)


def find_elem(s, tag, marker):
    return re.search(
        r"<%s\b[^>]*>(?:(?!</%s>).)*?%s(?:(?!</%s>).)*?</%s>"
        % (tag, tag, re.escape(marker), tag, tag),
        s,
        re.S,
    )


def replace_inner(path, s, tag, marker, new_inner):
    """Replace the inner text of an element, keeping its open tag (classes)."""
    m = find_elem(s, tag, marker)
    if not m:
        if new_inner and new_inner in s:
            STATS["skipped"] += 1
            return s
        FAIL.append("%s | %s %r not found" % (path, tag, marker[:70]))
        return s
    open_tag = m.group(0)[: m.group(0).index(">") + 1]
    new = open_tag + new_inner + "</%s>" % tag
    STATS["replaced"] += 1
    return s[: m.start()] + new + s[m.end():]


def replace_elem(path, s, tag, marker, new_elem):
    """Replace a whole element (open tag may change, e.g. p -> ul)."""
    m = find_elem(s, tag, marker)
    if not m:
        if new_elem and new_elem in s:
            STATS["skipped"] += 1
            return s
        FAIL.append("%s | %s %r not found" % (path, tag, marker[:70]))
        return s
    STATS["replaced"] += 1
    return s[: m.start()] + new_elem + s[m.end():]


def del_pair(path, s, tag, h_marker, p_marker):
    """Remove an element and the following paragraph (closed-direction block)."""
    mh = find_elem(s, tag, h_marker)
    mp = find_elem(s, "p", p_marker)
    if mh is None and mp is None:
        STATS["skipped"] += 1
        return s
    if mh is None or mp is None:
        FAIL.append("%s | pair %r / %r incomplete" % (path, h_marker[:50], p_marker[:50]))
        return s
    a, b = mh.start(), mp.end()
    STATS["deleted"] += 1
    return s[:a] + s[b:]


def link_li(path, s, marker, href, name):
    """Wrap the head of a list item in a link to the service page."""
    m = find_elem(s, "li", marker)
    if not m:
        if 'href="%s"' % href in s and name in s:
            STATS["skipped"] += 1
            return s
        FAIL.append("%s | li %r not found" % (path, marker[:70]))
        return s
    raw = m.group(0)
    op = raw[: raw.index(">") + 1]
    inner = raw[raw.index(">") + 1 : -len("</li>")]
    if 'href="%s"' % href in inner:
        STATS["skipped"] += 1
        return s
    if not inner.startswith(name):
        FAIL.append("%s | li %r text mismatch: %r" % (path, marker[:50], inner[:70]))
        return s
    new_inner = '<a href="%s">%s</a>' % (href, name) + inner[len(name):]
    STATS["replaced"] += 1
    return s[: m.start()] + op + new_inner + "</li>" + s[m.end():]


def insert_after_p(path, s, p_marker, insertion):
    """Insert html right after the paragraph containing p_marker."""
    if insertion in s:
        STATS["skipped"] += 1
        return s
    m = find_elem(s, "p", p_marker)
    if not m:
        FAIL.append("%s | p %r not found (insert)" % (path, p_marker[:60]))
        return s
    end = m.end()
    STATS["inserted"] += 1
    return s[:end] + insertion + s[end:]


def insert_before_h2(path, s, h2_marker, insertion):
    """Insert html before the <h2> containing h2_marker."""
    if insertion in s:
        STATS["skipped"] += 1
        return s
    i = s.find(h2_marker)
    if i == -1:
        FAIL.append("%s | h2 %r not found (insert)" % (path, h2_marker))
        return s
    j = s.rfind("<h2", 0, i)
    if j == -1:
        FAIL.append("%s | h2 open tag not found" % path)
        return s
    STATS["inserted"] += 1
    return s[:j] + insertion + s[j:]


# ---------------------------------------------------------------------------
# Page sitemap: restore the 4 URLs that were dropped when sections were closed
# ---------------------------------------------------------------------------

SITEMAP_PATHS = [
    "uslugi/1s-avtomatizaciya-ucheta/",
    "uslugi/publikaciya-prilozhenij/",
    "uslugi/3d-modelirovanie/3d-model-po-foto/",
    "uslugi/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/",
]


def patch_page_sitemap(path, s):
    changed = False
    for p in SITEMAP_PATHS:
        loc = BASE + p
        if "<loc>%s</loc>" % loc in s:
            STATS["skipped"] += 1
            continue
        i = s.find("</urlset>")
        if i == -1:
            FAIL.append("%s | </urlset> not found" % path)
            return s
        block = "<url><loc>%s</loc><lastmod>2026-12-05</lastmod></url>" % loc
        s = s[:i] + block + s[i:]
        changed = True
    if changed:
        STATS["inserted"] += 1
    return s


# ---------------------------------------------------------------------------
# Catalog card sample (built from the existing cards 01-04 on /uslugi/)
# ---------------------------------------------------------------------------

CARD_STYLE = (
    '<style>.kc-svc-list{margin:8px 0 0;padding-left:18px;font-size:.85em;'
    'line-height:1.5}.kc-svc-list li{margin:2px 0}</style>'
)


def card(label, href, title, desc, services):
    """Build one catalog card in the same markup as cards 01-04."""
    links = ""
    if services:
        items = []
        for item in services:
            if isinstance(item, tuple):
                items.append('<li><a href="%s">%s</a></li>' % (item[0], item[1]))
            else:
                items.append("<li>%s</li>" % item)
        links = '<ul class="kc-svc-list">%s</ul>' % "".join(items)
    return (
        '<div class="wp-block-column is-layout-flow wp-block-column-is-layout-flow">'
        '<div class="wp-block-group has-base-background-color has-background is-vertical '
        'is-content-justification-space-between is-layout-flex '
        'wp-container-core-group-is-layout-d937a0d6 wp-block-group-is-layout-flex" '
        'style="border-color:var(--wp--preset--color--accent-6);border-width:1px;'
        'border-radius:18px;padding-top:var(--wp--preset--spacing--40);'
        'padding-right:var(--wp--preset--spacing--40);'
        'padding-bottom:var(--wp--preset--spacing--40);'
        'padding-left:var(--wp--preset--spacing--40);min-height:100%%">'
        '<div class="wp-block-group has-global-padding is-layout-constrained '
        'wp-block-group-is-layout-constrained">'
        '<p class="has-accent-4-color has-text-color has-small-font-size wp-block-paragraph">%s</p>'
        '<h3 class="wp-block-heading"><a href="%s">%s</a></h3>'
        '<p class="wp-block-paragraph">%s</p>%s'
        "</div>"
        '<div class="wp-block-buttons is-content-justification-left is-layout-flex '
        'wp-container-core-buttons-is-layout-3b8eca09 wp-block-buttons-is-layout-flex">'
        '<div class="wp-block-button"><a class="wp-block-button__link has-base-color '
        'has-contrast-background-color has-text-color has-background wp-element-button" '
        'href="%s">Открыть раздел</a></div></div></div></div>'
        % (label, href, title, desc, links, href)
    )


U = "/uslugi/"

SOZDANIE_SVCS = [
    (U + "sozdanie-sajtov/sozdanie-sajtov-pod-klyuch/", "Создание сайтов и лендингов на WordPress"),
    (U + "sozdanie-sajtov/nastrojka-wordpress-na-hostinge/", "Установка и настройка WordPress на хостинге"),
    (U + "sozdanie-sajtov/nastrojka-domena-dns-ssl/", "Настройка домена, DNS и SSL-сертификата"),
    (U + "sozdanie-sajtov/nastrojka-bazy-dannyh-wordpress/", "Настройка подключения WordPress к базе данных"),
    (U + "sozdanie-sajtov/dorabotki-i-lechenie-wordpress/", "Доработка WordPress и исправление ошибок"),
    (U + "sozdanie-sajtov/dorabotka-temy-wordpress-dizajn/", "Доработка темы WordPress под дизайн сайта"),
    (U + "sozdanie-sajtov/adaptaciya-wordpress-dlya-mobilnyh/", "Адаптация сайта WordPress для мобильных устройств"),
    (U + "sozdanie-sajtov/uskorenie-wordpress/", "Ускорение сайта WordPress и оптимизация загрузки"),
    (U + "sozdanie-sajtov/tehnicheskaya-seo-nastrojka/", "Техническая SEO-настройка сайта"),
]

PROG_SVCS = [
    (U + "programmirovanie-avtomatizaciya/avtomatizaciya-na-python/", "Автоматизация задач на Python для бизнеса"),
    (U + "programmirovanie-avtomatizaciya/razrabotka-nastolnoj-programmy-python/", "Разработка небольшой настольной программы на Python"),
    (U + "programmirovanie-avtomatizaciya/ispravlenie-oshibok-python-programmy/", "Исправление и доработка небольших Python-скриптов"),
    (U + "programmirovanie-avtomatizaciya/avtomatizaciya-google-tablic/", "Автоматизация Google Таблиц для бизнеса"),
]

PARSING_SVCS = [
    (U + "parsing-obrabotka-dannyh/razrabotka-parsera-saytov/", "Разработка парсера сайтов и каталогов под задачу"),
    (U + "parsing-obrabotka-dannyh/parser-cen/", "Парсер цен"),
    (U + "parsing-obrabotka-dannyh/avtomatizaciya-excel-csv/", "Обработка Excel и CSV: очистка и сверка таблиц"),
    (U + "parsing-obrabotka-dannyh/konvertaciya-csv-xml-json-python/", "Конвертация CSV XML JSON на Python"),
]

D3_SVCS = [
    (U + "3d-modelirovanie/3d-model-po-chertezhu/", "3D-модель по чертежу"),
    (U + "3d-modelirovanie/3d-model-po-eskizu/", "3D-модель по эскизу и размерам в КОМПАС-3D"),
    (U + "3d-modelirovanie/3d-model-po-foto/", "3D-модель детали по фотографии"),
    (U + "3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/", "Доработка и исправление 3D-модели"),
]

NEW_CARDS = CARD_STYLE + (
    '<div class="wp-block-columns alignwide is-layout-flex '
    'wp-container-core-columns-is-layout-fdf5a56d wp-block-columns-is-layout-flex">'
    + card("05 · 1С И УЧЁТ", U + "1s-avtomatizaciya-ucheta/", "Услуги по 1С",
           "Интеграция 1С с сайтом и WooCommerce, обмены с Excel и PostgreSQL, резервное копирование и удалённый доступ, работа с SQL Server.",
           ["Интеграция 1С с сайтом и WooCommerce", "Обмен 1С с Excel",
            "Обмен 1С с PostgreSQL", "Резервное копирование 1С и удалённый доступ",
            "SQL Server для 1С"])
    + card("06 · ПРИЛОЖЕНИЯ", U + "publikaciya-prilozhenij/", "Публикация приложений",
           "Подготовка и публикация приложений в Google Play и RuStore: сборка и подпись, карточка приложения, декларации и прохождение модерации.",
           ["Сборка и подпись приложения", "Карточка приложения",
            "Декларации и модерация"])
    + card("07 · СЕРВЕРЫ И VPS", U + "servery-vps-vpn/", "Серверы, VPS и VPN",
           "Удалённая серверная инфраструктура: обслуживание Windows- и Linux-серверов, выбор VPS для VPN, базовая настройка и диагностика в пределах согласованного доступа.",
           [("/obsluzhivanie-windows-linux-serverov/", "Обслуживание серверов Windows и Linux"),
            ("/kak-vybrat-vps-dlya-vpn/", "Как выбрать VPS для VPN")])
    + card("08 · МЕССЕНДЖЕРЫ", U + "korporativnye-messendzhery/", "Корпоративные мессенджеры",
           "Создание корпоративного мессенджера для команды: обмен сообщениями и файлами, уведомления и базовая настройка окружения.",
           [(U + "korporativnye-messendzhery/sozdanie-korporativnogo-messendzhera/", "Создание корпоративного мессенджера")])
    + "</div>"
)


def patch_uslugi_index(path, s):
    # 1) card 04 description: drop the closed-services sentence
    s = replace_inner(
        path, s, "p",
        "Моделирование деталей по техническим чертежам и размерным эскизам.",
        "Моделирование деталей по техническим чертежам, эскизам и фотографиям; доработка существующих CAD-моделей и пересохранение в нужный формат.",
    )
    # 2) service lists inside cards 01-04
    s = insert_after_p(path, s,
        "Разработка сайтов и лендингов, установка и настройка WordPress",
        '<ul class="kc-svc-list">%s</ul>' % "".join('<li><a href="%s">%s</a></li>' % (a, b) for a, b in SOZDANIE_SVCS))
    s = insert_after_p(path, s,
        "Небольшие программы и скрипты на Python",
        '<ul class="kc-svc-list">%s</ul>' % "".join('<li><a href="%s">%s</a></li>' % (a, b) for a, b in PROG_SVCS))
    s = insert_after_p(path, s,
        "Разовые парсеры для выбранных источников при допустимом способе доступа",
        '<ul class="kc-svc-list">%s</ul>' % "".join('<li><a href="%s">%s</a></li>' % (a, b) for a, b in PARSING_SVCS))
    s = insert_after_p(path, s,
        "Моделирование деталей по техническим чертежам",
        '<ul class="kc-svc-list">%s</ul>' % "".join('<li><a href="%s">%s</a></li>' % (a, b) for a, b in D3_SVCS))
    # 3) cards 05-08 before "Как выбрать подходящую задачу"
    s = insert_before_h2(path, s, "Как выбрать подходящую задачу", NEW_CARDS)
    # 4) soften the closing sentence of "Как выбрать подходящую задачу"
    s = replace_inner(path, s, "p",
        "Опишите, что требуется получить, какие исходные материалы уже есть",
        "Опишите, что требуется получить, какие исходные материалы уже есть и где возникает проблема. Задача обсуждается до начала работ: важны входные данные, ожидаемый результат и ограничения. <a href=\"/contacts/#order-form\">Оставить заявку и обсудить задачу</a>.")
    return s


def seo_fix(path, s, pairs):
    """Plain string replacements for SEO metadata (title, og:*, canonical)."""
    for old, new in pairs:
        if old in s:
            s = s.replace(old, new)
            STATS["replaced"] += 1
        elif new in s:
            STATS["skipped"] += 1
        else:
            FAIL.append("%s | seo %r not found" % (path, old[:70]))
    return s


# ---------------------------------------------------------------------------
# Category pages: drop closed-direction blocks, link the service lists
# ---------------------------------------------------------------------------

def patch_cat_sozdanie(path, s):
    s = del_pair(path, s, "h2", "Направления, которые пока не принимаются",
                 "Полноценный интернет-магазин с оплатой и доставкой")
    for marker, slug in [
        ("Создание сайта или лендинга на WordPress", "sozdanie-sajtov-pod-klyuch"),
        ("Установка WordPress на хостинге", "nastrojka-wordpress-na-hostinge"),
        ("Настройка домена, DNS и HTTPS", "nastrojka-domena-dns-ssl"),
        ("Диагностика и исправление ошибок WordPress", "dorabotki-i-lechenie-wordpress"),
        ("Точечная доработка темы и шаблонов", "dorabotka-temy-wordpress-dizajn"),
        ("Исправление мобильного отображения", "adaptaciya-wordpress-dlya-mobilnyh"),
        ("Диагностика и базовая оптимизация загрузка", "uskorenie-wordpress"),
        ("Проверка подключения WordPress к MySQL/MariaDB", "nastrojka-bazy-dannyh-wordpress"),
        ("Базовая техническая SEO-подготовка", "tehnicheskaya-seo-nastrojka"),
    ]:
        s = link_li(path, s, marker, U + "sozdanie-sajtov/" + slug + "/", marker)
    return s


def patch_cat_prog(path, s):
    s = del_pair(path, s, "h2", "Направления на практической проверке",
                 "Разработка Telegram-ботов, запуск задач Cron")
    return s


def patch_cat_parsing(path, s):
    s = replace_inner(path, s, "h2", "Направления, которые сейчас не принимаются", "Направления")
    items = "".join(
        '<li><a href="%s">%s</a></li>' % (a, b) for a, b in PARSING_SVCS
    )
    s = replace_elem(path, s, "p", "Массовая выгрузка справочника 2ГИС",
                     '<ul class="wp-block-list">%s</ul>' % items)
    return s


# ---------------------------------------------------------------------------
# Reopened pages
# ---------------------------------------------------------------------------

def patch_1s(path, s):
    s = seo_fix(path, s, [
        ("Услуги по 1С — раздел на проверке", "Услуги по 1С"),
        ("Направления по 1С пока не принимаются к заказу. Требуется практическая проверка конфигурации, обмена данными, резервирования и восстановления.",
         "Автоматизация учёта в 1С: интеграция с сайтом и WooCommerce, обмены с Excel и PostgreSQL, резервное копирование и удалённый доступ, работа с SQL Server."),
        ("/uslugi/1s-avtomatizaciya-ucheta/1s-avtomatizaciya-ucheta/", "/uslugi/1s-avtomatizaciya-ucheta/"),
    ])
    s = replace_inner(path, s, "h1", "Услуги по 1С — раздел на проверке", "Услуги по 1С")
    s = replace_elem(path, s, "p",
        "Статус раздела: услуги по настройке и интеграции 1С",
        "<p>Автоматизация учёта в 1С: интеграция с сайтом и WooCommerce, обмены с Excel и PostgreSQL, резервное копирование и удалённый доступ, работа с SQL Server. Задача начинается с проверки вашей конфигурации и доступного сценария обмена; результат сверяется на копии данных.</p>")
    s = replace_inner(path, s, "h2", "Какие направления требуют практической проверки", "Направления")
    s = replace_inner(path, s, "h2", "Условия возможного возобновления", "Как передать задачу")
    s = replace_elem(path, s, "p", "До возвращения любого направления",
        "<p>Укажите используемую конфигурацию 1С и её версию, опишите задачу и приложите обезличенный пример данных. Для обменов с сайтом или внешней системой согласуем механизм интеграции и порядок сверки. Проверки выполняются на копии базы, а не на рабочих данных. Не передавайте пароли и ключи в открытых сообщениях.</p>")
    s = replace_inner(path, s, "p", "Для других подтверждённых задач используйте",
        "Для других задач доступен <a href=\"/uslugi/\">общий каталог IT-услуг</a>.")
    return s


def patch_publ(path, s):
    s = seo_fix(path, s, [
        ("Публикация приложений Google Play и RuStore — на проверке", "Публикация приложений Google Play и RuStore"),
        ("Публикация приложений в Google Play и RuStore пока не принимается: требуется подтверждённый практический процесс, актуальная проверка требований площадок и тестовый релиз.",
         "Подготовка и публикация приложений в Google Play и RuStore: сборка и подпись, карточка приложения, декларации и прохождение модерации."),
        ("/uslugi/publikaciya-prilozhenij/publikaciya-prilozhenij/", "/uslugi/publikaciya-prilozhenij/"),
    ])
    s = replace_inner(path, s, "h1",
        "Публикация приложений Google Play и RuStore — на проверке",
        "Публикация приложений Google Play и RuStore")
    s = replace_elem(path, s, "p", "Статус: направление пока не принимается к заказу",
        "<p>Подготовка и публикация приложений в Google Play и RuStore: сборка и подпись, карточка приложения, декларации и прохождение модерации.</p>")
    s = replace_inner(path, s, "h2", "Что требуется проверить", "Что входит в работу")
    s = replace_elem(path, s, "p", "До возобновления нужно проверить на тестовом приложении",
        "<p>Подготавливаю приложение к публикации: проверяю сборку и подпись, оформляю карточку и декларации по требованиям площадки, прохожу модерацию и разбираю замечания рецензентов. Сроки зависят от площадки и состояния аккаунта разработчика — они обсуждаются до старта.</p>")
    s = replace_inner(path, s, "h2", "Почему услуга пока закрыта", "Как проходит работа")
    s = replace_elem(path, s, "p", "Процесс публикации зависит от требований конкретной площадки",
        "<p>Сначала обсуждаем приложение: назначение, требуемые разрешения и целевую площадку — Google Play или RuStore. Затем подготовка материалов, загрузка сборки, оформление карточки и публикация. После релиза помогаю с обновлениями версий и устранением замечаний модерации.</p>")
    s = replace_elem(path, s, "p", "До завершения проверки эта страница",
        "<p>Заявку на публикацию можно отправить через <a href=\"/contacts/#order-form\">форму на странице контактов</a>: соберу список требуемых материалов — аккаунт разработчика, сборку приложения и материалы карточки.</p>")
    return s


def patch_foto(path, s):
    s = seo_fix(path, s, [
        ("3D-модель детали по фотографии — услуга пока не принимается", "3D-модель детали по фотографии"),
        ("Моделирование по фотографии пока не предлагается. Почему для достоверной геометрии нужны чертёж, размерный эскиз и дополнительные измерения.",
         "Моделирование детали по фотографиям: черновая геометрия по видам и габаритам с уточнением размеров. Для точной модели нужны подтверждённые измерения или чертёж."),
        ("/uslugi/3d-modelirovanie/3d-model-po-foto/3d-modelirovanie/3d-model-po-foto/", "/uslugi/3d-modelirovanie/3d-model-po-foto/"),
    ])
    s = replace_inner(path, s, "h1",
        "3D-модель детали по фотографии — услуга пока не принимается",
        "3D-модель детали по фотографии")
    s = replace_elem(path, s, "p", "Статус: моделирование только по фотографии",
        "<p>Моделирование детали по фотографиям: черновая геометрия по видам и габаритам с последующим уточнением размеров. Фотография задаёт пропорции, а не допуски — для точной модели нужны подтверждённые измерения или чертёж.</p>")
    s = replace_inner(path, s, "h2",
        "Что можно заказать вместо моделирования по фотографии", "Если есть чертёж или эскиз")
    s = replace_elem(path, s, "p", "Если есть полноценный технический чертёж",
        "<p>Если есть полноценный технический чертёж, доступно <a href=\"%s\">моделирование детали по чертежу</a>. Если чертежа нет, но есть эскиз с основными размерами — <a href=\"%s\">моделирование по эскизу и размерам</a>. В обоих случаях исходные данные проверяются до начала построения.</p>" % (U + "3d-modelirovanie/3d-model-po-chertezhu/", U + "3d-modelirovanie/3d-model-po-eskizu/"))
    s = replace_inner(path, s, "h3",
        "Принимаются ли сейчас заказы на моделирование по фото?", "Какая точность получается по фотографии?")
    s = replace_elem(path, s, "p", "Нет. Эта услуга остаётся на проверке",
        "<p>По фотографии восстанавливаются пропорции и видимые поверхности. Точные размеры и скрытая геометрия подтверждаются измерениями заказчика или чертежом — без них модель годится как черновая, а не как основа для изготовления.</p>")
    s = replace_inner(path, s, "h2", "Обсудить чертёж или размерный эскиз", "Обсудить задачу по фотографии")
    s = replace_elem(path, s, "p", "Если у вас есть чертёж или эскиз с размерами",
        "<p>Опишите деталь, приложите фотографии и известные размеры. Если есть чертёж или эскиз — приложите их тоже: это ускорит согласование. Заявку можно отправить через <a href=\"/contacts/#order-form\">форму на странице контактов</a>.</p>")
    return s


def patch_dorab3d(path, s):
    s = seo_fix(path, s, [
        ("Доработка и исправление 3D-модели — услуга пока не принимается", "Доработка и исправление 3D-модели"),
        ("Редактирование сторонних CAD-моделей пока не предлагается: совместимость форматов и восстановление повреждённой геометрии требуют практической проверки.",
         "Редактирование существующих CAD-моделей: правка геометрии и размеров, исправление повреждённых элементов, пересохранение в нужный формат."),
        ("/uslugi/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/", "/uslugi/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/"),
    ])
    s = replace_inner(path, s, "h1",
        "Доработка и исправление 3D-модели — услуга пока не принимается",
        "Доработка и исправление 3D-модели")
    s = replace_elem(path, s, "p", "Статус: доработка сторонних CAD-моделей",
        "<p>Редактирование существующих CAD-моделей: правка геометрии и размеров, исправление повреждённых элементов, пересохранение в нужный формат. Объём правок оценивается по исходному файлу — история построения и совместимость проверяются до начала работы.</p>")
    s = replace_inner(path, s, "h2",
        "Какие сведения потребуются для будущей оценки", "Какие сведения подготовить к заявке")
    s = replace_elem(path, s, "p",
        "Сейчас восстановление и редактирование сторонних CAD-файлов не принимается к заказу",
        "<p>Да: опишите, что нужно исправить, и приложите файл. Сначала проверяется формат и состояние геометрии, затем согласовывается объём правок и порядок передачи результата.</p>")
    s = replace_inner(path, s, "h2", "Обсудить задачу по чертежу", "Обсудить задачу по модели")
    s = replace_elem(path, s, "p", "Если исходной задачей является построение новой модели",
        "<p>Опишите, что нужно исправить в модели, приложите исходный файл и ожидаемый результат. Заявку можно отправить через <a href=\"/contacts/#order-form\">форму на странице контактов</a>.</p>")
    return s


# ---------------------------------------------------------------------------
# Cover images + contact block on the reopened pages (added 2026-12-05)
# ---------------------------------------------------------------------------

COVER_JOBS = [
    ("uslugi/1s-avtomatizaciya-ucheta/index.html",
     "/wp-content/uploads/2026/12/cover-1c-uchet.webp",
     "Автоматизация учёта в 1С"),
    ("uslugi/publikaciya-prilozhenij/index.html",
     "/wp-content/uploads/2026/12/cover-publikaciya-apps.webp",
     "Публикация приложений Google Play и RuStore"),
    ("uslugi/3d-modelirovanie/3d-model-po-foto/index.html",
     "/wp-content/uploads/2026/12/cover-3d-model-po-foto.webp",
     "3D-модель детали по фотографии"),
    ("uslugi/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/index.html",
     "/wp-content/uploads/2026/12/cover-dorabotka-3d-modeli.webp",
     "Доработка и исправление 3D-модели"),
]

CONTACT_BLOCK = (
    '<div class="kc-contact" style="border:1px solid var(--wp--preset--color--accent-6,#d0d4dc);'
    'border-radius:18px;padding:24px 28px;margin:2rem 0">'
    '<h2 class="wp-block-heading">Связаться</h2>'
    '<ul class="wp-block-list">'
    '<li>Телефон: <a href="tel:+79641519362">+7 964 151-93-62</a></li>'
    '<li>Мессенджер MAX: <a href="https://max.ru/u/f9LHodD0cOLDCVk4BwdKehW1RsW5hzz6v6N22YWoCYZJZyfWY8FRM7XEB7U" target="_blank" rel="noopener noreferrer">написать в MAX</a></li>'
    '<li>Отправить заявку: <a href="/contacts/">форма на странице контактов</a></li>'
    '</ul></div>'
)


def _meta_set(s, attr_name, value):
    """Replace the content of a single <meta> tag (property or name)."""
    for attr in ("property", "name"):
        marker = '%s="%s"' % (attr, attr_name)
        idx = s.find(marker)
        if idx == -1:
            continue
        ci = s.find('content="', idx + len(marker))
        if ci == -1:
            continue
        start = ci + len('content="')
        end = s.find('"', start)
        if end == -1:
            continue
        return s[:start] + value + s[end:]
    return None


def patch_cover_contacts(path, s, img_url, alt):
    """Cover image after H1 (+ SEO meta) and a contact block before </main>."""
    if img_url not in s:
        m = re.search(r"<h1\b[^>]*>.*?</h1>", s, re.S)
        if not m:
            FAIL.append("%s | h1 not found (cover)" % path)
        else:
            img = ('<img src="%s" alt="%s" width="1200" height="720" '
                   'style="width:100%%;height:auto;border-radius:16px;margin:0 0 1.5rem" '
                   'loading="lazy">' % (img_url, alt))
            s = s[: m.end()] + img + s[m.end():]
            STATS["inserted"] += 1
    else:
        STATS["skipped"] += 1
    for attr_name in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image"):
        new = _meta_set(s, attr_name, img_url)
        if new is not None:
            s = new
            STATS["replaced"] += 1
        else:
            STATS["skipped"] += 1
    if CONTACT_BLOCK not in s:
        i = s.rfind("</main>")
        if i == -1:
            FAIL.append("%s | </main> not found (contact)" % path)
            return s
        s = s[:i] + CONTACT_BLOCK + s[i:]
        STATS["inserted"] += 1
    else:
        STATS["skipped"] += 1
    return s


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

JOBS = [
    ("uslugi/index.html", patch_uslugi_index),
    ("uslugi/1s-avtomatizaciya-ucheta/index.html", patch_1s),
    ("uslugi/publikaciya-prilozhenij/index.html", patch_publ),
    ("uslugi/3d-modelirovanie/3d-model-po-foto/index.html", patch_foto),
    ("uslugi/3d-modelirovanie/dorabotka-ispravlenie-3d-modeli/index.html", patch_dorab3d),
    ("uslugi/sozdanie-sajtov/index.html", patch_cat_sozdanie),
    ("uslugi/programmirovanie-avtomatizaciya/index.html", patch_cat_prog),
    ("uslugi/parsing-obrabotka-dannyh/index.html", patch_cat_parsing),
    ("page-sitemap.xml", patch_page_sitemap),
]


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    for rel, fn in JOBS:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            FAIL.append("missing file: %s" % path)
            continue
        s = rd(path)
        orig = s
        s = fn(path, s)
        if s != orig:
            wr(path, s)
            print("patched: %s" % rel)
        else:
            print("no change: %s" % rel)
    for rel, img, alt in COVER_JOBS:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            FAIL.append("missing file: %s" % path)
            continue
        s = rd(path)
        orig = s
        s = patch_cover_contacts(path, s, img, alt)
        if s != orig:
            wr(path, s)
            print("patched: %s" % rel)
        else:
            print("no change: %s" % rel)
    print()
    print("stats: %s" % STATS)
    if FAIL:
        print()
        print("FAILURES (%d):" % len(FAIL))
        for f in FAIL:
            print("  " + f)
        sys.exit(1)
    print("done, no failures")


if __name__ == "__main__":
    main()
