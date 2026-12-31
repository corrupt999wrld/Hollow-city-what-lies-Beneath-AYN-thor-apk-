#!/usr/bin/env python3
"""Make the Thor's sharp townsfolk pictures (port/textures/art_*.png).

The designs and colours are the 3DS game's own pixel art (game/pixels.lua),
8 times finer: stair steps are traced as smooth curves and each colour patch
gets a thin ink edge. Run it again after changing pixels.lua; the PNGs and
port/art_index.lua are kept in the repository. Needs numpy and Pillow.

usage: python3 make_npc_art.py repo_dir
"""
import os
import re
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

FACTOR = 8      # pixels made for each pixel of the original art
SIGMA = 0.36    # how round the corners are, in original pixels
INK = 0.30      # how dark the line where two colours meet is
PAD = 4         # clear rim, so edges do not smear

repo = sys.argv[1]
src = open(os.path.join(repo, "game", "pixels.lua"), encoding="utf-8").read()
palette_line = next(line for line in src.splitlines() if line.startswith("M.pal"))
PAL = [tuple(float(v) for v in m)
       for m in re.findall(r"\{([\d.]+),([\d.]+),([\d.]+)\}", palette_line)]
ARTS = {m.group(1): [int(v) for v in m.group(2).split(",")]
        for m in re.finditer(r"^M\.(\w+) = \{ox=-?[\d.]+, base=-?[\d.]+, blocks=\{([\d,\-]+)\}\}",
                             src, re.M)}
# hands and drinking cups already have their own look: townsfolk only
NAMES = sorted(n for n in ARTS if not n.startswith(("h_", "c_")))


def grid(name):
    q = ARTS[name]
    blocks = [q[i:i + 5] for i in range(0, len(q), 5)]
    x0 = min(b[0] for b in blocks)
    y0 = min(b[1] for b in blocks)
    w = max(b[0] + b[2] for b in blocks) - x0
    h = max(b[1] + b[3] for b in blocks) - y0
    g = np.zeros((h, w), np.int32)
    for x, y, bw, bh, c in blocks:
        g[y - y0:y - y0 + bh, x - x0:x - x0 + bw] = c
    return g, x0, y0


def scale2x(g):
    p = np.pad(g, 1)
    c, u, d = p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1]
    l, r = p[1:-1, :-2], p[1:-1, 2:]
    ok = (u != d) & (l != r)
    out = np.repeat(np.repeat(g, 2, 0), 2, 1)
    out[0::2, 0::2] = np.where(ok & (l == u), l, c)
    out[0::2, 1::2] = np.where(ok & (u == r), r, c)
    out[1::2, 0::2] = np.where(ok & (l == d), l, c)
    out[1::2, 1::2] = np.where(ok & (d == r), r, c)
    return out


def blur(a, kernel):
    r = len(kernel) // 2
    for axis in (0, 1):
        p = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(2)])
        out = np.zeros_like(a)
        n = a.shape[axis]
        for i, w in enumerate(kernel):
            out += w * (p[i:i + n, :] if axis == 0 else p[:, i:i + n])
        a = out
    return a


def lum(c):
    return 1.0 if c == 0 else 0.3 * PAL[c - 1][0] + 0.6 * PAL[c - 1][1] + 0.1 * PAL[c - 1][2]


def trace(g, z):
    """which colour owns each point of a picture z times finer than g"""
    g = np.pad(scale2x(g), 2)
    half = z // 2
    big = np.repeat(np.repeat(g, half, 0), half, 1)
    sigma = SIGMA * z
    r = int(3 * sigma + 1)
    kernel = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2).astype(np.float32)
    kernel /= kernel.sum()
    best = np.full(big.shape, -1.0, np.float32)
    win = np.zeros_like(big)
    for c in np.unique(g):
        ys, xs = np.nonzero(big == c)
        y0, y1 = max(ys.min() - r, 0), min(ys.max() + r + 1, big.shape[0])
        x0, x1 = max(xs.min() - r, 0), min(xs.max() + r + 1, big.shape[1])
        f = blur((big[y0:y1, x0:x1] == c).astype(np.float32), kernel)
        if c:
            f *= 1.0 + 0.04 * (1 - lum(c))      # dark lines win ties, so they stay joined
        m = f > best[y0:y1, x0:x1]
        best[y0:y1, x0:x1][m] = f[m]
        win[y0:y1, x0:x1][m] = c
    cut = 2 * half
    return win[cut:-cut, cut:-cut]


def render(g):
    ss = 2
    z = FACTOR * ss
    win = trace(g, z)
    table = np.zeros((len(PAL) + 1, 4), np.float32)
    bright = np.zeros(len(PAL) + 1, np.float32)
    for i, c in enumerate(PAL):
        table[i + 1] = (*c, 1)
        bright[i + 1] = lum(i + 1)
    a = table[win]
    # ink: the darker side of a join between two clearly different colours
    e = z // 8
    mine = np.where(win > 0, bright[win], 2.0)
    p = np.pad(mine, e, constant_values=-1.0)
    h, w = win.shape
    edge = np.zeros(win.shape, bool)
    for dy, dx in ((e, 0), (-e, 0), (0, e), (0, -e)):
        other = p[e + dy:e + dy + h, e + dx:e + dx + w]
        edge |= (other > mine + 0.10) & (other < 1.5)
    edge &= (win > 0) & (mine > 0.16)           # leave the black outline alone
    a[..., :3][edge] *= 1 - INK
    a[..., :3] *= a[..., 3:]
    H, W = h // ss, w // ss
    a = a.reshape(H, ss, W, ss, 4).mean((1, 3))
    al = a[..., 3:]
    a[..., :3] = np.where(al > 0, a[..., :3] / np.maximum(al, 1e-6), 0)
    return a


def bleed(a):
    """clear pixels take the colour next door, so shrinking adds no dark fringe"""
    rgb = a[..., :3].copy()
    have = a[..., 3] > 0
    while not have.all():
        total = np.zeros_like(rgb)
        count = np.zeros(have.shape, np.float32)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            h2 = np.roll(have, step, axis)
            c2 = np.roll(rgb, step, axis)
            edge = [slice(None), slice(None)]
            edge[axis] = 0 if step == 1 else -1
            h2[tuple(edge)] = False
            total += c2 * h2[..., None]
            count += h2
        new = ~have & (count > 0)
        rgb[new] = total[new] / count[new][:, None]
        have |= new
    out = a.copy()
    out[..., :3] = rgb
    return out


def check(q):
    """the same sum port/hd.lua takes, so an old picture is never shown"""
    return sum(((i % 97) + 1) * v for i, v in enumerate(q, 1)) % 2147483647


def make(name):
    g, x0, y0 = grid(name)
    a = bleed(np.pad(render(g), ((PAD, PAD), (PAD, PAD), (0, 0))))
    im = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    im.save(os.path.join(repo, "port", "textures", "art_%s.png" % name), optimize=True)
    return name, x0, y0, check(ARTS[name])


if __name__ == "__main__":
    with Pool() as pool:
        made = pool.map(make, NAMES)
    with open(os.path.join(repo, "port", "art_index.lua"), "w", encoding="utf-8") as f:
        f.write("-- made by tools/make_npc_art.py: name = {left, top, check of the art}\n")
        f.write("return {factor = %d, pad = %d, art = {\n" % (FACTOR, PAD))
        for name, x0, y0, total in made:
            f.write("  %s = {%d, %d, %d},\n" % (name, x0, y0, total))
        f.write("}}\n")
    print(len(made), "pictures")
