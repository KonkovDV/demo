"""Иллюстрации и иконки из макета Figma.

Файлы в art/ — экспорт кадров Figma, сжатый SVGO. Их цвета совпадают
с палитрой макета, а site.css подменяет каждый цвет переменной темы.
Поэтому SVG встраивается прямо в страницу: так одна и та же картинка
работает в светлой и тёмной теме.

Иконки шагов короткие, их геометрия записана здесь же. Сетка 24 × 24,
линия 1,75, скруглённые концы и углы, цвет из currentColor.
"""
from pathlib import Path

from typo import esc

ART = Path(__file__).resolve().parent.parent / 'art'


def svg(name, label=None):
    """Встроенный SVG. С подписью — картинка для чтения с экрана,
    без подписи — оформление, которое программы чтения пропускают."""
    s = (ART / f'{name}.svg').read_text(encoding='utf-8').strip()
    if not s.startswith('<svg '):
        raise ValueError(f'art/{name}.svg: ожидался корневой <svg>')
    attrs = f' role="img" aria-label="{esc(label)}"' if label else ' aria-hidden="true"'
    return '<svg' + attrs + s[4:]


def pair(name, label_wide, label_narrow):
    """Большая композиция для широкого экрана и плитка для узкого:
    на телефоне подписи большой картинки стали бы слишком мелкими."""
    return (f'<div class="ill-d">{svg(name + "-hero", label_wide)}</div>'
            f'<div class="ill-m">{svg(name + "-tile", label_narrow)}</div>')


ICONS = {
    # AeroBIM: модель, правила, документы, решение
    'model': '<path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z"/><path d="M4.2 7.5 12 12l7.8-4.5M12 12v9"/>',
    'rules': ('<path d="m4 7 1.8 1.8L9.2 5.3M12.5 7H20M4 13.5l1.8 1.8 3.4-3.5M12.5 13.5H20'
              'M4.5 19.5h4M12.5 19.5H17"/>'),
    'sheet': ('<path d="M14.5 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7.5z"/>'
              '<path d="M14.5 3v4.5H19M8.5 12.5h7M8.5 16h4.5"/>'),
    'decision': '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="m8 12.3 2.8 2.8L16 9.6"/>',
    # OpenRebar: карта площади, шаг стержней, ячейки проверки, раскрой хлыстов
    'map': ('<rect x="3.5" y="3.5" width="17" height="17" rx="3"/>'
            '<path d="M3.5 10c2.8-2 5.7 2 8.5 0s5.7-2 8.5 0M3.5 15.5c2.8-2 5.7 2 8.5 0s5.7-2 8.5 0"/>'),
    'pitch': '<path d="M4.5 4v16M19.5 4v16"/><path d="M8 12h8M10.5 9.5 8 12l2.5 2.5M13.5 9.5 16 12l-2.5 2.5"/>',
    'cells': ('<rect x="3.5" y="3.5" width="17" height="17" rx="3"/>'
              '<path d="M9.17 3.5v17M14.83 3.5v17M3.5 9.17h17M3.5 14.83h17"/>'
              '<rect x="14.83" y="9.17" width="5.67" height="5.67" fill="currentColor" fill-opacity=".3" stroke="none"/>'),
    'cut': ('<rect x="3" y="5.5" width="18" height="5" rx="2.5"/><rect x="3" y="13.5" width="18" height="5" rx="2.5"/>'
            '<path d="M12.5 4.5v7M8 12.5v7M15.5 12.5v7"/>'),
    # Отрасли на странице карточек
    'v-construction': '<path d="M3.5 20.5h17M6 20.5V9.2L12 4.5l6 4.7v11.3"/><path d="M10 20.5v-5h4v5M9.5 11h5"/>',
    'v-finance': '<path d="M3.5 9 12 4.5 20.5 9M5 9h14M6.5 9v8.5M10.2 9v8.5M13.8 9v8.5M17.5 9v8.5M4 20.5h16"/>',
    'v-planning': '<rect x="3.5" y="4" width="17" height="16" rx="3"/><path d="M7 9h6M10 12.5h7M7 16h5"/>',
    'v-enterprise': ('<path d="M20 12a7.5 7.5 0 0 1-11 6.6L4.5 19.8l1.1-4.2A7.5 7.5 0 1 1 20 12z"/>'
                     '<path d="M9 12h.01M12.5 12h.01M16 12h.01"/>'),
    'v-geo': ('<circle cx="12" cy="12" r="8.5"/>'
              '<path d="M3.5 12h17M12 3.5c2.5 2.4 3.8 5.2 3.8 8.5s-1.3 6.1-3.8 8.5c-2.5-2.4-3.8-5.2-3.8-8.5S9.5 5.9 12 3.5z"/>'),
    'v-energy': '<path d="M12 3.5s6 6.3 6 10.5a6 6 0 0 1-12 0c0-4.2 6-10.5 6-10.5z"/><path d="M9.6 14.4a2.6 2.6 0 0 0 2.4 2.4"/>',
    'v-robotics': ('<rect x="5" y="8" width="14" height="11" rx="3"/>'
                   '<path d="M12 4.5V8M9.5 12.8h.01M14.5 12.8h.01M9.5 16h5M3 12.5v3M21 12.5v3"/>'),
    'v-health': ('<path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.4 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z"/>'
                 '<path d="M7.5 12.5h2.6l1.4-2.5 2 4 1.3-1.5h1.7"/>'),
    'v-science': '<path d="M17 5H7l5.5 7L7 19h10"/>',
    'v-other': '<path d="M12 4.5l2.1 4.8 5.3.5-4 3.5 1.2 5.2L12 15.8l-4.6 2.7 1.2-5.2-4-3.5 5.3-.5z"/>',
    # Схема сути: что продукт берёт на входе и что получает заказчик
    'in': ('<path d="M12 3.5V12M8.5 8.5 12 12l3.5-3.5"/>'
           '<path d="M3.5 13.5h4.3l1.4 2.5h5.6l1.4-2.5h4.3V18a2.5 2.5 0 0 1-2.5 2.5H6A2.5 2.5 0 0 1 3.5 18z"/>'),
    'result': '<circle cx="12" cy="12" r="8.5"/><path d="m8.3 12.2 2.6 2.6 4.8-5"/>',
    # Кнопки пошагового разбора
    'play': '<path d="M8 5.5v13l10-6.5z" fill="currentColor"/>',
    'pause': '<path d="M8.5 5.5v13M15.5 5.5v13" stroke-width="3"/>',
    'replay': '<path d="M4.5 12a7.5 7.5 0 1 0 2.3-5.4"/><path d="M4.5 4.5v4h4"/>',
    'prev': '<path d="m14.5 6-6 6 6 6"/>',
    'next': '<path d="m9.5 6 6 6-6 6"/>',
}


def icon(name, cls=''):
    """Иконка шага. Рядом всегда стоит заголовок, поэтому программы
    чтения с экрана её пропускают."""
    c = f'ic {cls}' if cls else 'ic'
    return (f'<svg class="{c}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
            f'{ICONS[name]}</svg>')
