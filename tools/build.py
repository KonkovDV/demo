"""Сборка сайта-портфеля «Код будущего».

    python3 tools/build.py                  # собрать сайт в docs/
    python3 tools/build.py --check <клоны>  # и сверить ссылки на файлы репозиториев
    node tools/shots.js                     # пересобрать PDF презентации и обложки ссылок

Тексты лежат в content.py, projects_a.py, projects_b.py и deep.py, метрики
репозиториев — в data/repos.json (их пересчитывает tools/metrics.py),
иллюстрации из макета Figma — в art/ (их встраивает tools/ill.py).
Результат — статический сайт в docs/, его публикует GitHub Pages.
"""
import hashlib
import json
import re
import subprocess
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import deep  # noqa: E402
import ill  # noqa: E402
from content import (AS_OF, AS_OF_ISO, FORKS_AS_OF, BASE_PATH, BRAND, CONTACT, FORK_GROUPS,  # noqa: E402
                     FORK_NOTE, OWNER, SITE_REPO, SITE_URL, TEAM, VERTICALS, gh)
from cards import CARD_DEEP, CARD_FIG, CARD_FLOW, CARD_TEXT, FLOW_LABELS  # noqa: E402
import deck  # noqa: E402
from projects_a import PROJECTS_A  # noqa: E402
from projects_b import PROJECTS_B  # noqa: E402
from typo import MONTHS_G, NB, dfmt, esc, num, plural, ty  # noqa: E402

DOCS = ROOT / 'docs'
PROJECTS = PROJECTS_A + PROJECTS_B
BY_SLUG = {p['slug']: p for p in PROJECTS}
VERT = {v[0]: v for v in VERTICALS}
REPOS = json.loads((ROOT / 'data' / 'repos.json').read_text(encoding='utf-8'))


# ---------------------------------------------------------------- метрики
def period(m):
    if not m or not m.get('first'):
        return '—'
    if m['first'] == m['last']:
        return dfmt(m['first'])
    return f'{dfmt(m["first"], year=False)} — {dfmt(m["last"])}'


def ndays(m):
    return (date.fromisoformat(m['last']) - date.fromisoformat(m['first'])).days + 1


def metrics(p):
    if p.get('private'):
        return None
    return REPOS.get(p['repo'])


PUBLIC = [p for p in PROJECTS if not p.get('private')]
AGG = {
    'repos': len(PROJECTS),
    'public': len(PUBLIC),
    'commits': sum(REPOS[p['repo']]['commits'] for p in PUBLIC),
    'loc': sum(REPOS[p['repo']]['loc_total'] for p in PUBLIC),
    'tests': sum(REPOS[p['repo']]['tests'] for p in PUBLIC),
    'days': len(set().union(*[REPOS[p['repo']]['days'].keys() for p in PUBLIC])),
    'first': min(REPOS[p['repo']]['first'] for p in PUBLIC),
    'last': max(REPOS[p['repo']]['last'] for p in PUBLIC),
    'verticals': len([v for v in VERTICALS if v[0] != 'other']),
}
N_DEV = f"{AGG['repos']} {plural(AGG['repos'], 'разработка', 'разработки', 'разработок')}"


def tya(s):
    """Текст заголовка: слова между звёздочками набираются акцентным курсивом."""
    return re.sub(r'\*(.+?)\*', r'<em class="acc">\1</em>', ty(s))


def sec_head(label, title, text='', extra=''):
    """Шапка раздела: надзаголовок с линией, заголовок с акцентом, пояснение."""
    p = f'<p>{ty(text)}</p>' if text else ''
    return f'<div class="section-head"><p class="eyebrow">{ty(label)}</p><h2>{tya(title)}</h2>{p}{extra}</div>'


def approx_mln(n):
    return (f'{n / 1e6:.2f}'.replace('.', ','), 'млн')


def approx_k(n):
    return (f'{n / 1e3:.1f}'.replace('.', ','), 'тыс.')


# ---------------------------------------------------------------- размеры картинок
def img_size(path):
    """Ширина и высота WebP или SVG, чтобы страница не прыгала при загрузке."""
    data = path.read_bytes()
    if path.suffix == '.svg':
        head = data[:600].decode('utf-8', 'replace')
        w = re.search(r'\swidth="(\d+)"', head)
        h = re.search(r'\sheight="(\d+)"', head)
        if w and h:
            return int(w.group(1)), int(h.group(1))
        vb = re.search(r'viewBox="[\d.]+ [\d.]+ ([\d.]+) ([\d.]+)"', head)
        return round(float(vb.group(1))), round(float(vb.group(2)))
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise ValueError(f'не WebP: {path}')
    kind = data[12:16]
    if kind == b'VP8X':
        return 1 + int.from_bytes(data[24:27], 'little'), 1 + int.from_bytes(data[27:30], 'little')
    if kind == b'VP8 ':
        return (int.from_bytes(data[26:28], 'little') & 0x3fff,
                int.from_bytes(data[28:30], 'little') & 0x3fff)
    if kind == b'VP8L':
        b = data[21:25]
        return (1 + (((b[1] & 0x3F) << 8) | b[0]),
                1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6)))
    raise ValueError(f'неизвестный WebP: {path}')


# ---------------------------------------------------------------- каркас страницы
# Обложки для ссылок: картинка в docs/assets и её описание.
OG_MAIN = ('og.jpg', f'{BRAND}: проверяемый ИИ для стройки, банков и промышленности')
OG_PAGES = {
    'aerobim': ('og-aerobim.jpg', 'AeroBIM: модель и чертёж КЖ-12 расходятся в защитном слое, 30 и 40 мм'),
    'openrebar': ('og-openrebar.jpg', 'OpenRebar: изометрия плиты с раскладкой 26 стержней'),
}
OG_DECK = ('og-presentation.jpg', f'{BRAND}: презентация для инвесторов. Проверяемый ИИ для стройки, банков и промышленности')

# Готовый PDF презентации и обложки ссылок снимает tools/shots.js (Node.js и Playwright).
# В data/shots.json записаны отпечатки слайдов и страниц, с которых они сняты: если те
# поменялись, а снимки нет, сборка остановится и попросит их пересобрать.
PDF_FILE = 'kod-budushchego.pdf'
PDF_NAME = f'{BRAND} — презентация для инвесторов.pdf'
SHOTS = ROOT / 'data' / 'shots.json'
DECK_FP = {}

# Картинки-метафоры сгенерированы в Figma и подготовлены скриптом tools/art.py.
# У главной для светлой темы свой вариант <имя>-light.avif: тёмные линии на бумаге.
ART_DIR = DOCS / 'assets' / 'art'
DECK_ART = {'problem': 'hourglass', 'approach': 'scales', 'banks': 'key', 'planning': 'orbit',
            'effect': 'ripple', 'why-now': 'dawn', 'market': 'compass', 'traction': 'stars',
            'portfolio': 'cells', 'pilots': 'sprout', 'team': 'tools', 'contact': 'bridge'}
HOME_ART = {'effects': 'ripple', 'thesis': 'dawn', 'traction': 'stars', 'method': 'scales',
            'portfolio': 'cells', 'pilots': 'sprout', 'team': 'tools', 'contact': 'bridge'}


def avif_size(path):
    """Ширина и высота картинки AVIF из её заголовка (блок ispe)."""
    b = path.read_bytes()
    i = b.find(b'ispe')
    if i < 0:
        raise SystemExit(f'{path.relative_to(DOCS)}: нет размеров в заголовке AVIF, пересоздайте файл')
    return int.from_bytes(b[i + 8:i + 12], 'big'), int.from_bytes(b[i + 12:i + 16], 'big')


def art_size(name):
    return avif_size(ART_DIR / f'{name}.avif')


def art(name, cls, light=False, pre=''):
    """Картинка-украшение: пустой alt, ленивая загрузка. Из пары для двух тем
    браузер скачивает только видимую: скрытая через display: none не грузится."""
    w, h = art_size(name)

    def img(f, c):
        return (f'<img class="{c}" src="{pre}assets/art/{f}.avif" alt="" width="{w}" height="{h}" '
                'loading="lazy" decoding="async">')
    if not light:
        return img(name, cls)
    return img(name, f'{cls} art-d') + img(f'{name}-light', f'{cls} art-l')


def head_art(name, pre=''):
    """Метафора в шапке страницы: справа от заголовка, на телефоне — значок у названия."""
    return f'<div class="p-art" aria-hidden="true">{art(name, "p-img", light=True, pre=pre)}</div>'


TEAM_DIR = DOCS / 'assets' / 'team'


def team_ava(t, pre=''):
    """Портрет участника: фото из assets/team, пока его нет — знак в стиле сайта.
    Знак стоит в тёмном круге в обеих темах, поэтому светлого варианта у него нет."""
    for ext in ('avif', 'webp'):
        f = TEAM_DIR / f'{t["key"]}.{ext}'
        if f.exists():
            w, h = avif_size(f) if ext == 'avif' else img_size(f)
            return (f'<img class="ava-photo" src="{pre}assets/team/{f.name}" alt="" width="{w}" height="{h}" '
                    'loading="lazy" decoding="async">')
    return art(f'team-{t["key"]}', 'ava-art', pre=pre)


HEADER_LINKS = [('effects', 'Эффект'), ('construction', 'Стройка'), ('portfolio', 'Портфель'),
                ('cards.html', 'Карточки'), ('pilots', 'Пилоты'), ('team', 'Команда'), ('contact', 'Контакты'),
                ('presentation.html', 'Презентация')]


