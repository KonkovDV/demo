"""Сборка сайта-портфеля «Код будущего».

    python3 tools/build.py                  # собрать сайт в docs/
    python3 tools/build.py --check <клоны>  # и сверить ссылки на файлы репозиториев

Тексты лежат в content.py, projects_a.py, projects_b.py и deep.py, метрики
репозиториев — в data/repos.json (их пересчитывает tools/metrics.py),
иллюстрации из макета Figma — в art/ (их встраивает tools/ill.py).
Результат — статический сайт в docs/, его публикует GitHub Pages.
"""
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
from content import (AS_OF, AS_OF_ISO, BASE_PATH, BRAND, CONTACT, FORK_GROUPS,  # noqa: E402
                     FORK_NOTE, OWNER, SITE_REPO, SITE_URL, TEAM, VERTICALS, gh)
from projects_a import PROJECTS_A  # noqa: E402
from projects_b import PROJECTS_B  # noqa: E402
from typo import NB, dfmt, esc, num, plural, ty  # noqa: E402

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
OG_MAIN = ('og.png', f'{BRAND}: проверяемый ИИ для стройки, банков и промышленности')
OG_PAGES = {
    'aerobim': ('og-aerobim.png', 'AeroBIM: модель IFC и лист КЖ-12 расходятся в защитном слое, 30 и 40 мм'),
    'openrebar': ('og-openrebar.png', 'OpenRebar: изометрия плиты с раскладкой 26 стержней'),
}

HEADER_LINKS = [('effects', 'Эффект'), ('construction', 'Стройка'), ('portfolio', 'Портфель'),
                ('pilots', 'Пилоты'), ('team', 'Команда'), ('contact', 'Контакты')]


def page(*, path, title, desc, body, depth, head_extra='', og=None):
    pre = '../' * depth
    og_img, og_alt = og or OG_MAIN
    home = f'{pre}index.html' if depth else ''
    url = SITE_URL + path
    nav = ' '.join(f'<a href="{home}#{a}">{t}</a>' for a, t in HEADER_LINKS)
    foot = ty(f'Метрики репозиториев посчитаны по клонам на {AS_OF} года скриптом tools/metrics.py: '
              'коммиты взяты из истории git, строки — непустые строки кода без сторонних библиотек и данных, '
              'тест-функции посчитаны по исходникам. Числа о продуктах взяты из README, отчётов и реестров '
              'утверждений, рядом с каждым стоит ссылка на источник. TRL и УГТ указаны по оценке команды.')
    foot = foot.replace('tools/metrics.py', '<code>tools/metrics.py</code>')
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
<link rel="stylesheet" href="{pre}assets/fonts.css">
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
<p class="foot-brand"><b>{BRAND}</b> · {ty(f'портфель разработок, данные на {AS_OF} года')}</p>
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
    eff = p['effect'][0][0] if p.get('effect') else ''
    eff_html = f'<p class="eff">{ty(eff)}</p>' if eff else ''
    return (f'<article class="card"><h3><a href="{href_to(p["slug"], depth)}">{ty(p["name"])}</a></h3>'
            f'{eff_html}<p>{ty(p["card"])}</p><p class="meta">{ty(p["stage"])}</p></article>')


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


