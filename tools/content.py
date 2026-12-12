"""Общие данные сайта: команда, отрасли, адреса, форки.

Тексты проектов лежат в projects_a.py и projects_b.py, глубокие страницы
AeroBIM и OpenRebar — в deep.py. Ссылки на файлы строит gh(), чтобы адреса
репозиториев были в одном месте.
"""

from urllib.parse import quote

BRAND = 'Код будущего'
OWNER = 'KonkovDV'
SITE_REPO = 'demo'
SITE_URL = f'https://konkovdv.github.io/{SITE_REPO}/'
BASE_PATH = f'/{SITE_REPO}/'
AS_OF = '12 декабря 2026'
AS_OF_ISO = '2026-12-12'
# Дата проверки форков на чужие коммиты.
FORKS_AS_OF = '11 декабря 2026'


# Оценка рынка инженерного ПО за 2025 год: «Системный софт», публикация ComNews 29.01.2026.
MARKET_ENG_SRC = ('https://www.comnews.ru/digital-economy/content/243505/2026-01-29/2026-w05/1012/importoza'
                  'meschenie-i-cifrovizaciya-obespechili-rost-rynka-inzhenernogo-softa')


def gh(repo, path=''):
    """Ссылка на файл или каталог репозитория на GitHub."""
    base = f'https://github.com/{OWNER}/{repo}'
    if not path:
        return base
    kind = 'tree' if path.endswith('/') else 'blob'
    return f'{base}/{kind}/main/{quote(path.rstrip("/"), safe="/")}'


# Порядок отраслей = порядок разделов на главной.
VERTICALS = [
    ('construction', 'Стройка и надзор',
     'Проверка проекта до экспертизы: модель, чертежи, армирование и документация трёх стадий.'),
    ('finance', 'Банки',
     'Проверка полномочий представителя компании и кредиты под лимиты Банка России.'),
    ('planning', 'Планирование производства и сетей',
     'Ядро SynAPS и пять отраслевых продуктов: графики, которые проверяет независимый контролёр.'),
    ('enterprise', 'Корпоративный ИИ',
     'Ответы по регламентам, ядро для ИИ-агентов и найм по подтверждённым навыкам.'),
    ('geo', 'Гео и экология',
     'Спутниковые снимки и лазерная съёмка: инвазивные растения и археологическая разведка.'),
    ('energy', 'Нефть и газ',
     'Ранние сигналы для скважин, бурения и трубопроводов, отбор попутных вод.'),
    ('robotics', 'Роботы и транспорт',
     'Резервная навигация беспилотного трамвая и гуманоидный робот-сортировщик.'),
    ('health', 'Медицина и биология',
     'Тренажёр для бионического протеза и проверка анализа генома.'),
    ('science', 'Математика',
     'Машинная проверка доказательств и рабочее место для открытых задач.'),
    ('other', 'Другое',
     'Консалтинг и соревнование игровых ботов.'),
]

# Портрет: фото docs/assets/team/<key>.avif или .webp, если оно есть, иначе знак team-<key>
# из docs/assets/art (штурвал и гироскоп, сгенерированы в Figma).
TEAM = [
    {
        'key': 'konkov',
        'name': 'Дмитрий Коньков',
        'role': 'Капитан, архитектор',
        'text': 'Ставит задачи, проектирует ядра, правила и модели, ведёт машинное обучение '
                'и спутниковые данные. Отвечает за все 29 разработок.',
    },
    {
        'key': 'konkova',
        'name': 'Елена Конькова',
        'role': 'Системный инженер',
        'text': 'Требования и риски, методика измерений, испытания и приёмка. Геоинформатика ИнваРадара. '
                'МГТУ им. Н. Э. Баумана, «Биотехнические и медицинские аппараты и системы».',
    },
]

CONTACT = {
    'name': 'Дмитрий Коньков',
    'email': 'konkov-dmitrij@yandex.ru',
    'github': f'https://github.com/{OWNER}',
}

# Форки чужих проектов. Проверка 11.12.2026: среди последних 300 коммитов
# каждого форка нет коммитов KonkovDV, кроме одного служебного в hive.
FORK_GROUPS = [
    ('Клиенты Ethereum', ['go-ethereum', 'reth', 'erigon', 'nethermind', 'besu',
                          'prysm', 'lighthouse', 'teku', 'lodestar', 'nimbus-eth1',
                          'nimbus-eth2', 'grandine']),
    ('Компиляторы и виртуальная машина', ['solidity', 'vyper', 'evmone']),
    ('Спецификации и тесты Ethereum', ['EIPs', 'execution-specs', 'consensus-specs',
                                       'execution-apis', 'execution-spec-tests',
                                       'consensus-spec-tests', 'tests', 'retesteth',
                                       'hive']),
    ('Прочее', ['public-disclosures', 'BIMCraft', 'gptheist', 'fluffy']),
]
FORK_NOTE = {
    'hive': 'один служебный коммит KonkovDV от 19 октября 2026 года: тестовые файлы FinPhoenix.',
}
