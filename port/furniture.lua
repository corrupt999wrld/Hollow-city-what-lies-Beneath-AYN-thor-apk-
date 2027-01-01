-- FURNITURE FOR THE THOR ----------------------------------------------
-- the 3DS draws its furniture as a few flat shapes. here each piece is a
-- finer pixel-art picture (tools/make_furniture.py) in the same shape and
-- colours, the wall fittings are pictures too, and the palace and houses
-- have more in them. none of this is on the 3DS
local g = love.graphics
local S = require("sprites")
local Fire = require("fire")
local Wd = require("world")
local Index = require("furn_index")

local abs, sin, floor = math.abs, math.sin, math.floor
local CW = 400/(PORT_COLUMNS or 80) -- width of one wall slice
local PPU = 3 -- art pixels per unit of the game's world (wall fittings)

local function load(name)
  local path = "textures/" .. name .. ".png"
  local ok, img = pcall(g.newImage, path, {mipmaps = true})
  if not ok then ok, img = true, g.newImage(path) end
  img:setFilter("linear", "nearest") -- hard square pixels up close
  pcall(img.setMipmapFilter, img, "linear")
  return img
end

local art = {}
for name, at in pairs(Index.pieces) do
  art[name] = {img = load("f_" .. name), x = at[1], y = at[2], k = 1/at[3]}
end

local function put(name)
  local p = art[name]
  g.setColor(1, 1, 1)
  g.draw(p.img, p.x, p.y, 0, p.k, p.k)
end

local function c(r, gr, b, a) g.setColor(r/255, gr/255, b/255, a or 1) end
local PX = 1/PPU
-- a candle flame a few pixels big, flickering
local function flame(x, y, t, seed)
  local f = floor((t or 0)*9 + seed*1.7) % 3
  c(255, 150, 40, 0.35); g.rectangle("fill", x - 3*PX, y - 6*PX, 6*PX, 7*PX)
  c(255, 170, 45); g.rectangle("fill", x - 2*PX, y - 4*PX, 4*PX, 4*PX)
  g.rectangle("fill", x - PX + (f - 1)*PX, y - 6*PX, 2*PX, 2*PX)
  c(255, 236, 150); g.rectangle("fill", x - PX, y - 3*PX, 2*PX, 3*PX)
end

-- THE PIECES THE GAME ALREADY HAS ---------------------------------------
for _, name in ipairs({"bed", "wardrobe", "stool", "barrel", "crate", "anvil", "elixirs",
  "straw", "bucket", "kingbed", "grandwardrobe", "stand", "chest", "counter"}) do
  S[name] = function() put(name) end
end
function S.table(t) put("table"); flame(4, -17.6, t, 1) end
function S.forge(t)
  put("forge")
  Fire.flame(0, -2.4, 9, 10, t or 0, 6)
end
function S.fireplace(t)
  put("fireplace")
  Fire.flame(0, -3, 8, 12, t or 0, 4)
  flame(-11, -33, t, 2); flame(11, -33, t, 3)
end
function S.candles(t)
  put("candles")
  for i = -1, 1 do flame(i*6, -26.6 - (i == 0 and 2 or 0), t, i + 2) end
end
function S.chest_dungeon() g.push(); g.scale(0.65, 0.65); put("chest_shut"); g.pop() end
function S.chest_open() g.push(); g.scale(0.65, 0.65); put("chest_open"); g.pop() end
function S.cauldron(t)
  t = t or 0
  put("cauldron")
  Fire.flame(-4, -0.6, 5, 4.6, t, 2, true); Fire.flame(3, -0.6, 6, 4.2, t, 9, true)
  for i = 0, 3 do
    local u = (t*0.7 + i*0.25) % 1
    local r = floor((1.2 + (1 - u)*1.4)*PPU)*PX
    c(130, 250, 180, 1 - u)
    g.rectangle("fill", -7 + i*4.6 + sin(t*3 + i)*1.5 - r, -21 - u*14 - r, r*2, r*2)
  end
end

-- NEW PIECES ------------------------------------------------------------
for _, name in ipairs({"banner", "pillar", "armor", "desk", "bookshelf", "globe", "bust",
  "harp", "plant", "drawers", "sacks", "firewood"}) do
  S[name] = function() put(name) end
end
function S.banquet(t)
  put("banquet")
  for _, x in ipairs({-20, 20}) do
    flame(x - 3.2, -26.4, t, 1); flame(x, -27.3, t, 2); flame(x + 3.2, -26.4, t, 3)
  end
