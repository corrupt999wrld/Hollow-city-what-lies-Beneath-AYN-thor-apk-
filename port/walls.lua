-- HIGH-RESOLUTION WALLS, FLOORS AND COUNTERS FOR THE THOR -----------
-- the 3DS paints each wall as stacks of flat rectangles from a 16x16
-- pattern. here the graphics chip paints real 512x512 textures instead
-- (tools/make_textures.py draws them in the game's own colours and layout)
local g = love.graphics
local Tex = require("tex")
local S = require("sprites")

local floor, ceil, abs = math.floor, math.ceil, math.abs
local CW = 400/(PORT_COLUMNS or 80) -- width of one wall slice
local T = 512/32 -- texture pixels per unit of the game's world

local function picture(name)
  local img = g.newImage("textures/" .. name .. ".png", {mipmaps = true})
  img:setWrap("repeat", "repeat")
  img:setFilter("linear", "linear", 8) -- stays sharp on walls seen at a slant
  img:setMipmapFilter("linear")
  return img
end

-- WALLS -------------------------------------------------------------
-- one batch for each texture: every slice on screen goes in, and the whole
-- lot is drawn at once
local walls, all, images = {}, {}, {}
for _, name in ipairs({"wall", "mossy", "cave", "goblin", "wood", "thatch"}) do
  images[name] = picture(name)
  local w = {batch = g.newSpriteBatch(images[name], 2048, "stream")}
  walls[Tex[name]], all[#all+1] = w, w
end

local quad = g.newQuad(0, 0, 1, 1, 512, 512)

function PORT_WALLS_CLEAR()
  for i = 1, #all do
    local w = all[i]
    w.batch:clear()
    w.x, w.px = nil, nil
  end
end

-- one slice of textured wall: u runs along the wall, a and b are the heights
-- it spans, x is its place across the screen, bottom the screen line of the
-- floor, unit how many screen units one world unit covers there
function PORT_WALL(tex, u, a, b, x, bottom, unit, fog)
  local w = walls[tex]
  local px = (u % 32)*T
  -- how much of the texture this slice covers, going by its neighbour
  local flat = CW*T/unit
  local du = flat
  if w.x and abs(x - w.x - CW) < 0.01 then
    local step = (px - w.px + 256) % 512 - 256
    if abs(step) < flat*6 and abs(step) > 0.001 then du = step end
  end
  w.x, w.px = x, px
  -- the tiles are stacked upwards from height a
  local top = (a + 32*ceil((b - a)/32) - b)*T
  quad:setViewport(px - du/2, top, du, (b - a)*T)
  w.batch:setColor(fog, fog, fog)
  w.batch:add(quad, x, bottom - b*unit, 0, CW/du, unit/T)
end

function PORT_WALLS()
  g.setColor(1, 1, 1)
  for i = 1, #all do g.draw(all[i].batch) end
end

-- FLOORS ------------------------------------------------------------
-- the game's flat floor colours stay; a fine layer of grain, cracks and
-- seams is laid over them in true perspective
local overlay
do
  local ok, shader = pcall(g.newShader, [[
    extern vec4 cam;      // x, y, cos, sin
    extern vec2 plane;    // height above or below the eye, size of one repeat
    extern Image detail;
    vec4 effect(vec4 colour, Image tex, vec2 tc, vec2 pc) {
      // highp: a phone chip's ordinary numbers are too coarse for this
      highp float sx = tc.x*400.0;
      highp float dy = max(abs(tc.y*240.0 - 120.0), 0.5);
      highp float d = plane.x*303.0/dy;
      highp float l = (sx - 200.0)*d/303.0;
      highp vec2 at = cam.xy + d*cam.zw + l*vec2(-cam.w, cam.z);
      float n = Texel(detail, at/plane.y).r - 0.5;
      float fade = colour.a*(1.0 - smoothstep(150.0, 330.0, d));
      if (n > 0.0) return vec4(1.0, 0.96, 0.88, n*0.30*fade);
      return vec4(0.0, 0.0, 0.0, -n*0.80*fade);
    }
  ]])
  if ok then overlay = shader else print("floor shader:", shader) end
end

local blank = g.newImage(love.image.newImageData(1, 1))
local detail = {grit = picture("floor_grit"), flag = picture("floor_flag"), plank = picture("floor_plank")}
local REPEAT = {grit = 64, flag = 64, plank = 40} -- world units across

-- strip of the screen from line y to line y + h
local strip = g.newQuad(0, 0, 1, 1, 400, 240)
local function lay(kind, x, y, c, s, height, top, h, strength)
  local r = REPEAT[kind]
  overlay:send("cam", {x % r, y % r, c, s})
  overlay:send("plane", {height, r})
  overlay:send("detail", detail[kind])
  g.setShader(overlay)
  g.setColor(1, 1, 1, strength)
  strip:setViewport(0, top, 400, h)
  g.draw(blank, strip, 0, top, 0, 1, 1)
  g.setShader()
end

-- after the floor colours, before anything that stands on the floor
function PORT_FLOOR(sc, x, y, ang)
  if not overlay then return end
  local c, s = math.cos(ang), math.sin(ang)
  if not sc then
    lay("grit", x, y, c, s, 16, 121, 119, 1)
  elseif sc.cave then
    lay("grit", x, y, c, s, 16, 121, 119, 1)
    lay("grit", x, y, c, s, 16, 0, 119, 0.7) -- the cave roof
  else
    lay(sc.floor == "plank" and "plank" or "flag", x, y, c, s, 16, 121, 119, 1)
    lay("grit", x, y, c, s, sc.height - 16, 0, 119, 0.55) -- the ceiling
  end
end

-- COUNTERS -----------------------------------------------------------
-- seen from very close in every shop, so they get real wood and better wares
local wood = images.wood
local plank = g.newQuad(0, 0, 1, 1, 512, 512)
local function c(r, gr, b, a) g.setColor(r/255, gr/255, b/255, a or 1) end

local function bottle(x, r, gr, b)
  c(r*0.55, gr*0.55, b*0.55); g.rectangle("fill", x, -17.4, 3.2, 3.4, 0.9, 0.9)
  g.rectangle("fill", x + 1, -19, 1.2, 2)
  c(r, gr, b); g.rectangle("fill", x + 0.3, -17.1, 2.6, 2.8, 0.7, 0.7)
  c(255, 255, 255, 0.45); g.rectangle("fill", x + 0.7, -16.8, 0.45, 2.1, 0.2, 0.2)
  c(120, 82, 46); g.rectangle("fill", x + 0.9, -19.6, 1.4, 0.8, 0.2, 0.2)
end

function S.counter()
  -- the front: upright boards
  g.setColor(1, 1, 1)
  plank:setViewport(0, 128, 40*12, 10*12)
  g.draw(wood, plank, -20, -10.4, 0, 1/12, 1/12)
  c(0, 0, 0, 0.45); g.rectangle("fill", -20, -11, 40, 2.2)
  c(0, 0, 0, 0.25); g.rectangle("fill", -20, -2, 40, 2)
  -- the top: one long board lying across
  g.setColor(1, 0.98, 0.95)
  plank:setViewport(152, 100, 66, 312) -- between the wood's two bands
  for i = 0, 2 do
    g.draw(wood, plank, -22 + i*44/3, -11, -math.pi/2, 3/66, 44/3/312)
  end
  c(255, 214, 160, 0.30); g.rectangle("fill", -22, -14, 44, 0.45)
  c(0, 0, 0, 0.35); g.rectangle("fill", -22, -11.4, 44, 0.45)
  -- a mug and three bottles, where the 3DS has them
  c(150, 118, 44); g.ellipse("line", 19.1, -16, 1.1, 1.3)
  c(181, 148, 58); g.rectangle("fill", 16, -18, 3, 4, 0.6, 0.6)
  c(236, 228, 208); g.ellipse("fill", 17.5, -17.9, 1.6, 0.55)
  c(255, 240, 190, 0.6); g.rectangle("fill", 16.4, -17.4, 0.45, 2.8, 0.2, 0.2)
  bottle(-20, 150, 30, 30)
  bottle(-15, 70, 130, 60)
end
