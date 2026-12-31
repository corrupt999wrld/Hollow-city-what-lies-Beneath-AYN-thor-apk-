-- THE SKY, SHARP ----------------------------------------------------
-- the 3DS game's own sky (view.lua), at the Thor's resolution: smooth dusk,
-- stars, a cratered moon, soft torn clouds, detailed dead mountains and ruined
-- keeps (painted by tools/make_sky.py) and soft weather clouds.
local g = love.graphics
local Weather = require("weather")

local P = 2167 -- the sky goes all the way round in this many 3DS pixels

local function image(name, wrap)
  local path = "textures/" .. name .. ".png"
  local ok, img = pcall(g.newImage, path, {mipmaps = true})
  if not ok then img = g.newImage(path) end
  img:setFilter("linear", "linear")
  pcall(img.setMipmapFilter, img, "linear")
  if wrap then img:setWrap("repeat", "clamp") end
  return img
end

local mountains, wisps, storms = {}, {}, {}
for i = 1, 4 do mountains[i] = image("sky_mountains" .. i) end
for i = 1, 3 do wisps[i], storms[i] = image("sky_wisp" .. i), image("sky_storm" .. i) end
local moon, overcast = image("sky_moon"), image("sky_overcast", true)

-- the dusk, blended instead of banded: {how far down, colour}
local DUSK = {{0, "0B0A14"}, {18, "100E1C"}, {40, "171425"}, {60, "1F1A2E"},
  {78, "2A2236"}, {96, "3A2A3A"}, {112, "4A3038"}, {122, "4A3038"}}
local function rgb(h, a)
  return tonumber(h:sub(1, 2), 16)/255, tonumber(h:sub(3, 4), 16)/255, tonumber(h:sub(5, 6), 16)/255, a or 1
end
local function ramp(stops)
  local points = {}
  for _, s in ipairs(stops) do
    local r, gr, b, a = rgb(s[2], s[3])
    points[#points+1] = {0, s[1], 0, 0, r, gr, b, a}
    points[#points+1] = {400, s[1], 1, 0, r, gr, b, a}
  end
  return g.newMesh(points, "strip", "static")
end
local dusk = ramp(DUSK)
local haze = ramp({{96, "5C3D4C", 0}, {114, "5C3D4C", 0.34}, {122, "3A2A3A", 0}})

-- stars in fixed places all the way round, each with its own slow twinkle
local stars = {}
do
  local seed = 7
  local function rnd() seed = (seed*16807) % 2147483647; return seed/2147483647 end
  for i = 1, 320 do
    local high = rnd()
    stars[i] = {x = rnd()*P, y = high*high*88 + 1, r = 0.16 + rnd()^3*0.55,
      a = 0.25 + rnd()*0.65, speed = 0.6 + rnd()*2.2, at = rnd()*6.3, warm = rnd() < 0.18}
  end
end

-- where something sits on screen; nil when none of it can be seen
local function seen(x, turn, left, right)
  local sx = (x - turn - left) % P + left
  if sx > 400 + right then return end
  return sx
end

function PORT_SKY(ang, eye, t, clouds)
  local turn = ang*345
  g.setColor(1, 1, 1)
  g.draw(dusk)

  local clear = 1 - (Weather.level or 0) -- stars go out behind bad weather
  if clear > 0.05 then
    for _, s in ipairs(stars) do
      local x = (s.x - turn) % P
      if x < 401 then
        local a = s.a*clear*(0.72 + 0.28*math.sin(t*s.speed + s.at))
        if s.warm then g.setColor(1, 0.86, 0.7, a) else g.setColor(0.82, 0.86, 1, a) end
        g.circle("fill", x, s.y, s.r, 8)
        if s.r > 0.55 then -- the brightest ones glint
          g.setColor(0.82, 0.86, 1, a*0.35)
          g.rectangle("fill", x - 2, s.y - 0.12, 4, 0.24)
          g.rectangle("fill", x - 0.12, s.y - 2, 0.24, 4)
        end
      end
    end
  end

  local mx = (260 - turn) % P - 100 -- the moon, where the 3DS has it
  if mx < 440 then
    g.setColor(1, 1, 1)
    g.draw(moon, mx - 32, 2, 0, 64/moon:getWidth(), 64/moon:getHeight())
  end

  for i = 0, 8 do -- long torn storm clouds
    local x = (i*241 - turn + t*4) % P - 100
    if x > -110 and x < 510 then
      local y = 16 + (i*29) % 44
      local img = wisps[i % 3 + 1]
      g.setColor(1, 1, 1, 0.95)
      g.draw(img, x - 62, y - 11, 0, 160/img:getWidth(), 26/img:getHeight())
    end
  end
  if clouds then clouds(turn - eye*4, t) end -- the weather's own, behind the peaks

  local wide = P/4
  g.setColor(1, 1, 1)
  for i, img in ipairs(mountains) do
    local x = seen((i - 1)*wide, turn - eye*4, -wide, 0)
    if x then g.draw(img, x, -8, 0, (wide + 0.1)/img:getWidth(), 130/img:getHeight()) end
  end

  for i = 0, 2 do -- crows, with wings that beat
    local x = (i*520 + t*22 - turn) % P - 50
    local y, w = 40 + i*13, math.sin(t*6 + i)*3
    if x < 440 then
      g.setColor(0.04, 0.03, 0.06)
      g.polygon("fill", x, y - 0.6, x - 3, y - 1.4 - w*0.7, x - 7, y - w, x - 3, y - w*0.45 + 0.6, x, y + 1.2)
      g.polygon("fill", x, y - 0.6, x + 3, y - 1.4 - w*0.7, x + 7, y - w, x + 3, y - w*0.45 + 0.6, x, y + 1.2)
      g.ellipse("fill", x, y + 0.3, 1.1, 1.7, 12)
    end
  end

  g.setColor(1, 1, 1)
  g.draw(haze)
  g.setColor(rgb("2A241F"))
  g.rectangle("fill", 0, 120, 400, 120)
end

-- the weather's overcast and rolling clouds. c = {r, g, b, speed}, n = 0..1
local sheet = g.newQuad(0, 0, 1024, 512, overcast:getDimensions())
function PORT_CLOUDS(c, n, turn, t)
  g.setColor(c[1], c[2], c[3], 0.6*n) -- the overcast that hides the moon
  g.rectangle("fill", 0, 0, 400, 122)
  for layer = 1, 2 do -- broken cloud inside it, two depths drifting
    local span = P/(layer == 1 and 5 or 7) -- goes into the circle, so no seam
    local k = span/1024
    local off = ((turn - t*c[4]*(layer == 1 and 0.6 or 1.1)) % span)/k
    sheet:setViewport((off + layer*377) % 1024, 0, 400/k, 512)
    local shade = layer == 1 and 0.68 or 1.18
    g.setColor(c[1]*shade, c[2]*shade, c[3]*shade, (layer == 1 and 0.5 or 0.35)*n)
    g.draw(overcast, sheet, 0, 0, 0, k, 122/512)
  end
  for i = 0, 7 do
    local x = (i*271 - turn + t*c[4]*(1 + (i % 3)*0.2)) % P - 130
    if x > -130 and x < 530 then
      local y, w = 8 + (i*31) % 46, 56 + (i*17) % 30
      local img = storms[i % 3 + 1]
      g.setColor(math.min(1, c[1]*1.4), math.min(1, c[2]*1.4), math.min(1, c[3]*1.4), 0.92*n)
      g.draw(img, x - w*1.25, y - 19, 0, w*2.5/img:getWidth(), 40/img:getHeight())
    end
  end
end
