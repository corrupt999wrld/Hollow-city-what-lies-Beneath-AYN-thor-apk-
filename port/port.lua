-- the 3DS game on a Thor: top screen and lower screen, touch, buttons
local Link = require("link")
local g = love.graphics
local TW, TH, BW, BH = 400, 240, 320, 240 -- the two 3DS screens
local SHARP = 3.875                       -- the lower screen at the panel's own 1240x930
-- A goes wherever you press it: the bottom button gives the Xbox layout. (The
-- old thor_buttons.txt went by the printed letters, so it is asked afresh.)
local KEYFILE = "thor_layout.txt"

local gameLoad, gameUpdate, gameDraw = love.load, love.update, love.draw
local gamePad, gameTouch = love.gamepadpressed, love.touchpressed

-- BUTTONS ----------------------------------------------------------
local SWAP = {a = "b", b = "a", x = "y", y = "x"}
local swapped, asking = false, false
local function named(b) return swapped and SWAP[b] or b end

-- the game asks the pad for the circle pad and held buttons every frame
local realPads = love.joystick.getJoysticks
local proxy = {}
function proxy:isGamepadDown(b)
  -- L1 and R1 are shortcuts here, so they do not turn you
  if b == "leftshoulder" or b == "rightshoulder" then return false end
  return self.j:isGamepadDown(named(b))
end
function proxy:getGamepadAxis(a)
  local v = self.j:getGamepadAxis(a)
  if a == "lefty" then return -v end -- the 3DS circle pad counts up as positive
  return v
end
local function pad()
  for _, j in ipairs(realPads()) do
    if j:isGamepad() then return j end
  end
end

-- L2 and R2 arrive as a trigger axis, or as plain buttons when the Thor's
-- triggers are set to digital (buttons 16 and 17 on Android)
local function squeeze(j, axis, button)
  if j.isDown and j:isDown(button) then return 1 end
  return j:getGamepadAxis(axis)
end

-- right stick: a small push turns slowly for aiming, a full push turns fast
local DEAD, FASTEST = 0.18, 1.25 -- FASTEST is against the 3DS's L and R
function PORT_LOOK()
  local j = pad()
  if not j or asking then return 0 end
  local x = j:getGamepadAxis("rightx")
  local far = (math.abs(x) - DEAD)/(1 - DEAD)
  if far <= 0 then return 0 end
  far = math.min(1, far)
  return (x < 0 and -1 or 1)*(0.35*far + 0.65*far*far)*FASTEST
end
function PORT_RUN()
  local j = pad()
  return j ~= nil and not asking and squeeze(j, "triggerleft", 16) > 0.4
end

love.joystick.getJoysticks = function()
  if asking then return {} end
  local j = pad()
  if not j then return {} end
  proxy.j = j
  return {proxy}
end

-- SCREENS ----------------------------------------------------------
local view = {}
local function fit()
  local ww, wh = g.getDimensions()
  if Link.second then
    local s = math.min(ww/TW, wh/TH)
    view.s, view.x, view.y = s, math.floor((ww - TW*s)/2), math.floor((wh - TH*s)/2)
  else -- only one screen: the two sit side by side
    local s = math.min(wh/TH, ww*0.66/TW)
    local b = math.min((ww - TW*s)/BW, wh/BH)
    local x = math.floor((ww - TW*s - BW*b)/2)
    view.s, view.x, view.y = s, x, math.floor((wh - TH*s)/2)
    view.bs, view.bx, view.by = b, math.floor(x + TW*s), math.floor((wh - BH*b)/2)
  end
end

local fonts = {}
local function font(scale) -- the same size on screen as the 3DS, but sharp
  local k = math.ceil(scale*8)/8
  if not fonts[k] then
    local f = g.newFont(11, "normal", k)
    f:setLineHeight(14/f:getHeight())
    fonts[k] = f
  end
  return fonts[k]
end

local function onScreen(x, y, s, w, h, draw)
  g.push("all")
  g.translate(x, y)
  g.scale(s, s)
  g.setScissor(x, y, math.floor(w*s), math.floor(h*s))
  g.setFont(font(s))
  draw()
  g.pop()
end

local function top() gameDraw() end
local function bottom() gameDraw("bottom") end

local canvas
local function sendBottom()
  if not canvas then
    local w, h = math.floor(BW*SHARP + 0.5), math.floor(BH*SHARP + 0.5)
    local ok, made = pcall(g.newCanvas, w, h, {msaa = 4})
    canvas = ok and made or g.newCanvas(w, h)
  end
  g.push("all")
  g.setCanvas(canvas)
  g.clear(0, 0, 0, 1)
  g.origin()
  g.scale(SHARP, SHARP)
  g.setFont(font(SHARP))
  gameDraw("bottom")
  g.pop()
