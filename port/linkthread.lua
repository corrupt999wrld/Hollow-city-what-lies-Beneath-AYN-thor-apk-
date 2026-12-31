-- the lower screen's socket. sends only the rows of the picture that changed
local socket = require("socket")
local ffi = require("ffi")
require("love.image")
ffi.cdef[[int memcmp(const void *a, const void *b, size_t n);]]

local out = love.thread.getChannel("hollow.out")
local back = love.thread.getChannel("hollow.in")
local PORT = 47613
local conn, part, retry = nil, "", 0
local last, wide, high -- what Java has, and the picture's size
local fresh = true     -- send all of it next time
local latest           -- the newest picture, kept for a reconnect

local function drop()
  if conn then conn:close() end
  conn, part, fresh = nil, "", true
  back:push({"S", false})
end

local function open()
  local c = socket.tcp()
  c:settimeout(0.05)
  if c:connect("127.0.0.1", PORT) then
    c:setoption("tcp-nodelay", true)
    conn, fresh = c, true
  else c:close() end
end

local function sendAll(s)
  conn:settimeout(1)
  local at = 1
  while at <= #s do
    local done, err, upto = conn:send(s, at)
    if done then at = done + 1
    elseif err == "timeout" and upto and upto >= at then at = upto + 1
    else return false end
  end
  return true
end

-- "F width height row rows" then those rows as RGBA
local function send(data)
  local w, h = data:getDimensions()
  local stride, px = w*4, ffi.cast("uint8_t*", data:getFFIPointer())
  if w ~= wide or h ~= high then
    wide, high, last, fresh = w, h, ffi.new("uint8_t[?]", stride*h), true
  end
  local top, bottom = 0, h - 1
  if not fresh then
    while top < h and ffi.C.memcmp(last + top*stride, px + top*stride, stride) == 0 do top = top + 1 end
    if top == h then return end -- nothing moved
    while ffi.C.memcmp(last + bottom*stride, px + bottom*stride, stride) == 0 do bottom = bottom - 1 end
  end
  local rows = bottom - top + 1
  ffi.copy(last + top*stride, px + top*stride, rows*stride)
  fresh = false
  if not sendAll(("F %d %d %d %d\n"):format(w, h, top, rows))
    or not sendAll(ffi.string(px + top*stride, rows*stride)) then drop() end
end

local function listen()
  conn:settimeout(0)
  while conn do
    local line, err, partial = conn:receive("*l", part)
    if not line then
      part = partial or ""
      if err ~= "timeout" then drop() end
      return
    end
    part = ""
    local kind, a, b = line:match("^(%a) (%d+) ?(%d*)")
    if kind == "S" then
      back:push({"S", a == "1"})
      fresh = true -- a new window: give it the whole picture
      if a == "1" and latest then send(latest) end
    elseif kind == "D" and b ~= "" then back:push({"D", tonumber(a), tonumber(b)}) end
  end
end

while true do
  local job = out:demand(0.008)
  if job == "stop" then break end
  if job then
    -- each picture is several megabytes that Lua's own clean-up does not
    -- count, so let the old one go by hand or they pile up
    if latest then latest:release() end
    latest = job
  end
  if not conn then
    retry = retry - 0.008
    if retry <= 0 then retry = 0.5; open() end
  end
  if conn then listen() end
  if conn and job then send(job) end
end
if conn then conn:close() end
