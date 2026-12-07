"""Generate icon.ico from the app's titlebar glyph.

The glyph is the SVG used in index.html (.titlebar-icon): a 24x24 viewBox with
a rounded rect, a small circle and a polyline, stroked at width 2 with round
caps and joins. Redrawn here at 1024px and downsampled so every size in the
.ico is derived from the same master, then flattened onto the app's primary
colour (--color-primary: #2563eb).

Usage: python tools/make_icon.py
"""
import os
from PIL import Image, ImageDraw

SIZE = 1024
UNIT = SIZE / 24.0          # SVG viewBox is 24x24
STROKE = int(2 * UNIT)
PRIMARY = (37, 99, 235, 255)   # #2563eb
GLYPH = (255, 255, 255, 255)
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def s(v):
    """Scale a viewBox coordinate to canvas pixels."""
    return v * UNIT


def build_master():
    img = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Full-bleed rounded tile
    d.rounded_rectangle(
        [0, 0, SIZE - 1, SIZE - 1],
        radius=s(4),
        fill=PRIMARY,
    )

    # <rect x=3 y=3 width=18 height=18 rx=2 ry=2>
    d.rounded_rectangle(
        [s(3), s(3), s(21), s(21)],
        radius=s(2),
        outline=GLYPH,
        width=STROKE,
    )

    # <circle cx=8.5 cy=8.5 r=1.5>
    d.ellipse(
        [s(7), s(7), s(10), s(10)],
        outline=GLYPH,
        width=STROKE,
    )

    # <polyline points="21 15 16 10 5 21"> -- pulled inward so the stroke stays
    # inside the frame instead of overflowing it at small sizes.
    mountain = [(s(18.6), s(14.4)), (s(15.2), s(10.8)), (s(5.6), s(18.4))]
    d.line(
        mountain,
        fill=GLYPH,
        width=STROKE,
        joint='curve',
    )
    # round caps: stroke-linecap=round
    for x, y in (mountain[0], mountain[-1]):
        r = STROKE / 2
        d.ellipse([x - r, y - r, x + r, y + r], fill=GLYPH)

    return img


def main():
    master = build_master()
    out = os.path.join(REPO, 'icon.ico')
    master.save(out, format='ICO', sizes=[(n, n) for n in ICO_SIZES])
    print(f'已生成 {out}')

    preview = os.path.join(REPO, 'build', 'icon_preview.png')
    os.makedirs(os.path.dirname(preview), exist_ok=True)
    master.save(preview)
    print(f'预览: {preview} ({SIZE}x{SIZE})')

    ico = Image.open(out)
    print('ICO 内含尺寸:', sorted(ico.info.get('sizes', [])))


if __name__ == '__main__':
    main()