def page(*, path, title, desc, body, depth, head_extra='', og=None):
    pre = '../' * depth
    og_img, og_alt = og or OG_MAIN
    home = f'{pre}index.html' if depth or path not in ('', '404.html') else ''
    url = SITE_URL + path

    def nav_link(a, t):
        if a.endswith('.html'):
            cur = ' aria-current="page"' if path == a else ''
            cta = ' class="nav-cta"' if a == 'presentation.html' else ''
            return f'<a href="{pre}{a}"{cta}{cur}>{t}</a>'
        return f'<a href="{home}#{a}">{t}</a>'
    nav = ' '.join(nav_link(a, t) for a, t in HEADER_LINKS)
    foot = ty(f'Данные на {AS_OF} года. Коммиты, строки кода и автотесты посчитаны по репозиториям, '
              'цифры о продуктах взяты из их документации, рядом с каждой стоит ссылка на источник.')
    # Шрифты первого экрана грузятся сразу, без мигания запасного шрифта.
    # Курсив Playfair нужен только страницам с акцентами в заголовках.
    fonts = ['manrope-cyr', 'manrope-lat'] + (['playfair-i-cyr'] if 'class="acc"' in body else [])
    preload = ''.join(f'<link rel="preload" href="{pre}assets/fonts/{f}.woff2" as="font" '
                      'type="font/woff2" crossorigin>\n' for f in fonts)
    return f'''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="ru_RU">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE_URL}assets/{og_img}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(og_alt)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#fcefe7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#1c1512" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{pre}assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{pre}assets/apple-touch-icon.png">
{preload}<link rel="stylesheet" href="{pre}assets/fonts.css">
<link rel="stylesheet" href="{pre}assets/site.css">
<script>try{{var t=localStorage.getItem('theme');if(t==='dark'||t==='light')document.documentElement.dataset.theme=t}}catch(e){{}}</script>{head_extra}
</head>
<body>
<a class="skip" href="#main">К содержанию</a>
<header class="top"><div class="wrap top-in">
<a class="brand" href="{pre}index.html"><b>{BRAND}</b><span> · портфель разработок</span></a>
<nav aria-label="Разделы">{nav}</nav>
<button class="theme" type="button" data-theme-toggle>Тема</button>
</div></header>
<main id="main">
{body}
</main>
<footer><div class="wrap">
<p class="foot-brand"><b>{BRAND}</b> · портфель разработок</p>
<p>{foot}</p>
<p><a href="{pre}projects/forks.html">Форки чужих проектов</a> · <a href="https://github.com/{OWNER}">GitHub {OWNER}</a> · <a href="https://github.com/{OWNER}/{SITE_REPO}">Исходники сайта</a></p>
</div></footer>
<script src="{pre}assets/site.js" defer></script>
</body>
</html>
'''


# ---------------------------------------------------------------- куски
def fig_list(figs, cls='figs'):
    out = [f'<ul class="{cls}">']
    for v, label, src in figs:
        s = f' <a class="fig-s" href="{esc(src)}">источник</a>' if src else ''
        val = (f'{ty(v[0])}<small>{ty(v[1])}</small>' if isinstance(v, tuple) else ty(v))
        plain = (v[0] + v[1]) if isinstance(v, tuple) else str(v)
        wide = ' class="wide"' if len(plain) > 9 else ''
        out.append(f'<li{wide}><span class="fig-v">{val}</span><span class="fig-l">{ty(label)}</span>{s}</li>')
    out.append('</ul>')
    return '\n'.join(out)


def href_to(slug, depth):
    return f'projects/{slug}.html' if depth == 0 else f'{slug}.html'


def card(p, depth):
    """Плитка портфеля на главной: цвет и значок отрасли, эффект, стадия и ссылка на карточку со схемой."""
    eff = p['effect'][0][0] if p.get('effect') else ''
    eff_html = f'<p class="eff">{ty(eff)}</p>' if eff else ''
    pre = '../' * depth
    return (f'<article class="card" data-v="{p["vertical"]}">'
            f'<p class="card-top"><span class="cx-ico" aria-hidden="true">{ill.icon("v-" + p["vertical"])}</span>'
            f'<span>{ty(p["stage"])}</span></p>'
            f'<h3><a href="{href_to(p["slug"], depth)}">{ty(p["name"])}</a></h3>'
            f'{eff_html}<p>{ty(p["card"])}</p>'
            f'<p class="card-go"><a href="{pre}cards.html#{p["slug"]}">Суть в схеме</a></p></article>')


def link_project(slug, depth=0):
    return f'<a href="{href_to(slug, depth)}">{ty(BY_SLUG[slug]["name"])}</a>'


def effect_band(p):
    title = p.get('effect_title', 'Что получает заказчик')
    items = ''.join(f'<li><h3>{ty(h)}</h3><p>{ty(t)}</p><p class="eff-b">{ty(b)}</p></li>'
                    for h, t, b in p['effect'])
    return (f'<section class="effect" id="effect" aria-labelledby="effect-h"><div class="wrap">'
            f'<h2 id="effect-h">{ty(title)}</h2><ul class="eff-list">{items}</ul></div></section>')


# ---------------------------------------------------------------- главная
def timeline_data():
    groups = []
    for vkey, vname, _ in VERTICALS:
        rows = []
        for p in PUBLIC:
            if p['vertical'] != vkey:
                continue
            m = REPOS[p['repo']]
            rows.append({'slug': p['slug'], 'name': p['name'], 'repo': p['repo'],
                         'first': m['first'], 'last': m['last'], 'commits': m['commits'],
                         'days': m['days']})
        if rows:
            groups.append({'label': vname, 'rows': rows})
    return {'start': '2026-04-01', 'end': AS_OF_ISO, 'groups': groups}


# Главная читается как презентация: тезис и цифры, эффект для заказчика,
# флагманская связка для стройки, почему это интересно инвестору, где
# разработки уже показаны, почему результатам можно доверять, весь портфель,
# условия пилотов, команда и контакты.

# Эффект для заказчика: число, что оно значит, как продукт его даёт, на чём основано.
GAINS = [
    ('aerobim', '5,8–11,5 млн ₽',
     'проценты по кредиту за две недели задержки ввода жилого комплекса на 50 000 м²',
     'AeroBIM находит расхождения в проекте до экспертизы, чтобы комплект не ушёл на лишний круг.',
     'иллюстративный расчёт по открытым данным'),
    ('openrebar', 'Один прогон',
     'от карты армирования до раскладки, ведомости и раскроя',
     'Нехватка арматуры видна до выпуска чертежей, а снабжение заранее знает закупку.',
     'показано на плите из репозитория'),
    ('mandat', '149 ₽ вместо 540 ₽',
     'за проверку полномочий представителя компании',
     '«Мандат» сводит доверенность, ЕГРЮЛ и устав в одно решение. Около 45 млн ₽ эффекта в год для банка.',
     'финансовая модель проекта'),
    ('provable-credit', '+18,3 %',
     'прибыли от того же лимита Банка России на кредиты с высокой долговой нагрузкой',
     'Программа подбирает сумму каждого кредита и соблюдает лимит в каждом прогоне.',
     'замер на открытых данных, условная экономика'),
    ('svod', '151 тыс. ₽ в месяц',
     'эффекта от ответов по регламентам',
     'Сотрудники находят ответ сами, а служба качества не отвечает дважды на один вопрос.',
     'расчёт экономики проекта'),
    ('synaps-programplan', 'На 28–54 %',
     'меньше просрочка программы опытно-конструкторских работ',
     'Планы нескольких работ с общими стендами и специалистами сводятся в один проверенный план.',
     'замер на учебных программах'),
    ('invaradar', '×2,33 и ×3,25',
     'больше находок борщевика и золотарника на тот же обход',
     'Инспектор начинает с самых вероятных мест и выходит на участок с готовым нарядом.',
     'проверка на участках вне обучения'),
    ('kontur', '132 параметра',
     'сверки проектной, рабочей и исполнительной документации',
     'Инспектор надзора проверяет готовые находки с доказательствами, а не тома.',
     'работает на стенде'),
]

SPOTLIGHT = [
    ('aerobim', [
        'Каждая находка показывает оба значения и место в модели и на чертеже.',
        'Неполные данные никогда не дают «прошёл».',
        'Решение эксперта записывается, замечания выгружаются для среды общих данных.',
        'Работает на сервере застройщика, код открыт.',
    ], 'Где прячется ошибка, пилот за восемь недель, рынок'),
    ('openrebar', [
        'Стержни с анкеровкой и нахлёстами по своду правил СП 63.',
        'Нехватка арматуры видна до выпуска чертежей.',
        'Снабжение заранее знает массу закупки и отход.',
        'Повторный прогон даёт те же файлы, каждое правило нормы связано с тестом.',
    ], 'Прогон на плите, раскрой, дорожная карта'),
]

# Где разработки уже показаны: площадка или заказчик, что было, разработки.
TRACTION = [
    ('Московский инновационный кластер, «Техлаб Москва»', 'задачи кластера и компании A101, демо-показ',
     ['aerobim', 'openrebar']),
    ('Мосгосстройнадзор', 'задача № 10 конкурса «Лидеры цифровой трансформации 2026»', ['kontur']),
    ('Объединённая двигателестроительная корпорация', 'запрос о сводных планах программ разработок',
     ['synaps-programplan']),
    ('Московский инновационный кластер и группа «Россети»', 'заявка в «Марафон инноваций. Энергия будущего»',
     ['synaps-gridplan']),
    ('Softline', 'задача хакатона «ИИкузница»', ['svod']),
    ('Точка Банк', 'заявка на конференцию «НИИ ИИ»', ['provable-credit']),
    ('Экологическая премия Москвы', 'конкурс 2026 года', ['invaradar']),
    ('INDUSTRIX 2026', 'конкурс, четыре решения для нефтегаза',
     ['wellguard-os', 'drillguard-os', 'brinevalue-os', 'open-integrity-twin']),
    ('Московский транспорт', 'хакатон, резервная навигация трамвая', ['railbreak']),
    ('ROS Humanoid Hack', 'хакатон, направление «Манипуляция»', ['deftsort']),
    ('«Моторика»', 'геймджем «Код движения»', ['synergy']),
    ('«Экспедиция. Data Science»', 'конкурс, задание «Комплексирование»', ['expds-koz3']),
    ('НИЯУ МИФИ', 'конкурс «Ход мысли» 2026', ['hod-mysli-2026-alphabet']),
    ('Школа Right Track', 'консалтинг: план роста дохода, проект сдан', ['rightrack']),
]

