#!/usr/bin/env python3
"""Pack the 3DS game plus the Android layer into game.love.

usage: build_love.py game_dir port_dir out.love
"""
import hashlib
import os
import sys
import zipfile

game, port, out = sys.argv[1:4]

# (what the 3DS line says, what it says on the Thor)
PATCHES = {}
PATCHES["main.lua"] = [
    # 60 frames a second instead of 20
    ("local FRAME = 0.05 ", "local FRAME = PORT_FRAME or 0.05 "),
    # hold L2 to run (D-Pad Up still runs too)
    ('local run = held("dpup") == 1 and RUN or 1',
     'local run = (held("dpup") == 1 or (PORT_RUN and PORT_RUN())) and RUN or 1'),
    # looking around is the right stick, as far as you push it
    ('ang = ang + (held("rightshoulder") - held("leftshoulder"))*',
     'ang = ang + ((PORT_LOOK and PORT_LOOK()) or (held("rightshoulder") - held("leftshoulder")))*'),
    # the controls screen names the Thor's buttons
    ('local KEYS = {{"Circle Pad or D-Pad", "move"}, {"Hold D-Pad Up", "run"}, {"L / R", "turn"},\n'
     '  {"A", "talk, enter, open, attack"}, {"X", "strike, or load and shoot"}, {"B", "leave, or go back"},\n'
     '  {"Y", "your bag; in a shop, ask"}, {"SELECT", "this menu"}, {"START twice", "quit the game"}}',
     'local KEYS = {{"Left Stick or D-Pad", "move"}, {"Right Stick", "look around"}, {"Hold L2", "run"},\n'
     '  {"A or R1", "talk, enter, open, attack"}, {"X or R2", "strike, or load and shoot"}, {"B", "leave, or go back"},\n'
     '  {"Y or L1", "your bag; in a shop, ask"}, {"SELECT", "this menu"}, {"START twice", "quit the game"}}'),
    ('text("In a fight: D-Pad picks, Left and Right aim, X loads."',
     'text("In a fight: stick or D-Pad picks and aims, X loads."'),
    # in shops L1 asks too
    ('text("ASK (Y)", 4, 68, 64, "center")', 'text("ASK (Y/L1)", 4, 68, 64, "center")'),
    # no crowd limit: everyone is drawn in full
    ("local budget = not busy and 4400 or drunk > 0 and 2000 or 3000",
     "local budget = PORT_BUDGET or (not busy and 4400 or drunk > 0 and 2000 or 3000)"),
]

# the 3D view: many more, finer wall slices, and no 3DS shortcuts
PATCHES["view.lua"] = [
    ("local F, T, N = 303, 32, 80", "local F, T, N = 303, 32, PORT_COLUMNS or 80\nlocal CW = 400/N"),
    ("local function steps(f) return math.floor(f*24 + 0.5)/24 end",
     "local function steps(f) return math.floor(f*48 + 0.5)/48 end"),
    ("X = i*5", "X = i*CW"),
    # walls are real textures, drawn by the graphics chip (port/walls.lua)
    ("  if b <= a then return end\n",
     "  if b <= a then return end\n  if PORT_WALL then return PORT_WALL(tex, u, a, b, X, bottom, unit, fog) end\n"),
    ("  nb, np, nc = 0, 0, 0\n", "  nb, np, nc = 0, 0, 0\n  if PORT_WALLS_CLEAR then PORT_WALLS_CLEAR() end\n"),
    # the walls go down first, then the flat trim on top of them
    ("  for i = 1, nb, 8 do\n", "  if PORT_WALLS then PORT_WALLS() end\n  for i = 1, nb, 8 do\n"),
    # grain and seams over the floor colours, under any puddles
    ("  if V.ground and not sc then V.ground(eye) end\n",
     "  if PORT_FLOOR then PORT_FLOOR(sc, x, y, ang) end\n  if V.ground and not sc then V.ground(eye) end\n"),
    ("local RANGE = 120", "local RANGE = 230"),
    ("local k = d < 65 and 0 or (d - 65)/(RANGE - 65)", "local k = d < 125 and 0 or (d - 125)/(RANGE - 125)"),
    ("local z = zbuf[math.floor(o.sx/5)]", "local z = zbuf[math.floor(o.sx/CW)]"),
    ("if F/o.d >= 2.6 and full <= left", "if F/o.d >= 0.6 and full <= left"),
    ("local column = math.floor(o.sx/5)", "local column = math.floor(o.sx/CW)"),
    ("share(math.min(budget or 4400, 3000), 900)",
     "share(math.min(budget or 4400, PORT_BUDGET or 3000), PORT_BUDGET or 900)"),
]

