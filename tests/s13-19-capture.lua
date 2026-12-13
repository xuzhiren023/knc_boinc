-- The two profiled generation-only jobs use the original executable's makeBodies.
local generate = makeBodies
function makeBodies(ctx, potential)
    local bodies = generate(ctx, potential)
    local out = assert(io.open(assert(os.getenv("S8_INITIAL_BODIES")) .. ".txt", "w"))
    for i = 1, #bodies do
        local b = bodies[i]
        local p, v = b.position, b.velocity
        assert(out:write(string.format("%.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
                                       p.x, p.y, p.z, v.x, v.y, v.z, b.mass)))
    end
    assert(out:close())
    os.exit(0)
end