OFFERS = [
    ('aerobim', 'Оплачиваемый пилот на 2 млн ₽: один корпус, одна ревизия, восемь недель. Заказчик получает '
                'замер полноты, точности и времени на своём комплекте.'),
    ('openrebar', 'Пилот с проектным бюро: раскладка, ведомость и раскрой на реальных плитах заказчика.'),
    ('mandat', 'Теневой пилот на одной операции: шесть недель «Мандат» проверяет те же документы, '
               'что и сотрудники, не влияя на решения.'),
    ('synaps-programplan', 'Пилот на обезличенной программе разработок по заранее согласованным критериям.'),
    ('synaps-gridplan', 'Пилот на данных одного района электросетей, перечень выгрузок готов.'),
    ('provable-credit', 'Пилот на обезличенной истории заявок банка без подключения к его системам.'),
    ('svod', 'Прогон на вопросах заказчика и запуск на его сервере с одной видеокартой.'),
    ('invaradar', 'Паспорт сезона для округа или префектуры: 490 тыс. ₽ без НДС, с полевой проверкой '
                  'очереди осмотров.'),
    ('kontur', 'Приёмка на комплектах надзорного органа, стенд работает без интернета.'),
]


def team_speed():
    """Недели от версии 0.1.0 до 0.5.0 «Мандата», дни до стенда «ФСП Таланта», начало портфеля."""
    # Даты версий — из CHANGELOG.md «Мандата»: 0.1.0 от 12.10.2026, 0.5.0 от 29.11.2026.
    # История коммитов в открытом репозитории начинается позже первых версий, поэтому
    # темп «Мандата» считаем по журналу изменений, а не от первого коммита.
    days = (date(2026, 11, 29) - date(2026, 10, 12)).days + 1
    w_mandat = round(days / 7)
    d_fsp = ndays(REPOS['fsp-talent'])
    start = date.fromisoformat(min(r['first'] for r in REPOS.values()))
    return w_mandat, d_fsp, start


def build_index():
    hero_figs = [
        (str(AGG['repos']), f'{plural(AGG["repos"], "разработка", "разработки", "разработок")}, '
                            f'{AGG["public"]} в открытых репозиториях', None),
        (str(AGG['verticals']), 'отраслей, от стройки до геномики', None),
        (approx_mln(AGG['loc']), 'строк кода', None),
        (approx_k(AGG['tests']), 'автотестов', None),
    ]

    gains = []
    for slug, value, what, how, basis in GAINS:
        p = BY_SLUG[slug]
        gains.append(f'<li><span class="fig-v">{ty(value)}</span><span class="fig-l">{ty(what)}</span>'
                     f'<p>{ty(how)}</p><p class="gain-f"><a href="projects/{slug}.html">{ty(p["name"])}</a>'
                     f' · {ty(basis)}</p></li>')

    prods = []
    for slug, points, more in SPOTLIGHT:
        p = BY_SLUG[slug]
        f = p['figures'][0]
        prods.append(
            f'<article class="prod"><div class="prod-art ill">{ill.svg(slug + "-tile")}</div>'
            f'<h3><a href="projects/{slug}.html">{ty(p["name"])}</a></h3>'
            f'<p class="prod-t">{ty(p["title"])}</p>{deep.ul(points, "checks")}'
            f'<p class="prod-f"><b>{ty(f[0])}</b> {ty(f[1])}</p>'
            f'<p class="prod-more"><a href="projects/{slug}.html">{ty("Подробно: " + more.lower())}</a></p></article>')

    w_mandat, d_fsp, start = team_speed()
    theses = [
        ('Спрос создают новые обязанности',
         'Застройщики, которые строят дома на деньги дольщиков, обязаны вести информационную модель. Банки работают '
         'под лимитами Банка России, а представители компаний приходят с электронными доверенностями. '
         'С марта 2026 года владельцы земли обязаны бороться с борщевиком. За каждой обязанностью стоит '
         'ручная проверка, и продукт берёт её на себя.',
         ['aerobim', 'provable-credit', 'mandat', 'invaradar']),
        ('Платформы, а не разовые решения',
         'На ядре SynAPS уже работают пять отраслевых продуктов. OpenRebar, AeroBIM и «Контур» складываются '
         'в линейку для стройки. «Мандат» и Provable Credit — в банковскую, «Свод» и Vesta — в корпоративный ИИ.',
         ['synaps', 'aerobim', 'svod']),
        ('Команда быстро доводит идею до стенда',
         f'«Мандат» прошёл путь от версии 0.1 до 0.5 за {w_mandat} '
         f'{plural(w_mandat, "неделю", "недели", "недель")}, «ФСП Талант» до рабочего стенда — за {d_fsp} '
         f'{plural(d_fsp, "день", "дня", "дней")}. С {MONTHS_G[start.month - 1]} {start.year} года '
         f'команда собрала {N_DEV}.',
         ['mandat', 'fsp-talent', 'synaps']),
    ]
    th_html = []
    for h, t, links in theses:
        ls = ', '.join(link_project(s) for s in links)
        th_html.append(f'<div><h3>{ty(h)}</h3><p>{ty(t)}</p><p class="small muted">Примеры: {ls}</p></div>')

    tr_rows = []
    for where, what, slugs in TRACTION:
        ls = ', '.join(link_project(s) for s in slugs)
        tr_rows.append(f'<tr><th scope="row">{ty(where)}</th><td data-label="Что было">{ty(what)}</td>'
                       f'<td data-label="Разработки">{ls}</td></tr>')

    method = [
        ('Решение остаётся за человеком',
         'Программа готовит находки и доказательства, а решает эксперт, инспектор или сотрудник банка. '
         'Спорный случай приходит к нему с готовым досье.',
         ['kontur', 'aerobim', 'mandat']),
        ('Результат можно проверить',
         'Графики SynAPS принимает независимый контролёр. Повторный прогон OpenRebar и «Эталона» '
         'даёт те же файлы до байта.',
         ['synaps', 'openrebar', 'etalon']),
        ('Данные остаются у заказчика',
         'Продукты работают на сервере заказчика без интернета, поэтому документы не покидают его контур.',
         ['kontur', 'svod', 'aerobim']),
        ('Метрики пилота известны заранее',
         'Пороги полноты, точности и времени стороны подписывают до первого прогона, '
         'поэтому результат пилота читается однозначно.',
         ['aerobim', 'mandat', 'synaps-programplan']),
    ]
    meth_html = []
    for i, (h, t, links) in enumerate(method, 1):
        ls = ', '.join(link_project(s) for s in links)
        meth_html.append(f'<li><span class="gn" aria-hidden="true">{i:02d}</span><h3>{ty(h)}</h3><p>{ty(t)}</p>'
                         f'<p class="small muted">Где посмотреть: {ls}</p></li>')

    port = []
    for vkey, vname, vdesc in VERTICALS:
        ps = [p for p in PROJECTS if p['vertical'] == vkey]
        if not ps:
            continue
        cards = '\n'.join(card(p, 0) for p in ps)
        port.append(f'<div class="vert" id="v-{vkey}" data-v="{vkey}"><div class="vert-head">'
                    f'<span class="cx-ico" aria-hidden="true">{ill.icon("v-" + vkey)}</span><h3>{ty(vname)}</h3>'
                    f'<p>{ty(vdesc)}</p></div><div class="cards">{cards}</div></div>')

    offer_html = '\n'.join(f'<li><b>{link_project(s)}</b>{ty(t)}</li>' for s, t in OFFERS)
    team_html = '\n'.join(
        f'<div class="person"><span class="ava" aria-hidden="true">{team_ava(t)}</span>'
        f'<div><h3>{ty(t["name"])}</h3><p class="role">{ty(t["role"])}</p><p>{ty(t["text"])}</p></div></div>'
        for t in TEAM)

    tl = json.dumps(timeline_data(), ensure_ascii=False, separators=(',', ':'))
    mail = CONTACT['email']
    cx_cta = (f'<p class="cx-cta"><a href="cards.html">'
              f'{ty("Карточки: суть каждой разработки в схеме и шаги работы по одному")}</a></p>')
    kontur_note = (ty('Для надзорных органов есть «') + link_project('kontur')
                   + ty('»: он сверяет документацию трёх стадий по 132 параметрам.'))
    body = f'''
<section class="hero"><div class="aura" aria-hidden="true"><i></i><i></i><i></i></div><div class="wrap">
<div class="hero-main"><div class="hero-text">
<p class="eyebrow">Инвесторам и заказчикам</p>
<h1>{tya('*Проверяемый* ИИ для стройки, банков и промышленности')}</h1>
<p class="lead">{ty(f'Команда «{BRAND}» автоматизирует ручные проверки и планирование: сверку проекта перед экспертизой, проверку полномочий в банке, планы производства и ремонтов. Решение остаётся за человеком, а каждую цифру на сайте можно проверить по источнику.')}</p></div>
<div class="hero-art" aria-hidden="true">{art('tower', 'hero-img', light=True)}<i class="hero-ping"></i></div>
<ul class="actions"><li><a href="presentation.html">Смотреть презентацию</a></li><li><a href="#construction">{ty('Стройка: AeroBIM и OpenRebar')}</a></li><li><a href="cards.html">{ty(f'Все {N_DEV} в карточках')}</a></li><li><a href="mailto:{mail}">Написать команде</a></li></ul>
</div>
{fig_list(hero_figs, 'figs big')}
</div></section>

<section id="effects" class="has-art" data-rail="Эффект"><div class="wrap">
{art(HOME_ART['effects'], 'hart', light=True)}
{sec_head('Эффект', 'Что получает *заказчик*', 'Эффект в рублях, днях и находках. Под каждой цифрой указано, на чём она основана.')}
<ul class="gains">{''.join(gains)}</ul>
</div></section>

<section id="construction" data-rail="Стройка"><div class="wrap">
{sec_head('Флагман', 'Стройка: от расчёта *до экспертизы*', 'Два продукта закрывают путь, на котором теряются недели. OpenRebar превращает расчёт в раскладку плиты, AeroBIM сверяет весь комплект перед экспертизой.')}
{deep.chain(None, 'projects/')}
<div class="prods">{''.join(prods)}</div>
<p class="small muted">{kontur_note}</p>
</div></section>

<section id="thesis" class="has-art" data-rail="Инвестору"><div class="wrap">
{art(HOME_ART['thesis'], 'hart', light=True)}
{sec_head('Инвестору', 'Почему это *интересно* инвестору')}
<div class="theses">{''.join(th_html)}</div>
</div></section>

<section id="traction" class="has-art" data-rail="Где показаны"><div class="wrap">
{art(HOME_ART['traction'], 'hart', light=True)}
{sec_head('Площадки', 'Где разработки *уже показаны*', 'Конкурсы, хакатоны и запросы заказчиков, под которые сделаны разработки.')}
<div class="table-wrap"><table class="stack traction">
<thead><tr><th scope="col">Площадка или заказчик</th><th scope="col">Что было</th><th scope="col">Разработки</th></tr></thead>
<tbody>
{chr(10).join(tr_rows)}
</tbody></table></div>
</div></section>

<section id="method" class="has-art" data-rail="Доверие"><div class="wrap">
{art(HOME_ART['method'], 'hart', light=True)}
{sec_head('Доверие', 'Почему результатам *можно доверять*', 'Четыре правила, на которых построены ключевые продукты.')}
<ul class="method">{''.join(meth_html)}</ul>
</div></section>

<section id="portfolio" class="has-art" data-rail="Портфель"><div class="wrap">
{art(HOME_ART['portfolio'], 'hart', light=True)}
{sec_head('Портфель', f'Все {N_DEV} *по отраслям*', 'У каждой разработки своя страница: эффект для заказчика, как она работает, что проверено и какой следующий шаг.', cx_cta)}
<figure class="chart">
<div class="chart-title">Портфель на шкале времени</div>
<div class="tl" id="timeline" aria-describedby="tl-cap"><noscript><p class="muted">{ty('Шкала времени рисуется скриптом. Все разработки перечислены ниже.')}</p></noscript></div>
<figcaption id="tl-cap">{ty('Строка — открытый репозиторий. Линия идёт от первого до последнего коммита, засечки отмечают дни с коммитами. Нажмите на строку, чтобы открыть проект.')}</figcaption>
</figure>
<script type="application/json" id="timeline-data">{tl}</script>
{''.join(port)}
</div></section>

<section id="pilots" class="has-art" data-rail="Пилоты"><div class="wrap">
{art(HOME_ART['pilots'], 'hart', light=True)}
{sec_head('Пилоты', 'С чего *начать*', 'Условия пилотов уже описаны. Форму участия — пилот, грант или инвестиции в отдельную линейку — обсуждаем лично.')}
<ul class="offer">{offer_html}</ul>
</div></section>

<section id="team" class="has-art" data-rail="Команда"><div class="wrap">
{art(HOME_ART['team'], 'hart', light=True)}
{sec_head('Команда', f'Команда *«{BRAND}»*', 'Два инженера: один отвечает за архитектуру и правила, другой — за измерения и приёмку.')}
<div class="team">{team_html}</div>
</div></section>

<section id="contact" class="has-art" data-rail="Контакты"><div class="wrap">
{art(HOME_ART['contact'], 'hart', light=True)}
{sec_head('Контакты', 'Напишите *команде*', 'Расскажите, какой продукт вам интересен, — пришлём его подробную презентацию и условия пилота.')}
<p class="contact-line"><a href="mailto:{mail}">{mail}</a></p>
<p>{ty(CONTACT['name'])} · <a href="{CONTACT['github']}">github.com/{OWNER}</a></p>
<p class="contact-deck">{ty('Презентация для инвесторов:')} <a href="presentation.html">{ty('смотреть на сайте')}</a> или {pdf_link('скачать PDF', size=True)}</p>
</div></section>
'''
    org = {
        '@context': 'https://schema.org', '@type': 'Organization', 'name': BRAND, 'url': SITE_URL,
        'email': f'mailto:{mail}', 'sameAs': [CONTACT['github']],
        'member': [{'@type': 'Person', 'name': t['name'], 'jobTitle': t['role']} for t in TEAM],
    }
    ld = f'\n<script type="application/ld+json">{json.dumps(org, ensure_ascii=False)}</script>'
    return page(path='', title=f'{BRAND} — проверяемый ИИ для стройки, банков и промышленности',
                desc=f'Команда «{BRAND}»: {N_DEV} для стройки, банков, планирования, корпоративного ИИ, '
                     'гео и нефтегаза. У каждого продукта — эффект для заказчика и источник каждой цифры.',
                body=body, depth=0, head_extra=ld)