end

-- the picture is read back a frame after it was drawn, so the graphics chip
-- has finished it and the game does not stall waiting
local function collect()
  local data = canvas:newImageData()
  Link.frame(data)
  data:release()
end

local function ask()
  g.setColor(0.04, 0.02, 0.03, 1); g.rectangle("fill", 40, 62, 320, 112)
  g.setColor(1, 0.85, 0.3)
  g.printf("Press the button you want as A", 40, 78, 320, "center")
  g.setColor(0.72, 0.68, 0.6)
  g.printf("Xbox style: press the BOTTOM one. Then right is B, left is X and top is Y.\nTo change this later, press both sticks in.",
    56, 104, 288, "center")
  g.setColor(1, 1, 1)
end

local turn, drawn = 0, false
function love.draw()
  fit()
  onScreen(view.x, view.y, view.s, TW, TH, top)
  if Link.second then
    turn = turn + 1
    if drawn then drawn = false; collect()
    elseif turn >= 3 and Link.ready() then
      turn, drawn = 0, true -- 20 times a second is plenty for menus
      sendBottom()
    end
  else
    drawn = false
    onScreen(view.bx, view.by, view.bs, BW, BH, bottom)
  end
  if asking then onScreen(view.x, view.y, view.s, TW, TH, ask) end
end

-- INPUT ------------------------------------------------------------
local function remember(value)
  swapped, asking = value, false
  love.filesystem.write(KEYFILE, value and "swapped" or "normal")
end

-- a finger on the lower screen, in 3DS pixels
local function tap(x, y)
  if asking then remember(swapped) return end
  gameTouch(nil, x, y)
end

-- R1 is A, and L1 opens and closes the bag (in a shop it asks), so your thumbs can
-- stay on the sticks
function love.gamepadpressed(j, b)
  if (b == "leftstick" and j:isGamepadDown("rightstick"))
    or (b == "rightstick" and j:isGamepadDown("leftstick")) then
    asking = true
  elseif asking then
    if b == "a" or b == "b" then remember(b == "b") end
  elseif b == "rightshoulder" then gamePad(j, "a")
  elseif b == "leftshoulder" then
    local state = PORT_STATE()
    if state == "walk" or state == "shop" or state == "tavern" or state == "wizard" then gamePad(j, "y")
    elseif state == "bag" then gamePad(j, "b") end
  else gamePad(j, named(b)) end
end

-- the left stick moves through menus and the bag, and R2 is the X button
local held, wait, lastState = {}, {}, nil
-- true when a push counts: once, then again and again if you hold it
local function pushed(name, amount, dt, again)
  local was = held[name]
  held[name] = amount > (was and 0.35 or 0.6)
  if not held[name] then return false end
  if not was then wait[name] = 0.45 return true end
  if not again then return false end
  wait[name] = wait[name] - dt
  if wait[name] > 0 then return false end
  wait[name] = 0.14
  return true
end
local function sticks(dt)
  local j = pad()
  if not j then return end
  local state = PORT_STATE()
  if state ~= lastState then
    -- a stick you were already holding does not start moving a new menu
    lastState = state
    for name in pairs(wait) do wait[name] = math.huge end
  end
  local x, y = j:getGamepadAxis("leftx"), j:getGamepadAxis("lefty")
  if math.abs(x) > math.abs(y) then y = 0 else x = 0 end -- one direction at a time
  local step
  for _, d in ipairs({{"dpup", -y}, {"dpdown", y}, {"dpleft", -x}, {"dpright", x}}) do
    if pushed(d[1], d[2], dt, true) then step = d[1] end
  end
  local strike = pushed("r2", squeeze(j, "triggerright", 17), dt, false)
  if asking then return end
  if step and state ~= "walk" then gamePad(j, step) end
  -- only where X means strike or load: in the bag it would drop things
  if strike and (PORT_STATE() == "walk" or PORT_STATE() == "battle") then gamePad(j, "x") end
end

function love.touchpressed(_, x, y)
  if Link.second or not view.bs then return end -- the 3DS top screen is not touch
  local bx, by = (x - view.bx)/view.bs, (y - view.by)/view.bs
  if bx >= 0 and bx < BW and by >= 0 and by < BH then tap(bx, by)
  elseif asking then remember(swapped) end
end

-- LOOP -------------------------------------------------------------
function love.load()
  gameLoad()
  local saved = love.filesystem.read(KEYFILE)
  if saved then swapped = saved == "swapped" else asking = true end
end

function love.quit()
  Link.stop()
end

function love.update(dt)
  Link.update(dt, tap)
  sticks(math.min(dt, 0.1))
  gameUpdate(dt)
end
