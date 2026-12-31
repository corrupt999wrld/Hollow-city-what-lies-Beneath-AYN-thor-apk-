-- SHARPER PICTURES FOR THE THOR ------------------------------------
-- the Thor's screen is 1080p, so the 3DS artwork is rebuilt finer here. the
-- colours and designs are the game's own.
local ffi = require("ffi")
local g = love.graphics
local Pix = require("pix")
local Pixels = require("pixels")

local floor, min, max = math.floor, math.min, math.max

-- PIXEL ART: redrawn 4x finer, with the stair steps smoothed (Scale2x) ----
local function scale2x(src, w, h)
  local W = w*2
  local out = ffi.new("uint16_t[?]", W*h*2)
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      local at = y*w + x
      local p = src[at]
      local up = y > 0 and src[at - w] or 0
      local down = y < h - 1 and src[at + w] or 0
      local left = x > 0 and src[at - 1] or 0
      local right = x < w - 1 and src[at + 1] or 0
      local a, b, c, d = p, p, p, p
      if up ~= down and left ~= right then
        if left == up then a = left end
        if up == right then b = right end
        if left == down then c = left end
        if down == right then d = right end
      end
      local o = y*2*W + x*2
      out[o], out[o+1], out[o+W], out[o+W+1] = a, b, c, d
    end
  end
  return out
end

local mipmaps = true
-- blocks = x, y, width, height, colour, ... as the game stores its art.
-- colour(i) gives that colour as {r, g, b}
local function picture(blocks, colour)
  local x0, y0, x1, y1 = 1e9, 1e9, -1e9, -1e9
  for i = 1, #blocks, 5 do
    x0, y0 = min(x0, blocks[i]), min(y0, blocks[i+1])
    x1, y1 = max(x1, blocks[i] + blocks[i+2]), max(y1, blocks[i+1] + blocks[i+3])
  end
  local w, h = x1 - x0, y1 - y0
  local grid = ffi.new("uint16_t[?]", w*h)
  for i = 1, #blocks, 5 do
    local bx, by, c = blocks[i] - x0, blocks[i+1] - y0, blocks[i+4]
    for y = by, by + blocks[i+3] - 1 do
      for x = bx, bx + blocks[i+2] - 1 do grid[y*w + x] = c end
    end
  end
  grid = scale2x(scale2x(grid, w, h), w*2, h*2)
  w, h = w*4, h*4

  local W, H = w + 2, h + 2 -- a clear rim, so edges do not smear
  local data = love.image.newImageData(W, H)
  local px = ffi.cast("uint8_t*", data:getFFIPointer())
  local seen = {}
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      local c = grid[y*w + x]
      if c ~= 0 then
        local k = seen[c]
        if not k then
          local v = colour(c)
          k = {floor(v[1]*255 + 0.5), floor(v[2]*255 + 0.5), floor(v[3]*255 + 0.5)}
          seen[c] = k
        end
        local o = ((y+1)*W + x+1)*4
        px[o], px[o+1], px[o+2], px[o+3] = k[1], k[2], k[3], 255
      end
    end
  end
  -- clear pixels borrow a neighbour's colour, so shrinking adds no dark fringe
  for y = 0, H - 1 do
    for x = 0, W - 1 do
      local o = (y*W + x)*4
      if px[o+3] == 0 then
        local n = x > 0 and px[o-1] == 255 and o - 4 or x < W-1 and px[o+7] == 255 and o + 4
          or y > 0 and px[o - W*4 + 3] == 255 and o - W*4 or y < H-1 and px[o + W*4 + 3] == 255 and o + W*4
        if n then px[o], px[o+1], px[o+2] = px[n], px[n+1], px[n+2] end
      end
    end
  end
  local img
  if mipmaps then
    local ok, made = pcall(g.newImage, data, {mipmaps = true})
    if ok then img = made else mipmaps = false end
  end
  img = img or g.newImage(data)
  data:release()
  img:setFilter("linear", "nearest") -- crisp up close, smooth far away
  if mipmaps then img:setMipmapFilter("linear") end
  -- where the image's corner falls, in the artwork's own pixels
  return {img = img, x = x0 - 0.25, y = y0 - 0.25}
end

-- the townsfolk and their portraits: traced 8x finer by
-- tools/make_npc_art.py. anything it did not make is rebuilt here
local Made = require("art_index")
local function sharp(name, q)
  local m = Made.art[name]
  if not m then return end
  local sum = 0
  for i = 1, #q do sum = sum + (i % 97 + 1)*q[i] end
  if sum % 2147483647 ~= m[3] then return end -- the art changed since
  local ok, img = pcall(g.newImage, "textures/art_" .. name .. ".png", {mipmaps = true})
  if not ok then ok, img = pcall(g.newImage, "textures/art_" .. name .. ".png") end
  if not ok then return end
  img:setFilter("linear", "linear")
  pcall(img.setMipmapFilter, img, "linear")
  local k = 1/Made.factor
  return {img = img, x = m[1] - Made.pad*k, y = m[2] - Made.pad*k, k = k}
end

-- the townsfolk, portraits and hands
local arts = {}
PORT_ARTS = arts -- the tests look here
function Pix.blit(name, x, y, s)
  local art = arts[name]
  if not art then
    local q = Pixels[name].blocks
    art = sharp(name, q) or picture(q, function(c) return Pixels.pal[c] end)
    art.k = art.k or 1/4
    art.last = q[#q]
    arts[name] = art
  end
  g.setColor(1, 1, 1)
  g.draw(art.img, x + art.x*s, y + art.y*s, 0, s*art.k, s*art.k)
  local k = Pixels.pal[art.last] -- leave the colour as the block drawing did
  g.setColor(k[1], k[2], k[3])
end

-- monsters. each shade of each monster is its own picture, plus a white one
-- for the flash when it is struck. returns true when it has drawn it
local beasts, keys = {}, setmetatable({}, {__mode = "k"})
local white = {1, 1, 1}
function PORT_ART(a, cx, base, px, flash, alpha, pal, flip)
  local key = flash and "white" or keys[pal]
  if not key then
    local parts = {}
    for i = 1, #pal do parts[i] = ("%.3f %.3f %.3f"):format(pal[i][1], pal[i][2], pal[i][3]) end
    key = table.concat(parts, " ")
    keys[pal] = key
  end
  local made = beasts[a]
  if not made then made = {}; beasts[a] = made end
  local art = made[key]
  if not art then
    art = picture(a.blocks, function(c) return flash and white or pal[c] end)
    made[key] = art
  end
  local left, top = cx - a.w*px/2, base - a.h*px
  g.setColor(1, 1, 1, alpha)
  g.draw(art.img, flip and left + (a.w - art.x)*px or left + art.x*px, top + art.y*px, 0,
    (flip and -px or px)/4, px/4)
  return true
end