# ---------------------------------------------------------------- страница проекта
SYNAPS_SCALE = [
    ('60 000 операций', '100', '3 из 3', [7.022, 6.957, 4.477]),
    ('100 000 операций', '200', '2 из 3', [13.719, 12.569]),
    ('200 000 операций', '400', '3 из 3', [24.286, 24.046, 23.79]),
    ('500 000 операций', '1 000', '3 из 3', [73.001, 74.172, 71.446]),
]


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def synaps_chart():
    def sec(v):
        return f'{v:.1f}'.replace('.', ',') + NB + 'с'
    rows = [(name, f'{machines} станков', median(xs)) for name, machines, seeds, xs in SYNAPS_SCALE]
    trs = [(name, machines, seeds, '; '.join(f'{x:.2f}'.replace('.', ',') for x in xs))
           for name, machines, seeds, xs in SYNAPS_SCALE]
    src = gh('SynAPS', 'benchmark/BENCHMARK_EVIDENCE_COVER_2026_08_26.md')
    caption = (ty('Три запуска на каждом масштабе. В каждом завершённом запуске поставлены все операции, '
                  'независимый контролёр нашёл 0 нарушений. На 100 тыс. операций один запуск остановлен '
                  'через 8 минут, медиана посчитана по двум другим.') + ' ' + deep.src(src))
    return deep.bars(rows, 80.0, 'Время построения графика, медиана по запускам, секунды', caption, sec,
                     reserve='4.5rem', table=(['Масштаб', 'Станков', 'Запусков', 'Время по запускам, с'], trs),
                     summary='Таблица по запускам')


def repo_parts(p):
    """Сводка по репозиторию: коммиты, период, строки кода, автотесты и лицензия."""
    m = metrics(p)
    if m is None:
        return None
    kv = [('Коммитов', num(m['commits'])), ('Период', period(m)), ('Строк кода', num(m['loc_total']))]
    if m['tests']:
        kv.append(('Автотестов', num(m['tests'])))
    kv.append(('Лицензия', ty(p['license'])))
    kv_html = '<dl class="kv">' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in kv) + '</dl>'
    note = f'<p class="note">{ty(f"Данные на {AS_OF} года.")}</p>'
    return kv_html, note


def repo_block(p):
    parts = repo_parts(p)
    if parts is None:
        return ('<h2>Репозиторий</h2><p class="muted">Закрытый репозиторий: код показываем по запросу.</p>')
    kv_html, note = parts
    return f'<h2>Репозиторий</h2>{kv_html}{note}'


def image_figure(p):
    im = p.get('image')
    if not im:
        return ''
    logo = ' logo' if im.get('kind') == 'logo' else ''
    w, h = img_size(DOCS / 'assets' / 'img' / im['src'])
    cap = f'<figcaption>{ty(im["caption"])}</figcaption>' if im.get('caption') else ''
    return (f'<figure class="shot{logo}"><div class="plate{logo}">'
            f'<img src="../assets/img/{im["src"]}" alt="{esc(im["alt"])}" width="{w}" height="{h}" '
            f'loading="lazy" decoding="async"></div>{cap}</figure>')


def project_og(p):
    """Обложка ссылки: своя у каждого проекта, пока её не сняли — общая."""
    if p['slug'] in OG_PAGES:
        return OG_PAGES[p['slug']]
    if (DOCS / 'assets' / f'og-{p["slug"]}.jpg').exists():
        return f'og-{p["slug"]}.jpg', f'{p["name"]}: {p["title"]}'
    return None


def build_project(i, p):
    """Страница проекта отвечает на вопросы по порядку: что получает заказчик,
    какую задачу решает продукт, как он работает, что уже проверено, кто
    покупает и какой следующий шаг."""
    vname = VERT[p['vertical']][1]
    facts = [('Стадия', p['stage']), ('Откуда задача', p['context'])]
    facts_html = ''.join(f'<div><dt>{k}</dt><dd>{ty(v)}</dd></div>' for k, v in facts)
    links = ''.join(f'<li><a href="{esc(u)}">{ty(t)}</a></li>' for t, u in p['links'])
    actions = f'<ul class="actions">{links}</ul>' if links else ''
    flow = (f'<div class="p-flow" data-v="{p["vertical"]}">{cx_flow(p)}'
            f'<p class="p-flow-go"><a href="../cards.html#{p["slug"]}">{ty("Карточка проекта: шаги работы по одному")}</a></p></div>')
    pa = '' if p.get('deep') else f'p-{p["slug"]}'
    if pa and not (ART_DIR / f'{pa}.avif').exists():
        raise SystemExit(f'Нет рисунка assets/art/{pa}.avif для страницы проекта: tools/art.py')
    head = f'''<p class="crumbs"><a href="../index.html">Портфель</a> / <a href="../index.html#v-{p['vertical']}">{ty(vname)}</a></p>
<header class="p-head{' has-pa' if pa else ''}">
<h1>{ty(p['name'])}</h1>
{head_art(pa, '../') if pa else ''}
<p class="lead">{ty(p['title'])}</p>
{flow}
<dl class="facts">{facts_html}</dl>
{actions}
</header>'''

    rel = [BY_SLUG[s] for s in p['related']]
    rel_html = ''
    if rel:
        rel_html = ('<section class="related"><div class="wrap"><h2>Рядом в портфеле</h2>'
                    f'<div class="cards">{"".join(card(r, 1) for r in rel)}</div></div></section>')
    prev_p = PROJECTS[i - 1] if i > 0 else None
    next_p = PROJECTS[i + 1] if i + 1 < len(PROJECTS) else None
    pn = '<nav class="wrap pn" aria-label="Соседние проекты">'
    pn += (f'<a href="{prev_p["slug"]}.html"><span>← Предыдущий</span><b>{ty(prev_p["name"])}</b></a>'
           if prev_p else '<span></span>')
    pn += (f'<a class="nx" href="{next_p["slug"]}.html"><span>Следующий →</span><b>{ty(next_p["name"])}</b></a>'
           if next_p else '<span></span>')
    pn += '</nav>'

    if p.get('deep'):
        items, chapters = deep.RENDER[p['deep']](p)
        parts = repo_parts(p)
        repo_ch = ''
        if parts:
            kv_html, note = parts
            repo_ch = deep.chapter('repo', 'Репозиторий', '', f'<div class="repo-sum">{kv_html}{note}</div>')
            items = items + [('repo', 'Репозиторий')]
        body = f'''
<div class="wrap">
{head}
{deep.hero(p['deep'])}
{deep.toc(items)}
</div>
{effect_band(p)}
{chapters}
{repo_ch}
{rel_html}
{pn}
'''
    else:
        def ul(items):
            return ('<ul>' + ''.join(f'<li>{ty(x)}</li>' for x in items) + '</ul>') if items else ''
        im = p.get('image') or {}
        img = image_figure(p)
        logo = img if im.get('kind') == 'logo' else ''
        at_proof = im.get('at') == 'proof'
        img_how = img if img and not logo and not at_proof else ''
        img_proof = img if at_proof else ''
        chart = synaps_chart() if p.get('chart') == 'synaps' else ''
        figs = fig_list(p['figures']) if p['figures'] else ''
        sections = [
            (p.get('problem_title', 'Задача заказчика'), f'<p>{ty(p["problem"])}</p>'),
            ('Как работает', ul(p['solution']) + img_how),
            ('Что уже проверено', figs + ul(p['proof']) + img_proof + chart),
            (p.get('market_title', 'Кто покупает'), ul(p['market'])),
        ]
        if p['next'] and p['next'] != '—':
            sections.append(('Следующий шаг', f'<p class="next-step">{ty(p["next"])}</p>'))
        main = '\n'.join(f'<section><h2>{ty(h)}</h2>{b}</section>' for h, b in sections)
        body = f'''
<div class="wrap">
{head}
</div>
{effect_band(p)}
<div class="wrap">
<div class="p-grid">
<div class="p-main">
{main}
</div>
<aside class="p-side">{logo}{repo_block(p)}</aside>
</div>
</div>
{rel_html}
{pn}
'''
    return page(path=f'projects/{p["slug"]}.html', title=f'{p["name"]} — портфель «{BRAND}»',
                desc=p['card'], body=body, depth=1, og=project_og(p))


