"""Картинки-метафоры: слайды, разделы главной, страницы проектов и команда.

Исходники сгенерированы в Figma и собраны на странице макета «01 Иллюстрации
и метафоры»: светящиеся бирюзовые линии на чёрном. Скрипт делает из каждого
PNG файлы AVIF в docs/assets/art:

  <имя>.avif        для тёмной темы и презентации: чёрный фон становится
                    прозрачным, свечение ложится на любой тёмный фон;
  <имя>-light.avif  для светлой темы: те же линии тёмной бирюзой,
                    коралловая точка становится бордовой, как на сайте.

Рисунки страниц проектов называются p-<адрес проекта>, знаки команды —
team-<фамилия>. AVIF выбран потому, что сохраняет мягкий ореол без ступенек
и весит десятки килобайт; WebP с прозрачностью давал ступеньки или в разы
больший вес.

Запуск:  python3 tools/art.py <папка с PNG из Figma>
Скрипт берёт из папки те исходники, что в ней есть, остальные пропускает.
Нужны Pillow и numpy (pip install pillow numpy). Сборке сайта они не нужны:
build.py берёт готовые файлы из docs/assets/art.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

OUT = Path(__file__).resolve().parent.parent / 'docs' / 'assets' / 'art'

# имя исходника → (имя на сайте, наибольшая сторона, обрезать по рисунку, нужен ли светлый вариант)
ART = {
    'hero': ('tower', 1100, False, True),
    'problem': ('hourglass', 640, True, False),
    'approach': ('scales', 640, True, True),
    'banks': ('key', 640, True, False),
    'planning': ('orbit', 640, True, False),
    'effect': ('ripple', 640, True, True),
    'whynow': ('dawn', 640, True, True),
    'market': ('compass', 640, True, True),
    'traction': ('stars', 640, True, True),
    'portfolio': ('cells', 640, True, True),
    'pilots': ('sprout', 640, True, True),
    'team': ('tools', 640, True, True),
    'contact': ('bridge', 800, True, True),
}
# Страницы проектов: исходник назван адресом проекта. У AeroBIM и OpenRebar
# свои подробные иллюстрации, им метафора не нужна.
PROJECT_ART = (
    'kontur', 'mandat', 'provable-credit', 'synaps', 'synaps-gridplan', 'synaps-repairflow',
    'synaps-programplan', 'synaps-mobiroute', 'synaps-signplan', 'svod', 'vesta', 'lime',
    'fsp-talent', 'invaradar', 'expds-koz3', 'wellguard-os', 'drillguard-os', 'brinevalue-os',
    'open-integrity-twin', 'railbreak', 'deftsort', 'synergy', 'etalon', 'omega-math',
    'hod-mysli-2026-alphabet', 'rightrack', 'snow',
)
ART.update({slug: (f'p-{slug}', 640, True, True) for slug in PROJECT_ART})
# Знаки команды вместо портретов, пока нет фотографий. Они стоят в тёмном круге
# в обеих темах, поэтому светлый вариант им не нужен.
ART.update({name: (name, 360, True, False) for name in ('team-konkov', 'team-konkova')})

INK = np.array([0x0b, 0x6e, 0x78]) / 255      # --link светлой темы
INK_DEEP = np.array([0x05, 0x3a, 0x40]) / 255  # самые яркие линии
CLARET = np.array([0x99, 0x0f, 0x3d]) / 255    # --claret светлой темы


def split(rgb):
    """Чёрный фон в прозрачность: альфа — яркость, цвет — без примеси чёрного."""
    v = np.clip((rgb - 0.02) / 0.98, 0, 1)
    a = v.max(axis=2)
    c = np.where(a[..., None] > 0, v / np.maximum(a, 1e-6)[..., None], 0)
    return np.clip(c, 0, 1), a


def tidy(c, a):
    """Цвет почти прозрачных точек не виден: ставим средний, чтобы не кодировать шум."""
    w = a[..., None]
    avg = (c * w).sum(axis=(0, 1)) / max(w.sum(), 1e-6)
    c = avg + (c - avg) * np.clip(a / 0.08, 0, 1)[..., None]
    c = np.dstack([blur(c[..., i], 0.8) for i in range(3)])
    return c, np.where(a < 3 / 255, 0, a)


def crop_box(a, pad=0.05):
    ys, xs = np.nonzero(a > 0.05)
    h, w = a.shape
    m = int(max(h, w) * pad)
    return (max(xs.min() - m, 0), max(ys.min() - m, 0), min(xs.max() + m, w), min(ys.max() + m, h))


def blur(a, radius):
    img = Image.fromarray((a * 255).round().astype('uint8'), 'L').filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(img, dtype=np.float64) / 255


def light(c, a):
    """Светлая тема: линии тёмной бирюзой, белые сердцевины глубже, коралл в бордо.

    Свечение на бумаге превращается в грязное пятно, поэтому от него остаётся
    только край: из альфы вычитается её размытая копия, тонкие линии при этом
    почти не меняются. Коралловая точка сохраняет полную силу.
    """
    white = c.min(axis=2) / np.maximum(c.max(axis=2), 1e-6)
    ink = INK + (INK_DEEP - INK) * white[..., None]
    red = (c[..., 0] - np.maximum(c[..., 1], c[..., 2])) > 0.18
    ink[red] = CLARET
    soft = np.clip((a - 0.04) / 0.96, 0, 1) ** 1.35
    edge = np.clip((a - 0.8 * blur(a, 6)) * 1.9, 0, 1) ** 1.1
    out = np.maximum(edge, 0.2 * soft)
    out[red] = np.maximum(out[red], soft[red])
    return ink, out


def save(c, a, path, size):
    rgba = (np.dstack([c, a]) * 255).round().astype('uint8')
    img = Image.fromarray(rgba, 'RGBA')
    img.thumbnail((size, size), Image.LANCZOS)
    img.save(path, 'AVIF', quality=60, speed=2)
    return img.size


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if not src or not src.is_dir():
        print(__doc__)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    done = 0
    for raw, (name, size, crop, home) in ART.items():
        if not (src / f'{raw}.png').exists():
            continue
        done += 1
        rgb = np.asarray(Image.open(src / f'{raw}.png').convert('RGB'), dtype=np.float64) / 255
        c, a = split(rgb)
        if crop:
            x0, y0, x1, y1 = crop_box(a)
            c, a = c[y0:y1, x0:x1], a[y0:y1, x0:x1]
        files = [f'{name}.avif']
        w, h = save(*tidy(c, a), OUT / files[0], size)
        if home:
            files.append(f'{name}-light.avif')
            save(*tidy(*light(c, a)), OUT / files[1], size)
        kb = sum((OUT / f).stat().st_size for f in files) / 1024
        print(f'{name:28} {w}×{h}  {kb:.0f} КБ, файлов: {len(files)}')
    if not done:
        print(f'В папке {src} нет ни одного известного исходника.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
