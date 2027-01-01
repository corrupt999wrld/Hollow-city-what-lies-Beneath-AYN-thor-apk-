-- The Hollow City on Android. game_main.lua is the same game that runs on the
-- 3DS; port.lua gives it the Thor's two screens, touch and buttons.
PORT_FRAME = 1/60    -- 60 frames a second
PORT_COLUMNS = 640   -- wall slices across the view (the 3DS has 80)
PORT_BUDGET = 1e9    -- no limit on how much is drawn in full detail
PORT_WEATHER_DENSITY = 2.6 -- thicker rain and snow than the 3DS has
PORT_WEATHER_LINE = 0.45   -- and finer streaks, for the sharp screen

-- textfix.lua wraps the game's text into lines itself. give the engine a little
-- spare width for each of those lines, or rounding can wrap one a second time
-- and draw its last word over the line below
local lg = love.graphics
local printf = lg.printf
lg.printf = function(s, x, y, w, align)
  local spare = 6
  if align == "center" then x = x - spare/2 elseif align == "right" then x = x - spare end
  return printf(s, x, y, w + spare, align)
end

require("game_main")
require("hd")
require("walls")
require("furniture")
require("sky")
require("port")