# ---------------------------------------------------------------- карточки
def _q(*parts):
    """Текст для поиска по карточке: строчные буквы, ё как е, пробелы схлопнуты."""
    return re.sub(r'\s+', ' ', ' '.join(parts).replace('\u00a0', ' ').lower().replace('ё', 'е')).strip()


CX_TABS = ('Суть', 'Задача и результат', 'Как работает', 'Кому и что дальше')


def cx_flow(p):
    """Суть в схеме: на входе → что делает → результат. Средний шаг несёт значок отрасли."""
    icons = ('in', 'v-' + p['vertical'], 'result')
    items = ''.join(f'<li><p class="cx-fl">{ill.icon(ic)}{ty(lab)}</p><p>{ty(t)}</p></li>'
                    for ic, lab, t in zip(icons, FLOW_LABELS, CARD_FLOW[p['slug']]))
    return f'<ol class="cx-flow" aria-label="Суть в схеме">{items}</ol>'


# Кнопки пошагового разбора. Без скрипта их нет, а шаги видны списком.
CX_WALK = ('<div class="cx-walk">'
           '<button type="button" class="cx-play" data-state="idle">'
           + ill.icon('play', 'ic-play') + ill.icon('pause', 'ic-pause') + ill.icon('replay', 'ic-replay')
           + '<span>Пройти по шагам</span></button>'
           '<button type="button" class="cx-stepbtn" data-dir="-1" aria-label="Предыдущий шаг" disabled>'
           + ill.icon('prev') + '</button>'
           '<button type="button" class="cx-stepbtn" data-dir="1" aria-label="Следующий шаг">'
           + ill.icon('next') + '</button>'
           '<span class="cx-walk-n" aria-live="polite"></span></div>')


def cx_card(p, vname):
    slug = p['slug']
    about, buyer = CARD_TEXT[slug]
    extra = CARD_DEEP.get(slug, {})
    problem = p.get('problem') or extra['problem']
    nxt = p.get('next') or extra.get('next', '')
    nxt = '' if nxt == '—' else nxt
    if slug == 'aerobim':
        steps = deep.AEROBIM_STEPS
    elif slug == 'openrebar':
        steps = deep.OPENREBAR_STEPS
    else:
        steps = [(None, None, t) for t in p['solution']]

    fig = ''
    if p.get('figures'):
        v, label, src = p['figures'][CARD_FIG.get(slug, 0)]
        val = f'{ty(v[0])}<small>{ty(v[1])}</small>' if isinstance(v, tuple) else ty(v)
        s_ = f' <a class="fig-s" href="{esc(src)}">источник</a>' if src else ''
        fig = f'<p class="cx-fig"><b>{val}</b><span>{ty(label)}{s_}</span></p>'

    eff = ''.join(f'<li><b>{ty(h)}</b><span>{ty(b)}</span></li>' for h, _t, b in p['effect'])
    step_li = []
    for i, (ic, h, t) in enumerate(steps, 1):
        mark = (f'<span class="cx-n cx-n-ic">{ill.icon(ic)}</span>' if ic
                else f'<span class="cx-n" aria-hidden="true">{i}</span>')
        head = f'<b>{ty(h)}</b>' if h else ''
        step_li.append(f'<li>{mark}<div>{head}<p>{ty(t)}</p></div></li>')
    result = (f'<div class="cx-res"><span class="cx-n">{ill.icon("result")}</span>'
              f'<div><b>Результат</b><p>{ty(CARD_FLOW[slug][2])}</p></div></div>')
    buyer_label = 'Место в портфеле' if p.get('market_title') == 'Место в портфеле' else 'Для кого'
    dl = [(buyer_label, buyer), ('Откуда задача', p['context'])]
    dl_html = ''.join(f'<div><dt>{ty(a)}</dt><dd>{ty(b)}</dd></div>' for a, b in dl)
    road = [('Сейчас', p['stage'])] + ([('Следующий шаг', nxt)] if nxt else [])
    road_html = ''.join(f'<li><p class="cx-lab">{ty(a)}</p><p>{ty(b)}</p></li>' for a, b in road)

    panels = [
        f'<p class="cx-about">{ty(about)}</p>',
        (f'<div class="cx-ba"><div class="cx-b"><p class="cx-lab">Задача</p><p>{ty(problem)}</p></div>'
         f'<div class="cx-arrow" aria-hidden="true"></div>'
         f'<div class="cx-a"><p class="cx-lab">Что получает заказчик</p><ul class="cx-eff">{eff}</ul></div></div>'),
        f'{CX_WALK}<ol class="cx-steps">{"".join(step_li)}</ol>{result}',
        (f'<dl class="cx-dl">{dl_html}</dl>'
         f'<ol class="cx-road" aria-label="Стадия и следующий шаг">{road_html}</ol>'),
    ]
    tab_html = []
    for i, t in enumerate(CX_TABS):
        sel = 'true' if i == 0 else 'false'
        rest = '' if i == 0 else ' tabindex="-1"'
        tab_html.append(f'<button type="button" role="tab" id="{slug}-t{i}" aria-controls="{slug}-p{i}" '
                        f'aria-selected="{sel}"{rest}>{ty(t)}</button>')
    tabs = ''.join(tab_html)
    pan = ''.join(
        f'<div class="cx-panel" role="tabpanel" id="{slug}-p{i}" aria-labelledby="{slug}-t{i}">'
        f'<h4 class="cx-ph">{ty(t)}</h4>{body}</div>'
        for i, (t, body) in enumerate(zip(CX_TABS, panels)))
    code = (f'<a href="{esc(gh(p["repo"]))}">Код на GitHub</a>'
            if p.get('repo') and not p.get('private') else '')
    q = _q(p['name'], p['title'], about, buyer, vname, problem, p.get('card', ''), *CARD_FLOW[slug])
    return (f'<article class="cx" id="{slug}" data-v="{p["vertical"]}" data-q="{esc(q)}" '
            f'aria-labelledby="{slug}-h">'
            f'<div class="cx-hero">'
            f'<div class="cx-top"><span class="cx-ico" aria-hidden="true">{ill.icon("v-" + p["vertical"])}</span>'
            f'<p class="cx-stage">{ty(p["stage"])}</p></div>'
            f'<h3 id="{slug}-h"><a href="projects/{slug}.html">{ty(p["name"])}</a></h3>'
            f'<p class="cx-what">{ty(p["title"])}</p>{fig}</div>'
            f'<div class="cx-body">{cx_flow(p)}'
            f'<div class="cx-tabs" role="tablist" aria-label="{esc(p["name"])}: разделы карточки">{tabs}</div>'
            f'{pan}'
            f'<p class="cx-links"><a class="cx-more" href="projects/{slug}.html">Подробно о проекте</a>{code}'
            f'<button type="button" class="cx-copy" data-cx-copy="{slug}">Скопировать ссылку</button></p>'
            f'</div></article>')


