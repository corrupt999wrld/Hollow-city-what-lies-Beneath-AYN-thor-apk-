#!/usr/bin/env python3
"""Make the Thor's sharp sky (port/textures/sky_*.png).

The same sky as the 3DS game's (view.lua): the same twelve dead mountains in
the same places, the same ruined keeps and moon, painted at five pixels to a
3DS pixel. Run it again only to change the art; the PNGs are kept in the
repository. Needs numpy and Pillow.

usage: python3 make_sky.py out_dir
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

out = sys.argv[1]
os.makedirs(out, exist_ok=True)

P = 2167.0              # the sky goes all the way round in this many 3DS pixels
S = 5                   # picture pixels to a 3DS pixel
SS = 2                  # drawn this much finer again, then shrunk, for soft edges
TOP, BASE = -8, 122     # the strip of sky the mountains live in
TILES = 4
TW = int(round(P / TILES * S))
TH = (BASE - TOP) * S


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def noise1(x, seed):
    """smooth noise from -1 to 1 along a line, one bump per whole number"""
    t = np.random.RandomState(seed).rand(4096).astype(np.float32) * 2 - 1
    i = np.floor(x).astype(np.int64)
    f = (x - i).astype(np.float32)
    f = f * f * (3 - 2 * f)
    return t[i % 4096] * (1 - f) + t[(i + 1) % 4096] * f


def noise2(x, y, seed):
    t = np.random.RandomState(seed).rand(512, 512).astype(np.float32) * 2 - 1
    ix, iy = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - ix).astype(np.float32), (y - iy).astype(np.float32)
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = t[iy % 512, ix % 512] * (1 - fx) + t[iy % 512, (ix + 1) % 512] * fx
    b = t[(iy + 1) % 512, ix % 512] * (1 - fx) + t[(iy + 1) % 512, (ix + 1) % 512] * fx
    return a * (1 - fy) + b * fy


def wrap(d):
    return (d + P / 2) % P - P / 2


def jag(u, seed, amps):
    """ragged rock: several sizes of bump, each repeating round the sky"""
    total = np.zeros_like(u)
    for n, (wave, amp) in enumerate(amps):
        count = int(round(P / wave))
        total += amp * noise1(u * count / P % count, seed + n)
    return total


NEAR = [((i * 180.6 - 150) % P, 46 + (i * 37) % 48) for i in range(12)]
FAR = [((i * 180.6 - 58) % P, 34 + (i * 53) % 34) for i in range(12)]


def height_near(u):
    """how high the near range stands over the horizon, and which peak it is"""
    best = np.zeros_like(u)
    who = np.zeros(u.shape, np.int32)
    for i, (p, h) in enumerate(NEAR):
        d = wrap(u - p)
        main = h * np.clip(np.where(d < 0, 1 + d / 110, 1 - d / 100), 0, None)
        left = np.interp(d, [-110, -46, -30, -8], [0, h * 0.62, h * 0.5, 0], left=0, right=0)
        right = np.interp(d, [6, 14, 34, 52, 70], [0, h * 0.7, h * 0.86, h * 0.45, 0], left=0, right=0)
        tall = np.maximum(np.maximum(main, left), right).astype(np.float32)
        m = tall > best
        best[m] = tall[m]
        who[m] = i
    return best, who


def height_far(u):
    best = np.zeros_like(u)
    for p, h in FAR:
        d = wrap(u - p)
        best = np.maximum(best, h * np.clip(1 - np.abs(d) / 92, 0, None).astype(np.float32))
    return best


def mountains(tile):
    w, h = TW * SS, TH * SS
    u = ((tile + (np.arange(w) + 0.5) / w) * (P / TILES)).astype(np.float32)
    v = (TOP + (np.arange(h) + 0.5) / (S * SS)).astype(np.float32)[:, None]
    U = np.broadcast_to(u, (h, w))
    V = np.broadcast_to(v, (h, w))
    img = np.zeros((h, w, 4), np.float32)
    fog = rgb("3A2A3A")

    def paint(mask, colour):
        img[..., :3][mask] = colour[mask] if colour.ndim == 3 else colour
        img[..., 3][mask] = 1

    # the far range, pale with distance
    tall = height_far(u)
    tall = tall + jag(u, 40, [(30, 3.0), (11, 1.6), (4.5, 0.8), (2, 0.35)]) * np.clip(tall / 14, 0, 1)
    top = BASE - tall
    inside = V >= top[None, :]
    col = np.broadcast_to(rgb("292338"), (h, w, 3)).copy()
    col *= (1 + 0.07 * noise2(U * 0.22, V * 0.5, 3) + 0.04 * noise2(U * 0.9, V * 0.9, 4))[..., None]
    cap = np.clip((tall - 30) * 0.45, 0, None) * (0.6 + 0.6 * np.abs(noise1(u * 0.35, 8)))
    col[inside & (V < (top + cap)[None, :])] = rgb("3D3751")
    haze = np.clip((V - 84) / 38, 0, 1)[..., None]
    col = col * (1 - haze) + fog * haze
    paint(inside, col)

    # the near range: the game's twelve peaks
    tall, who = height_near(u)
    rough = jag(u, 60, [(26, 3.4), (12, 2.0), (5.5, 1.1), (2.6, 0.55), (1.2, 0.25)])
    tall = tall + rough * np.clip(tall / 16, 0, 1)
    top = BASE - tall
    inside = V >= top[None, :]
    apex_u = np.array([p for p, _ in NEAR], np.float32)[who]
    peak_h = np.array([q for _, q in NEAR], np.float32)[who]
    d = wrap(u - apex_u)[None, :]
    drop = V - (BASE - peak_h)[None, :]
    fan = d / (np.clip(drop, 0, None) + 7)                  # gullies run down from the top
    gully = noise1(fan * 7 + who[None, :] * 31 + noise2(U * 0.16, V * 0.16, 5) * 1.3, 11)
    side = np.where(fan < 0.05 * noise2(U * 0.3, V * 0.3, 6), 1.0, -1.0)
    shade = (1 + 0.13 * gully + 0.07 * side + 0.06 * noise2(U * 0.55, V * 0.55, 7)
             + 0.05 * noise2(U * 1.6, V * 1.6, 9))
    col = rgb("1C1826") * shade[..., None]
    col[(gully > 0.55) & (side > 0)] += 0.028               # ribs catching the moon
    # old snow on the crowns, ragged and running down the gullies
    snow = (peak_h[None, :] * 0.25 - drop + 7.5 * gully + 3.5 * noise2(U * 0.45, V * 0.45, 12)) > 0
    snow &= (np.abs(d) < 30) & (tall[None, :] > peak_h[None, :] * 0.55)
    lit = rgb("4A4458") * (1 + 0.12 * noise2(U * 0.8, V * 0.8, 13) + 0.1 * gully)[..., None]
    dim = rgb("2E2A3D") * (1 + 0.10 * noise2(U * 0.8, V * 0.8, 14))[..., None]
    col = np.where((snow & (side > 0))[..., None], lit, col)
    col = np.where((snow & (side < 0))[..., None], dim, col)
    rim = (V - top[None, :] < 0.7) & (side > 0)
    col = np.where(rim[..., None], col + 0.07, col)
    haze = (np.clip((V - 96) / 26, 0, 1) * 0.8)[..., None]
    col = col * (1 - haze) + fog * haze
    paint(inside, col)

    picture = Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    features(ImageDraw.Draw(picture), tile)
    return picture


def features(draw, tile):
    """ruined keeps on every fourth peak, and dead pines at the foot"""
    left = tile * P / TILES

    def pt(x, y):
        return ((x - left) * S * SS, (y - TOP) * S * SS)

    def poly(points, colour):
        draw.polygon([pt(*q) for q in points], fill=colour)

    def rect(x, y, w, h, colour):
        poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], colour)

    stone, light, dark = (28, 24, 38, 255), (52, 46, 68, 255), (15, 12, 22, 255)
    red, glow = (140, 51, 38, 255), (232, 124, 62, 255)
    rnd = np.random.RandomState(5)
    for i, (p, h) in enumerate(NEAR):
        if i % 4 != 1:
            continue
        for x in (p - P, p, p + P):
            y = BASE - h
            poly([(x - 24, y + 22), (x - 13, y + 1), (x - 9, y - 4), (x + 9, y - 4), (x + 14, y + 3),
                  (x + 22, y + 22), (x + 9, y + 17), (x - 4, y + 21), (x - 14, y + 17)], stone)
            rect(x - 8, y - 24, 16, 22, stone)
            rect(x - 8, y - 24, 2.2, 22, light)
            for bx in (-8, -4.4, -0.8, 2.8, 6):                       # broken battlements
                rect(x + bx, y - 27 - (1.6 if bx in (-8, -0.8) else 0), 2, 3 + (1.6 if bx in (-8, -0.8) else 0), stone)
            rect(x - 8, y - 30, 4, 6, stone)
            rect(x - 1, y - 27, 3, 3, stone)
            poly([(x + 5, y - 24), (x + 5, y - 33), (x + 6.4, y - 31.6), (x + 8, y - 34), (x + 8, y - 24)], stone)
            rect(x - 20, y + 2, 9, 12, stone)                         # a side tower
            poly([(x - 21.5, y + 2.4), (x - 15.5, y - 7), (x - 9.5, y + 2.4)], dark)
            for row in range(7):                                      # courses of stone
                for col_ in range(4):
                    if rnd.rand() < 0.45:
                        rect(x - 7 + col_ * 3.8 + (row % 2) * 1.6, y - 21 + row * 3, 2.6, 0.5, light)
            poly([(x - 1.4, y - 12), (x - 1.4, y - 15.6), (x, y - 17), (x + 1.4, y - 15.6), (x + 1.4, y - 12)], red)
            rect(x - 0.5, y - 15.4, 1.0, 3.0, glow)
            rect(x - 16.6, y + 5, 1.2, 2.6, red)
            rect(x + 4.6, y - 9, 0.9, 2.4, dark)
            rect(x - 5.6, y - 6, 0.9, 2.4, dark)
    rnd = np.random.RandomState(9)
    pine = (16, 13, 22, 255)
    trees = []
    u = 0.0
    while u < P:
        thick = float(noise1(np.array([u / 47.0]), 21)[0])
        if thick > -0.25:
            trees.append((u, 3.5 + rnd.rand() * 7 * (0.6 + 0.4 * thick), rnd.rand()))
            u += 1.6 + rnd.rand() * 3.4
        else:
            u += 6 + rnd.rand() * 10
    for u, tall, lean in trees:
        for x in (u - P, u, u + P):
            if x < left - 10 or x > left + P / TILES + 10:
                continue
            foot = BASE - 1.5 + lean * 1.5
            wide = tall * 0.36
            poly([(x - 0.35, foot), (x, foot - tall), (x + 0.35, foot)], pine)
            for k in range(3):
                y = foot - tall * (0.12 + 0.24 * k)
                ww = wide * (1 - 0.24 * k)
                poly([(x - ww, y), (x, y - tall * 0.36), (x + ww, y), (x + ww * 0.3, y - tall * 0.05),
                      (x - ww * 0.3, y - tall * 0.05)], pine)
    rect(left, BASE - 0.8, P / TILES, 1.0, pine)


def save(img, name, size):
    a = np.asarray(img, np.float32) / 255
    a[..., :3] *= a[..., 3:]
    fy, fx = a.shape[0] // size[1], a.shape[1] // size[0]
    a = a.reshape(size[1], fy, size[0], fx, 4).mean((1, 3))
    al = a[..., 3:]
    a[..., :3] = np.where(al > 0, a[..., :3] / np.maximum(al, 1e-6), rgb("241F30"))
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(
        os.path.join(out, name + ".png"), optimize=True)


def rgba(col, alpha):
    a = np.dstack([np.clip(col, 0, 1), np.clip(alpha, 0, 1)])
    return Image.fromarray((a * 255 + 0.5).astype(np.uint8), "RGBA")


def moon():
    """30 3DS pixels of halo around a moon 17 across the middle"""
    n = 64 * S
    y, x = (np.mgrid[0:n, 0:n].astype(np.float32) + 0.5) / S - 32
    r = np.hypot(x, y)
    disc = np.clip((17 - r) * S + 0.5, 0, 1)
    col = np.broadcast_to(rgb("C9CCD8"), (n, n, 3)).copy()
    seas = np.clip((noise2(x * 0.16 + 40, y * 0.16 + 40, 31) + 0.5 * noise2(x * 0.4, y * 0.4, 32)) * 1.4, 0, 1)
    col -= (seas * 0.11)[..., None]
    col += (0.035 * noise2(x * 1.3, y * 1.3, 33))[..., None]
    for cx, cy, cr, depth in [(-5, -4, 4, 1.0), (6, 6, 3, 1.0), (3, -9, 1.8, 0.8), (-8, 6, 1.5, 0.7),
                              (9, -3, 1.2, 0.6), (-1, 10, 1.0, 0.6), (-11, -1, 0.9, 0.5), (1, 2, 0.8, 0.5),
                              (10, 8, 0.8, 0.5), (-3, -12, 0.7, 0.5)]:
        d = np.hypot(x - cx, y - cy)
        inside = np.clip((cr - d) * S + 0.5, 0, 1)
        col = col * (1 - inside[..., None] * depth) + rgb("9EA2B4") * (inside * depth)[..., None]
        lip = np.clip(1 - np.abs(d - cr) / 0.55, 0, 1) * np.clip(((x - cx) + (y - cy)) / cr, 0, 1)
        col += (lip * 0.14 * depth)[..., None]
    col *= (1 - 0.20 * np.clip((r - 9) / 8, 0, 1) * np.clip((x + y) / 20 + 0.5, 0, 1))[..., None]
    halo = 0.20 * np.clip(1 - (r - 17) / 14, 0, 1) ** 2
    alpha = disc + (1 - disc) * halo
    col = col * disc[..., None] + rgb("BFC7D9") * (1 - disc)[..., None]
    rgba(col, alpha).save(os.path.join(out, "sky_moon.png"), optimize=True)


def wisp(n, seed):
    """a long torn cloud, 160 x 26 3DS pixels"""
    w, h = 160 * S, 26 * S
    y, x = (np.mgrid[0:h, 0:w].astype(np.float32) + 0.5) / S
    bend = 2.6 * noise2(x * 0.035, y * 0.05, seed)
    body = 1 - ((x - 80) / 74) ** 2 - ((y - 13 + bend) / 7.5) ** 2
    torn = (0.55 * noise2(x * 0.06, (y + bend) * 0.34, seed + 1) + 0.30 * noise2(x * 0.15, y * 0.7, seed + 2)
            + 0.15 * noise2(x * 0.42, y * 1.4, seed + 3))
    a = np.clip((body + 1.1 * torn - 0.12) * 1.7, 0, 1)
    a *= np.clip(np.minimum(np.minimum(x, 160 - x) / 10, np.minimum(y, 26 - y) / 4), 0, 1)
    light = 1 + 0.55 * np.clip((11 - y + bend) / 7, 0, 1) + 0.12 * torn
    rgba(rgb("211C2E") * light[..., None], a * 0.82).save(
        os.path.join(out, "sky_wisp%d.png" % n), optimize=True)


def storm(n, seed):
    """a weather cloud in greys, tinted by the game: 2 x 1.35 units wide"""
    w, h = 200 * S, 44 * S
    y, x = (np.mgrid[0:h, 0:w].astype(np.float32) + 0.5) / S
    x, y = x - 100, y - 24
    rnd = np.random.RandomState(seed)
    body = np.zeros_like(x)
    for _ in range(26):
        cx = rnd.uniform(-66, 66)
        cy = rnd.uniform(-5, 6) - 7 * (1 - abs(cx) / 70) * rnd.rand()
        rx = rnd.uniform(14, 30) * (1 - abs(cx) / 150)
        ry = rx * rnd.uniform(0.36, 0.55)
        body = np.maximum(body, 1 - np.hypot((x - cx) / rx, (y - cy) / ry))
    ragged = (0.5 * noise2(x * 0.09, y * 0.2, seed) + 0.3 * noise2(x * 0.23, y * 0.45, seed + 1)
              + 0.2 * noise2(x * 0.6, y * 0.9, seed + 2))
    a = np.clip((body + 0.42 * ragged - 0.05) * 3.2, 0, 1)
    a *= np.clip(np.minimum(x + 100, 100 - x) / 14, 0, 1) * np.clip(np.minimum(y + 24, 20 - y) / 4, 0, 1)
    up = np.clip((4 - y) / 14, 0, 1)
    grey = 0.50 + 0.46 * up + 0.10 * ragged + 0.10 * noise2(x * 0.16, y * 0.3, seed + 5)
    rgba(np.repeat(grey[..., None], 3, 2), a).save(
        os.path.join(out, "sky_storm%d.png" % n), optimize=True)


def overcast():
    """a sheet of broken darker cloud that repeats side to side"""
    w, h = 1024, 512
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    total = np.zeros_like(x)
    for k, (cell, amp) in enumerate([(128, 0.55), (64, 0.3), (32, 0.15)]):
        cols = w // cell
        t = np.random.RandomState(50 + k).rand(h // (cell // 2) + 2, cols).astype(np.float32)
        ix = (x // cell).astype(int)
        iy = (y // (cell // 2)).astype(int)
        fx, fy = (x % cell) / cell, (y % (cell // 2)) / (cell // 2)
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        a = t[iy, ix % cols] * (1 - fx) + t[iy, (ix + 1) % cols] * fx
        b = t[iy + 1, ix % cols] * (1 - fx) + t[iy + 1, (ix + 1) % cols] * fx
        total += amp * (a * (1 - fy) + b * fy)
    a = np.clip((total - 0.42) * 2.4, 0, 1)
    rgba(np.ones((h, w, 3), np.float32), a).save(os.path.join(out, "sky_overcast.png"), optimize=True)


if __name__ == "__main__":
    for tile in range(TILES):
        save(mountains(tile), "sky_mountains%d" % (tile + 1), (TW, TH))
    moon()
    for i in range(3):
        wisp(i + 1, 100 + 7 * i)
        storm(i + 1, 200 + 9 * i)
    overcast()
    print("sky written to", out)