# Эффект для заказчика на главной: число, что оно значит, как продукт его даёт, на чём основано.
GAINS = [
    ('aerobim', '5,8–11,5 млн ₽',
     'проценты по проектному кредиту за две недели задержки ввода жилого комплекса на 50 000 м²',
     'AeroBIM находит расхождения между моделью, листами и ведомостями до экспертизы, чтобы комплект '
     'не уходил на лишний круг согласования.',
     'иллюстративный расчёт по открытым данным'),
    ('openrebar', 'Один прогон',
     'от карты армирования до раскладки плиты, ведомости, раскроя и модели IFC4',
     'Недобор площади виден до выпуска чертежей, а снабжение заранее знает массу закупки.',
     'свойство продукта, показано на плите из репозитория'),
    ('mandat', '149 ₽ вместо 540 ₽',
     'за проверку полномочий представителя компании',
     '«Мандат» сводит МЧД, ЕГРЮЛ и устав в одно решение со статьёй закона. Около 45 млн ₽ эффекта '
     'в год для банка.',
     'финансовая модель проекта, базовый сценарий'),
    ('provable-credit', '+18,3 %',
     'прибыли от той же квоты Банка России на кредиты с высоким ПДН',
     'Движок подбирает сумму каждого кредита под лимит и соблюдает его в каждом прогоне.',
     'замер на открытых данных, условная экономика'),
    ('svod', '151 тыс. ₽ в месяц',
     'эффекта от ответов по регламентам, 6,7 ₽ на рубль затрат',
     'Сотрудники находят ответ сами, а служба качества не отвечает дважды на один вопрос.',
     'расчёт экономики проекта, базовый сценарий'),
    ('synaps-programplan', 'На 28–54 %',
     'меньше суммарная просрочка программы ОКР, чем у жадного плана',
     'Работы с общими специалистами и стендами сводятся в один проверенный план.',
     'замер на учебных программах до 64 ОКР'),
    ('invaradar', '×2,33 и ×3,25',
     'больше находок борщевика и золотарника на тот же обход',
     'Инспектор начинает с верхних 10 % площади по карте риска и выходит на участок с готовым нарядом.',
     'проверка на блоках вне обучения'),
    ('kontur', '132 параметра',
     'сверки проектной, рабочей и исполнительной документации',
     'Инспектор надзора проверяет готовые находки с файлом, страницей и областью на листе, а не тома.',
     'работает на стенде с учебным комплектом'),
]

SPOTLIGHT = [
    ('aerobim', [
        'Противоречия между моделью, листами и ведомостями находятся до подачи комплекта.',
        'Каждая находка приходит с GUID элемента, листом и пунктом требований.',
        'Решение эксперта пишется в журнал, замечания уходят в среду общих данных файлом BCF.',
        'Офлайн-сборка работает в контуре застройщика, ядро открыто под MIT.',
    ], 'Дефект в шве комплекта, пилот за восемь недель, рынок'),
    ('openrebar', [
        'Раскладка стержней с анкеровкой и нахлёстами по СП 63 за один прогон.',
        'Площадь проверяется в каждой ячейке, недобор виден до выпуска КЖ.',
        'Ведомость, раскрой, масса закупки и модель IFC4.',
        'Прогон повторяется байт в байт, каждое правило нормы связано с тестом.',
    ], 'Прогон на плите, раскрой, нормы, дорожная карта'),
]

OFFERS = [
    ('aerobim', 'Оплачиваемый пилот на 2 млн ₽: один корпус, одна ревизия, восемь недель. Заказчик получает '
                'протокол полноты, точности и времени на своём комплекте и проверенный импорт BCF.'),
    ('openrebar', 'Пилот с проектным бюро на реальных плитах: раскладка, ведомость и раскрой по картам '
                  'заказчика с проверкой площади в каждой ячейке.'),
    ('mandat', 'Теневой пилот на одной операции: 4–8 недель подготовки и шесть недель, когда «Мандат» '
               'проверяет те же пакеты, что и сотрудники, не влияя на решения.'),
    ('synaps-programplan', 'Пилот на обезличенной программе ОКР по критериям приёмки из плана пилота.'),
    ('synaps-gridplan', 'Пилот на данных одного РЭС: перечень выгрузок уже подготовлен.'),
    ('provable-credit', 'Пилот на обезличенной истории заявок банка без интеграции с его системами.'),
    ('svod', 'Прогон на вопросах заказчика и развёртывание в его контуре на одной видеокарте с 16 ГБ памяти.'),
    ('invaradar', 'Паспорт сезона для округа или префектуры: 490 тыс. ₽ без НДС в модели проекта, '
                  'с полевой проверкой очереди осмотров.'),
    ('kontur', 'Приёмка на комплектах надзорного органа: стенд поднимается одной командой, '
               'есть офлайн-сборка.'),
]