def build_cards():
    chips = [f'<button type="button" class="cx-chip" data-cx-filter="all" aria-pressed="true">'
             f'Все<span>{len(PROJECTS)}</span></button>']
    groups = []
    for vkey, vname, vdesc in VERTICALS:
        ps = [p for p in PROJECTS if p['vertical'] == vkey]
        if not ps:
            continue
        chips.append(f'<button type="button" class="cx-chip" data-cx-filter="{vkey}" data-v="{vkey}" '
                     f'aria-pressed="false"><i aria-hidden="true"></i>{ty(vname)}<span>{len(ps)}</span></button>')
        cards_html = ''.join(cx_card(p, vname) for p in ps)
        groups.append(
            f'<div class="cx-group" id="v-{vkey}" data-v="{vkey}">'
            f'<div class="cx-ghead"><span class="cx-ico" aria-hidden="true">{ill.icon("v-" + vkey)}</span>'
            f'<h2>{ty(vname)}</h2><p>{ty(vdesc)}</p></div>'
            f'<div class="cx-grid">{cards_html}</div></div>')
    n = len(PROJECTS)
    lead = ('Схема на каждой карточке показывает суть разработки: что она берёт на входе, что делает '
            'и что получает заказчик. Во вкладках — задача, шаги работы и следующий шаг. '
            f'Вид «Кратко» оставляет одни схемы, чтобы быстро сравнить все {n} разработок.')
    body = f'''
<div class="wrap">
<p class="crumbs"><a href="index.html">Портфель</a></p>
<header class="p-head cx-head has-pa">
<h1>{tya('Карточки *разработок*')}</h1>
{head_art('cells')}
<p class="lead">{ty(lead)}</p>
</header>
<div class="cx-tools">
<label class="cx-search"><span class="vh">Найти разработку</span><input type="search" data-cx-search placeholder="Поиск: банк, трамвай, протез" autocomplete="off"></label>
<div class="cx-chips" role="group" aria-label="Отрасли">{''.join(chips)}</div>
<div class="cx-meta"><p class="cx-count" aria-live="polite">Показано {n} из {n}</p>
<div class="cx-view" role="group" aria-label="Вид карточек"><button type="button" data-cx-view="full" aria-pressed="true">Подробно</button><button type="button" data-cx-view="brief" aria-pressed="false">Кратко</button></div></div>
</div>
{''.join(groups)}
<p class="cx-empty" hidden>{ty('Ничего не найдено. Попробуйте другое слово или выберите «Все».')}</p>
</div>
'''
    return page(path='cards.html', title=f'Карточки разработок — портфель «{BRAND}»',
                desc=f'{n} разработок команды «{BRAND}» в карточках: суть в схеме, задача и результат, '
                     'шаги работы и следующий шаг.',
                body=body, depth=0, head_extra='\n<script src="assets/cards.js" defer></script>')


# ---------------------------------------------------------------- презентация
# Слайды 16:9 из тех же сверенных данных, что и главная. На широком экране
# их листают клавишами, точками справа и колесом, на телефоне они идут лентой,
# печать даёт PDF по слайду на страницу. Оформление — в deck.css, листание — в deck.js.
STAGE_MQ = '(min-width: 1024px) and (min-height: 640px)'


def d_links(slugs):
    return ', '.join(f'<a href="projects/{s}.html">{ty(BY_SLUG[s]["name"])}</a>' for s in slugs)


def d_src(items, lead='Источники'):
    links = ' · '.join(f'<a href="{esc(u)}">{ty(t)}</a>' for t, u in items)
    return f'<p class="s-src">{lead}: {links}</p>'


def d_head(eyebrow, title, lead='', icon=None):
    ic = ill.icon(icon) if icon else ''
    ld = f'<p class="s-lead">{ty(lead)}</p>' if lead else ''
    return f'<div class="s-head"><p class="s-eyebrow">{ic}<span>{ty(eyebrow)}</span></p><h2>{tya(title)}</h2>{ld}</div>'


def pdf_link(text, size=False, cls=''):
    """Ссылка на готовый PDF презентации. Метка ?v= — отпечаток слайдов:
    новый PDF получает новый адрес, и браузер не покажет старый из кэша."""
    pdf = DOCS / 'assets' / PDF_FILE
    if size and pdf.exists():
        text += f', {pdf.stat().st_size / 1048576:.1f}'.replace('.', ',') + NB + 'МБ'
    c = f' class="{cls}"' if cls else ''
    return (f'<a{c} href="assets/{PDF_FILE}?v={DECK_FP["fp"]}" download="{esc(PDF_NAME)}" '
            f'type="application/pdf" data-deck-pdf>{text}</a>')


def d_ui(n, rail, pdf):
    """Шапка сцены, полоса прогресса, точки слайдов и клавиши листания."""
    keys = ('<div class="deck-keys">'
            '<button type="button" data-deck="prev" aria-label="Предыдущий слайд"><kbd>←</kbd></button>'
            '<button type="button" data-deck="next" aria-label="Следующий слайд"><kbd>→</kbd></button>'
            '<span>листать</span><span class="deck-dot" aria-hidden="true">·</span>'
            '<button type="button" data-deck="full" aria-label="Во весь экран"><kbd>F</kbd></button>'
            '<span data-deck-full-label>весь экран</span></div>')
    top = (f'<div class="deck-top"><a class="deck-brand" href="index.html"><b>{BRAND}</b>'
           '<span> · презентация</span></a>'
           '<div class="deck-links"><a href="index.html">Сайт</a><a href="cards.html">Карточки</a>'
           '<button type="button" data-deck="grid" aria-pressed="false">Все слайды</button>'
           f'{pdf}</div>'
           f'<p class="deck-count" aria-hidden="true"><span data-deck-n>1</span> / {n}</p></div>')
    return (f'<div class="deck-ui" hidden><div class="deck-aura" aria-hidden="true"><i></i><i></i><i></i></div>'
            f'{top}<div class="deck-pg" aria-hidden="true"><i></i></div>'
            f'<nav class="deck-rail" aria-label="Слайды">{rail}</nav>{keys}</div>')