end
function S.goldpile(t)
  put("goldpile")
  local at = {{-7, -3}, {2, -7}, {9, -2}, {-2, -4.5}}
  local i = floor((t or 0)*2.5) % #at + 1
  c(255, 252, 220)
  g.rectangle("fill", at[i][1] - PX*3, at[i][2], PX*7, PX)
  g.rectangle("fill", at[i][1], at[i][2] - PX*3, PX, PX*7)
end
function S.brazier(t)
  put("brazier")
  Fire.flame(0, -16, 10, 10, t or 0, 7)
end
local CANDLES = {{-16, -46}, {-9.4, -43.2}, {0, -42.6}, {9.4, -43.2}, {16, -46}, {-8, -49.2}, {8, -49.2}}
function S.chandelier(t)
  put("chandelier")
  for i, p in ipairs(CANDLES) do flame(p[1], p[2], t, i) end
end
-- the tavern's: a cartwheel of candles, hung lower
local WHEEL = {{-15, -45.8}, {-8, -43}, {8, -43}, {15, -45.8}, {0, -48.8}}
function S.chandelier_low(t)
  g.push(); g.translate(0, 10)
  put("wheel")
  for i, p in ipairs(WHEEL) do flame(p[1], p[2], t, i) end
  g.pop()
end

-- the lamps: the same glow and flame, finer iron
function Fire.lantern(x, y, s, t, seed, far)
  seed = seed or 0
  local lit = Fire.flick(t, seed, 7)
  g.push(); g.translate(x, y); g.scale(s, s)
  c(255, 176, 72, 0.13 + lit*0.06)
  g.ellipse("fill", 0, 2, 27 + lit*4, 27 + lit*4, 40)
  c(240 + lit*15, 196 + lit*30, 104 + lit*30); g.rectangle("fill", -10, -13, 20, 25)
  Fire.flame(0, 9, 6, 17, t, seed)
  put("lantern")
  g.pop()
end

-- the things worth stealing, on their stands and in your hands
local Loot = require("loot")
local plainIcon = Loot.icon
function Loot.icon(id, x, y)
  local p = art["loot_" .. id]
  if not p then return plainIcon(id, x, y) end
  g.setColor(1, 1, 1)
  g.draw(p.img, x + p.x, y + p.y, 0, p.k, p.k)
end

for name, h in pairs({banner = 52, pillar = 54, armor = 40, banquet = 28, bookshelf = 40}) do S.tall[name] = h end
for _, k in ipairs({"brazier", "chandelier", "chandelier_low", "goldpile", "table", "banquet"}) do S.phased[k] = true end