# rugs on the floor, and wall fittings drawn as pictures (port/furniture.lua)
PATCHES["view.lua"].append(
    ('    elseif r[1] == "carpet" then\n',
     '    elseif r[1] == "rug" then\n      PORT_RUG(quad, x, y, rw, rh)\n    elseif r[1] == "carpet" then\n'))
PATCHES["view.lua"].append(
    ("  textured(base, u, 0, h)\n  local v = u % 32\n",
     "  textured(base, u, 0, h)\n  local v = u % 32\n"
     "  if PORT_DECOR and PORT_DECOR(cell, v, X, bottom, unit, fog, h) then return end\n"))

# things partly round a corner are cut off at the corner (port/furniture.lua)
PATCHES["view.lua"].append(
    ("      local k, fy, sx = F/o.d, 120 + 16*F/o.d, o.sx + eye*shift(o.d)\n",
     "      local k, fy, sx = F/o.d, 120 + 16*F/o.d, o.sx + eye*shift(o.d)\n"
     "      local cut = PORT_CLIP and PORT_CLIP(o.kind, sx, o.d, k, zbuf)\n"))
PATCHES["view.lua"].append(
    ("      S.far = false\n      g.pop()\n",
     "      S.far = false\n      g.pop()\n      if cut then PORT_UNCLIP() end\n"))

# the city sky is painted pictures, and the weather's clouds are soft ones (port/sky.lua)
PATCHES["view.lua"].append(
    ('  local bands = {"0B0A14"',
     '  if PORT_SKY then return PORT_SKY(ang, eye, t, V.clouds) end\n  local bands = {"0B0A14"'))
PATCHES["weather.lua"] = [
    ("  if not c or n <= 0 then return end\n",
     "  if not c or n <= 0 then return end\n  if PORT_CLOUDS then return PORT_CLOUDS(c, n, turn, t) end\n"),
]

# lamp and fire glows: round, not the eight-sided 3DS stand-in
PATCHES["fire.lua"] = [
    ("Q(x-rx,y, x-rx*0.7,y-ry*0.7, x,y-ry, x+rx*0.7,y-ry*0.7, x+rx,y, x+rx*0.7,y+ry*0.7, x,y+ry, x-rx*0.7,y+ry*0.7)",
     'g.ellipse("fill", x, y, rx, ry, 40)'),
]

# monsters: always the detailed art, drawn as smooth pictures
PATCHES["battle.lua"] = [
    ("local art = (count < LIGHT or detail) and Art or Lite",
     "local art = (PORT_ART or count < LIGHT or detail) and Art or Lite"),
    ("pal = pal or a.pal\n",
     "pal = pal or a.pal\n  if PORT_ART and burst == 0 and PORT_ART(a, cx, base, px, white, alpha, pal, flip) then return end\n"),
]

files = {}
for root, _, names in os.walk(game):
    for name in names:
        if name.endswith((".lua", ".wav", ".txt")):
            path = os.path.join(root, name)
            files[os.path.relpath(path, game).replace(os.sep, "/")] = open(path, "rb").read()

# view.lua's rectangle joiner is swapped out whole (port/put.lua.in). the
# checksum stops the build if the 3DS version of it ever changes
view = files["view.lua"].decode("utf-8")
a = view.index("local function put(x, y, h, r, gr, b, p)")
b = view.index("-- one screen column currently being built")
if hashlib.sha1(view[a:b].encode("utf-8")).hexdigest() != "ff197baaf341abb1ef7b06c58d444dee717b2834":
    sys.exit("view.lua's put() has changed, update port/put.lua.in")
new = open(os.path.join(port, "put.lua.in"), encoding="utf-8").read()
files["view.lua"] = (view[:a] + new + view[b:]).encode("utf-8")

for name, patches in PATCHES.items():
    text = files[name].decode("utf-8")
    for old, new in patches:
        if text.count(old) != 1:
            sys.exit("%s has changed, update build_love.py near: %s" % (name, old[:60]))
        text = text.replace(old, new)
    files[name] = text.encode("utf-8")

main = files.pop("main.lua").decode("utf-8")
# lets the Android layer ask which screen or menu you are on
main += "\nfunction PORT_STATE() return state end\n"
files["game_main.lua"] = main.encode("utf-8")

for name in os.listdir(port):
    if name.endswith(".lua"):
        files[name] = open(os.path.join(port, name), "rb").read()
for name in os.listdir(os.path.join(port, "textures")):
    if name.endswith(".png"):
        files["textures/" + name] = open(os.path.join(port, "textures", name), "rb").read()
# fuller, stereo versions of some sounds take the place of the 3DS ones
for name in os.listdir(os.path.join(port, "sounds")):
    if name.endswith(".wav"):
        files[name] = open(os.path.join(port, "sounds", name), "rb").read()

os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for name in sorted(files):
        z.writestr(name, files[name])
print(out, len(files), "files")