def build_deck():
    slides = []

    def add(sid, title, head, body, v=None, cls='', foot=''):
        slides.append(dict(sid=sid, title=title, head=head, body=body, v=v, cls=cls, foot=foot,
                           art=DECK_ART.get(sid)))

    # 1. обложка
    tiles = ''.join(f'<span data-v="{v}">{ill.icon("v-" + v)}</span>' for v, _, _ in VERTICALS if v != 'other')
    hm = [(str(AGG['repos']), plural(AGG['repos'], 'разработка', 'разработки', 'разработок')),
          (str(AGG['verticals']), 'отраслей'),
          (NB.join(approx_mln(AGG['loc'])), 'строк кода'),
          (NB.join(approx_k(AGG['tests'])), 'автотестов')]
    hm_html = ''.join(f'<li><b>{ty(v)}</b><span>{ty(t)}</span></li>' for v, t in hm)
    lead1 = ('Программы берут на себя ручные проверки и планирование. Решение остаётся за человеком, '
             'а каждую цифру можно проверить по источнику.')
    add('cover', 'Обложка', f'<p class="s-mark">{BRAND}</p>',
        f'<div class="s-cover-text"><p class="s-eyebrow"><span>{ty("Презентация для инвесторов и заказчиков")}</span></p>'
        f'<h1>{tya("*Проверяемый* ИИ для стройки, банков и промышленности")}</h1>'
        f'<p class="s-lead">{ty(lead1)}</p><ul class="s-hm">{hm_html}</ul></div>'
        f'<div class="s-tiles" aria-hidden="true">{tiles}</div>',
        cls='s-dark s-cover',
        foot=f'<p class="s-src">{ty(f"Данные на {AS_OF} года")} · <a href="index.html">konkovdv.github.io/demo</a></p>')

    # 2. проблема
    items = []
    for v, lab, num_, what, how, basis in deck.PROBLEM:
        items.append(f'<li data-v="{v}"><p class="s-tag">{ill.icon("v-" + v)}<span>{ty(lab)}</span></p>'
                     f'<p class="s-num">{ty(num_)}</p><p class="s-what">{ty(what)}</p>'
                     f'<p class="s-how">{ty(how)}</p><p class="s-basis">{ty(basis)}</p></li>')
    add('problem', 'Проблема', d_head('Проблема', 'Ручные проверки стоят заказчику *недель и денег*'),
        f'<ul class="s-cols s-stagger">{"".join(items)}</ul>', foot=d_src(deck.PROBLEM_SRC))

    # 3. подход
    pipe = ''.join(f'<li>{ill.icon(ic)}<span>{ty(t)}</span></li>' for ic, t in deck.PIPE)
    princ = ''.join(f'<li><span class="s-gn" aria-hidden="true">{i:02d}</span><h3>{ty(h)}</h3><p>{ty(t)}</p>'
                    f'<p class="s-where">Где посмотреть: {d_links(ls)}</p></li>'
                    for i, (h, t, ls) in enumerate(deck.APPROACH, 1))
    add('approach', 'Подход', d_head('Подход', 'Программа готовит решение с доказательствами, *человек его принимает*'),
        f'<ol class="s-pipe s-stagger" aria-label="Путь от данных к решению">{pipe}</ol>'
        f'<ul class="s-princ s-stagger">{princ}</ul>')

    # 4. стройка
    steps = []
    for ic, slug, name, text, fig in deck.CHAIN:
        nm = f'<a href="projects/{slug}.html">{ty(name)}</a>' if slug else ty(name)
        chip = f'<p class="s-chip"><b>{ty(fig[0])}</b><span>{ty(fig[1])}</span></p>' if fig else ''
        cl = ' class="is-prod"' if slug else ''
        steps.append(f'<li{cl}><span class="s-node">{ill.icon(ic)}</span><div><h3>{nm}</h3><p>{ty(text)}</p>{chip}</div></li>')
    kontur = (ty('Для надзора есть «') + link_project('kontur')
              + ty('»: он сверяет документацию трёх стадий по 132 параметрам.'))
    add('construction', 'Стройка', d_head('Стройка и надзор', 'Расхождения в проекте находятся *до экспертизы*',
                                         icon='v-construction'),
        f'<div class="s-con"><div class="s-con-main"><ol class="s-chain s-stagger">{"".join(steps)}</ol>'
        f'<p class="s-note">{kontur}</p></div><div class="s-con-side">'
        f'<figure class="s-art"><div class="ill">{ill.svg("aerobim-tile")}</div>'
        f'<figcaption>{ty(deck.CONSTRUCTION_ART)}</figcaption></figure>'
        f'<p class="s-pilot">{ty(deck.CONSTRUCTION_PILOT)}</p></div></div>',
        v='construction', foot=d_src(deck.CONSTRUCTION_SRC))

    # 5. банки
    cols = []
    for slug, text, figs, basis in deck.BANKS:
        fl = ''.join(f'<li><span class="s-num">{ty(v)}</span><span>{ty(t)}</span></li>' for v, t in figs)
        cols.append(f'<article class="s-prod"><h3><a href="projects/{slug}.html">{ty(BY_SLUG[slug]["name"])}</a></h3>'
                    f'<p>{ty(text)}</p><ul class="s-figs">{fl}</ul><p class="s-basis">{ty(basis)}</p></article>')
    add('banks', 'Банки', d_head('Банки', 'Проверка полномочий дешевле, *прибыль от лимита выше*', icon='v-finance'),
        f'<div class="s-duo s-stagger">{"".join(cols)}</div>', v='finance', foot=d_src(deck.BANKS_SRC))

    # 6. планирование
    rows = ''.join(f'<li><a href="projects/{sl}.html">{ty(BY_SLUG[sl]["name"])}</a><span class="s-dom">{ty(dom)}</span>'
                   f'<span class="s-eff">{ty(BY_SLUG[sl]["effect"][0][0])}</span></li>' for sl, dom in deck.PLATFORM)
    core_txt = ty('Каждый график проверяет независимый контролёр, повторный запуск даёт тот же график.')
    add('planning', 'Планирование', d_head('Планирование производства и сетей',
                                           'Одно ядро планирования, *пять отраслевых продуктов*', icon='v-planning'),
        f'<div class="s-plat"><div class="s-core"><p class="s-tag">Ядро</p>'
        f'<h3><a href="projects/synaps.html">SynAPS</a></h3><p class="s-num">{ty(deck.PLATFORM_CORE[0])}</p>'
        f'<p>{ty(deck.PLATFORM_CORE[1])}</p><p class="s-how">{core_txt}</p></div>'
        f'<ul class="s-prods s-stagger">{rows}</ul></div><p class="s-note">{ty(deck.PLATFORM_NOTE)}</p>',
        v='planning', foot=d_src(deck.PLATFORM_SRC))

    # 7. эффект
    tiles7 = []
    for slug, value, what, how, basis in GAINS:
        pp = BY_SLUG[slug]
        tiles7.append(f'<li data-v="{pp["vertical"]}"><span class="s-num">{ty(value)}</span>'
                      f'<span class="s-what">{ty(what)}</span>'
                      f'<span class="s-by"><a href="projects/{slug}.html">{ty(pp["name"])}</a> · {ty(basis)}</span></li>')
    note7 = ty('Под каждой цифрой — на чём она основана. Ссылка на источник — на странице продукта.')
    add('effect', 'Эффект', d_head('Что получает заказчик', 'Эффект в рублях, *днях и находках*'),
        f'<ul class="s-gains s-stagger">{"".join(tiles7)}</ul>', foot=f'<p class="s-src">{note7}</p>')

    # 8. почему сейчас
    rows8 = ''.join(f'<li><span class="s-date">{ty(d)}</span><span class="s-text">{ty(t)}</span>'
                    f'<span class="s-for">{d_links(ls)}</span></li>' for d, t, ls in deck.WHY_NOW)
    add('why-now', 'Почему сейчас', d_head('Почему сейчас', 'Спрос создают *новые обязанности*',
                                           'За каждой обязанностью стоит ручная проверка, и продукт берёт её на себя.'),
        f'<ol class="s-when s-stagger">{rows8}</ol>', foot=d_src(deck.WHY_NOW_SRC))

    # 9. рынок
    rows9 = ''.join(f'<tr data-v="{BY_SLUG[sl]["vertical"]}"><th scope="row"><a href="projects/{sl}.html">'
                    f'{ty(BY_SLUG[sl]["name"])}</a></th><td>{ty(b)}</td><td>{ty(a)}</td><td>{ty(c)}</td></tr>'
                    for sl, b, a, c in deck.MARKET)
    figs9 = ''.join(f'<li><span class="s-num">{ty(v)}</span><span>{ty(t)}</span></li>' for v, t in deck.MARKET_FIGS)
    add('market', 'Рынок', d_head('Рынок и модель дохода', 'Покупатель понятен, *цены пилотов названы*'),
        f'<table class="s-table"><thead><tr><th scope="col">Продукт</th><th scope="col">Покупатель</th>'
        f'<th scope="col">Вход</th><th scope="col">Дальше</th></tr></thead><tbody>{rows9}</tbody></table>'
        f'<div class="s-mkt"><p class="s-sub">{ty("Рынок для AeroBIM")}</p><ul class="s-figs s-figs3">{figs9}</ul></div>'
        f'<p class="s-note">{ty(deck.MARKET_NOTE)}</p>', foot=d_src(deck.MARKET_SRC))

    # 10. где показаны
    items10 = ''.join(f'<li><b>{ty(w)}</b><span>{ty(t)} · <span class="s-for">{d_links(ss)}</span></span></li>'
                      for w, t, ss in TRACTION)
    add('traction', 'Где показаны', d_head('Площадки', 'Где разработки *уже показаны*',
                                          'Задачи заказчиков, конкурсы и хакатоны, под которые сделаны разработки.'),
        f'<ul class="s-trac">{items10}</ul>')

    # 11. портфель и темп
    w_mandat, d_fsp, start = team_speed()
    speed = [(f'{w_mandat}{NB}{plural(w_mandat, "неделя", "недели", "недель")}', '«Мандат» от версии 0.1 до 0.5'),
             (f'{d_fsp}{NB}{plural(d_fsp, "день", "дня", "дней")}', '«ФСП Талант» от первого коммита до рабочего стенда'),
             (f'{AGG["public"]} из {AGG["repos"]}', 'разработок в открытых репозиториях')]
    sp = ''.join(f'<li><span class="s-num">{ty(v)}</span><span>{ty(t)}</span></li>' for v, t in speed)
    inds = []
    for vkey, vname, _ in VERTICALS:
        cnt = len([pp for pp in PROJECTS if pp['vertical'] == vkey])
        if cnt:
            inds.append(f'<li data-v="{vkey}"><i aria-hidden="true"></i><span>{ty(vname)}</span><b>{cnt}</b></li>')
    title11 = (f'{AGG["repos"]} {plural(AGG["repos"], "разработка", "разработки", "разработок")} '
               f'*с {MONTHS_G[start.month - 1]} {start.year} года*')
    note11 = ty(f'Посчитано по репозиториям на {AS_OF} года. Даты версий «Мандата» — по журналу изменений.')
    add('portfolio', 'Портфель', d_head('Портфель и темп', title11),
        f'<div class="s-port"><div><p class="s-sub">Темп</p><ul class="s-speed s-stagger">{sp}</ul></div>'
        f'<div><p class="s-sub">{ty("Разработки по отраслям")}</p><ul class="s-inds">{"".join(inds)}</ul></div></div>',
        foot=f'<p class="s-src">{note11}</p>')

    # 12. пилоты
    offers = ''.join(f'<li data-v="{BY_SLUG[sl]["vertical"]}"><h3><a href="projects/{sl}.html">'
                     f'{ty(BY_SLUG[sl]["name"])}</a></h3><p>{ty(t)}</p></li>' for sl, t in OFFERS)
    add('pilots', 'Пилоты', d_head('С чего начать', 'Пилот на данных заказчика, *метрики подписаны заранее*'),
        f'<ul class="s-offers s-stagger">{offers}</ul>')

    # 13. команда
    people = ''.join(
        f'<li><span class="s-ava" aria-hidden="true">{team_ava(t)}</span>'
        f'<div><h3>{ty(t["name"])}</h3><p class="s-role">{ty(t["role"])}</p><p>{ty(t["text"])}</p></div></li>'
        for t in TEAM)
    add('team', 'Команда', d_head('Команда', 'Два инженера: *архитектура и правила, измерения и приёмка*'),
        f'<ul class="s-team s-stagger">{people}</ul>')

    # 14. предложение
    lines = []
    for vkey, lab, slugs in deck.LINES:
        names = d_links(slugs[:1]) + ty(' и пять продуктов на ядре') if vkey == 'planning' else d_links(slugs)
        lines.append(f'<li data-v="{vkey}"><p class="s-tag">{ill.icon("v-" + vkey)}<span>{ty(lab)}</span></p>'
                     f'<p>{names}</p></li>')
    mail = CONTACT['email']
    add('contact', 'Предложение', d_head('Предложение', 'Обсудим пилот, грант или *инвестиции в отдельную линейку*',
                                         'Напишите, какой продукт вам интересен, — пришлём его подробную презентацию '
                                         'и условия пилота.'),
        f'<ul class="s-lines s-stagger">{"".join(lines)}</ul>'
        f'<div class="s-contact"><a class="s-mail" href="mailto:{mail}">{mail}</a>'
        f'<p>{ty(CONTACT["name"])} · <a href="index.html">konkovdv.github.io/demo</a> · '
        f'<a href="{CONTACT["github"]}">github.com/{OWNER}</a></p></div>',
        cls='s-dark s-final')

    n = len(slides)
    out, rail = [], []
    for i, sl in enumerate(slides, 1):
        dv = f' data-v="{sl["v"]}"' if sl['v'] else ''
        cl = ('slide ' + sl['cls']).strip()
        no = '' if sl['sid'] == 'cover' else f'<p class="s-no"><b>{BRAND}</b> · {i} / {n}</p>'
        foot = sl['foot'] or '<p></p>'
        pic = art(sl['art'], 's-hart') if sl['art'] else ''
        out.append(f'<section class="{cl}" id="{sl["sid"]}"{dv} aria-roledescription="слайд" '
                   f'aria-label="{i} из {n}: {esc(sl["title"])}" data-title="{esc(sl["title"])}">{pic}'
                   f'<div class="slide-in">{sl["head"]}<div class="s-body">{sl["body"]}</div>'
                   f'<div class="s-foot">{foot}{no}</div></div></section>')
        rail.append(f'<button type="button" data-go="{i - 1}" aria-label="{i}. {esc(sl["title"])}">'
                    f'<i></i><span>{esc(sl["title"])}</span></button>')
    deck_html = ('<div class="deck" id="deck" role="region" aria-roledescription="презентация" '
                 'aria-label="Презентация для инвесторов">\n' + '\n'.join(out) + '\n</div>')
    # отпечаток слайдов: им помечена ссылка на PDF, его же сверяет check_shots
    look = ''.join((DOCS / 'assets' / f).read_text(encoding='utf-8') for f in ('deck.css', 'fonts.css'))
    DECK_FP['fp'] = hashlib.sha256((deck_html + look).encode('utf-8')).hexdigest()[:12]
    lede = f'Презентация для инвесторов: {n} слайдов о продуктах, эффекте для заказчика и условиях пилотов.'
    intro = (f'<div class="deck-intro wrap"><p class="crumbs"><a href="index.html">Портфель</a></p>'
             f'<p class="deck-lede">{ty(lede)}</p>'
             f'<p class="deck-acts">{pdf_link("Скачать PDF", size=True, cls="deck-dl")}</p></div>')
    body = (intro + '\n' + deck_html + '\n' + d_ui(n, ''.join(rail), pdf_link('PDF'))
            + '\n<p class="vh" aria-live="polite" data-deck-live></p>\n')
    boot = ("document.documentElement.classList.add('deck-page');"
            f"try{{if(CSS.supports('width','1cqw')&&matchMedia('{STAGE_MQ}').matches)"
            "document.documentElement.classList.add('deck-stage')}catch(e){}"
            "addEventListener('load',function(){var r=document.documentElement;"
            "if(!r.classList.contains('deck-js'))r.classList.remove('deck-stage')})")
    head = (f'\n<link rel="stylesheet" href="assets/deck.css">\n<script>{boot}</script>'
            '\n<script src="assets/deck.js" defer></script>')
    return page(path='presentation.html', title=f'Презентация для инвесторов — {BRAND}',
                desc=f'Команда «{BRAND}»: проблема, продукты, эффект для заказчика, рынок, пилоты и команда '
                     f'на {n} слайдах. Каждая цифра со ссылкой на источник.',
                body=body, depth=0, head_extra=head, og=OG_DECK)