-- WHAT STANDS WHERE -----------------------------------------------------
-- kind, tile across, tile down, how much floor it takes up (0: walk under it)
-- nothing here may block a door, a person, a thing you can take, or the King
local PALACE = {
  -- the throne room
  {"pillar", 7.35, 3.5, 8}, {"pillar", 13.65, 3.5, 8}, {"pillar", 7.35, 7.3, 8}, {"pillar", 13.65, 7.3, 8},
  {"banner", 8.75, 1.35, 6}, {"banner", 12.25, 1.35, 6},
  {"armor", 7.35, 5.45, 8}, {"armor", 13.65, 5.45, 8},
  {"brazier", 7.45, 9.6, 8}, {"brazier", 13.55, 9.6, 8},
  {"chandelier", 10.5, 5.2, 0}, {"chandelier", 10.5, 8.6, 0},
  {"banquet", 8.55, 7.65, 14}, {"banquet", 12.5, 7.65, 14},
  {"bust", 8.3, 9.75, 6}, {"harp", 12.7, 9.8, 6},
  {"goldpile", 13.35, 2.6, 8},
  -- the King's own room
  {"desk", 4.4, 3.45, 10}, {"bookshelf", 1.45, 3.35, 9}, {"armor", 1.4, 5.35, 8},
  {"globe", 4.6, 9.5, 7}, {"goldpile", 2.9, 9.65, 8}, {"chandelier", 3.0, 6.6, 0},
}
local ROYAL = {
  {"bookshelf", 4.9, 1.3, 8}, {"drawers", 6.55, 2.45, 8}, {"plant", 6.65, 3.6, 5}, {"candles", 1.35, 2.55, 4},
}
local COMMON = {
  {"firewood", 4.9, 1.3, 8}, {"sacks", 6.5, 2.4, 9}, {"plant", 6.65, 3.6, 5}, {"barrel", 1.4, 2.45, 8},
}
local PIECES = {
  palace = PALACE,
  house1 = ROYAL, house2 = ROYAL, house3 = ROYAL, house4 = ROYAL,
  house5 = COMMON, house6 = COMMON, house7 = COMMON, house8 = COMMON,
  myhouse = {{"bookshelf", 7.2, 1.3, 8}, {"plant", 1.35, 3.6, 5}, {"drawers", 1.45, 2.75, 6}},
  tavern = {{"firewood", 9.6, 3.0, 8}, {"sacks", 9.5, 5.45, 9}, {"chandelier_low", 5.5, 3.8, 0}},
  smithy = {{"firewood", 8.55, 3.0, 8}, {"sacks", 1.45, 4.45, 9}},
  curios = {{"bookshelf", 1.45, 3.3, 8}, {"globe", 7.7, 4.5, 7}},
  barracks = {{"armor", 1.45, 4.35, 8}, {"armor", 9.55, 4.35, 8}},
  ork = {{"sacks", 1.5, 3.4, 9}},
}
-- rugs: left, top, width, depth in world units
local RUGS = {
  palace = {{54, 168, 84, 76}},
  house1 = {{78, 62, 74, 46}}, house2 = {{78, 62, 74, 46}}, house3 = {{78, 62, 74, 46}},
  house4 = {{78, 62, 74, 46}}, house5 = {{78, 62, 74, 46}}, house6 = {{78, 62, 74, 46}},
  house7 = {{78, 62, 74, 46}}, house8 = {{78, 62, 74, 46}},
  myhouse = {{108, 62, 100, 48}},
}
-- more on the walls: column, row (counted from 1), and which fitting.
-- p portrait, f banner, s shelf, h shield and swords, m mirror, t antlers,
-- g tapestry
local ROYAL_WALLS = {{2, 1, "p"}, {6, 1, "p"}, {1, 3, "m"}, {8, 2, "g"}, {2, 5, "h"}, {6, 5, "p"}}
local COMMON_WALLS = {{2, 1, "s"}, {6, 1, "t"}, {1, 3, "s"}, {8, 2, "h"}, {6, 5, "s"}}
local WALLS = {
  palace = {
    {8, 1, "h"}, {14, 1, "h"}, {7, 2, "g"}, {15, 2, "g"}, {7, 5, "h"}, {7, 7, "h"}, {15, 5, "h"}, {15, 7, "h"},
    {7, 10, "g"}, {15, 10, "g"}, {8, 12, "h"}, {9, 12, "f"}, {13, 12, "f"}, {14, 12, "h"},
    {2, 3, "g"}, {5, 3, "m"}, {1, 5, "h"}, {1, 7, "t"}, {1, 8, "p"},
  },
  house1 = ROYAL_WALLS, house2 = ROYAL_WALLS, house3 = ROYAL_WALLS, house4 = ROYAL_WALLS,
  house5 = COMMON_WALLS, house6 = COMMON_WALLS, house7 = COMMON_WALLS, house8 = COMMON_WALLS,
  myhouse = {{2, 1, "s"}, {9, 1, "p"}, {1, 3, "g"}, {10, 3, "m"}},
  tavern = {{2, 1, "t"}, {10, 1, "t"}, {11, 3, "h"}, {1, 6, "h"}, {11, 6, "t"}, {3, 7, "s"}, {9, 7, "p"}},
  smithy = {{1, 3, "h"}, {10, 3, "h"}, {3, 6, "h"}, {8, 6, "h"}},
  curios = {{1, 2, "t"}, {11, 2, "m"}},
  barracks = {{4, 1, "h"}, {8, 1, "h"}, {1, 2, "h"}, {11, 2, "h"}, {3, 6, "h"}, {9, 6, "h"}},
  ork = {{1, 3, "t"}, {7, 3, "t"}},
}

