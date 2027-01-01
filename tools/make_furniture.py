#!/usr/bin/env python3
"""Paint the Thor's furniture and wall fittings (port/textures/f_*.png, w_*.png)
as retro pixel art.

The furniture the 3DS game has keeps its shapes, sizes and colours
(sprites.lua and view.lua); the detail is new. There are also new pieces that
only the Thor version has. Run it again only to change the art; the PNGs are
kept in the repository.

usage: python3 make_furniture.py port_dir
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PPU = 3         # art pixels per unit of the game's world (the townsfolk: about 2)
COLOURS = 40    # each picture keeps to a small palette, as old games did

port = sys.argv[1]
tex = os.path.join(port, "textures")


def rgb(v):
    if isinstance(v, str):
        return np.array([int(v[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255
    return np.array(v[:3], np.float32) / 255


def noise(w, h, sx, sy, seed):
    """Smooth noise about sx by sy pixels across, mean 0, spread about 1."""
    r = np.random.default_rng(seed)
    small = r.standard_normal((max(2, int(h / sy) + 2), max(2, int(w / sx) + 2))).astype(np.float32)
    im = Image.fromarray(small, mode="F").resize((w, h), Image.BICUBIC)
    return np.asarray(im, np.float32)


class Art:
    """One picture. Every place and size is in the game's world units, with
    y = 0 at the floor and going up into the negative, as the game draws."""

    def __init__(self, x0, y0, x1, y1, ppu=PPU, seed=1):
        self.x0, self.y0, self.ppu, self.k = x0, y0, ppu, ppu
        self.W, self.H = int(round((x1 - x0) * self.k)), int(round((y1 - y0) * self.k))
        self.col = np.zeros((self.H, self.W, 3), np.float32)
        self.a = np.zeros((self.H, self.W), np.float32)
        self.seed = seed
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        self.X, self.Y = xx / self.k + x0, yy / self.k + y0

    def _seed(self):
        self.seed += 1
        return self.seed

    def pt(self, x, y):
        return ((x - self.x0) * self.k, (y - self.y0) * self.k)

    def mask(self, fn):
        im = Image.new("L", (self.W, self.H), 0)
        fn(ImageDraw.Draw(im))
        return np.asarray(im, np.float32) / 255

    def poly(self, *p):
        pts = [self.pt(p[i], p[i + 1]) for i in range(0, len(p), 2)]
        return self.mask(lambda d: d.polygon(pts, fill=255))

    def rect(self, x, y, w, h, r=0):
        a, b = self.pt(x, y), self.pt(x + w, y + h)
        ax, ay = int(round(a[0])), int(round(a[1]))
        box = [ax, ay, max(ax, int(round(b[0])) - 1), max(ay, int(round(b[1])) - 1)]
        if r * self.k >= 1.5 and box[2] - box[0] > 3 and box[3] - box[1] > 3:
            return self.mask(lambda d: d.rounded_rectangle(box, radius=r * self.k, fill=255))
        return self.mask(lambda d: d.rectangle(box, fill=255))

    def oval(self, x, y, rx, ry=None):
        ry = rx if ry is None else ry
        a, b = self.pt(x - rx, y - ry), self.pt(x + rx, y + ry)
        ax, ay = int(round(a[0])), int(round(a[1]))
        box = [ax, ay, max(ax, int(round(b[0])) - 1), max(ay, int(round(b[1])) - 1)]
        return self.mask(lambda d: d.ellipse(box, fill=255))

    def line(self, pts, width):
        p = [self.pt(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)]
        w = max(1, int(round(width * self.k)))

        def draw(d):
            d.line(p, fill=255, width=w, joint="curve")
            if w > 2:
                for q in (p[0], p[-1]):
                    d.ellipse([q[0] - w / 2, q[1] - w / 2, q[0] + w / 2 - 1, q[1] + w / 2 - 1], fill=255)
        return self.mask(draw)

    # -- painting ------------------------------------------------------
    def put(self, m, colour, alpha=1.0):
        """colour: one colour, or a picture of colours the size of the canvas."""
        m = m * alpha
        c = colour if isinstance(colour, np.ndarray) and colour.ndim == 3 else rgb(colour)
        out = m + self.a * (1 - m)
        safe = np.where(out > 0, out, 1)
        self.col = (c * m[..., None] + self.col * (self.a * (1 - m))[..., None]) / safe[..., None]
        self.a = out

    def tint(self, m, colour, alpha):
        """Wash over what is already painted, without widening it."""
        t = (m * alpha)[..., None]
        self.col = self.col * (1 - t) + rgb(colour) * t

    def shift(self, m, dx, dy):
        sx, sy = int(round(dx * self.k)), int(round(dy * self.k))
        out = np.zeros_like(m)
        H, W = m.shape
        out[max(0, sy):H + min(0, sy), max(0, sx):W + min(0, sx)] = \
            m[max(0, -sy):H - max(0, sy), max(0, -sx):W - max(0, sx)]
        return out

    def bevel(self, m, size=0.45, light=0.32, dark=0.42):
        """One pixel of light along the top and left, of shade bottom and right."""
        px = 1.0 / self.k
        hi = np.clip(m - self.shift(m, px, px), 0, 1) * m
        lo = np.clip(m - self.shift(m, -px, -px), 0, 1) * m
        self.tint(hi, "fff0d0", light)
        self.tint(lo, "000000", dark)

    def edge(self, m, size=0.28, alpha=0.75, colour="140c08"):
        """A one-pixel dark outline round the shape."""
        px = 1.0 / self.k
        grow = np.zeros_like(m)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            grow = np.maximum(grow, self.shift(m, dx * px, dy * px))
        self.put(np.clip(grow - m, 0, 1), colour, min(1.0, alpha + 0.15))

    def shade(self, base, field):
        return np.clip(rgb(base) * (1 + field)[..., None], 0, 1)

    # -- materials -------------------------------------------------------
    def wood(self, m, base, along="v", bev=True, rim=True):
        k = self.k
        sx, sy = (0.55 * k, 7 * k) if along == "v" else (7 * k, 0.55 * k)
        g = noise(self.W, self.H, sx, sy, self._seed()) * 0.10
        g += noise(self.W, self.H, sx * 0.35, sy * 0.45, self._seed()) * 0.06
        g += noise(self.W, self.H, 6 * k, 6 * k, self._seed()) * 0.05
        wave = noise(self.W, self.H, sx * 2.5, sy * 1.2, self._seed())
        across = self.X if along == "v" else self.Y
        lines = np.abs(np.sin((across + wave * 0.9) * 2.7))
        g -= np.clip(0.16 - lines, 0, 1) * 1.5
        if rim:
            self.edge(m)
        self.put(m, self.shade(base, g))
        if bev:
            self.bevel(m)

    def metal(self, m, base, bev=True, rim=True, gloss=0.35):
        ys, xs = np.nonzero(m > 0.5)
        g = noise(self.W, self.H, 0.3 * self.k, 0.3 * self.k, self._seed()) * 0.035
        if len(xs):
            u = (np.arange(self.W) - xs.min()) / max(1, xs.max() - xs.min())
            g = g + gloss * np.exp(-((u - 0.3) / 0.16) ** 2) - 0.28 * np.clip(u - 0.6, 0, 1)
        if rim:
            self.edge(m)
        self.put(m, self.shade(base, g))
        if bev:
            self.bevel(m, 0.3, 0.45, 0.38)

    def gold(self, m, rim=True):
        ys, xs = np.nonzero(m > 0.5)
        g = noise(self.W, self.H, 0.4 * self.k, 0.4 * self.k, self._seed()) * 0.05
        if len(xs):
            u = (np.arange(self.W) - xs.min()) / max(1, xs.max() - xs.min())
            v = (np.arange(self.H) - ys.min()) / max(1, ys.max() - ys.min())
            d = u[None, :] * 0.7 + v[:, None] * 0.7
            g = g + 0.42 * np.exp(-((d - 0.35) / 0.18) ** 2) - 0.30 * np.clip(d - 0.75, 0, 1)
        if rim:
            self.edge(m, 0.22, 0.7, "2a1804")
        self.put(m, self.shade("c4a042", g))
        self.bevel(m, 0.22, 0.55, 0.40)

    def stone(self, m, base, bev=True, rim=True):
        g = noise(self.W, self.H, 1.6 * self.k, 1.6 * self.k, self._seed()) * 0.08
        g += noise(self.W, self.H, 0.25 * self.k, 0.25 * self.k, self._seed()) * 0.07
        if rim:
            self.edge(m)
        self.put(m, self.shade(base, g))
        if bev:
            self.bevel(m)

    def cloth(self, m, base, folds=3.0, deep=0.22, bev=True, rim=True):
        wave = noise(self.W, self.H, 3 * self.k, 5 * self.k, self._seed())
        g = np.sin(self.X * 6.283 / folds + wave * 1.3) * deep
        g += noise(self.W, self.H, 0.2 * self.k, 0.2 * self.k, self._seed()) * 0.04
        if rim:
            self.edge(m)
        self.put(m, self.shade(base, g))
        if bev:
            self.bevel(m, 0.4, 0.2, 0.35)

    def flat(self, m, colour, rim=False, bev=False, alpha=1.0):
        if rim:
            self.edge(m)
        self.put(m, colour, alpha)
        if bev:
            self.bevel(m)

    def glass(self, x, y, w, h, liquid, level=0.7, r=0.5):
        body = self.rect(x, y, w, h, r)
        self.edge(body, 0.2)
        self.put(body, "c9d2d8", 0.92)
        top = y + h * (1 - level)
        fill = self.rect(x + 0.3, top, w - 0.6, y + h - top - 0.3, r * 0.6)
        self.put(fill, self.shade(liquid, noise(self.W, self.H, self.k, self.k, self._seed()) * 0.05))
        self.tint(self.rect(x + w * 0.62, y, w * 0.38, h), "000000", 0.22)
        self.put(self.rect(x + w * 0.16, y + 0.5, w * 0.14, h - 1.2, 0.15) * body, "ffffff", 0.7)

    def rivet(self, x, y, r=0.45, colour="9aa0a8"):
        m = self.oval(x, y, r)
        self.put(self.oval(x + 0.12, y + 0.16, r), "000000", 0.55)
        self.put(m, colour)
        self.put(self.oval(x - r * 0.3, y - r * 0.3, r * 0.35), "ffffff", 0.7)

    def shadow(self, w, y=0.0, alpha=0.4):
        d = ((self.X / (w / 2)) ** 2 + ((self.Y - y) / 1.1) ** 2)
        self.put(np.clip(1.4 - d, 0, 1), "000000", alpha)

    def glow(self, x, y, r, colour, alpha=0.5):
        d = np.sqrt((self.X - x) ** 2 + (self.Y - y) ** 2) / r
        self.put(np.clip(1 - d, 0, 1) ** 1.6, colour, alpha)

    def save(self, name):
        # see-through comes in steps (shadows and glows), never a soft blend
        a = np.select([self.a < 0.14, self.a < 0.5, self.a < 0.82], [0.0, 0.34, 0.66], 1.0).astype(np.float32)
        col = (np.clip(self.col, 0, 1) * 255 + 0.5).astype(np.uint8)
        seen = a > 0
        flat = Image.fromarray(col[seen][None, :, :], "RGB")
        flat = flat.quantize(colors=COLOURS, method=Image.MAXCOVERAGE, dither=Image.NONE).convert("RGB")
        col[seen] = np.asarray(flat)[0]
        out = np.dstack([col, (a * 255 + 0.5).astype(np.uint8)])
        Image.fromarray(out, "RGBA").save(os.path.join(tex, name + ".png"), optimize=True)


PIECES = {}     # name: (left, top, pixels per unit)
FITTINGS = {}   # letter: (lowest height, highest height)


def piece(name, box, ppu=PPU):
    def wrap(fn):
        art = Art(box[0], box[1], box[2], box[3], ppu, seed=sum(map(ord, name)) * 7)
        fn(art)
        art.save("f_" + name)
        PIECES[name] = (box[0], box[1], ppu)
        return fn
    return wrap


# ====================================================================
# THE FURNITURE THE GAME ALREADY HAS
# ====================================================================
@piece("bed", (-20, -21, 20, 2))
def bed(a):
    a.shadow(38)
    a.wood(a.rect(-18, -18, 4, 18, 0.6), "3c2616")          # head post
    a.wood(a.rect(14, -10, 4, 10, 0.6), "3c2616")           # foot post
    a.wood(a.oval(-16, -18.4, 2.2), "4a3020", "h")
    a.wood(a.oval(16, -10.4, 2.2), "4a3020", "h")
    a.wood(a.rect(-15, -8, 31, 4), "3c2616", "h")
    a.tint(a.rect(-15, -5.2, 31, 1.2), "000000", 0.35)
    a.cloth(a.rect(-15, -12, 30, 5, 1.4), "a08c6e", 7, 0.08)
    a.cloth(a.rect(-14.2, -15.4, 9.4, 4.4, 2), "e1dac8", 9, 0.07)
    a.tint(a.oval(-9.5, -13, 3, 0.8), "000000", 0.14)
    cover = a.poly(-5, -13, 16, -12.2, 16.4, -6, -5, -6)
    a.cloth(cover, "641c22", 4.6, 0.26)
    a.gold(a.rect(-5, -13, 2, 7))
    a.tint(a.rect(-3, -7.6, 19, 0.55), "c4a042", 0.85)
    for x in range(-1, 16, 3):
        a.tint(a.oval(x, -9.3, 0.42), "c4a042", 0.8)
    for x in (-16, 16):
        a.rivet(x, -6, 0.4, "6a6e74")


@piece("wardrobe", (-16, -35, 16, 2))
def wardrobe(a):
    a.shadow(30)
    for x in (-12, 9):
        a.wood(a.rect(x, -2, 3, 2, 0.5), "2c1a0c")
    a.wood(a.rect(-13, -30, 26, 28.4), "342012")
    for x in (-11, 1):
        a.wood(a.rect(x, -28, 10, 25), "603e22")
        for y, h in ((-25, 9), (-13, 8)):
            a.flat(a.rect(x + 1.6, y - 0.4, 6.8, h + 0.8, 0.5), "261608")
            a.wood(a.rect(x + 2, y, 6, h, 0.4), "462c18")
    a.wood(a.rect(-14, -31.4, 28, 2.6, 0.5), "b5943a" if False else "573a20", "h")
    a.gold(a.rect(-13.6, -31.4, 27.2, 0.8), rim=False)
    for x in (-2.5, 2.5):
        a.gold(a.oval(x, -15, 1.15))
    for x in (-10.6, 9.4):
        for y in (-25, -8):
            a.metal(a.rect(x, y, 1.2, 3, 0.3), "6a5830")
    a.flat(a.oval(2.5, -11.6, 0.5), "0c0804")


@piece("table", (-15, -21, 15, 2))
def table(a):
    a.shadow(27)
    for x in (-10, 8):
        a.wood(a.rect(x, -9.4, 2.5, 9.4, 0.4), "462c18")
        a.wood(a.oval(x + 1.25, -5.4, 1.7, 1.1), "54361e", "h")
        a.wood(a.oval(x + 1.25, -1.5, 1.6, 0.8), "54361e", "h")
    a.wood(a.rect(-8, -3.6, 16, 1.3), "3c2616", "h")
    a.wood(a.rect(-13, -12, 26, 3, 0.5), "78522e", "h")
    a.tint(a.rect(-13, -12, 26, 0.55), "ffd8a0", 0.45)
    # a tankard with a head on it
    a.edge(a.line([-2.2, -14.9, -0.6, -14.4, -0.8, -13.2, -2.2, -12.8], 0.7))
    a.metal(a.line([-2.2, -14.9, -0.6, -14.4, -0.8, -13.2, -2.2, -12.8], 0.7), "8a6c38", rim=False)
    a.wood(a.rect(-6, -16, 4, 4, 0.3), "a06e3c")
    for y in (-15.3, -13.1):
        a.metal(a.rect(-6, y, 4, 0.6), "787c84", bev=False, rim=False)
    a.flat(a.rect(-6.2, -17, 4.4, 1.6, 0.7), "e6dcb4", rim=True)
    a.flat(a.oval(-5, -16.9, 0.8), "f6f0d8")
    # candle in a dish
    a.metal(a.oval(4, -12.1, 2.4, 0.6), "8a6c38")
    a.flat(a.rect(3, -17, 2, 5, 0.3), "c7a96b", rim=True, bev=True)
    a.flat(a.rect(3.2, -17, 0.6, 2.6, 0.3), "eadbb0")
    a.flat(a.line([4, -17, 4, -17.7], 0.22), "1a1208")
    # a heel of bread
    loaf = a.oval(9, -13.2, 2.8, 1.5) * a.rect(5, -15, 8, 3)
    a.stone(loaf, "b07a38")
    for x in (8, 9.6):
        a.tint(a.line([x, -14.4, x + 0.8, -13.4], 0.3), "f0d090", 0.8)


@piece("stool", (-8, -12, 8, 2))
def stool(a):
    a.shadow(13)
    a.wood(a.poly(-3.6, -7.2, -2.1, -7.2, -3.4, 0, -4.8, 0), "462c18")
    a.wood(a.poly(2.1, -7.2, 3.6, -7.2, 4.8, 0, 3.4, 0), "462c18")
    a.wood(a.rect(-3.6, -3.6, 7.2, 1), "3c2616", "h")
    a.wood(a.rect(-5.4, -9, 11, 2.5, 1.1), "78522e", "h")
    a.tint(a.oval(0.1, -8.7, 4.6, 0.45), "ffd8a0", 0.4)


@piece("barrel", (-11, -22, 11, 2))
def barrel(a):
    a.shadow(19)
    body = a.poly(-7, 0, -8.6, -5, -9.2, -9, -8.6, -13, -7, -18, 7, -18, 8.6, -13, 9.2, -9, 8.6, -5, 7, 0)
    a.wood(body, "603e22")
    for x in (-5.2, -1.8, 1.8, 5.2):
        a.tint(a.line([x * 0.78, -18, x, -9, x * 0.78, 0], 0.3), "1c1006", 0.75)
    for x in (-3, 3):
        a.tint(a.rect(x - 0.9, -18, 1.8, 18), "c08850", 0.26)
    a.tint(body * np.clip((np.abs(a.X) - 3.5) / 6, 0, 1), "000000", 0.55)
    a.tint(body * np.exp(-((a.X + 3.4) / 2.0) ** 2), "ffd8a0", 0.2)
    for y in (-15, -14 + 9):
        hoop = a.rect(-9.4, y, 18.8, 2, 0.4) * np.clip(body + a.shift(body, 0.5, 0) + a.shift(body, -0.5, 0), 0, 1)
        a.metal(hoop, "5a5e66")
        for x in (-6.4, -2.2, 2.2, 6.4):
            a.rivet(x, y + 1, 0.36)
    a.wood(a.oval(0, -18, 7, 1.5), "4a3020", "h")
    a.tint(a.oval(0, -18.1, 5.4, 0.8), "000000", 0.25)
    a.metal(a.rect(-1, -8.6, 2, 2.4, 0.5), "8a6c38")
    a.gold(a.rect(-0.4, -10, 0.8, 1.6, 0.2))


@piece("crate", (-12, -25, 12, 2))
def crate(a):
    a.shadow(22)
    a.wood(a.rect(-10, -18, 20, 18), "6e4c2a", "h")
    for y in (-13.5, -9, -4.5):
        a.tint(a.rect(-10, y, 20, 0.4), "1c1006", 0.8)
        a.tint(a.rect(-10, y + 0.4, 20, 0.3), "ffd8a0", 0.3)
    a.wood(a.poly(-8, -16, -5.6, -16, 8, -2, 5.6, -2), "4a2e18", "h")
    for m, way in ((a.rect(-10, -18, 20, 2.2), "h"), (a.rect(-10, -2.2, 20, 2.2), "h"),
                   (a.rect(-10, -18, 2.2, 18), "v"), (a.rect(7.8, -18, 2.2, 18), "v")):
        a.wood(m, "462c18", way)
    for x in (-8.9, 8.9):
        for y in (-16.9, -1.1):
            a.rivet(x, y, 0.42)
    a.gold(a.rect(-3.2, -22, 6.4, 4, 0.5))
    a.tint(a.rect(-3.2, -20.4, 6.4, 0.45), "6a4a10", 0.9)
    a.flat(a.rect(-0.6, -21, 1.2, 1.6, 0.3), "2a1804")


def bricks(a, m, x0, y0, x1, y1, base, bw=5.0, bh=3.2, seed=3):
    """A wall of dressed stone inside the shape m."""
    a.edge(m)
    a.put(m, "26242a")
    r = np.random.default_rng(seed)
    row, y = 0, y0
    while y < y1:
        x = x0 - (bw / 2 if row % 2 else 0)
        while x < x1:
            block = a.rect(x + 0.18, y + 0.18, bw - 0.36, bh - 0.36, 0.45) * m
            v = 1 + (r.random() - 0.5) * 0.22
            a.stone(block, tuple(rgb(base) * 255 * v), rim=False, bev=False)
            a.bevel(block, 0.3, 0.3, 0.38)
            x += bw
        y += bh
        row += 1


@piece("forge", (-18, -36, 18, 2))
def forge(a):
    a.shadow(36)
    bricks(a, a.rect(-9, -34, 18, 19), -9, -34, 9, -15, "46444a", 4.6, 2.9, 11)
    bricks(a, a.rect(-16, -16, 32, 16), -16, -16, 16, 0, "46444a", 5.4, 3.2, 5)
    a.tint(a.rect(-9, -34, 18, 20) * np.clip((-a.Y - 20) / 14, 0, 1), "000000", 0.45)
    a.stone(a.rect(-17, -17.4, 34, 2.4, 0.6), "58565c")
    a.metal(a.poly(-11, -19, 11, -19, 13, -14.6, -13, -14.6), "3a3c44")
    for x in (-9, -3, 3, 9):
        a.rivet(x, -15.8, 0.42, "70747c")
    hole = a.rect(-11, -13, 22, 11, 1.2)
    a.edge(hole, 0.5, 0.9, "08060a")
    a.flat(hole, "1e1a1c")
    a.glow(0, -2, 11, "ff7818", 0.75)
    r = np.random.default_rng(4)
    for i in range(26):
        x, y = r.uniform(-9.6, 9.6), r.uniform(-3.8, -2.2)
        a.stone(a.oval(x, y, r.uniform(0.7, 1.4), 0.8) * hole, "241410", rim=False)
        if i % 2:
            a.put(a.oval(x, y - 0.1, 0.45, 0.35), "ffa030", 0.9)
    a.metal(a.rect(-12, -2.4, 24, 1.2), "43454d")


@piece("anvil", (-12, -16, 18, 2))
def anvil(a):
    a.shadow(19)
    stump = a.rect(-7, -6, 14, 6, 1)
    a.wood(stump, "5a3e24")
    a.wood(a.oval(0, -6, 7, 1.1), "8a6636", "h")
    for r in (4.6, 2.6, 1.0):
        ring = np.clip(a.oval(0, -6, r, r * 0.16) - a.oval(0, -6, r - 0.45, (r - 0.45) * 0.16), 0, 1)
        a.tint(ring, "3a2410", 0.7)
    a.metal(a.poly(-4, -9.2, 4, -9.2, 5.4, -6, -5.4, -6), "4e525a")
    a.metal(a.poly(-9, -13, 9, -13, 9, -9, 4, -9, 3, -8.4, -3, -8.4, -4, -9, -9, -9), "565a62")
    a.metal(a.poly(9, -13, 15, -12, 9, -9), "565a62")
    a.metal(a.rect(-9.4, -13.4, 18.8, 1.2, 0.3), "8c929c", gloss=0.55)
    a.flat(a.rect(-7, -12.9, 0.9, 0.5), "20222a")
    # his hammer, leaning on the stump
    a.wood(a.line([9.6, -0.4, 12.6, -7.6], 1.1), "8a6636")
    a.metal(a.poly(10.6, -8.4, 14.4, -6.9, 13.5, -5.2, 9.9, -6.8), "62666e")


@piece("elixirs", (-25, -23, 19, 2))
def elixirs(a):
    a.shadow(32)
    for x in (-14, 12):
        a.wood(a.rect(x, -8.2, 2, 8.2, 0.3), "462c18")
    a.wood(a.line([-13, -6, 13, -1.6], 0.8), "3c2616", "h")
    a.wood(a.line([-13, -1.6, 13, -6], 0.8), "3c2616", "h")
    a.wood(a.rect(-22, -10.2, 41, 2.7, 0.4), "54361e", "h")
    for i, liquid in enumerate(("c49c2c", "c8322a", "6a0808")):
        x = -12 + i * 7
        body = a.poly(x - 3.1, -13, x - 1.3, -16.2, x - 1, -17.6, x + 1, -17.6, x + 1.3, -16.2,
                      x + 3.1, -13, x + 2.6, -11, x + 1.6, -10, x - 1.6, -10, x - 2.6, -11)
        a.edge(body, 0.22)
        a.put(body, "b8c8d0", 0.85)
        fill = body * np.clip((a.Y + 14.6) * 8, 0, 1)
        a.put(fill, a.shade(liquid, -0.35 + 0.55 * np.exp(-(((a.X - x + 1) / 2.0) ** 2 + ((a.Y + 12.4) / 2.0) ** 2))))
        a.tint(body * np.clip((a.X - x - 0.6) / 2, 0, 1), "000000", 0.3)
        a.put(a.line([x - 2.2, -12.8, x - 1, -15.6], 0.45), "ffffff", 0.75)
        a.put(a.oval(x + 0.8, -12, 0.3), "ffffff", 0.6)
        a.flat(a.rect(x - 0.9, -19, 1.8, 1.8), "c9d2d8", rim=True, bev=True)
        a.gold(a.rect(x - 2, -20.2, 4, 1.3, 0.4))
    for i, liquid in enumerate(("57a047", "1e5a21")):
        x = 7.5 + i * 5.5
        a.flat(a.rect(x - 1, -19, 2, 2.4, 0.3), "b8884c", rim=True, bev=True)
        a.glass(x - 2.1, -17.2, 4.2, 7.1, liquid, 0.72, 0.9)
        a.flat(a.rect(x - 1.5, -13.8, 3, 1.9, 0.2), "e6dcb4", rim=True)
        for d in (-0.7, 0.1):
            a.flat(a.rect(x - 1, -13.4 + d + 0.7, 2, 0.25), "6a5030")


@piece("fireplace", (-18, -34, 18, 2))
def fireplace(a):
    a.shadow(32)
    bricks(a, a.rect(-14, -26, 28, 26), -14, -26, 14, 0, "46444a", 4.8, 3.1, 21)
    hole = np.clip(a.rect(-10, -14, 20, 12) + a.oval(0, -14, 10, 4.4), 0, 1)
    a.edge(hole, 0.55, 0.9, "08060a")
    a.flat(hole, "0e0a0a")
    for i in range(11):                                     # arch stones
        t = math.pi * (0.04 + i * 0.092)
        x, y = -11.3 * math.cos(t), -14 - 5.6 * math.sin(t)
        a.stone(a.oval(x, y, 1.45, 1.25), "66626a")
    a.glow(0, -4, 11, "ff6a10", 0.6)
    a.stone(a.rect(-15, -2.2, 30, 2.2, 0.4), "55525a")
    for x0, x1, y0, y1 in ((-8.6, 7.4, -3.4, -2.6), (-6.4, 8.8, -2.6, -3.8)):
        a.wood(a.line([x0, y0, x1, y1], 1.7), "6a3a18", "h")
        a.flat(a.oval(x1, y1, 0.8), "b07434", rim=True)
    a.stone(a.rect(-16.4, -28.4, 32.8, 3.4, 0.8), "68646c")
    a.tint(a.rect(-16, -25.4, 32, 0.9), "000000", 0.5)
    a.gold(a.rect(-2.6, -23.6, 5.2, 2.2, 1.0))
    for x in (-11, 11):
        a.gold(a.rect(x - 0.5, -31, 1, 2.8, 0.3))
        a.flat(a.rect(x - 0.45, -33, 0.9, 2.2, 0.2), "e6dcbe", rim=True)
        a.glow(x, -33.4, 1.3, "ffc040", 0.95)
    a.metal(a.rect(3, -30.4, 3, 2.2, 0.8), "8a6c38")


@piece("candles", (-10, -31, 10, 2))
def candles(a):
    a.shadow(13)
    a.gold(a.poly(-5, 0, -4, -1.6, -1.6, -2.4, 1.6, -2.4, 4, -1.6, 5, 0))
    a.gold(a.rect(-1, -22, 2, 20.4, 0.6))
    for y in (-6, -13):
        a.gold(a.oval(0, y, 1.9, 1.2))
    for sign in (-1, 1):
        a.gold(a.line([0, -15, sign * 2.6, -16, sign * 5, -17.6, sign * 6, -19.6], 1.1))
    a.gold(a.rect(-7, -20.4, 14, 1.3, 0.5))
    for i in (-1, 0, 1):
        x, lift = i * 6, 2 if i == 0 else 0
        a.gold(a.poly(x - 1.8, -21.2 - lift, x + 1.8, -21.2 - lift, x + 1, -19.6 - lift, x - 1, -19.6 - lift))
        if lift:
            a.gold(a.rect(-0.6, -23, 1.2, 2.4))
        a.flat(a.rect(x - 1, -26 - lift, 2, 5, 0.35), "e6dcbe", rim=True, bev=True)
        a.flat(a.rect(x - 1.2, -26 - lift, 0.6, 2.6, 0.3), "f6f0da")
        a.flat(a.line([x, -26 - lift, x, -26.9 - lift], 0.22), "1a1208")


def chest_body(a, top=-18):
    a.wood(a.rect(-11, -11, 22, 11, 0.5), "6e4622", "h")
    for y in (-7.4, -3.8):
        a.tint(a.rect(-11, y, 22, 0.35), "241404", 0.8)


@piece("chest", (-16, -21, 16, 2))
def chest(a):
    a.shadow(28)
    chest_body(a)
    lid = a.poly(-11, -11, -10.2, -15, -8, -18, 8, -18, 10.2, -15, 11, -11)
    a.wood(lid, "7c5028", "h")
    for y in (-15.6, -13.2):
        a.tint(a.rect(-10.4, y, 20.8, 0.35), "241404", 0.8)
    a.gold(a.rect(-11.4, -12.2, 22.8, 2.2, 0.4))
    for x in (-8, 6):
        a.gold(a.rect(x, -18.2, 2, 18.2, 0.4))
        for y in (-16.4, -8, -4, -1.4):
            a.rivet(x + 1, y, 0.38, "f0d888")
    a.gold(a.rect(-2.4, -12.4, 4.8, 6, 0.9))
    a.flat(a.oval(0, -10, 0.75), "241404")
    a.flat(a.rect(-0.3, -10, 0.6, 2), "241404")
    a.gold(a.rect(-2.4, -18.4, 4.8, 1.2, 0.3))
    a.flat(a.oval(0, -14, 1.7), "b8332a", rim=True, bev=True)
    a.put(a.oval(-0.5, -14.6, 0.5), "ffffff", 0.8)
    for x, y in ((-4, -13), (2, -13), (13, -1), (-13, -1), (-14.4, -0.7), (14, -0.5), (12, -0.4), (-11.6, -0.4)):
        a.gold(a.oval(x, y, 1.5, 1.5 if y < -5 else 0.95))
        a.tint(a.oval(x, y, 0.8, 0.5), "8a6410", 0.6)


def iron_box(a):
    a.shadow(24)
    a.wood(a.rect(-11, -10, 22, 10, 0.3), "64401c", "h")
    a.tint(a.rect(-11, -6.2, 22, 0.8), "1e1006", 0.85)
    for m in (a.rect(-11, -2.2, 22, 2.2), a.rect(-11, -11.2, 22, 2.2),
              a.rect(-11, -10, 2.5, 10), a.rect(8.5, -10, 2.5, 10)):
        a.metal(m, "706c72")
    for x, y in ((-9.8, -10.1), (9.8, -10.1), (-9.8, -1.1), (9.8, -1.1), (-9.8, -5.6), (9.8, -5.6), (0, -1.1)):
        a.rivet(x, y, 0.45)
    for x, y, w, h in ((-6, -2, 2, 1), (4, -11, 2, 1), (-11, -5, 1.5, 1.5), (9, -7, 1.5, 1.5)):
        a.put(a.oval(x + w / 2, y + h / 2, w * 0.7, h * 0.7), "80482a", 0.8)


@piece("chest_shut", (-14, -20, 14, 2), 2)
def chest_shut(a):
    iron_box(a)
    lid = a.poly(-11, -11, -10, -15, -6, -18, 6, -18, 10, -15, 11, -11)
    a.wood(lid, "70481e", "h")
    a.tint(a.rect(-10, -14.6, 20, 0.35), "241404", 0.8)
    for x, y, w, h in ((-8, -17, 2, 6), (3, -18, 2, 7)):
        a.metal(a.rect(x, y, w, h) * lid, "706c72")
        a.rivet(x + 1, y + h / 2, 0.42)
    a.metal(a.rect(-11.2, -12.2, 22.4, 2.2, 0.4), "706c72")
    a.metal(a.rect(-2.2, -13.2, 4.8, 5.2, 0.6), "8a868c")
    a.flat(a.oval(0.1, -11.4, 0.8), "140c08")
    a.flat(a.rect(-0.25, -11.4, 0.7, 2.2), "140c08")


@piece("chest_open", (-14, -27, 14, 2), 2)
def chest_open(a):
    lid = a.poly(-11, -13, -10, -25, 10, -25, 11, -13)
    a.metal(lid, "706c72")
    inner = a.poly(-9, -14, -8.5, -23, 8.5, -23, 9, -14)
    a.wood(inner, "442a14", "h")
    a.tint(a.rect(-9, -19, 18, 1), "1e1006", 0.85)
    for x in (-8.6, 8.6):
        for y in (-23.6, -16):
            a.rivet(x, y, 0.45)
    iron_box(a)
    a.flat(a.rect(-9, -13, 18, 3.2), "24160a", rim=True)
    a.glow(0, -12, 10, "ffc848", 0.45)
    r = np.random.default_rng(9)
    for i in range(20):
        x = r.uniform(-7.4, 7.4)
        y = -10.6 - r.uniform(0, 1.6) * (1 - abs(x) / 9)
        a.gold(a.oval(x, y, 1.25, 0.8))


@piece("straw", (-19, -11, 19, 2))
def straw(a):
    a.shadow(34)
    heap = a.poly(-16, 0, -12, -7, -4, -8.2, 4, -7.4, 10, -8, 16, 0)
    a.stone(heap, "76602a")
    r = np.random.default_rng(12)
    for i in range(150):
        x, y = r.uniform(-14.5, 13.5), r.uniform(-7.6, -0.4)
        if y < -8 + max(0, abs(x) - 8) * 0.75:
            continue
        t = r.uniform(-0.75, 0.75)
        n = r.uniform(1.6, 4.4)
        m = a.line([x, y, x + n * math.cos(t), y + n * math.sin(t)], 0.28)
        a.put(a.shift(m, 0.18, 0.22), "2a1e08", 0.45)
        a.put(m, ("b08e3e", "c7a752", "8e722e", "d8bc68")[i % 4])
    a.cloth(a.rect(-14.4, -9.2, 8.6, 4.4, 1.6), "5c4634", 5, 0.12)
    a.tint(a.line([-12.6, -7, -7.6, -7.2], 0.3), "20140a", 0.6)


@piece("bucket", (-8, -15, 8, 2))
def bucket(a):
    a.shadow(11)
    handle = a.line([-5.8, -9.6, -4, -13, 0, -13.8, 4, -13, 5.8, -9.6], 0.6)
    a.edge(handle, 0.2)
    a.metal(handle, "6c7078", rim=False, bev=False)
    body = a.poly(-4, 0, -6, -10, 6, -10, 4, 0)
    a.wood(body, "603e22")
    for x in (-2.6, 0, 2.6):
        a.tint(a.line([x * 1.25, -10, x * 0.85, 0], 0.28), "1c1006", 0.75)
    a.tint(body * np.clip((np.abs(a.X) - 2) / 4, 0, 1), "000000", 0.45)
    for x, y, w in ((-5.7, -8, 11.4), (-4.7, -3, 9.4)):
        a.metal(a.rect(x, y, w, 1.5), "5a5e66")
    a.wood(a.oval(0, -10, 6, 1.3), "462c18", "h")
    a.flat(a.oval(0, -9.9, 4.9, 0.8), "1e2a34")
    a.put(a.oval(-1.6, -10, 1.6, 0.25), "a8c8e0", 0.7)


@piece("kingbed", (-32, -46, 32, 2))
def kingbed(a):
    a.shadow(62, 0, 0.45)
    for x, y, h in ((-29, -40, 40), (25, -28, 28)):
        a.wood(a.rect(x, y, 4, h, 0.7), "58401c")
        for yy in (y + 4, y + h - 9):
            a.gold(a.rect(x - 0.3, yy, 4.6, 1.3, 0.4))
        a.gold(a.oval(x + 2, y - 1, 3))
    head = np.clip(a.rect(-27, -34, 8.4, 26) + a.oval(-22.8, -34, 4.2, 3), 0, 1)
    a.wood(head, "342012")
    a.gold(a.rect(-27, -34, 8, 1.8, 0.5))
    a.gold(a.oval(-23, -28.6, 2.3, 2.8))
    a.flat(a.oval(-23, -28.6, 1.0), "7a0d12", rim=True)
    a.wood(a.rect(-27, -10, 54, 8, 0.6), "462c18", "h")
    for x in (-18, -4, 10):
        a.flat(a.rect(x, -8.4, 11, 4.8, 0.6), "261608")
        a.wood(a.rect(x + 0.5, -7.9, 10, 3.8, 0.4), "54361e", "h")
        a.gold(a.oval(x + 5.5, -6, 0.8))
    a.cloth(a.rect(-24, -17, 48, 7, 2), "e1dac8", 8, 0.07)
    cover = a.poly(-9, -18, 26, -18, 28.4, -5.6, -9, -5.6)
    a.cloth(cover, "7a0d12", 5.4, 0.3)
    a.gold(a.rect(-9, -18, 3, 12.4, 0.4))
    a.gold(a.rect(-6, -10.6, 33.6, 2, 0.3), rim=False)
    for x in np.arange(-5.4, 28, 1.3):
        a.flat(a.rect(x, -5.7, 0.55, 2.0, 0.2), "c4a042")
    for x in (2, 12, 21):                                   # embroidered diamonds
        a.tint(a.poly(x, -16.6, x + 1.8, -14.4, x, -12.2, x - 1.8, -14.4), "c4a042", 0.85)
        a.tint(a.poly(x, -15.6, x + 0.8, -14.4, x, -13.2, x - 0.8, -14.4), "7a0d12", 0.95)
    a.cloth(a.rect(-23.4, -21.6, 11.6, 5.8, 2.2), "f0ece0", 9, 0.07)
    a.cloth(a.rect(-15.4, -20.4, 7.6, 4.2, 1.8), "c8be aa".replace(" ", ""), 6, 0.08)
    a.tint(a.oval(-18, -18.6, 3.6, 0.7), "000000", 0.14)


@piece("grandwardrobe", (-24, -57, 24, 2))
def grandwardrobe(a):
    a.shadow(44, 0, 0.45)
    for x in (-21, 16):
        a.wood(a.rect(x, -3, 5, 3, 0.8), "261608")
    a.wood(a.rect(-20, -46, 40, 43.6), "342012")
    for x in (-18, 1):
        a.wood(a.rect(x, -43, 17, 39), "6c4626")
        for y, h in ((-40, 15), (-21, 14)):
            a.flat(a.rect(x + 2.4, y - 0.6, 12.2, h + 1.2, 1), "261608")
            a.wood(a.rect(x + 3, y, 11, h, 0.8), "4e321c")
            cx, cy = x + 8.5, y + h / 2
            ring = np.clip(a.poly(cx, cy - 5.6, cx + 4.2, cy, cx, cy + 5.6, cx - 4.2, cy)
                           - a.poly(cx, cy - 4.4, cx + 3.2, cy, cx, cy + 4.4, cx - 3.2, cy), 0, 1)
            a.tint(ring, "c4a042", 0.85)
            a.gold(a.oval(cx, cy, 1.0))
    a.gold(a.rect(-22.4, -48.4, 44.8, 3.2, 0.7))
    a.gold(a.poly(-8, -48, -3, -52.4, 0, -53.4, 3, -52.4, 8, -48))
    for x in (-3, 1.4):
        a.gold(a.rect(x, -25, 1.6, 6.4, 0.8))
    a.gold(a.rect(-20, -4.2, 40, 1.7, 0.4))
    a.flat(a.oval(0, -50.2, 1.8), "a01820", rim=True, bev=True)
    a.put(a.oval(-0.5, -50.8, 0.55), "ffffff", 0.85)
    for x in (-18.4, 16.6):
        for y in (-38, -12):
            a.gold(a.rect(x, y, 1.6, 4.4, 0.4))


@piece("stand", (-9, -16, 9, 2))
def stand(a):
    a.shadow(14)
    a.wood(a.rect(-5, -2, 10, 2, 0.6), "4e321c", "h")
    a.wood(a.rect(-1.5, -11, 3, 9.2), "4e321c")
    for y, r in ((-9, 2.3), (-3.6, 2.6)):
        a.wood(a.oval(0, y, r, 1.1), "5e3e22", "h")
    a.wood(a.rect(-7, -13, 14, 2.5, 0.6), "78522e", "h")
    a.cloth(a.poly(-6.4, -14.2, 6.4, -14.2, 6.4, -12.4, 4.4, -9, 2.4, -12.4, -6.4, -12.4), "7a0d12", 2.6, 0.2)
    a.gold(a.rect(-6.4, -12.9, 12.8, 0.55), rim=False)
    a.gold(a.oval(4.4, -8.6, 0.75))


@piece("cauldron", (-16, -23, 16, 2))
def cauldron(a):
    a.shadow(27)
    for x in (-10, 8):
        a.metal(a.poly(x, -8, x + 2.4, -8, x + (0 if x < 0 else 3.6), 0, x + (-1.2 if x < 0 else 2.4), 0), "2c2a34")
    for x0, x1 in ((-9, 2), (-3, 9)):
        a.wood(a.line([x0, -0.9, x1, -2.3], 1.6), "5a3014", "h")
    belly = a.poly(-12, -18, 12, -18, 13.2, -13, 11.4, -8.4, 8, -4.8, -8, -4.8, -11.4, -8.4, -13.2, -13)
    a.metal(belly, "262330", gloss=0.55)
    a.tint(belly * np.clip((a.Y + 9) / 4, 0, 1), "ff8c28", 0.35)
    for x in (-9, -3, 3, 9):
        a.rivet(x, -15.8, 0.45, "55525e")
    for x in (-13.4, 13.4):
        ring = np.clip(a.oval(x, -14.4, 1.9) - a.oval(x, -14.4, 1.1), 0, 1)
        a.metal(ring, "4a4854", bev=False)
    a.metal(a.rect(-13.4, -20.4, 26.8, 3, 1.3), "4a4858", gloss=0.5)
    a.flat(a.oval(0, -19.6, 11, 1.1), "3fc878", rim=True)
    a.put(a.oval(-2, -19.8, 7, 0.6), "a8ffc8", 0.85)
    a.glow(0, -20, 9, "5ae696", 0.35)


@piece("counter", (-24, -22, 24, 2))
def counter(a):
    a.shadow(44)
    a.wood(a.rect(-20, -10.4, 40, 10.4), "603e22")
    for x in range(-14, 20, 7):
        a.tint(a.rect(x, -10.4, 0.34, 10.4), "1c1006", 0.85)
    for y in (-8.4, -2.4):
        a.metal(a.rect(-20, y, 40, 1.1), "5a5e66", bev=False, rim=False)
        for x in range(-18, 20, 7):
            a.rivet(x, y + 0.55, 0.34)
    a.tint(a.rect(-20, -10.4, 40, 1.4), "000000", 0.45)
    a.wood(a.rect(-22, -14, 44, 3, 0.4), "78522e", "h")
    a.tint(a.rect(-22, -14, 44, 0.45), "ffd8a0", 0.5)
    a.gold(a.rect(16, -18, 3, 4, 0.5))                              # a mug
    a.edge(a.line([19, -17, 20.6, -16.4, 20.6, -15.4, 19, -14.8], 0.7))
    a.gold(a.line([19, -17, 20.6, -16.4, 20.6, -15.4, 19, -14.8], 0.7), rim=False)
    a.flat(a.rect(15.8, -19, 3.4, 1.4, 0.6), "ece4d0", rim=True)
    a.glass(-20.4, -18.4, 3.6, 4.4, "961e1e", 0.8, 0.8)             # two bottles
    a.glass(-15.4, -18.4, 3.6, 4.4, "46823c", 0.8, 0.8)
    for x in (-18.6, -13.6):
        a.flat(a.rect(x - 0.6, -20.4, 1.2, 2.2), "78522e", rim=True)


# ====================================================================
# NEW PIECES, ONLY ON THE THOR
# ====================================================================
def curve(pts, steps=14):
    """A smooth line through the points (Catmull-Rom)."""
    out = []
    p = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(p) - 2):
        for j in range(steps):
            u = j / steps
            out.append(tuple(
                0.5 * (2 * p[i][k] + (p[i + 1][k] - p[i - 1][k]) * u
                       + (2 * p[i - 1][k] - 5 * p[i][k] + 4 * p[i + 1][k] - p[i + 2][k]) * u * u
                       + (3 * p[i][k] - p[i - 1][k] - 3 * p[i + 1][k] + p[i + 2][k]) * u ** 3)
                for k in (0, 1)))
    out.append(pts[-1])
    return out


def wyrm(a, x, y, s):
    """The royal badge: a winged golden wyrm."""
    def poly(*q):
        return a.poly(*[v for i in range(0, len(q), 2) for v in (x + q[i] * s, y + q[i + 1] * s)])
    wing = poly(0.3, -0.5, -0.4, -2.4, -3.2, -3.4, -2.5, -1.8, -3.3, -1.0, -2.2, -0.4, -2.7, 0.7, -1.2, 0.2,
                0.1, 0.8)
    body = curve([(0.7, -2.4), (-0.3, -1.2), (0.3, 0.1), (1.3, 1.2), (0.5, 2.4), (-1.0, 2.3), (-2.0, 3.0)])
    m = wing
    for i, (px, py) in enumerate(body):
        r = s * (0.62 - 0.46 * i / (len(body) - 1))
        m = np.maximum(m, a.oval(x + px * s, y + py * s, r))
    head = poly(0.0, -2.3, 0.3, -3.3, 1.4, -3.5, 2.9, -2.9, 1.7, -2.6, 2.6, -1.9, 1.2, -1.7, 0.7, -1.5)
    horn = poly(0.5, -3.1, -1.0, -4.1, 0.2, -2.6)
    tail = poly(-1.8, 2.8, -3.3, 2.2, -2.8, 3.1, -2.9, 4.0)
    for part in (head, horn, tail):
        m = np.maximum(m, part)
    a.gold(m)
    for q in ((-3.2, -3.4), (-3.3, -1.0), (-2.7, 0.7)):
        a.tint(a.line([x + 0.1 * s, y - 0.1 * s, x + q[0] * s * 0.92, y + q[1] * s * 0.92], 0.16 * s), "5a3c08", 0.7)
    a.flat(a.oval(x + 1.1 * s, y - 2.95 * s, s * 0.24), "a01820")


@piece("banner", (-12, -54, 12, 2))
def banner(a):
    a.shadow(14)
    a.gold(a.poly(-5, 0, -3.4, -2.6, 3.4, -2.6, 5, 0))
    a.wood(a.rect(-0.9, -50, 1.8, 48), "4a3020")
    a.gold(a.oval(0, -51, 1.6))
    a.gold(a.poly(-1, -51.8, 0, -53.6, 1, -51.8))
    a.gold(a.rect(-9.6, -48.2, 19.2, 1.5, 0.6))
    for x in (-9.6, 9.6):
        a.gold(a.oval(x, -47.5, 1.2))
    sheet = a.poly(-8.4, -46.8, 8.4, -46.8, 8.4, -17, 0, -11, -8.4, -17)
    a.cloth(sheet, "7a0d12", 5.2, 0.3)
    for x in (-7.4, 6.4):
        a.tint(a.rect(x, -46.6, 1, 30.2) * sheet, "c4a042", 0.9)
    wyrm(a, 0, -32, 1.75)
    for x, y in ((-8.4, -17), (0, -11), (8.4, -17)):
        a.gold(a.oval(x, y + 0.6, 0.9))
        for d in (-0.5, 0, 0.5):
            a.flat(a.line([x + d * 0.5, y + 1.2, x + d, y + 3.4], 0.28), "c4a042")


@piece("pillar", (-10, -55, 10, 2))
def pillar(a):
    a.shadow(18, 0, 0.45)
    shaft = a.rect(-5, -46, 10, 40)
    a.stone(shaft, "8c8894")
    a.tint(shaft * np.clip(a.X / 5, 0, 1), "000000", 0.45)
    a.tint(shaft * np.exp(-((a.X + 2.4) / 1.6) ** 2), "ffffff", 0.22)
    for x in (-3, -0.6, 1.8, 3.8):
        a.tint(a.rect(x, -45, 0.45, 38), "22202a", 0.45)
        a.tint(a.rect(x + 0.45, -45, 0.35, 38), "ffffff", 0.2)
    wave = noise(a.W, a.H, 2 * a.k, 5 * a.k, 77)
    vein = np.clip(0.13 - np.abs(np.sin((a.X + a.Y * 0.35 + wave * 2.4) * 0.8)), 0, 1) * 6
    a.tint(shaft * vein, "d8d4e0", 0.35)
    for x, y, w, h in ((-8, -2.6, 16, 2.6), (-7, -5, 14, 2.6), (-6, -6.8, 12, 2)):
        a.stone(a.rect(x, y, w, h, 0.5), "77737f")
    a.gold(a.rect(-5.8, -8, 11.6, 1.5, 0.6))
    a.gold(a.rect(-5.8, -46.4, 11.6, 1.5, 0.6))
    a.stone(a.poly(-5.4, -46.4, -7.6, -51, 7.6, -51, 5.4, -46.4), "9a96a2")
    for sign in (-1, 1):
        a.gold(a.line([sign * 2, -47.4, sign * 4, -49.6, sign * 6, -49, sign * 5.6, -47.8], 0.8))
    a.gold(a.oval(0, -48.8, 1.3))
    a.stone(a.rect(-8.6, -54, 17.2, 3.2, 0.5), "8c8894")


@piece("armor", (-13, -42, 13, 2))
def armor(a):
    a.shadow(18)
    a.wood(a.rect(-7, -2, 14, 2, 0.6), "342012", "h")
    a.wood(a.line([10.4, -1, 10.4, -37], 1.1), "54361e")    # his halberd
    a.metal(a.poly(10.4, -41.6, 11.6, -37.4, 9.2, -37.4), "b8bec8")
    a.metal(a.poly(10.6, -37.6, 13, -36.6, 13, -32.6, 10.6, -33.6), "a8aeb8")
    for sign in (-1, 1):
        a.metal(a.rect(sign * 2.6 - 1.7, -15, 3.4, 13, 1), "8a909a")
        a.metal(a.oval(sign * 2.6, -9, 2.1, 1.5), "b0b6c0")
        a.metal(a.poly(sign * 0.8, -3, sign * 5.4, -3, sign * 5.8, -1.4, sign * 0.8, -1.4), "70767f")
    a.cloth(a.poly(-4, -18, 4, -18, 3, -7, 0, -5.6, -3, -7), "a01820", 3, 0.28)
    for sign in (-1, 1):
        a.metal(a.poly(sign * 1.6, -19, sign * 6, -19, sign * 6.6, -13.6, sign * 2.4, -12.6), "949aa4")
    plate = a.poly(-6.4, -29, -2, -30.4, 2, -30.4, 6.4, -29, 5, -21, 4.4, -18, -4.4, -18, -5, -21)
    a.metal(plate, "a2a8b2", gloss=0.55)
    a.tint(a.line([0, -30, 0, -19], 0.4), "3a3e46", 0.8)
    wyrm(a, 0, -24.4, 0.75)
    a.gold(a.rect(-4.8, -19, 9.6, 1.6, 0.4))
    for sign in (-1, 1):
        a.metal(a.rect(sign * 8 - 1.5, -27, 3, 10.4, 1.3), "868c96")
        a.metal(a.oval(sign * 8, -16.2, 1.7), "70767f")
        a.metal(a.oval(sign * 6.8, -28, 3.1, 2.6), "b0b6c0", gloss=0.5)
        a.rivet(sign * 6.8, -28, 0.45, "e8d490")
    helm = np.clip(a.rect(-4, -37, 8, 7, 1.4) + a.oval(0, -36.6, 4, 2.6), 0, 1)
    a.metal(helm, "aab0ba", gloss=0.55)
    a.flat(a.rect(-3.2, -34.8, 6.4, 1.1), "08070a")          # visor slit
    a.tint(a.rect(-0.35, -34, 0.7, 3.4), "08070a", 0.9)
    for x in (-1.8, 1.8):
        for y in (-32.4, -31.2):
            a.flat(a.oval(x, y, 0.3), "1a1a20")
    a.gold(a.rect(-0.5, -39.6, 1, 4.6, 0.4))
    plume = a.line([0.2, -39, 2.2, -41, 4.8, -40.4, 6, -37.8], 1.8)
    a.edge(plume, 0.22)
    a.put(plume, "b01c26")


def goblet(a, x, y, s=1.0):
    a.gold(a.poly(x - 1.3 * s, y - 3.6 * s, x + 1.3 * s, y - 3.6 * s, x + 0.55 * s, y - 1.8 * s,
                  x - 0.55 * s, y - 1.8 * s))
    a.gold(a.rect(x - 0.3 * s, y - 1.9 * s, 0.6 * s, 1.6 * s))
    a.gold(a.rect(x - 1 * s, y - 0.55 * s, 2 * s, 0.55 * s, 0.2))


def candelabrum(a, x, y):
    a.gold(a.rect(x - 1.8, y - 0.8, 3.6, 0.8, 0.3))
    a.gold(a.rect(x - 0.5, y - 9, 1, 8.4))
    a.gold(a.line([x - 3.2, y - 8.4, x - 2.2, y - 6.6, x, y - 6, x + 2.2, y - 6.6, x + 3.2, y - 8.4], 0.7))
    for d, lift in ((-3.2, 0), (0, 0.9), (3.2, 0)):
        a.flat(a.rect(x + d - 0.55, y - 11.6 - lift, 1.1, 3.2, 0.2), "e6dcbe", rim=True, bev=True)
        a.glow(x + d, y - 12.6 - lift, 2.2, "ffb030", 0.6)
        a.flat(a.oval(x + d, y - 12.5 - lift, 0.5, 0.95), "ffd868")


@piece("banquet", (-28, -30, 28, 2))
def banquet(a):
    a.shadow(54, 0, 0.45)
    for x in (-22, 19):
        a.wood(a.rect(x, -10, 3, 10, 0.5), "3c2616")
        a.wood(a.oval(x + 1.5, -5.4, 2.2, 1.4), "4a3020", "h")
    a.wood(a.rect(-19, -4, 38, 1.4), "342012", "h")
    a.cloth(a.poly(-25, -13.6, 25, -13.6, 26.4, -6.6, -26.4, -6.6), "e8e2d2", 6.4, 0.14)
    a.cloth(a.rect(-9, -13.8, 18, 9.4), "7a0d12", 5, 0.2)
    a.gold(a.rect(-9, -5.6, 18, 0.9), rim=False)
    wyrm(a, 0, -9.6, 0.8)
    a.wood(a.rect(-25.6, -14.8, 51.2, 1.6, 0.5), "78522e", "h")
    candelabrum(a, -20, -14.6)
    candelabrum(a, 20, -14.6)
    a.metal(a.oval(0, -15.3, 7.6, 1.1), "b4bac4", gloss=0.6)     # the roast
    a.stone(a.oval(0, -17.6, 4.8, 2.7), "8a4a1c")
    a.tint(a.oval(-1.2, -18.8, 2.4, 0.9), "f0b060", 0.55)
    for sign in (-1, 1):
        a.flat(a.line([sign * 4, -17.4, sign * 6, -19.4], 0.8), "e8e0c8", rim=True)
        a.flat(a.oval(sign * 6.2, -19.7, 0.75), "e8e0c8", rim=True)
    a.metal(a.poly(8.6, -18, 15.4, -18, 13.4, -15.4, 10.6, -15.4), "8a6c38")  # fruit
    for x, y, c in ((10, -18.4, "b8242c"), (12, -19.2, "d89020"), (14, -18.4, "6a9430"),
                    (11.2, -18, "6a1858"), (13, -18, "b8242c")):
        a.flat(a.oval(x, y, 1.35), c, rim=True, bev=True)
    a.stone(a.oval(-11.4, -16.2, 3.6, 1.8), "b07a38")            # bread
    for x in (-13, -11.4, -9.8):
        a.tint(a.line([x, -17.4, x + 0.8, -16.2], 0.35), "f0d090", 0.85)
    for x in (-15.6, -6.8, 6.6, 16.6):
        goblet(a, x, -14.8)


@piece("desk", (-18, -34, 18, 2))
def desk(a):
    a.shadow(32)
    back = np.clip(a.rect(-6.6, -27, 13.2, 17) + a.oval(0, -27, 6.6, 4), 0, 1)   # the chair behind
    a.wood(back, "3c2616")
    a.cloth(np.clip(a.rect(-4.6, -26, 9.2, 13) + a.oval(0, -26, 4.6, 3), 0, 1), "7a0d12", 3.4, 0.18)
    for x in (-6.6, 6.6):
        a.gold(a.oval(x, -28, 1.2))
    for x in (-15, 6):
        a.wood(a.rect(x, -12, 9, 12, 0.4), "4e321c")
        for y in (-10.6, -5.6):
            a.wood(a.rect(x + 1, y, 7, 4, 0.4), "603e22", "h")
            a.gold(a.oval(x + 4.5, y + 2, 0.75))
    a.wood(a.rect(-17, -14.6, 34, 2.8, 0.5), "78522e", "h")
    for y, c, w in ((-16.4, "641c22", 7), (-18, "1e4a3a", 6.4), (-19.4, "26345a", 5.6)):
        a.flat(a.rect(-15.2, y, w, 1.7, 0.3), c, rim=True, bev=True)
        a.flat(a.rect(-15.2 + w - 1.1, y + 0.35, 1.1, 1.0), "e8dcb4")
    page = a.poly(-4.8, -17, -0.2, -15.8, 4.8, -17, 5.6, -15, -0.2, -13.9, -5.6, -15)
    a.flat(page, "ead9ae", rim=True, bev=True)
    a.tint(a.line([-0.2, -15.8, -0.2, -14], 0.3), "6a5030", 0.9)
    for y in (-15.9, -15.1):
        for x in (-4, 1):
            a.tint(a.line([x, y, x + 3, y + 0.45], 0.2), "3a2a14", 0.75)
    a.metal(a.rect(8, -17.4, 2.8, 2.8, 0.8), "2a2c3a")
    quill = a.poly(9.6, -17.2, 10.6, -21.6, 14, -24.4, 13, -21, 10.2, -17)
    a.flat(quill, "e8e4d8", rim=True)
    a.tint(a.line([9.6, -17.2, 13.6, -23.8], 0.25), "8a8070", 0.9)
    a.gold(a.rect(12.6, -15.4, 3.6, 0.8, 0.3))
    a.flat(a.rect(13.6, -19, 1.6, 3.8, 0.3), "e6dcbe", rim=True, bev=True)
    a.glow(14.4, -20.2, 2.4, "ffb030", 0.65)
    a.flat(a.oval(14.4, -20, 0.55, 1.1), "ffd868")


@piece("bookshelf", (-14, -41, 14, 2))
def bookshelf(a):
    a.shadow(26, 0, 0.45)
    a.wood(a.rect(-12, -36, 24, 36, 0.4), "462c18")
    a.flat(a.rect(-10.2, -34, 20.4, 31.6), "1a1008", rim=True)
    r = np.random.default_rng(31)
    spines = ["641c22", "1e4a3a", "26345a", "7a5a1c", "4a2a4a", "803c18", "2c4c58"]
    for row, floor in enumerate((-26.4, -18.6, -10.8, -3)):
        x = -10
        while x < 9.4:
            if row == 1 and -1 < x < 3:                          # a skull on the shelf
                a.flat(a.oval(x + 1.9, floor - 2.4, 1.8), "d8d0b8", rim=True, bev=True)
                a.flat(a.rect(x + 1, floor - 1.6, 1.8, 1.6, 0.3), "c8c0a8", rim=True)
                for d in (1.2, 2.6):
                    a.flat(a.oval(x + d, floor - 2.4, 0.48), "0c0808")
                x += 4.2
                continue
            w, h = r.uniform(1.0, 2.2), r.uniform(4.6, 6.8)
            w = min(w, 10 - x)
            if r.random() < 0.09 and x + 3 < 9:                  # one leaning
                m = a.poly(x + 2.4, floor - h + 0.4, x + 3.8, floor - h + 1, x + 1.4, floor, x, floor - 0.6)
                a.flat(m, spines[int(r.integers(len(spines)))], rim=True, bev=True)
                x += 4
                continue
            m = a.rect(x, floor - h, w - 0.1, h, 0.2)
            a.flat(m, spines[int(r.integers(len(spines)))], rim=True, bev=True)
            a.tint(a.rect(x, floor - h + 1, w - 0.1, 0.45), "d8b860", 0.85)
            a.tint(a.rect(x, floor - 1.6, w - 0.1, 0.45), "d8b860", 0.85)
            x += w
    for y in (-26.4, -18.6, -10.8, -3):
        a.wood(a.rect(-10.4, y, 20.8, 1.3), "603e22", "h")
    a.wood(a.rect(-13, -38.4, 26, 3, 0.6), "603e22", "h")
    a.gold(a.rect(-13, -36.2, 26, 0.6), rim=False)


@piece("globe", (-9, -23, 9, 2))
def globe(a):
    a.shadow(13)
    a.wood(a.poly(-5, 0, -1, -4, 1, -4, 5, 0, 3, 0, 0, -2.4, -3, 0), "4a3020")
    a.wood(a.rect(-0.9, -8, 1.8, 5), "4a3020")
    ring = np.clip(a.oval(0, -14.6, 7.6) - a.oval(0, -14.6, 6.6), 0, 1) * np.clip((a.X + 1) * 2, 0, 1)
    sphere = a.oval(0, -14.6, 6.2)
    a.edge(sphere)
    d = np.sqrt((a.X + 2.2) ** 2 + (a.Y + 16.8) ** 2)
    a.put(sphere, a.shade("2e5c74", 0.55 * np.exp(-(d / 3.4) ** 2) - 0.45 * np.clip((d - 4) / 5, 0, 1)))
    land = np.clip(noise(a.W, a.H, 1.9 * a.k, 1.5 * a.k, 5) * 3, 0, 1)
    a.tint(sphere * land, "8a9440", 0.85)
    a.tint(sphere * np.clip((a.X + a.Y + 17) / 6, 0, 1), "000000", 0.35)
    for x in (-3, 0, 3):
        a.tint(np.clip(a.oval(0, -14.6, abs(x) + 0.3, 6.2) - a.oval(0, -14.6, abs(x), 6), 0, 1), "e8d890", 0.4)
    a.gold(ring)
    a.gold(a.oval(0, -21.8, 0.9))


@piece("goldpile", (-17, -14, 17, 2))
def goldpile(a):
    a.shadow(30)
    r = np.random.default_rng(17)
    a.stone(a.poly(-13, 0, -7, -5, 0, -8, 7, -5.4, 13, 0), "8a6a1c")
    for i in range(120):
        x = r.uniform(-13, 13)
        top = -8.6 * max(0, 1 - (abs(x) / 14) ** 1.4)
        y = r.uniform(top, -0.5)
        a.gold(a.oval(x, y, 1.3, 0.75))
    for x, y, c in ((-6, -4.4, "b8242c"), (4, -6.2, "2464c8"), (8, -2.4, "1e8a4a"), (-1, -1.6, "8a2aa0")):
        a.flat(a.poly(x, y - 1.3, x + 1.3, y, x, y + 1.3, x - 1.3, y), c, rim=True, bev=True)
        a.put(a.oval(x - 0.35, y - 0.35, 0.3), "ffffff", 0.85)
    goblet(a, -9.4, -3.6, 1.5)
    a.gold(a.poly(-2.6, -7.4, -2.6, -11.4, -1, -9.4, 0.2, -12.2, 1.4, -9.4, 3, -11.4, 3, -7.4))
    a.flat(a.oval(0.2, -8.6, 0.65), "b8242c", rim=True)
    for x, y in ((-3, -6), (6, -4.4), (10, -1.4)):
        a.put(a.line([x - 0.9, y, x + 0.9, y], 0.16), "fff8d0", 0.9)
        a.put(a.line([x, y - 0.9, x, y + 0.9], 0.16), "fff8d0", 0.9)


@piece("brazier", (-10, -24, 10, 2))
def brazier(a):
    a.shadow(14)
    for x0, x1 in ((-5.6, -1.4), (5.6, 1.4), (0, 0)):
        a.metal(a.line([x0, -0.6, x1, -13], 1.3), "30323a")
    a.metal(a.rect(-3.8, -6.4, 7.6, 1.1), "3a3c44")
    a.glow(0, -16.4, 9, "ff7818", 0.45)
    r = np.random.default_rng(8)
    for i in range(16):
        x, y = r.uniform(-5.6, 5.6), r.uniform(-16.8, -15.6)
        a.stone(a.oval(x, y, 1.4, 1.0), "261612", rim=False)
        a.put(a.oval(x, y - 0.3, 0.55, 0.4), "ffa030", 0.9)
    bowl = a.poly(-7.6, -16, 7.6, -16, 5.4, -12, 2.6, -10.8, -2.6, -10.8, -5.4, -12)
    a.metal(bowl, "464850", gloss=0.5)
    a.gold(a.rect(-8, -16.6, 16, 1.4, 0.6))
    for x in (-4.4, 0, 4.4):
        a.rivet(x, -13.6, 0.45, "c4a042")


@piece("bust", (-9, -34, 9, 2))
def bust(a):
    a.shadow(14)
    for x, y, w, h in ((-6.4, -2.4, 12.8, 2.4), (-5, -15, 10, 12.8), (-6.4, -17.4, 12.8, 2.6)):
        a.stone(a.rect(x, y, w, h, 0.4), "6c6874")
    a.flat(a.rect(-3.2, -11.6, 6.4, 5, 0.3), "2c2a32", rim=True)
    a.gold(a.rect(-2.8, -11.2, 5.6, 4.2, 0.2), rim=False)
    wyrm(a, 0, -9, 0.45)
    shoulders = a.poly(-6, -17.4, -5.2, -21, -2, -22.6, 2, -22.6, 5.2, -21, 6, -17.4)
    a.stone(shoulders, "c4c0c8")
    a.stone(a.rect(-1.5, -24, 3, 2.4), "bcb8c0", rim=False, bev=False)
    a.stone(a.oval(0, -26.4, 3.1, 3.5), "cac6ce")
    for x in (-1.25, 1.25):
        a.flat(a.rect(x - 0.42, -27.2, 0.85, 0.85), "0c0a0e")    # black eyes
    a.tint(a.line([0, -26.6, -0.3, -25], 0.3), "6a6672", 0.8)
    a.tint(a.line([-1.2, -24.1, 1.2, -24.1], 0.3), "6a6672", 0.8)
    beard = a.poly(-2.8, -25.2, -1.2, -23.4, 0, -23.8, 1.2, -23.4, 2.8, -25.2, 2, -22, 0, -20.6, -2, -22)
    a.stone(beard, "b4b0ba", rim=False)
    a.gold(a.poly(-3.2, -28.8, -3.4, -32.4, -1.6, -30.6, 0, -33, 1.6, -30.6, 3.4, -32.4, 3.2, -28.8))


@piece("harp", (-11, -34, 11, 2))
def harp(a):
    a.shadow(15)
    a.wood(a.rect(-7, -2.4, 14, 2.4, 0.8), "4a3020", "h")
    for i in range(9):
        x = -5.4 + i * 1.35
        top = -28.4 + 3.4 * math.sin(i / 8 * math.pi) + i * 0.6
        a.put(a.line([x, top, x, -3 - (8 - i) * 0.5], 0.18), "e8dcb0", 0.95)
    a.gold(a.line([-7, -2.6, -7, -30], 1.7))
    a.gold(a.line([-7, -30, -3, -31.4, 1, -28.4, 4, -26.4, 7.4, -27.4], 1.6))
    a.gold(a.line([7.4, -27.4, 6.4, -18, 3, -8, -6, -2.8], 1.9))
    a.gold(a.oval(-7, -31, 1.8))
    a.flat(a.oval(-7, -31, 0.7), "a01820", rim=True)


@piece("chandelier", (-22, -56, 22, -34))
def chandelier(a):
    for y in np.arange(-56, -47, 2.0):
        ring = np.clip(a.oval(0, y + 1.2, 0.95, 1.5) - a.oval(0, y + 1.2, 0.4, 0.95), 0, 1)
        a.metal(ring, "7a6a40", bev=False)
    for x in (-15, -5, 5, 15):
        a.metal(a.line([0, -47, x, -41], 0.6), "7a6a40", bev=False)
    a.gold(a.oval(0, -47, 2.1))
    hoop = np.clip(a.oval(0, -41, 17, 3.8) - a.oval(0, -41.4, 15.2, 2.5), 0, 1)
    a.gold(hoop)
    for x, y in ((-16, -41), (-9.4, -38.2), (0, -37.6), (9.4, -38.2), (16, -41), (-8, -44.2), (8, -44.2)):
        a.gold(a.poly(x - 1.5, y - 1, x + 1.5, y - 1, x + 0.8, y + 0.6, x - 0.8, y + 0.6))
        a.flat(a.rect(x - 0.7, y - 5, 1.4, 4, 0.25), "e6dcbe", rim=True, bev=True)
    for x in (-12.6, -4.8, 4.8, 12.6):
        a.flat(a.poly(x, -38.6 + abs(x) * -0.08, x + 0.8, -36.8, x, -35.2, x - 0.8, -36.8), "9ad8f0", rim=True)


@piece("plant", (-10, -24, 10, 2))
def plant(a):
    a.shadow(12)
    r = np.random.default_rng(22)
    greens = ["2a5c20", "3c7a2c", "4c9038", "1e4418"]
    for i in range(46):
        t = r.uniform(-2.7, -0.45)
        n = r.uniform(4, 12)
        x, y = r.uniform(-2, 2), -8.6
        mx, my = x + n * 0.55 * math.cos(t), y + n * 0.75 * math.sin(t)
        ex, ey = x + n * math.cos(t) * 1.02, y + n * math.sin(t) * 0.9 + 2.4
        a.flat(a.line([x, y, mx, my], 0.3), "26501c")
        dx, dy = ex - mx, ey - my
        length = math.hypot(dx, dy) or 1
        px, py = -dy / length, dx / length
        side = [(mx + dx * u + px * w, my + dy * u + py * w)
                for u, w in ((0, 0), (0.2, 0.75), (0.45, 1.0), (0.75, 0.65), (1, 0),
                             (0.75, -0.65), (0.45, -1.0), (0.2, -0.75))]
        leaf = a.poly(*[v for q in side for v in q])
        a.flat(leaf, greens[i % 4], rim=True, bev=True)
        a.tint(a.line([mx, my, mx + dx * 0.85, my + dy * 0.85], 0.16), "a8d870", 0.55)
    a.stone(a.poly(-5, -8, 5, -8, 3.6, 0, -3.6, 0), "a0522c")
    a.stone(a.rect(-5.8, -9.8, 11.6, 2.4, 0.6), "b0603a")
    a.tint(a.rect(-4.6, -5.4, 9.2, 0.8), "e8c890", 0.6)


@piece("drawers", (-14, -31, 14, 2))
def drawers(a):
    a.shadow(25)
    for x in (-11, 8):
        a.wood(a.rect(x, -2.4, 3, 2.4, 0.5), "2c1a0c")
    a.wood(a.rect(-12, -18, 24, 16), "4e321c", "h")
    for y in (-16.8, -11.8, -6.8):
        a.wood(a.rect(-10.6, y, 21.2, 4.2, 0.5), "68442a", "h")
        for x in (-5.4, 5.4):
            a.gold(a.rect(x - 1.5, y + 1.6, 3, 0.9, 0.4))
    a.wood(a.rect(-13, -20, 26, 2.4, 0.5), "603e22", "h")
    a.metal(a.poly(-9.6, -23.4, -1.6, -23.4, -3.2, -20, -8, -20), "b0bcc4", gloss=0.6)     # basin
    jug = np.clip(a.oval(5.4, -23, 3, 3) + a.rect(4, -28, 2.8, 4) + a.poly(3.6, -28.8, 7.2, -28.8, 6.6, -27.4, 4.2, -27.4), 0, 1)
    a.stone(jug, "3a6a8c")
    a.stone(a.line([7.8, -24.4, 9.6, -25.8, 8.6, -27.6, 6.8, -27.4], 0.8), "3a6a8c")
    a.tint(a.oval(4.2, -23.8, 0.8, 1.4), "d8f0ff", 0.65)


@piece("sacks", (-15, -17, 15, 2))
def sacks(a):
    a.shadow(27)
    def sack(x, w, h, c):
        body = a.poly(x - w, 0, x - w * 1.08, -h * 0.45, x - w * 0.6, -h * 0.82, x - w * 0.2, -h,
                      x + w * 0.2, -h, x + w * 0.6, -h * 0.82, x + w * 1.08, -h * 0.45, x + w, 0)
        a.cloth(body, c, 4.2, 0.14)
        a.tint(body * np.clip((a.X - x) / w, 0, 1), "000000", 0.32)
        a.cloth(a.poly(x - 1.8, -h - 2.4, x + 2, -h - 2, x + 0.8, -h + 0.2, x - 0.8, -h + 0.2), c, 2, 0.2)
        a.flat(a.rect(x - 1.5, -h - 0.4, 3, 0.9, 0.3), "4a3014", rim=True)
    sack(-6.4, 6, 12.4, "a08860")
    sack(5, 6.6, 10, "8c7650")
    heap = a.poly(7, 0, 9.4, -2.2, 11.4, -3, 13.4, -1.6, 14.6, 0)          # spilled grain
    a.stone(heap, "c4a04c")
    r = np.random.default_rng(41)
    for i in range(14):
        a.flat(a.rect(r.uniform(8.4, 13), -r.uniform(0.6, 2.2), 0.34, 0.34) * heap, "f0d890")


@piece("firewood", (-15, -15, 15, 2))
def firewood(a):
    a.shadow(27)
    for x in (-13, 11.4):
        a.wood(a.rect(x, -12, 1.6, 12, 0.4), "3c2616")
    r = np.random.default_rng(6)
    for row, (y, xs) in enumerate(((-2.4, (-8.6, -4.2, 0.2, 4.6, 8.8)), (-6.4, (-6.4, -2, 2.4, 6.8)), (-10.2, (-4.2, 0.2, 4.4)))):
        for x in xs:
            rr = r.uniform(2.0, 2.45)
            a.wood(a.oval(x, y, rr), "54341a", "h")
            a.flat(a.oval(x, y, rr * 0.72), "b4844a", rim=False)
            for k in (0.52, 0.3):
                ring = np.clip(a.oval(x, y, rr * k) - a.oval(x, y, rr * k - 0.28), 0, 1)
                a.tint(ring, "6a4420", 0.85)
            a.tint(a.line([x, y, x + rr * 0.6 * math.cos(row + x), y + rr * 0.6 * math.sin(row + x)], 0.2), "4a2c10", 0.9)


# ====================================================================
# WALL FITTINGS. each picture is one wall tile wide (32 units) and runs
# between two heights; heights count up from the floor here
# ====================================================================
def fitting(letter, low, high):
    def wrap(fn):
        art = Art(0, -high, 32, -low, PPU, seed=ord(letter) * 131)
        fn(art)
        art.save("w_" + letter)
        FITTINGS[letter] = (low, high)
        return fn
    return wrap


def frame(a, x, y, w, h, t=2.0):
    outer = a.rect(x, y, w, h, 0.7)
    inner = a.rect(x + t, y + t, w - 2 * t, h - 2 * t)
    a.gold(np.clip(outer - inner, 0, 1))
    a.tint(np.clip(a.rect(x + t * 0.45, y + t * 0.45, w - t * 0.9, h - t * 0.9)
                   - a.rect(x + t * 0.65, y + t * 0.65, w - t * 1.3, h - t * 1.3), 0, 1), "3a2404", 0.8)
    for cx in (x + t / 2, x + w - t / 2):
        for cy in (y + t / 2, y + h - t / 2):
            a.gold(a.oval(cx, cy, t * 0.62))


@fitting("p", 10, 31)
def portrait(a):
    a.tint(a.rect(6.8, -29.4, 20.4, 18.8), "000000", 0.0)
    a.put(a.rect(6.8, -29.4, 20.4, 18.8, 0.8), "000000", 0.45)
    a.flat(a.rect(7, -29, 18, 17), "1f1a2a")
    a.glow(16, -23, 11, "5a4a72", 0.8)
    robe = a.poly(10, -14, 11, -18, 14, -20.4, 18, -20.4, 21, -18, 22, -14)
    a.cloth(robe * a.rect(8, -28, 16, 14), "7a0d12", 3.2, 0.28)
    a.flat(a.poly(14, -20.4, 16, -16.6, 18, -20.4), "e8e2d2", rim=True)
    for x in (14.6, 16, 17.4):
        a.flat(a.oval(x, -19.2 + (x == 16) * 1.0, 0.25), "1a1018")
    a.gold(a.line([12, -18.4, 14.4, -16, 16, -15.6, 17.6, -16, 20, -18.4], 0.45))
    a.flat(a.oval(16, -23, 2.9, 3.4), "c9a27e", rim=True, bev=True)
    hair = np.clip(a.oval(16, -23.6, 3.9, 3.6) - a.oval(16, -22.6, 2.6, 3.2), 0, 1)
    a.flat(hair * a.rect(10, -29, 12, 8), "4a2e14", rim=True)
    for x in (14.85, 17.15):
        a.flat(a.rect(x - 0.34, -23.6, 0.7, 0.7), "0a0608")      # black eyes
    a.tint(a.line([16, -23, 15.7, -21.9], 0.24), "8a5a40", 0.85)
    a.tint(a.line([15.1, -20.8, 16.9, -20.8], 0.3), "7a3028", 0.85)
    a.gold(a.poly(13.4, -25.4, 13.2, -28, 14.6, -26.8, 16, -28.6, 17.4, -26.8, 18.8, -28, 18.6, -25.4))
    a.flat(a.oval(16, -26, 0.45), "b01820")
    frame(a, 6, -30, 20, 18.6, 2.1)
    a.gold(a.rect(12.6, -12.2, 6.8, 1.9, 0.4))
    a.tint(a.line([13.8, -11.3, 18.2, -11.3], 0.3), "4a3008", 0.85)


@fitting("f", 8, 48)
def flag(a):
    sheet = a.poly(8, -46.4, 24, -46.4, 24, -13.6, 16, -8, 8, -13.6)
    a.put(a.shift(sheet, 0.9, 0.7), "000000", 0.4)
    a.cloth(sheet, "8a0707", 5.4, 0.32)
    for x in (9, 21.8):
        a.tint(a.rect(x, -46.2, 1.2, 32.6) * sheet, "c4a042", 0.92)
    a.tint(a.poly(8, -15.4, 16, -9.8, 24, -15.4, 24, -13.6, 16, -8, 8, -13.6), "c4a042", 0.92)
    wyrm(a, 16, -30, 1.6)
    a.gold(a.rect(6.6, -48, 18.8, 2.2, 0.8))
    for x in (6.6, 25.4):
        a.gold(a.oval(x, -46.9, 1.35))
    a.gold(a.oval(16, -8, 1.0))


@fitting("s", 7, 30)
def shelf(a):
    r = np.random.default_rng(19)
    for floor, row in ((-21, 1), (-11, 0)):
        x = 4.2
        order = (0, 1, 2, 0, 3, 1, 0) if row else (2, 0, 3, 1, 0, 2, 1)
        i = 0
        while x < 27:
            kind = order[i % len(order)]
            c = ("b8332a", "57a047", "c4a042", "6a1414", "2a6a29", "2c5a8a")[int(r.integers(6))]
            if kind == 0:                                      # a jar
                a.glass(x, floor - 4.6, 3.2, 4.6, c, 0.7, 1.1)
                a.flat(a.rect(x + 0.6, floor - 5.6, 2, 1.1, 0.3), "b8884c", rim=True, bev=True)
                x += 3.9
            elif kind == 1:                                    # two books
                for d, h in ((0, 5.6), (1.7, 4.8)):
                    a.flat(a.rect(x + d, floor - h, 1.6, h, 0.2), c if d == 0 else "4a2a4a", rim=True, bev=True)
                    a.tint(a.rect(x + d, floor - h + 0.9, 1.6, 0.4), "d8b860", 0.9)
                x += 4.1
            elif kind == 2:                                    # a flask
                body = np.clip(a.oval(x + 1.8, floor - 1.9, 1.8, 1.9) + a.rect(x + 1.2, floor - 5, 1.2, 2), 0, 1)
                a.edge(body, 0.22)
                a.put(body, "b8c8d0", 0.9)
                a.put(a.oval(x + 1.8, floor - 1.6, 1.45, 1.45), c)
                a.put(a.oval(x + 1.2, floor - 2.3, 0.42), "ffffff", 0.8)
                a.flat(a.rect(x + 1, floor - 5.9, 1.6, 1.1, 0.3), "b8884c", rim=True)
                x += 4.3
            else:                                              # a rolled scroll and a box
                a.wood(a.rect(x, floor - 3, 3.8, 3, 0.3), "74502c", "h")
                a.gold(a.rect(x + 1.5, floor - 2.2, 0.8, 1.1, 0.2))
                a.flat(a.oval(x + 1.9, floor - 3.9, 1.7, 0.85), "e8d8a8", rim=True, bev=True)
                x += 4.4
            i += 1
        a.put(a.rect(3.6, floor + 1.8, 25, 1.4), "000000", 0.35)
        a.wood(a.rect(3, floor, 26, 2, 0.3), "54361e", "h")
        for bx in (5, 25.4):
            a.metal(a.poly(bx, floor + 2, bx + 1.6, floor + 2, bx + 0.2, floor + 4), "4a4c54")


@fitting("r", 3, 31)
def rack(a):
    for y in (-7, -27.4):
        a.wood(a.rect(3, y, 26, 1.8, 0.4), "4a2e18", "h")
        for x in (4.2, 27.8):
            a.rivet(x, y + 0.9, 0.5)
    for i, x in enumerate((7, 16, 25)):
        a.put(a.rect(x - 0.4, -28, 2.4, 22), "000000", 0.28)
        if i == 1:                                             # an axe
            a.wood(a.rect(x - 0.6, -29, 1.2, 24, 0.4), "6a4420")
            a.metal(a.poly(x - 0.5, -28.4, x - 4.6, -30, x - 5.4, -25, x - 4.6, -20, x - 0.5, -22), "9aa0a8", gloss=0.55)
            a.metal(a.poly(x + 0.5, -26.6, x + 3, -25, x + 0.5, -23.4), "787e88")
            a.gold(a.rect(x - 1, -27.4, 2, 4.6, 0.3))
        else:                                                  # a sword, point up
            blade = a.poly(x - 1, -12, x - 1, -27, x, -29.6, x + 1, -27, x + 1, -12)
            a.metal(blade, "b8bec8", gloss=0.55)
            a.tint(a.rect(x - 0.18, -26.4, 0.36, 13.6), "5a606a", 0.8)
            a.gold(a.rect(x - 2.6, -12.6, 5.2, 1.7, 0.6))
            a.wood(a.rect(x - 0.6, -11, 1.2, 4.6), "5c3218")
            for y in (-10, -8.6):
                a.tint(a.line([x - 0.6, y, x + 0.6, y - 0.6], 0.3), "c4a042", 0.8)
            a.gold(a.oval(x, -5.6, 1.15))


@fitting("w", 8, 29)
def window(a):
    a.put(a.rect(5.4, -27.2, 22, 17.8, 0.6), "000000", 0.4)
    a.wood(a.rect(6, -26.4, 20, 16.4, 0.5), "36200f", "h")
    for x, w in ((8, 7.6), (16.4, 7.6)):
        a.wood(a.rect(x, -24.4, w, 12.4, 0.3), "66441f")
        for d in (w / 3, 2 * w / 3):
            a.tint(a.rect(x + d, -24.4, 0.3, 12.4), "2e1c10", 0.85)
        for y in (-22.6, -15.6):
            a.metal(a.rect(x, y, w, 1.5, 0.2), "4e5255")
            for d in (1.2, w - 1.2):
                a.rivet(x + d, y + 0.75, 0.36)
    a.flat(a.rect(15.6, -24.4, 0.8, 12.4), "141a2a")            # night through the gap
    a.glow(16, -20, 2.6, "aac8ff", 0.45)
    for x in (13.8, 18.2):
        ring = np.clip(a.oval(x, -18, 1.0) - a.oval(x, -18, 0.55), 0, 1)
        a.metal(ring, "c4a042", bev=False)
    a.stone(a.rect(4.6, -10.4, 22.8, 2.2, 0.5), "66626c")
    a.stone(a.rect(5.4, -28.4, 21.2, 2.2, 0.5), "66626c")


@fitting("d", 0, 29)
def door_(a):
    arch = np.clip(a.rect(5.4, -22, 21.2, 22) + a.oval(16, -22, 10.6, 6.4), 0, 1)
    a.stone(arch, "4e4a54")
    frame_ = np.clip(a.rect(6, -21.6, 20, 21.6) + a.oval(16, -21.6, 10, 5.8), 0, 1)
    a.wood(frame_, "3a2414")
    leaf = np.clip(a.rect(8, -20.8, 16, 20.8) + a.oval(16, -20.8, 8, 4.6), 0, 1)
    a.wood(leaf, "5c3a20")
    for x in (11, 16, 21):
        a.tint(a.rect(x - 0.2, -26, 0.4, 26) * leaf, "1c1006", 0.85)
        a.tint(a.rect(x + 0.2, -26, 0.25, 26) * leaf, "ffd8a0", 0.22)
    for y in (-20, -6):
        a.metal(a.rect(8, y, 16, 1.8, 0.3), "3c3e46")
        for x in (9.4, 13, 19, 22.6):
            a.rivet(x, y + 0.9, 0.45)
    ring = np.clip(a.oval(21, -11, 1.6) - a.oval(21, -11, 0.95), 0, 1)
    a.gold(a.oval(21, -12.6, 0.9))
    a.gold(ring)


@fitting("m", 6, 33)
def mirror(a):
    a.put(a.oval(16.8, -18.6, 8.6, 12), "000000", 0.4)
    a.gold(a.oval(16, -19.5, 8.2, 11.6))
    glass = a.oval(16, -19.5, 6.4, 9.8)
    a.edge(glass, 0.35, 0.8, "3a2404")
    a.put(glass, a.shade("5a6a80", (-a.Y - 19.5) / 22 + noise(a.W, a.H, 3 * a.k, 3 * a.k, 3) * 0.04))
    for x0, y0, x1, y1, w in ((12, -19, 17, -27, 1.3), (14.6, -15.6, 19.6, -23.6, 0.55)):
        a.put(a.line([x0, y0, x1, y1], w) * glass, "e8f4ff", 0.4)
    a.gold(a.poly(13, -30.6, 16, -33, 19, -30.6))
    a.gold(a.oval(16, -30.8, 1.3))
    a.flat(a.oval(16, -30.8, 0.6), "a01820")
    a.gold(a.oval(16, -8, 1.5))


@fitting("h", 9, 32)
def heraldry(a):
    for sign in (-1, 1):
        x0, x1 = 16 - sign * 10.4, 16 + sign * 9.6
        a.put(a.line([x0 + 0.6, -10.4, x1 + 0.6, -29.4], 1.4), "000000", 0.35)
        a.metal(a.line([16 - sign * 4.6, -16.6, x1, -30], 1.25), "b8bec8", gloss=0.55)
        a.wood(a.line([x0 + sign * 1.2, -12.4, 16 - sign * 4.6, -16.6], 1.3), "5c3218", "h")
        a.gold(a.line([16 - sign * 7.4, -18.2, 16 - sign * 3.6, -13.8], 1.0))
        a.gold(a.oval(x0 + sign * 0.8, -12, 1.2))
    shield = a.poly(9, -29, 23, -29, 23, -20, 21, -15, 16, -11, 11, -15, 9, -20)
    a.put(a.shift(shield, 0.8, 0.8), "000000", 0.4)
    a.gold(shield)
    field = a.poly(10.4, -27.6, 21.6, -27.6, 21.6, -20.2, 19.8, -15.8, 16, -12.8, 12.2, -15.8, 10.4, -20.2)
    a.cloth(field, "7a0d12", 5, 0.16)
    a.tint(field * np.clip((a.X - 16) * 3, 0, 1), "000000", 0.25)
    wyrm(a, 16, -21, 1.15)


@fitting("t", 12, 34)
def trophy(a):
    plaque = a.poly(11, -23, 16, -25.4, 21, -23, 20, -17, 16, -13.4, 12, -17)
    a.put(a.shift(plaque, 0.8, 0.8), "000000", 0.4)
    a.wood(plaque, "4a2e18")
    for sign in (-1, 1):
        def x(d):
            return 16 + sign * d
        for pts, w in (([x(1.6), -23, x(5), -25.6, x(8.6), -28, x(10), -32], 1.5),
                       ([x(5), -25.6, x(5.4), -30.4], 1.1), ([x(8.4), -28, x(12.6), -29.4], 1.0),
                       ([x(3), -24.2, x(2.6), -28.4], 0.9)):
            m = a.line(pts, w)
            a.edge(m, 0.22)
            a.put(m, "d8c8a0")
            a.tint(m * np.clip((a.Y + 27) / 4, 0, 1), "8a6a40", 0.5)
    skull = a.poly(13.4, -23.6, 18.6, -23.6, 18, -19, 17, -16, 15, -16, 14, -19)
    a.flat(skull, "e0d6bc", rim=True, bev=True)
    for x_ in (14.6, 17.4):
        a.flat(a.oval(x_, -20.8, 0.8, 0.95), "100a08")
    for x_ in (15.5, 16.5):
        a.flat(a.oval(x_, -17, 0.3), "3a2a20")


@fitting("g", 7, 33)
def tapestry(a):
    a.put(a.rect(3.8, -30.4, 26, 22, 0.4), "000000", 0.38)
    sheet = a.rect(3, -31, 26, 21.6)
    a.cloth(sheet, "2a3a5c", 6.4, 0.14)
    moon = a.oval(23.4, -26.8, 2.2)
    a.flat(moon, "e8dcb0")
    a.cloth(a.poly(3, -16, 8, -20.4, 13, -17, 19, -22, 29, -15, 29, -9.4, 3, -9.4), "1e3a22", 5, 0.14, rim=False)
    for x, w, h in ((13.4, 3, 8), (16.4, 5, 5.6), (21.4, 3, 9.6)):      # a keep
        a.flat(a.rect(x, -16 - h, w, h), "8c8894", rim=True, bev=True)
        a.flat(a.poly(x - 0.4, -16 - h, x + w / 2, -19.4 - h, x + w + 0.4, -16 - h), "7a0d12", rim=True)
        a.flat(a.rect(x + w / 2 - 0.45, -15 - h + 1, 0.9, 1.6), "ffd868")
    wyrm(a, 8.4, -23, 1.05)
    for y in (-30.2, -10.8):
        a.gold(a.rect(3, y, 26, 0.9), rim=False)
    for x in (3, 28.1):
        a.gold(a.rect(x, -31, 0.9, 21.6), rim=False)
    a.wood(a.rect(2, -32.6, 28, 1.6, 0.6), "4a2e18", "h")
    for x in (2.2, 29.8):
        a.gold(a.oval(x, -31.8, 1.1))
    for x in np.arange(3.6, 29, 1.5):
        a.flat(a.line([x, -9.4, x, -7.4], 0.55), "c4a042", rim=True)


# a cartwheel of candles, for where a king's chandelier would be too grand
@piece("wheel", (-20, -52, 20, -34))
def wheel(a):
    for y in np.arange(-52, -47, 2.0):
        ring = np.clip(a.oval(0, y + 1.2, 0.95, 1.5) - a.oval(0, y + 1.2, 0.4, 0.95), 0, 1)
        a.metal(ring, "5a5e66", bev=False)
    for x in (-13, 0, 13):
        a.metal(a.line([0, -47, x, -41.4 if x else -38], 0.55), "5a5e66", bev=False)
    a.metal(a.oval(0, -47, 1.4), "5a5e66")
    hoop = np.clip(a.oval(0, -40.6, 17, 4) - a.oval(0, -41.4, 13.6, 2.1), 0, 1)
    a.wood(hoop, "6e4c2a", "h")
    a.wood(a.rect(-14, -41.6, 28, 1.1, 0.3), "54361e", "h")
    a.metal(np.clip(a.oval(0, -40.2, 17, 4) - a.oval(0, -41, 17, 3.6), 0, 1), "5a5e66", bev=False)
    for x, y in ((-15, -41), (-8, -38.2), (8, -38.2), (15, -41), (0, -44)):
        a.metal(a.rect(x - 1.3, y - 0.8, 2.6, 1.2, 0.3), "5a5e66")
        a.flat(a.rect(x - 0.7, y - 4.8, 1.4, 4.2, 0.25), "e6dcbe", rim=True, bev=True)


# the lamps' iron: cap, bars and foot, with the glass left clear so the flame
# behind shows. (in the lamp's own units: about 30 wide and 52 tall)
@piece("lantern", (-17, -31, 17, 28), 1)
def lantern(a):
    iron = "4a4e58"
    a.metal(a.poly(-16, -13, -8, -23, 8, -23, 16, -13), iron)
    a.metal(a.poly(-7, -22, -4, -30, 4, -30, 7, -22), "6a6e78")
    a.flat(a.poly(-3, -23, -1.4, -27, 1.4, -27, 3, -23), "1e1e24")
    for x, w in ((-12, 4), (-1, 2), (8, 4)):
        a.metal(a.rect(x, -13, w, 26), "565a64", bev=False)
    a.gold(a.rect(-12, -2, 24, 3))
    a.metal(a.rect(-16, -16, 32, 4), "7a7e8a")
    a.metal(a.rect(-15, 12, 30, 5), "7a7e8a")
    a.metal(a.rect(-11, 17, 22, 5), iron)
    a.gold(a.rect(-4, 22, 8, 5))


# ====================================================================
# THE THINGS WORTH STEALING (centred, about 24 across, as loot.lua has them).
# 1.25 pixels a unit, so on their stands they match the furniture's pixels
# ====================================================================
def loot(name):
    return piece("loot_" + name, (-16, -16, 16, 16), 1.25)


def gem(a, x, y, r, colour):
    a.flat(a.oval(x, y, r), colour, rim=True, bev=True)
    a.flat(a.rect(x - r * 0.55, y - r * 0.55, 0.85, 0.85), "ffffff")


@loot("pewtermug")
def pewtermug(a):
    handle = a.line([5, -4, 10, -3.4, 10, 4, 5, 5], 2.4)
    a.metal(handle, "787e8a")
    a.metal(a.rect(-9, -9, 14, 19, 1), "8c929e", gloss=0.5)
    a.metal(a.rect(-10, -11, 16, 3, 1), "b0b6c2")
    a.flat(a.rect(-8, -10.4, 12, 1), "3a3e48")
    for y in (-5, 6):
        a.metal(a.rect(-9.4, y, 14.8, 1.6), "676d79", bev=False, rim=False)


@loot("tincandle")
def tincandle(a):
    a.metal(a.oval(0, 10.4, 9, 2.6), "8c8c84")
    a.metal(a.rect(-2, -2, 4, 12), "a0a096")
    a.metal(a.oval(0, 3.4, 3, 1.6), "a0a096")
    a.metal(a.rect(-4.6, -4, 9.2, 2.4, 0.8), "a8a89e")
    a.flat(a.rect(-2.2, -11, 4.4, 7, 0.5), "e6dcbe", rim=True, bev=True)
    a.flat(a.poly(-2.2, -11.8, 0, -16, 2.2, -11.8, 0, -10.4), "ffb432", rim=True)
    a.flat(a.rect(-0.7, -12.8, 1.4, 2), "fff0a0")


@loot("woodcharm")
def woodcharm(a):
    a.flat(a.line([-9.6, -12, 0, -3, 9.6, -12], 1.5), "c8b080", rim=True)
    a.wood(a.oval(0, 3.4, 9), "7a5028", "h")
    a.tint(np.clip(a.oval(0, 3.4, 6.6) - a.oval(0, 3.4, 5.2), 0, 1), "2c1a0a", 0.75)
    a.flat(a.rect(-1, -1, 2, 9), "e0b878")
    a.flat(a.rect(-4, 1.4, 8, 2), "e0b878")
    a.flat(a.oval(0, -4.4, 1.6), "4a3018", rim=True)


@loot("copperring")
def copperring(a):
    ring = np.clip(a.oval(0, 2, 10.5) - a.oval(0, 2, 6), 0, 1)
    a.metal(ring, "b86c3a", gloss=0.55)
    a.flat(a.rect(-3.4, -10, 6.8, 4.6, 1), "e8a064", rim=True, bev=True)
    a.flat(a.rect(-2, -8.8, 1.6, 1.6), "fff0d8")


@loot("goblet")
def goblet(a):
    silver = "bec6d4"
    a.metal(a.oval(0, 10.4, 8, 2.4), silver)
    a.metal(a.rect(-1.8, -1, 3.6, 11), silver)
    a.metal(a.oval(0, 3.6, 3.2, 1.8), silver)
    a.metal(a.poly(-10, -12, 10, -12, 8.6, -5, 5, 0, -5, 0, -8.6, -5), "aab2c2", gloss=0.4)
    a.metal(a.oval(0, -12, 10, 2.2), "eef2fa")
    a.flat(a.oval(0, -12, 8, 1.2), "781420")
    gem(a, 0, -6, 1.9, "3c78dc")


@loot("brooch")
def brooch(a):
    for i in range(10):
        t = i * math.pi / 5
        a.metal(a.oval(10 * math.cos(t), 10 * math.sin(t), 2.6), "bec6d4")
    a.metal(a.oval(0, 0, 10), "a8b0c0", gloss=0.5)
    a.tint(np.clip(a.oval(0, 0, 8) - a.oval(0, 0, 6.6), 0, 1), "404858", 0.7)
    a.stone(a.oval(0, 0, 5.6), "ece8dc")
    a.flat(a.rect(-3, -3.4, 2.4, 2.4), "ffffff")


@loot("goldcandle")
def goldcandle(a):
    a.gold(a.oval(0, 10.6, 10, 2.4))
    a.gold(a.rect(-1.8, -2, 3.6, 12))
    a.gold(a.oval(0, 4, 3.2, 1.8))
    a.gold(a.line([-9, -5, -8, -0.4, 0, 1, 8, -0.4, 9, -5], 2))
    for x, lift in ((-9, 0), (0, 2), (9, 0)):
        a.gold(a.rect(x - 2.4, -6 - lift, 4.8, 2.2, 0.6))
        a.flat(a.rect(x - 1.2, -11.4 - lift, 2.4, 5.6), "e6dcbe", rim=True)
        a.flat(a.poly(x - 1.4, -12 - lift, x, -15 - lift, x + 1.4, -12 - lift, x, -11 - lift), "ffb432", rim=True)


@loot("rubyring")
def rubyring(a):
    ring = np.clip(a.oval(0, 4, 9.6) - a.oval(0, 4, 5.8), 0, 1)
    a.gold(ring)
    a.gold(a.rect(-4.4, -7.4, 8.8, 3, 0.8))
    stone = a.poly(0, -14.6, 6.6, -9, 0, -3.6, -6.6, -9)
    a.edge(stone)
    a.put(stone, "be1422")
    a.put(a.poly(0, -14.6, 0, -9, -6.6, -9), "f0505c")
    a.put(a.poly(0, -9, 6.6, -9, 0, -3.6), "78040e")
    a.flat(a.rect(-2.6, -11.4, 1.6, 1.6), "ffffff")


@loot("chalice")
def chalice(a):
    a.gold(a.oval(0, 10.6, 9.6, 2.8))
    a.gold(a.rect(-2, -1, 4, 11))
    a.gold(a.oval(0, 4.6, 3.8, 2.4))
    a.gold(a.poly(-11, -12, 11, -12, 9, -4, 4, 1, -4, 1, -9, -4))
    a.gold(a.oval(0, -12, 11, 2.2))
    a.flat(a.oval(0, -12, 8.8, 1.2), "5a0a14")
    gem(a, 0, -6, 2.4, "d01c30")
    for x in (-6, 6):
        gem(a, x, -6.4, 1.4, "3c78dc")
    gem(a, 0, 4.6, 1.4, "3cb050")


@loot("seal")
def seal(a):
    a.wood(a.poly(-3, 2, -2, -7, 2, -7, 3, 2), "603e22")
    a.gold(a.oval(0, -9, 5.4, 4.6))
    a.flat(a.rect(-2.6, -11.6, 1.6, 1.6), "fff4c0")
    a.gold(a.rect(-9, 2, 18, 8.4, 1))
    a.gold(a.rect(-10, 1, 20, 2.6, 0.6))
    a.flat(a.rect(-8.4, 10.6, 16.8, 3, 0.8), "9a1018", rim=True, bev=True)
    gem(a, 0, 6.6, 1.8, "d01c30")


@loot("tiara")
def tiara(a):
    for x, h in ((-10, 9), (0, 16), (10, 9)):
        a.gold(a.poly(x - 4.6, 6, x, 6 - h, x + 4.6, 6))
        gem(a, x, 6 - h, 1.6, "ece8dc")
    for x in (-5, 5):
        a.gold(a.poly(x - 2.6, 6, x, -1, x + 2.6, 6))
    a.gold(a.rect(-13, 5, 26, 5, 1.4))
    gem(a, 0, -1.4, 2.6, "d01c30")
    for x in (-9, 9):
        gem(a, x, 2, 1.7, "3c78dc")
    for x in (-8, 0, 8):
        gem(a, x, 7.4, 1.3, "d01c30" if x == 0 else "3cb050")


# ---------------------------------------------------------------- the list
with open(os.path.join(port, "furn_index.lua"), "w") as f:
    f.write("-- made by tools/make_furniture.py: where each picture sits\n")
    f.write("return {\n  pieces = {\n")
    for name in sorted(PIECES):
        x0, y0, ppu = PIECES[name]
        f.write("    %s = {%g, %g, %g},\n" % (name, x0, y0, ppu))
    f.write("  },\n  fittings = {\n")
    for letter in sorted(FITTINGS):
        low, high = FITTINGS[letter]
        f.write("    %s = {%g, %g},\n" % (letter, low, high))
    f.write("  },\n}\n")
print("painted", len(PIECES), "pieces and", len(FITTINGS), "wall fittings")
