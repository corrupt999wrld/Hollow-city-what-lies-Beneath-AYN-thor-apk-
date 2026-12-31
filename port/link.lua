-- talks to the Java side of the app, which owns the Thor's lower screen. the
-- socket work is on its own thread (linkthread.lua), so the game never waits
local L = {second = false}
local out = love.thread.getChannel("hollow.out")
local back = love.thread.getChannel("hollow.in")
local thread, rest = nil, 0

local function start()
  thread = love.thread.newThread("linkthread.lua")
  thread:start()
end

-- "S 1" or "S 0": is there a second screen. "D x y": a finger on it
function L.update(dt, touched)
  if not thread then start()
  elseif not thread:isRunning() then -- never leave the lower screen dead
    rest = rest - dt
    if rest <= 0 then
      print("lower screen link stopped: "..tostring(thread:getError()))
      L.second, rest = false, 2
      out:clear()
      start()
    end
  end
  local m = back:pop()
  while m do
    if m[1] == "S" then L.second = m[2]
    elseif m[1] == "D" then touched(m[2], m[3]) end
    m = back:pop()
  end
end

-- is the last picture on its way? (no queue, so the lower screen never lags)
function L.ready() return out:getCount() == 0 end
function L.frame(data) out:push(data) end

function L.stop()
  if thread and thread:isRunning() then
    out:clear()
    out:push("stop")
    thread:wait()
  end
end

return L
