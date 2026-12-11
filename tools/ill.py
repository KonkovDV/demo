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
}


def icon(name):
    """Иконка шага. Рядом всегда стоит заголовок, поэтому программы
    чтения с экрана её пропускают."""
    return ('<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
            f'{ICONS[name]}</svg>')
