"""Генератор значка SWCHECK: пиксельный клубок (запутанные линки); нить-патч-корд выходит
снизу, лежит по «полу» и заканчивается коннектором RJ45 (вид сбоку, с защёлкой).
Нить не поднимается вверх и контур тёмно-синий, а не чёрный — иначе клубок похож на бомбу с фитилём.

    python tools/icon/draw_icon.py      # перезапишет assets/icon.png, icon.ico, icon.svg (нужен Pillow)

Рисунок 32x32 строится из фигур с автоматическим тёмно-синим контуром.
"""
import math
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]

PAL = {
 'M': (120, 188, 248), 'D': (44, 112, 194), 'd': (22, 70, 136), 'Q': (18, 52, 104),
 'K': (31, 38, 56),      # контур
 'O': (247, 148, 44),
 'B': (70, 156, 235), 'b': (34, 96, 172), 'l': (170, 214, 255),   # клубок
 'G': (226, 232, 240), 'g': (120, 134, 152), 'Y': (242, 192, 64),
}

class Canvas:
    def __init__(self, n=32):
        self.n = n
        self.px = {}

    def inside(self, x, y):
        return 0 <= x < self.n and 0 <= y < self.n

    def layer(self, mask, fill, outline='K', clip=None):
        """mask: set of (x,y); fill: char or fn(x,y)->char. Внутренний контур по границе маски."""
        mask = {p for p in mask if self.inside(*p) and (clip is None or p in clip)}
        for x, y in mask:
            edge = outline and any((x+dx, y+dy) not in mask for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)))
            c = outline if edge else (fill(x, y) if callable(fill) else fill)
            if c:
                self.px[(x, y)] = c
        return mask

    def put(self, x, y, c):
        if self.inside(x, y):
            if c == '.':
                self.px.pop((x, y), None)
            else:
                self.px[(x, y)] = c

    def sprite(self, x0, y0, rows):
        for dy, row in enumerate(rows):
            for dx, c in enumerate(row):
                if c != ' ':
                    self.put(x0+dx, y0+dy, c)

    def image(self):
        im = Image.new('RGBA', (self.n, self.n), (0, 0, 0, 0))
        for (x, y), c in self.px.items():
            im.putpixel((x, y), PAL[c] + (255,))
        return im

def disc(cx, cy, r):
    return {(x, y) for y in range(int(cy-r)-1, int(cy+r)+2) for x in range(int(cx-r)-1, int(cx+r)+2)
            if (x+.5-cx)**2 + (y+.5-cy)**2 <= r*r}

def line(points):
    """Ломаная без «диагональных дыр»."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        n = max(abs(x1-x0), abs(y1-y0), 1)
        for i in range(n+1):
            p = (round(x0 + (x1-x0)*i/n), round(y0 + (y1-y0)*i/n))
            if not out or out[-1] != p:
                out.append(p)
    return out

def strand(c, pts, col):
    for x, y in line(pts):
        c.put(x, y, col)

def draw(cord='O', outline='Q'):
    c = Canvas()
    cx, cy, r = 14.5, 13.0, 11.0
    ball = disc(cx, cy, r)
    def f(x, y):
        X, Y = x + .5, y + .5
        u, v = (X - cx) / r, (Y - cy) / r
        if v < -0.15 - 0.55 * u:
            d = math.hypot(X - (cx + r * 1.1), Y - (cy - r * 1.1))
        elif u < 0.2:
            d = math.hypot(X - (cx - r * 1.25), Y - (cy + r * 0.95))
        else:
            d = math.hypot(X - (cx + r * 1.35), Y - (cy + r * 0.6))
        light = u + v < -0.55
        dark = u + v > 0.75
        if (d % 3.0) < 1.25:
            return 'B' if light else ('d' if dark else 'b')
        return 'M' if light else ('D' if dark else 'B')
    c.layer(ball, f, outline=outline)
    # нить: выходит снизу-слева, ложится волной по «полу» и уходит вправо к коннектору
    strand(c, [(8, 22), (6, 25), (7, 27), (10, 27), (13, 26), (16, 27), (19, 28), (21, 28)], cord)
    rows = [" QQQ      ",
                         "QGGGQ     ",
                         "QQQQQQQQQQ",
                         "QGGGGYYYYQ",
                         "QGlGGGGGGQ",
                         "QGGGGGGGGQ",
                         "QQQQQQQQQQ"]
    c.sprite(21, 23, rows)
    return c


def main() -> None:
    img = draw().image()
    assets = ROOT / "assets"
    big = img.resize((256, 256), Image.NEAREST)
    big.save(assets / "icon.png")
    big.save(assets / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    canvas = draw()
    rects = []
    for (x, y), ch in sorted(canvas.px.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        r, g, b = PAL[ch]
        rects.append(f'<rect x="{x}" y="{y}" width="1" height="1" fill="#{r:02X}{g:02X}{b:02X}"/>')
    (assets / "icon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" shape-rendering="crispEdges">\n'
        + "\n".join(rects) + "\n</svg>\n", encoding="utf-8")
    print("\n".join("".join(canvas.px.get((x, y), ".") for x in range(32)) for y in range(32)))
    print("ok:", assets / "icon.png", assets / "icon.ico", assets / "icon.svg")


if __name__ == "__main__":
    main()