def build_index():
    hero_figs = [
        (str(AGG['repos']), f'{plural(AGG["repos"], "разработка", "разработки", "разработок")}: '
                            f'{AGG["public"]} в открытых репозиториях и одна в закрытом', None),
        (num(AGG['commits']), 'коммитов в открытых репозиториях', None),
        (approx_mln(AGG['loc']), 'строк кода без сторонних библиотек и данных', None),
        (approx_k(AGG['tests']), 'тест-функций в исходниках', None),
        (str(AGG['days']), f'дней с коммитами с {dfmt(AGG["first"], False)} по {dfmt(AGG["last"], False)}', None),
        (str(AGG['verticals']), 'отраслей, от стройки до геномики', None),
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

    m_mandat, m_fsp = REPOS['Mandat'], REPOS['fsp-talent']
    theses = [
        ('Спрос создают новые обязанности',
         'Застройщики ведут информационную модель, банки работают под лимитами Банка России на кредиты '
         'с высокой долговой нагрузкой, представители компаний приходят в банк с машиночитаемыми доверенностями, '
         'а с 1 марта 2026 года правообладатели земли обязаны бороться с борщевиком. Каждая обязанность — '
         'проверка, которую сегодня делают руками, и продукт снимает эту работу.',
         ['aerobim', 'provable-credit', 'mandat', 'invaradar']),
        ('Эффект считается в рублях и днях',
         'Проверка полномочий за 149 ₽ вместо 540 ₽ в модели «Мандата», 151 тыс. ₽ эффекта в месяц '
         'у «Свода», +18,3 % прибыли от той же кредитной квоты у Provable Credit. Каждый пилот начинается '
         'с метрики, которую стороны записывают до старта.',
         ['mandat', 'svod', 'provable-credit']),
        ('Платформы, а не разовые решения',
         'Ядро SynAPS уже несёт пять отраслевых продуктов. OpenRebar, AeroBIM и «Контур» складываются '
         'в линейку проверок для стройки, «Мандат» и Provable Credit — в банковскую, «Свод» и Vesta — '
         'в корпоративный ИИ.',
         ['synaps', 'aerobim', 'svod']),
        ('Команда быстро доводит идею до стенда',
         f'«Мандат» прошёл путь от первого коммита до живого стенда, релизов и Docker-образа за '
         f'{ndays(m_mandat)} {plural(ndays(m_mandat), "день", "дня", "дней")}, «ФСП Талант» — '
         f'{num(m_fsp["commits"])} коммитов за {ndays(m_fsp)} {plural(ndays(m_fsp), "день", "дня", "дней")}. '
         f'За 2026 год команда собрала {N_DEV} в {AGG["verticals"]} отраслях.',
         ['mandat', 'fsp-talent', 'synaps']),
    ]
    th_html = []
    for h, t, links in theses:
        ls = ', '.join(link_project(s) for s in links)
        th_html.append(f'<div><h3>{ty(h)}</h3><p>{ty(t)}</p><p class="small muted">Примеры: {ls}</p></div>')

    port = []
    for vkey, vname, vdesc in VERTICALS:
        ps = [p for p in PROJECTS if p['vertical'] == vkey]
        if not ps:
            continue
        cards = '\n'.join(card(p, 0) for p in ps)
        port.append(f'<div class="vert" id="v-{vkey}"><div class="vert-head"><h3>{ty(vname)}</h3>'
                    f'<p>{ty(vdesc)}</p></div><div class="cards">{cards}</div></div>')

    method = [
        ('Итог ставят правила и человек',
         'В «Контуре» языковая модель не пишет статус находки, в AeroBIM вердикт одинаков с моделью '
         'и без неё, в «Мандате» спорный случай уходит сотруднику с готовым досье. Заказчик получает '
         'решение, которое можно объяснить проверяющему.',
         ['kontur', 'aerobim', 'mandat']),
        ('Результат принимает независимый проверщик',
         'Расписания SynAPS, GridPlan и RepairFlow принимает отдельный проверщик, который не вызывает '
         'решатель. План уходит в работу, только когда проверщик не нашёл ни одного нарушения.',
         ['synaps', 'synaps-gridplan', 'synaps-repairflow']),
        ('У каждого числа есть команда воспроизведения',
         'Числа README в OpenRebar читаются из прогона, и CI останавливает сборку при расхождении; '
         'в «Эталоне» VCF совпадает побайтно в 12 сравнениях из 12. Заказчик и инвестор могут повторить '
         'любой замер сами.',
         ['openrebar', 'etalon', 'mandat']),
        ('Данные заказчика остаются у заказчика',
         'Офлайн-сборка в Docker, локальное распознавание и модели с открытыми весами работают на сервере '
         'заказчика, поэтому документы не покидают его контур.',
         ['kontur', 'svod', 'aerobim']),
        ('Пилот с метриками, записанными до старта',
         'Пороги полноты, точности и времени стороны подписывают до первого прогона, поэтому результат '
         'пилота читается однозначно.',
         ['aerobim', 'mandat', 'synaps-programplan']),
    ]
    meth_html = []
    for h, t, links in method:
        ls = ', '.join(link_project(s) for s in links)
        meth_html.append(f'<li><h3>{ty(h)}</h3><p>{ty(t)}</p><p class="small muted">Где посмотреть: {ls}</p></li>')

    rows = []
    for vkey, vname, _ in VERTICALS:
        ps = [p for p in PROJECTS if p['vertical'] == vkey]
        if not ps:
            continue
        rows.append(f'<tr class="grp-row"><th colspan="6" scope="colgroup">{ty(vname)}</th></tr>')
        for p in ps:
            m = metrics(p)
            commits = num(m['commits']) if m else '—'
            per = period(m) if m else 'закрытый репозиторий'
            rows.append(
                f'<tr><th scope="row">{link_project(p["slug"])}</th>'
                f'<td data-label="Стадия">{ty(p["stage"])}</td>'
                f'<td data-label="Контекст">{ty(p["context"])}</td>'
                f'<td data-label="Лицензия">{ty(p["license"])}</td>'
                f'<td class="num" data-label="Коммитов">{commits}</td>'
                f'<td data-label="Период">{per}</td></tr>')

    offer_html = '\n'.join(f'<li><b>{link_project(s)}</b>{ty(t)}</li>' for s, t in OFFERS)
    team_html = '\n'.join(
        f'<div><h3>{ty(t["name"])}</h3><p class="role">{ty(t["role"])}</p><p>{ty(t["text"])}</p></div>'
        for t in TEAM)

    tl = json.dumps(timeline_data(), ensure_ascii=False, separators=(',', ':'))
    mail = CONTACT['email']
    body = f'''
<section class="hero"><div class="wrap">
<p class="eyebrow">Инвесторам и заказчикам</p>
<h1>{ty('Проверяемый ИИ для стройки, банков и промышленности')}</h1>
<p class="lead">{ty(f'Команда «{BRAND}» за 2026 год собрала {N_DEV}. Каждая снимает с заказчика ручную проверку: сверку проектного комплекта перед экспертизой, проверку полномочий представителя в банке, план производства или ремонтов. Итог ставят правила и человек, а каждое число на этом сайте ведёт к файлу в репозитории.')}</p>
<ul class="actions"><li><a href="#construction">{ty('Стройка: AeroBIM и OpenRebar')}</a></li><li><a href="#pilots">Условия пилотов</a></li><li><a href="mailto:{mail}">Написать команде</a></li></ul>
{fig_list(hero_figs, 'figs big')}
</div></section>

<section id="effects"><div class="wrap">
<div class="section-head"><h2>Что получают заказчики</h2><p>{ty('Эффект продуктов в рублях, днях и находках. Под каждой цифрой указано, на чём она основана: замер, финансовая модель проекта или иллюстративный расчёт.')}</p></div>
<ul class="gains">{''.join(gains)}</ul>
</div></section>

<section id="construction"><div class="wrap">
<div class="section-head"><h2>{ty('Стройка: от расчёта до экспертизы')}</h2><p>{ty('Два продукта закрывают путь, на котором сегодня теряются недели. OpenRebar превращает расчёт в раскладку плиты, AeroBIM сверяет весь комплект перед экспертизой, и оба передают друг другу проверяемые файлы.')}</p></div>
{deep.chain(None, 'projects/')}
<div class="prods">{''.join(prods)}</div>
<p class="small muted">{ty('Для надзорных органов есть «Контур»: он сверяет проектную, рабочую и исполнительную документацию по 132 параметрам.')} {link_project('kontur')}</p>
</div></section>

<section id="thesis"><div class="wrap">
<div class="section-head"><h2>Почему это интересно инвестору</h2></div>
<div class="theses">{''.join(th_html)}</div>
</div></section>

<section id="portfolio"><div class="wrap">
<div class="section-head"><h2>Все разработки по отраслям</h2><p>{ty(f'{N_DEV}, у каждой своя страница: что получает заказчик, как это работает, что уже измерено, кто покупатель и какой следующий шаг.')}</p></div>
<figure class="chart">
<div class="chart-title">Портфель на шкале времени</div>
<div class="tl" id="timeline" aria-describedby="tl-cap"><noscript><p class="muted">{ty('Шкала времени рисуется скриптом. Те же даты и число коммитов есть в таблице готовности ниже.')}</p></noscript></div>
<figcaption id="tl-cap">{ty('По строке на открытый репозиторий, по отраслям. Линия идёт от первого до последнего коммита, засечка отмечает день с коммитами, её высота растёт с их числом. Наведите курсор или нажмите на строку, чтобы открыть страницу проекта.')}</figcaption>
</figure>
<script type="application/json" id="timeline-data">{tl}</script>
{''.join(port)}
</div></section>

<section id="method"><div class="wrap">
<div class="section-head"><h2>Почему результатам можно доверять</h2><p>{ty('Пять правил, общих для всего портфеля. Они делают результат каждого продукта проверяемым для заказчика, эксперта и инвестора.')}</p></div>
<ul class="method">{''.join(meth_html)}</ul>
</div></section>

<section id="readiness"><div class="wrap">
<div class="section-head"><h2>Готовность продуктов</h2><p>{ty('Стадию каждый репозиторий формулирует сам, коммиты и период взяты из истории git.')}</p></div>
<div class="table-wrap"><table class="stack">
<thead><tr><th scope="col">Проект</th><th scope="col">Стадия</th><th scope="col">Контекст</th><th scope="col">Лицензия</th><th scope="col" class="num">Коммитов</th><th scope="col">Период</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody></table></div>
</div></section>

<section id="pilots"><div class="wrap">
<div class="section-head"><h2>С чего начать</h2><p>{ty('Условия пилотов уже записаны в репозиториях. Форму участия — пилот с отраслевым заказчиком, грант или инвестиции в отдельную линейку — обсуждаем лично.')}</p></div>
<ul class="offer">{offer_html}</ul>
</div></section>

<section id="team"><div class="wrap">
<div class="section-head"><h2>{ty(f'Команда «{BRAND}»')}</h2><p>{ty('Два инженера с разделённой ответственностью: один отвечает за архитектуру и правила, другой — за измерения, проверку и приёмку.')}</p></div>
<div class="team">{team_html}</div>
</div></section>

<section id="contact"><div class="wrap">
<div class="section-head"><h2>Контакты</h2><p>{ty('Напишите, какой продукт вам интересен, — пришлём презентацию и условия пилота.')}</p></div>
<p class="contact-line"><a href="mailto:{mail}">{mail}</a></p>
<p>{ty(CONTACT['name'])} · <a href="{CONTACT['github']}">github.com/{OWNER}</a></p>
</div></section>
'''
    org = {
        '@context': 'https://schema.org', '@type': 'Organization', 'name': BRAND, 'url': SITE_URL,
        'email': f'mailto:{mail}', 'sameAs': [CONTACT['github']],
        'member': [{'@type': 'Person', 'name': t['name'], 'jobTitle': t['role']} for t in TEAM],
    }
    ld = f'\n<script type="application/ld+json">{json.dumps(org, ensure_ascii=False)}</script>'
    return page(path='', title=f'{BRAND} — проверяемый ИИ для стройки, банков и промышленности',
                desc=f'Команда «{BRAND}»: {N_DEV} 2026 года для стройки, банков, планирования, '
                     'корпоративного ИИ, гео и нефтегаза. У каждого продукта — эффект для заказчика и ссылки на файлы.',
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
    rows = [(name, f'{machines} станков, сидов {seeds}', median(xs)) for name, machines, seeds, xs in SYNAPS_SCALE]
    trs = [(name, machines, seeds, '; '.join(f'{x:.2f}'.replace('.', ',') for x in xs))
           for name, machines, seeds, xs in SYNAPS_SCALE]
    src = gh('SynAPS', 'benchmark/BENCHMARK_EVIDENCE_COVER_2026_08_26.md')
    caption = (ty('Конфигурация RHC-GREEDY-COVER: на каждом завершённом сиде поставлены все операции, '
                  'независимый проверщик нашёл 0 нарушений. На 100 тыс. операций один сид остановлен '
                  'через 8 минут, медиана посчитана по двум другим.') + ' ' + deep.src(src))
    return deep.bars(rows, 80.0, 'Время построения расписания, медиана по сидам, секунды', caption, sec,
                     reserve='4.5rem', table=(['Масштаб', 'Станков', 'Сидов', 'Время по сидам, с'], trs),
                     summary='Таблица по сидам')


def repo_parts(p):
    m = metrics(p)
    if m is None:
        return None
    kv = [('Коммитов', num(m['commits'])), ('Период', period(m)),
          ('Дней с коммитами', num(len(m['days']))), ('Строк кода', num(m['loc_total']))]
    if m['tests']:
        kv.append(('Тест-функций в исходниках', num(m['tests'])))
    if m.get('lean_theorems'):
        kv.append(('Теорем Lean', num(m['lean_theorems'])))
    kv.append(('Workflow CI', num(m['workflows'])))
    kv.append(('Документов Markdown', num(m['docs_md'])))
    kv_html = '<dl class="kv">' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in kv) + '</dl>'
    langs = sorted(m['loc'].items(), key=lambda x: -x[1])
    total = m['loc_total'] or 1
    shown = [(k, v) for k, v in langs if v / total >= 0.01][:6]
    if shown:
        li = ''.join(
            f'<li><span>{esc(k)}</span><span class="bar" aria-hidden="true"><i style="width:{v / total * 100:.1f}%"></i></span>'
            f'<span class="pct">{round(v / total * 100)}{NB}%</span></li>' for k, v in shown)
        lang_html = f'<ul class="langs" aria-label="Доля языков в строках кода">{li}</ul>'
    else:
        lang_html = '<p class="note">В репозитории документы и данные, кода нет.</p>'
    note = (f'<p class="note">{ty("Посчитано по клону на " + AS_OF + " года: строки — непустые строки кода; тест-функции — счёт по исходникам, параметризованный тест считается один раз.")}</p>')
    return kv_html, lang_html, note


def repo_block(p):
    parts = repo_parts(p)
    if parts is None:
        return ('<h2>Репозиторий</h2><p class="muted">Закрытый репозиторий: код и история '
                'показываются по запросу.</p>')
    kv_html, lang_html, note = parts
    return f'<h2>Репозиторий в цифрах</h2>{kv_html}{lang_html}{note}'


def image_figure(p):
    im = p.get('image')
    if not im:
        return ''
    kind = im.get('kind', 'photo')
    w, h = img_size(DOCS / 'assets' / 'img' / im['src'])
    cap = f'<figcaption>{ty(im["caption"])}</figcaption>' if im.get('caption') else ''
    return (f'<figure class="shot"><div class="plate{" logo" if kind == "logo" else ""}">'
            f'<img src="../assets/img/{im["src"]}" alt="{esc(im["alt"])}" width="{w}" height="{h}" '
            f'loading="lazy" decoding="async"></div>{cap}</figure>')


def build_project(i, p):
    vname = VERT[p['vertical']][1]
    facts = [('Стадия', p['stage']), ('Контекст', p['context']), ('Лицензия', p['license'])]
    facts_html = ''.join(f'<div><dt>{k}</dt><dd>{ty(v)}</dd></div>' for k, v in facts)
    links = ''.join(f'<li><a href="{esc(u)}">{ty(t)}</a></li>' for t, u in p['links'])
    actions = f'<ul class="actions">{links}</ul>' if links else ''
    head = f'''<p class="crumbs"><a href="../index.html">Портфель</a> / <a href="../index.html#v-{p['vertical']}">{ty(vname)}</a></p>
<header class="p-head">
<h1>{ty(p['name'])}</h1>
<p class="lead">{ty(p['title'])}</p>
<dl class="facts">{facts_html}</dl>
{actions}
</header>'''
    figs = (f'<div class="keyfigs"><h2>Ключевые цифры</h2>{fig_list(p["figures"])}</div>'
            if p['figures'] else '')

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
            kv_html, lang_html, note = parts
            repo_ch = deep.chapter('repo', 'Репозиторий в цифрах', '',
                                   f'<div class="duo"><div>{kv_html}</div><div>{lang_html}{note}</div></div>')
            items = items + [('repo', 'Репозиторий')]
        body = f'''
<div class="wrap">
{head}
{deep.hero(p['deep'])}
{deep.toc(items)}
</div>
{effect_band(p)}
<div class="wrap">{figs.replace('class="keyfigs"', 'class="keyfigs end"', 1)}</div>
{chapters}
{repo_ch}
{rel_html}
{pn}
'''
    else:
        def ul(items):
            return '<ul>' + ''.join(f'<li>{ty(x)}</li>' for x in items) + '</ul>'
        stack = ''.join(f'<li>{ty(s)}</li>' for s in p['stack'])
        chart = synaps_chart() if p.get('chart') == 'synaps' else ''
        next_html = ''
        if p['next'] and p['next'] != '—':
            next_html = f'<section><h2>Следующий шаг</h2><p class="next-step">{ty(p["next"])}</p></section>'
        body = f'''
<div class="wrap">
{head}
</div>
{effect_band(p)}
<div class="wrap">
{figs}
{image_figure(p)}
{chart}
<div class="p-grid">
<div class="p-main">
<section><h2>Задача заказчика</h2><p>{ty(p['problem'])}</p></section>
<section><h2>Как это работает</h2>{ul(p['solution'])}<ul class="stack-list" aria-label="Технологии">{stack}</ul></section>
<section><h2>Что уже работает</h2>{ul(p['proof'])}</section>
<section><h2>Покупатель и рынок</h2>{ul(p['market'])}</section>
<section><h2>Рамки текущей стадии</h2>{ul(p['limits'])}</section>
{next_html}
</div>
<aside class="p-side">{repo_block(p)}</aside>
</div>
</div>
{rel_html}
{pn}
'''
    return page(path=f'projects/{p["slug"]}.html', title=f'{p["name"]} — портфель «{BRAND}»',
                desc=p['card'], body=body, depth=1, og=OG_PAGES.get(p['slug']))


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
<header class="p-head">
<h1>Форки</h1>
<p class="lead">{ty(f'{n} форков открытых проектов, в основном клиентов, компиляторов и спецификаций Ethereum. Команда держит их для изучения кода, в портфель разработок они не входят.')}</p>
<p class="muted">{ty(f'Проверка на {AS_OF} года: в последних 300 коммитах каждого форка нет коммитов {OWNER}, кроме одного служебного в hive.')}</p>
</header>
<div class="forks">{''.join(groups)}</div>
</div>
'''
    return page(path='projects/forks.html', title=f'Форки чужих проектов — портфель «{BRAND}»',
                desc='Форки открытых проектов, которые команда держит для изучения кода.',
                body=body, depth=1)


def build_404():
    body = f'''
<div class="wrap"><header class="p-head">
<h1>Страница не найдена</h1>
<p class="lead">Такого адреса на сайте нет. Все разработки — на <a href="{BASE_PATH}">главной</a>.</p>
</header></div>'''
    s = page(path='404.html', title=f'Страница не найдена — {BRAND}', desc='Страница не найдена.',
             body=body, depth=0, head_extra='\n<meta name="robots" content="noindex">')
    # 404 открывается на любом адресе, поэтому пути к ресурсам абсолютные
    s = s.replace('href="assets/', f'href="{BASE_PATH}assets/').replace('src="assets/', f'src="{BASE_PATH}assets/')
    s = s.replace('href="index.html', f'href="{BASE_PATH}index.html').replace('href="projects/', f'href="{BASE_PATH}projects/')
    s = s.replace('href="#', f'href="{BASE_PATH}index.html#').replace(f'href="{BASE_PATH}index.html#main"', 'href="#main"')
    return s


def build_sitemap():
    urls = [''] + [f'projects/{p["slug"]}.html' for p in PROJECTS] + ['projects/forks.html']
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
    (out / 'index.html').write_text(build_index(), encoding='utf-8')
    for i, p in enumerate(PROJECTS):
        (out / 'projects' / f'{p["slug"]}.html').write_text(build_project(i, p), encoding='utf-8')
    (out / 'projects' / 'forks.html').write_text(build_forks(), encoding='utf-8')
    (out / '404.html').write_text(build_404(), encoding='utf-8')
    (out / 'sitemap.xml').write_text(build_sitemap(), encoding='utf-8')
    (out / '.nojekyll').write_text('', encoding='utf-8')


def main():
    args = sys.argv[1:]
    out = DOCS
    write_site(out)
    print(f'страниц проектов: {len(PROJECTS)} | вывод: {out}')
    bad = check_site(out)
    if '--check' in args:
        bad += check_repo_links(out, args[args.index('--check') + 1])
    if bad:
        sys.exit(1)


if __name__ == '__main__':
    main()
