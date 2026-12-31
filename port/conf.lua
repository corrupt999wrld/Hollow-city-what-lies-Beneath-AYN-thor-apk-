function love.conf(t)
  t.identity = "game"
  t.version = "11.5"
  t.accelerometerjoystick = false -- the motion sensor is not a controller
  t.window.title = "The Hollow City"
  t.window.fullscreen = true
  t.window.usedpiscale = false    -- work in real pixels
  t.window.msaa = 4               -- smooth edges
  t.modules.physics = false
  t.modules.video = false
end
