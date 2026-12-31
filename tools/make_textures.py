#!/usr/bin/env python3
"""Make the Thor's high-resolution textures (port/textures/*.png).

The designs and colours are the 3DS game's own (tex.lua): three courses of
stones, four planks with two bands, two layers of straw. Only the detail is new.
Every picture tiles in both directions. Run it again only to change the art;
the PNGs are kept in the repository.

usage: python3 make_textures.py out_dir
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

N = 512                      # one wall tile: 32 x 32 world units
out = sys.argv[1]
os.makedirs(out, exist_ok=True)

Y, X = np.mgrid[0:N, 0:N].astype(np.float32)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def noise(seed, smooth, stretch=(1.0, 1.0), size=N):
    """Noise that wraps round at the edges, mean 0, standard deviation 1.

    smooth: about how many pixels wide the blobs are."""
    r = np.random.default_rng(seed)
    f = np.fft.fft2(r.standard_normal((size, size)))
    fy = np.fft.fftfreq(size)[:, None] * stretch[1]
    fx = np.fft.fftfreq(size)[None, :] * stretch[0]
    f *= np.exp(-((fx ** 2 + fy ** 2) * (smooth ** 2) * 2))
    f[0, 0] = 0
    a = np.real(np.fft.ifft2(f))
    return (a / a.std()).astype(np.float32)


def step(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t[..., None]


def save(name, a):
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(
        os.path.join(out, name + ".png"), optimize=True)


def cracks(seed, count, length, width):
    """A 0..1 mask of thin wandering lines, wrapping at the edges."""
    r = np.random.default_rng(seed)
    big = N * 2
    im = Image.new("L", (big, big), 0)
    d = ImageDraw.Draw(im)
    for _ in range(count):
        x, y = r.uniform(0, big, 2)
        a = r.uniform(0, 2 * np.pi)
        pts = [(x, y)]
        for _ in range(int(r.integers(length // 2, length))):
            a += r.uniform(-0.7, 0.7)
            x += np.cos(a) * 9
            y += np.sin(a) * 9
            pts.append((x, y))
        for dx in (-big, 0, big):
            for dy in (-big, 0, big):
                d.line([(px + dx, py + dy) for px, py in pts], fill=255, width=width)
    im = im.resize((N, N), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255


def bricks(seed, stones, mortar, moss=None, rough=1.0):
    r = np.random.default_rng(seed)
    faces = [rgb(h) for h in stones]
    # wobble the edges so no stone is a perfect box
    wx = X + noise(seed + 1, 22) * 4.5 * rough + noise(seed + 2, 6) * 1.5 * rough
    wy = Y + noise(seed + 3, 22) * 4.0 * rough + noise(seed + 4, 6) * 1.5 * rough
    wx, wy = np.mod(wx, N), np.mod(wy, N)

    high = N / 3
    course = np.minimum((wy // high).astype(np.int32), 2)
    y_in = wy - course * high

    img = np.zeros((N, N, 3), np.float32)
    edge = np.zeros((N, N), np.float32)        # distance inside the stone face
    light = np.zeros((N, N), np.float32)
    grain = noise(seed + 5, 1.6)
    blotch = noise(seed + 6, 14)
    broad = noise(seed + 7, 45)
    gapx, gapy = 15.0, 22.0

    stone_no = 0
    for c in range(3):
        seam = (128 if c % 2 else 0) + r.uniform(-22, 22)
        widths = [256 + r.uniform(-36, 36)]
        widths.append(N - widths[0])
        start = seam
        for k, w in enumerate(widths):
            x_in = np.mod(wx - start, N)
            here = (course == c) & (x_in < w)
            face_w, face_h = w - gapx, high - gapy
            # distance to each side, corners rounded off
            left, right = x_in, face_w - x_in
            top, bottom = y_in, face_h - y_in
            rad = 16.0
            cx = rad - np.minimum(np.minimum(left, right), rad)
            cy = rad - np.minimum(np.minimum(top, bottom), rad)
            inside = np.minimum(np.minimum(left, right), np.minimum(top, bottom))
            inside = np.where((cx > 0) & (cy > 0), rad - np.sqrt(cx * cx + cy * cy), inside)

            base = faces[(c * 2 + k) % len(faces)] * r.uniform(0.94, 1.07)
            img[here] = base
            edge[here] = inside[here]
            shade = (0.26 * (1 - step(0, 20, top))            # lit top
                     - 0.30 * (1 - step(0, 28, bottom))       # shaded foot
                     + 0.11 * (1 - step(0, 16, left))
                     - 0.15 * (1 - step(0, 18, right))
                     + 0.07 * (0.5 - y_in / high))            # a gentle roundness
            light[here] = shade[here]
            start += w
            stone_no += 1

    tone = 1 + light + 0.055 * grain + 0.065 * blotch + 0.035 * broad
    # pits and chips, each with a lit lower lip
    pit = step(1.55, 2.1, noise(seed + 8, 3.2))
    tone = tone * (1 - 0.28 * pit) + 0.16 * np.clip(np.roll(pit, 4, 0) - pit, 0, 1)
    cr = cracks(seed + 9, int(9 * rough) + 3, 22, 4)
    tone = tone * (1 - 0.42 * cr) + 0.12 * np.clip(np.roll(cr, 3, 0) - cr, 0, 1)
    stone = img * tone[..., None]

    # mortar: gritty, darker right under a stone, with a few pale pebbles
    gap = rgb(mortar) * (1 + 0.16 * grain + 0.10 * blotch)[..., None]
    pebble = step(1.9, 2.5, noise(seed + 10, 2.6))
    gap = gap * (1 + 0.55 * pebble)[..., None]
    solid = step(-1.5, 1.5, edge)
    shadow = np.clip(np.roll(solid, 9, 0) - solid, 0, 1)
    gap = gap * (1 - 0.30 * shadow)[..., None]
    img = mix(gap, stone, solid)

    if moss:
        green = rgb(moss)
        clump = noise(seed + 11, 16) * 0.8 + noise(seed + 12, 4.5) * 0.55
        near_gap = 1 - step(0, 34, edge)
        grow = step(0.55, 0.95, clump + 1.0 * near_gap - 0.95)
        # tongues of it creeping down from the joints
        drip = noise(seed + 13, 5.5, stretch=(1.0, 4.5))
        top_of_stone = 1 - step(8, 66, y_in)
        grow = np.maximum(grow, step(1.3, 1.8, drip + 0.9 * top_of_stone - 0.6))
        leaf = noise(seed + 14, 1.5)
        fuzz = green * (0.92 + 0.15 * leaf + 0.11 * np.clip(noise(seed + 15, 5), -2, 2))[..., None]
        fuzz = fuzz * np.where((leaf > 1.4)[..., None], 1.15, 1.0)
        under = np.clip(np.roll(grow, 5, 0) - grow, 0, 1)
        img = img * (1 - 0.30 * under)[..., None]
        img = mix(img, fuzz, grow)
    return img


def wood(seed):
    r = np.random.default_rng(seed)
    planks = [rgb(h) for h in ("6B4526", "5C3A20", "75502E", "63401F")]
    wide = N // 4
    plank = (X // wide).astype(np.int32)
    u = X - plank * wide
    warp = noise(seed + 1, 30, stretch=(1.0, 3.5))
    fine = noise(seed + 2, 1.5, stretch=(1.0, 0.12))
    long = noise(seed + 3, 5, stretch=(1.0, 0.07))
    img = np.zeros((N, N, 3), np.float32)
    phase = u / 15.0 + warp * 0.9
    ring = np.zeros((N, N), np.float32)
    knot_at = []
    for p in range(4):
        ky = ((p * 37 + 19) % 34 + 15) * 8
        kx = p * wide + 9 * 8
        knot_at.append((kx, ky))
        dy = np.mod(Y - ky + N / 2, N) - N / 2
        dx = X - kx
        dist = np.sqrt(dx * dx * 2.6 + dy * dy * 0.55)
        inplank = plank == p
        phase = np.where(inplank, phase + 2.2 * np.exp(-(dist / 46) ** 2) * np.sign(dx + 0.5), phase)
        ring = np.where(inplank, ring + (1 - step(8, 30, dist)) * (0.7 + 0.3 * np.cos(dist / 3.0)), ring)
        img[inplank] = planks[p]
    lines = np.clip(np.sin(phase * 2 * np.pi), 0, 1) ** 6
    tone = 1 - 0.20 * lines + 0.055 * fine + 0.06 * long - 0.42 * ring
    # rounded edges: lit on the left, shaded on the right, a dark seam between
    tone += 0.20 * (1 - step(14, 30, u)) - 0.22 * step(wide - 24, wide, u)
    img = img * tone[..., None]
    seam = 1 - step(11, 17, u + noise(seed + 4, 8) * 1.6)
    img = mix(img, rgb("2E1C10") * (1 + 0.1 * fine)[..., None], seam)
    # the two bands across, with their nails
    for y0 in (64, 416):
        v = Y - y0
        band = step(-1, 1, v) * (1 - step(31, 33, v)) * (1 - seam)
        col = rgb("3A2414") * (1 + 0.34 * (1 - step(0, 7, v)) - 0.30 * step(24, 32, v)
                               + 0.08 * fine + 0.08 * noise(seed + 5, 6))[..., None]
        cast = step(31, 33, v) * (1 - step(33, 46, v))
        img = img * (1 - 0.35 * cast * (1 - seam))[..., None]
        img = mix(img, col, band)
        for p in range(4):
            cx, cy = p * wide + 68, y0 + 16
            d = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
            hl = np.sqrt((X - cx + 3) ** 2 + (Y - cy + 3) ** 2)
            head = rgb("8A8478") * (1.0 + 0.55 * (1 - step(1, 6, hl)) - 0.35 * step(4, 11, d))[..., None]
            img = img * (1 - 0.4 * (1 - step(9, 15, np.sqrt((X - cx - 2) ** 2 + (Y - cy - 4) ** 2))))[..., None]
            img = mix(img, head, 1 - step(9.5, 11, d))
    return img


def thatch(seed):
    r = np.random.default_rng(seed)
    straws = [rgb(h) for h in ("A48573", "81604F", "907363", "AF9181", "9B7864", "BCA192")]
    S = 2
    big = N * S
    im = Image.new("RGB", (big, big), tuple(int(v * 255) for v in rgb("5E4536")))
    d = ImageDraw.Draw(im)

    def straw(x, y0, y1, lean, colour, width):
        fill = tuple(int(min(1, v) * 255) for v in colour)
        for dx in (-big, 0, big):
            for dy in (-big, 0, big):
                d.line([(x + dx, y0 + dy), (x + lean + dx, y1 + dy)], fill=fill, width=width)

    # lower layer first, so each layer's ragged ends lie over the next one
    for layer in (1, 0):
        top = layer * big / 2
        for k in range(330):
            x = r.uniform(0, big)
            clump = int(x // (big / 16))
            colour = straws[(clump * 5 + layer * 3) % 6] * r.uniform(0.84, 1.18)
            y0 = top - r.uniform(10, 90)
            y1 = top + big / 2 - r.uniform(14, 96) + ((clump * 5 + layer * 3) % 5) * 8
            lean = r.uniform(-30, 30)
            width = int(r.integers(7, 13))
            straw(x + 5, y0, y1 + 8, lean, colour * 0.55, width)       # its shadow
            straw(x, y0, y1, lean, colour, width)
            straw(x - width / 4, y0, y1 - 6, lean, colour * 1.2, max(2, width // 4))
    img = np.asarray(im.resize((N, N), Image.LANCZOS), np.float32) / 255
    # each layer sits in the shadow of the one above
    v = np.mod(Y, N / 2)
    shade = 1 - 0.34 * (1 - step(0, 54, v)) + 0.05 * noise(seed + 1, 1.5)
    return img * shade[..., None]


save("wall", bricks(11, ["4E4E48", "5B5B55", "454641", "52524C", "4A4944"], "2A2B28"))
save("mossy", bricks(23, ["53555A", "424342", "606268", "4C4E54"], "2E2F2C", moss="566724"))
save("cave", bricks(37, ["6E5C4C", "5F4F42", "776454"], "332A24", rough=2.3))
save("goblin", bricks(41, ["4A5232", "3D4529", "565C38"], "221E14", moss="6E7E2A", rough=2.3))
save("wood", wood(53))
save("thatch", thatch(67))


# FLOOR DETAIL: grey pictures laid over the game's flat floor colours.
# mid grey changes nothing, lighter lightens, darker darkens
def grit(seed):
    g = 0.5 + 0.065 * noise(seed, 1.4) + 0.06 * noise(seed + 1, 7) + 0.045 * noise(seed + 2, 30)
    pit = step(1.6, 2.2, noise(seed + 3, 3.0))
    g = g - 0.22 * pit + 0.15 * np.clip(np.roll(pit, 4, 0) - pit, 0, 1)
    cr = cracks(seed + 4, 14, 26, 4)
    return g - 0.26 * cr + 0.10 * np.clip(np.roll(cr, 3, 0) - cr, 0, 1)


def flags(seed):            # 64 units across: seams every 32
    g = grit(seed)
    for axis in (X, Y):
        v = np.mod(axis + noise(seed + 9, 10) * 2.5, N / 2)
        g = g - 0.30 * (1 - step(3, 7, v)) + 0.13 * step(6, 9, v) * (1 - step(10, 15, v))
    return g


def boards(seed):           # 40 units across: four boards, 10 wide
    wide = N / 4
    plank = (X // wide).astype(np.int32)
    u = X - plank * wide
    warp = noise(seed + 1, 34, stretch=(1.0, 3.5))
    lines = np.clip(np.sin((u / 17.0 + warp * 0.8 + plank * 0.37) * 2 * np.pi), 0, 1) ** 5
    g = (0.53 - 0.17 * lines + 0.05 * noise(seed + 2, 1.5, stretch=(1.0, 0.15))
         + 0.05 * noise(seed + 3, 6, stretch=(1.0, 0.1)))
    g = g - 0.34 * (1 - step(2, 6, u)) + 0.12 * step(5, 8, u) * (1 - step(9, 14, u))
    # board ends, staggered
    for p, ky in enumerate((70, 300, 180, 430)):
        here = plank == p
        v = np.mod(Y - ky, N)
        g = np.where(here, g - 0.30 * (1 - step(3, 6, v)), g)
        for nx in (wide * 0.3, wide * 0.7):
            d = np.sqrt((u - nx) ** 2 + (np.mod(Y - ky - 18 + N / 2, N) - N / 2) ** 2)
            g = np.where(here, g - 0.25 * (1 - step(4, 6, d)), g)
    return g


for name, a in (("floor_grit", grit(71)), ("floor_flag", flags(83)), ("floor_plank", boards(97))):
    save(name, a)

print("textures written to", out)
