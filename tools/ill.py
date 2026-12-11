"""Иллюстрации из макета Figma.

Файлы в art/ — экспорт кадров Figma, сжатый SVGO. Их цвета совпадают
с палитрой макета, а site.css подменяет каждый цвет переменной темы.
Поэтому SVG встраивается прямо в страницу: так одна и та же картинка
работает в светлой и тёмной теме.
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