def build_forks():
    groups = []
    for g, names in FORK_GROUPS:
        li = ''.join(
            f'<li><a href="https://github.com/{OWNER}/{esc(n)}">{esc(n)}</a>'
            + (f' — {ty(FORK_NOTE[n])}' if n in FORK_NOTE else '') + '</li>' for n in names)
        groups.append(f'<section><h2>{ty(g)}</h2><ul>{li}</ul></section>')
    n = sum(len(x[1]) for x in FORK_GROUPS)
    body = f'''
<div class="wrap">
<p class="crumbs"><a href="../index.html">Портфель</a></p>
<header class="p-head has-pa">
<h1>Форки</h1>
{head_art('stars', '../')}
<p class="lead">{ty(f'{n} копий чужих открытых проектов, в основном из экосистемы Ethereum. Команда держит их для изучения кода, в портфель разработок они не входят.')}</p>
<p class="muted">{ty(f'Проверка на {FORKS_AS_OF} года: в последних 300 коммитах каждого форка нет коммитов {OWNER}, кроме одного служебного в hive.')}</p>
</header>
<div class="forks">{''.join(groups)}</div>
</div>
'''
    return page(path='projects/forks.html', title=f'Форки чужих проектов — портфель «{BRAND}»',
                desc='Форки открытых проектов, которые команда держит для изучения кода.',
                body=body, depth=1)


def build_404():
    body = f'''
<div class="wrap"><header class="p-head has-pa">
<h1>Страница не найдена</h1>
{head_art('compass')}
<p class="lead">Такого адреса на сайте нет. Все разработки — на <a href="{BASE_PATH}">главной</a>.</p>
</header></div>'''
    s = page(path='404.html', title=f'Страница не найдена — {BRAND}', desc='Страница не найдена.',
             body=body, depth=0, head_extra='\n<meta name="robots" content="noindex">')
    # 404 открывается на любом адресе, поэтому пути к ресурсам абсолютные
    s = s.replace('href="assets/', f'href="{BASE_PATH}assets/').replace('src="assets/', f'src="{BASE_PATH}assets/')
    s = s.replace('href="index.html', f'href="{BASE_PATH}index.html').replace('href="projects/', f'href="{BASE_PATH}projects/')
    s = s.replace('href="cards.html', f'href="{BASE_PATH}cards.html')
    s = s.replace('href="presentation.html', f'href="{BASE_PATH}presentation.html')
    s = s.replace('href="#', f'href="{BASE_PATH}index.html#').replace(f'href="{BASE_PATH}index.html#main"', 'href="#main"')
    return s


def build_sitemap():
    urls = ['', 'presentation.html', 'cards.html'] + [f'projects/{p["slug"]}.html' for p in PROJECTS] + ['projects/forks.html']
    items = ''.join(f'<url><loc>{SITE_URL}{u}</loc><lastmod>{AS_OF_ISO}</lastmod></url>' for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>\n')


# ---------------------------------------------------------------- проверки
class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.refs = set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.add(a['id'])
        for k in ('href', 'src'):
            if a.get(k):
                self.refs.append(a[k])


def check_site(out):
    """Внутренние ссылки и якоря ведут на существующие файлы и элементы."""
    pages = {}
    for f in out.rglob('*.html'):
        ps = _Links()
        ps.feed(f.read_text(encoding='utf-8'))
        pages[f.resolve()] = ps
    bad = 0
    for f, ps in pages.items():
        for ref in ps.refs:
            u = urlsplit(ref)
            if u.scheme in ('http', 'https', 'mailto', 'data', 'javascript'):
                continue
            path = unquote(u.path)
            if not path:
                target = f
            elif path.startswith(BASE_PATH):
                target = (out / path[len(BASE_PATH):]).resolve()
            elif path.startswith('/'):
                bad += 1
                print(f'АБСОЛЮТНЫЙ ПУТЬ: {f.relative_to(out.resolve())}: {ref}')
                continue
            else:
                target = (f.parent / path).resolve()
            if target.is_dir():
                target = target / 'index.html'
            if not target.exists():
                bad += 1
                print(f'НЕТ ФАЙЛА: {f.relative_to(out.resolve())}: {ref}')
                continue
            if u.fragment and target.suffix == '.html' and u.fragment not in pages[target].ids:
                bad += 1
                print(f'НЕТ ЯКОРЯ: {f.relative_to(out.resolve())}: {ref}')
    print('внутренние ссылки проверены, ошибок:', bad)
    return bad


def check_repo_links(out, clones):
    """Каждая ссылка на файл или каталог репозитория должна вести на путь в клоне."""
    pat = re.compile(rf'https://github\.com/{OWNER}/([^/"]+)/(?:blob|tree)/main/([^"#]+)')
    cache, seen, bad = {}, set(), 0
    for f in out.rglob('*.html'):
        for repo, path in pat.findall(f.read_text(encoding='utf-8')):
            path = unquote(path)
            if (repo, path) in seen:
                continue
            seen.add((repo, path))
            if repo not in cache:
                d = Path(clones) / repo
                res = subprocess.run(['git', '-C', str(d), '-c', 'core.quotepath=off', 'ls-tree', '-r', '-t',
                                      '--name-only', 'HEAD'], capture_output=True, text=True)
                cache[repo] = set(res.stdout.split('\n'))
            if path not in cache[repo]:
                bad += 1
                print(f'НЕТ В РЕПОЗИТОРИИ: {repo}/{path}  ({f.name})')
    print(f'ссылки на репозитории проверены: {len(seen)}, ошибок: {bad}')
    return bad


# ---------------------------------------------------------------- сборка
def write_site(out):
    (out / 'projects').mkdir(parents=True, exist_ok=True)
    deck_page = build_deck()  # первой: главная ссылается на PDF с отпечатком слайдов
    (out / 'index.html').write_text(build_index(), encoding='utf-8')
    for i, p in enumerate(PROJECTS):
        (out / 'projects' / f'{p["slug"]}.html').write_text(build_project(i, p), encoding='utf-8')
    (out / 'projects' / 'forks.html').write_text(build_forks(), encoding='utf-8')
    (out / 'cards.html').write_text(build_cards(), encoding='utf-8')
    (out / 'presentation.html').write_text(deck_page, encoding='utf-8')
    (out / '404.html').write_text(build_404(), encoding='utf-8')
    (out / 'sitemap.xml').write_text(build_sitemap(), encoding='utf-8')
    (out / '.nojekyll').write_text('', encoding='utf-8')


def cover_slugs():
    """Проекты, у которых обложка ссылки снимается со страницы: название, лид и рисунок."""
    return [p['slug'] for p in PROJECTS if not p.get('deep')]


def covers_fp():
    """Отпечаток того, из чего сняты обложки проектов: название, лид, отрасль, рисунок."""
    rows = []
    for p in PROJECTS:
        row = [p['slug'], p['name'], p['title'], VERT[p['vertical']][1]]
        if not p.get('deep'):
            row.append(hashlib.sha256((ART_DIR / f'p-{p["slug"]}.avif').read_bytes()).hexdigest())
        rows.append(row)
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def check_shots():
    """PDF и обложки сняты с нынешних слайдов и страниц: отпечатки в data/shots.json совпадают."""
    try:
        got = json.loads(SHOTS.read_text(encoding='utf-8'))
    except FileNotFoundError:
        got = {}
    assets = DOCS / 'assets'
    want = {OG_MAIN[0], OG_DECK[0], *(f for f, _ in OG_PAGES.values()), *(f'og-{s}.jpg' for s in cover_slugs())}
    have = {f.name for f in assets.glob('og*.jpg')}
    for f in sorted(have - want):
        print(f'ЛИШНЯЯ ОБЛОЖКА: assets/{f} — её не открывает ни одна страница', file=sys.stderr)
    if have - want:
        return 1
    if (got.get('slides') == DECK_FP['fp'] and got.get('covers') == covers_fp()
            and (assets / PDF_FILE).exists() and not want - have):
        return 0
    print('PDF презентации и обложки ссылок сняты не с этих слайдов и страниц. '
          'Пересоберите их: node tools/shots.js', file=sys.stderr)
    return 1


def main():
    args = sys.argv[1:]
    if '--covers' in args:
        # для tools/shots.js: какие обложки снимать и каким отпечатком их пометить
        print(json.dumps({'fp': covers_fp(), 'slugs': cover_slugs()}))
        return
    out = DOCS
    write_site(out)
    print(f'страниц проектов: {len(PROJECTS)} | вывод: {out}')
    if '--for-shots' in args:
        return  # tools/shots.js снимет PDF и обложки, а проверки сделает сборка после них
    bad = check_site(out) + check_shots()
    if '--check' in args:
        bad += check_repo_links(out, args[args.index('--check') + 1])
    if bad:
        sys.exit(1)


if __name__ == '__main__':
    main()