PORT_DECOR_PROPS = {} -- what was added (the tests take it away again to compare)
for id, list in pairs(PIECES) do
  local props = Wd.rooms[id].props
  for _, p in ipairs(list) do
    local o = {p[1], p[2]*32, p[3]*32, p[4]}
    props[#props+1] = o
    PORT_DECOR_PROPS[o] = id
  end
end
for id, list in pairs(RUGS) do
  local rects = Wd.rooms[id].rects
  for _, r in ipairs(list) do rects[#rects+1] = {"rug", r[1], r[2], r[3], r[4]} end
end
for id, list in pairs(WALLS) do
  local map = Wd.rooms[id].map
  for _, w in ipairs(list) do
    local row = map[w[2]]
    local cell = row and row[w[1]]
    -- only ever onto bare wall: doors, windows and what hangs there stay
    if cell == "#" or cell == "=" then row[w[1]] = w[3] end
  end
end

-- NOTHING SHOWS THROUGH CORNERS -----------------------------------------
-- a thing is drawn whole when its middle can be seen. one that is partly
-- round a corner is now cut off where the nearer wall begins
local COLUMNS = PORT_COLUMNS or 80
local halfWide = {}
for name, p in pairs(art) do halfWide[name] = math.max(-p.x, p.x + p.img:getWidth()*p.k) end
halfWide.walllantern, halfWide.chandelier_low = 10, halfWide.wheel
local was = {}
function PORT_CLIP(kind, sx, d, k, zbuf)
  local half = halfWide[kind] or 24
  local w = half*k
  local mid = floor(sx/CW)
  local lo, hi = math.max(0, floor((sx - w)/CW)), math.min(COLUMNS - 1, floor((sx + w)/CW))
  -- a wall a little nearer is just the one the thing stands against
  -- (a lamp hangs on its wall, which runs on much nearer when seen edgeways)
  local near = d - (kind == "walllantern" and 56 or 28 + half*0.4)
  local a, b = mid, mid
  while a > lo and zbuf[a-1] and zbuf[a-1] > near do a = a - 1 end
  while b < hi and zbuf[b+1] and zbuf[b+1] > near do b = b + 1 end
  if a <= lo and b >= hi then return false end
  local x1 = g.transformPoint(a <= lo and -400 or a*CW, 0)
  local x2 = g.transformPoint(b >= hi and 800 or (b + 1)*CW, 0)
  was[1], was[2], was[3], was[4] = g.getScissor()
  g.intersectScissor(floor(x1), 0, math.max(0, floor(x2 + 0.5) - floor(x1)), 100000)
  return true
end
function PORT_UNCLIP()
  if was[1] then g.setScissor(was[1], was[2], was[3], was[4]) else g.setScissor() end
end

-- a rug: borders inside borders, a medallion and a fringe at the ends
function PORT_RUG(quad, x, y, w, h)
  quad({x, y, w, h}, "4A0A10")
  quad({x + 2.5, y + 2.5, w - 5, h - 5}, "B5943A")
  quad({x + 4.5, y + 4.5, w - 9, h - 9}, "7A0D12")
  quad({x + 9, y + 9, w - 18, h - 18}, "1F2A48")
  quad({x + 11, y + 11, w - 22, h - 22}, "6A0C12")
  local cx, cy = x + w/2, y + h/2
  quad({cx - 10, cy - 5, 20, 10}, "B5943A"); quad({cx - 5, cy - 10, 10, 20}, "B5943A")
  quad({cx - 6, cy - 6, 12, 12}, "1F2A48"); quad({cx - 2, cy - 2, 4, 4}, "E8CF8A")
  for _, px in ipairs({x + 12, x + w - 16}) do
    for _, py in ipairs({y + 12, y + h - 16}) do quad({px, py, 4, 4}, "B5943A") end
  end
  for py = y + 2, y + h - 3, 5 do
    quad({x - 4, py, 4, 2}, "D8C48A"); quad({x + w, py, 4, 2}, "D8C48A")
  end
end

-- WALL FITTINGS ---------------------------------------------------------
-- drawn a slice at a time along with the wall, like its stones are
local fits, all = {}, {}
for letter, at in pairs(Index.fittings) do
  local img = load("w_" .. letter)
  local w, h = img:getDimensions()
  local f = {low = at[1], high = at[2], h = h, batch = g.newSpriteBatch(img, 1024, "stream"),
    quad = g.newQuad(0, 0, 1, h, w, h)}
  fits[letter], all[#all+1] = f, f
end

local wallsDraw, wallsClear = PORT_WALLS, PORT_WALLS_CLEAR
function PORT_WALLS_CLEAR()
  wallsClear()
  for i = 1, #all do
    local f = all[i]
    f.batch:clear()
    f.x, f.px = nil, nil
  end
end
function PORT_WALLS()
  wallsDraw()
  g.setColor(1, 1, 1)
  for i = 1, #all do g.draw(all[i].batch) end
end

-- v is how far along its tile of wall this slice is (0 to 32), h the height
-- of the room. true when the slice has been dealt with
function PORT_DECOR(cell, v, x, bottom, unit, fog, h)
  local f = fits[cell]
  if not f then return false end
  local high = cell == "f" and h - 4 or f.high -- a banner hangs from the top
  local px = v*PPU
  local flat = CW*PPU/unit
  local du = flat
  if f.x and abs(x - f.x - CW) < 0.01 then
    local step = px - f.px
    if abs(step) < flat*6 and abs(step) > 0.001 then du = step end
  end
  f.x, f.px = x, px
  f.quad:setViewport(px - du/2, 0, du, f.h)
  f.batch:setColor(fog, fog, fog)
  f.batch:add(f.quad, x, bottom - high*unit, 0, CW/du, (high - f.low)*unit/f.h)
  return true
end
