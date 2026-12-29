from saber import *

rim = param('rim diameter', 92, 75, 105)
height = param('height', 62, 50, 75)
wall = param('wall', 2, 1.6, 3, 0.2)

R = rim / 2
H = height
foot = R * 0.44
lip = 2.0

belly = [(R * 0.80, H * 0.27), (R * 0.855, H * 0.50), (R * 0.82, H * 0.73)]

# the inside of the cup, taken out of the profile and of the handle
with BuildSketch(Plane.XZ) as inside:
    with BuildLine():
        low = Line((0, 6), (foot - 4, 6))
        g = Spline(low @ 1, *[(x - wall, z) for x, z in belly], (R - 2 * lip, H - lip),
                   tangents=[(1, 0.15), (0.6, 0.8)])
        Polyline(g @ 1, (R - 2 * lip, H + 8), (0, H + 8), low @ 0)
    make_face()
cavity = revolve(inside.sketch, axis=Axis.Z)

# outer skin: foot ring, round belly, waist, flaring lip
with BuildSketch(Plane.XZ) as profile:
    with BuildLine():
        a = Polyline((0, 1.6), (foot - 5.6, 1.6), (foot - 4, 0), (foot - 0.5, 0), (foot, 0.5), (foot, 4))
        f = Spline(a @ 1, *belly, (R - lip - 0.2, H - 2.6), tangents=[(1, 0.45), (0.7, 0.75)])
        Polyline(f @ 1, (R - lip - 1.5, H - 2), (0, H - 2), a @ 0)
    make_face()
    # rolled lip, and rings above the foot and under the lip, each with a 45 degree underside
    for x, z, r, back in ((R - lip, H - lip, lip, 8), (foot + 0.4, 4.2, 1.5, 1.2), (R * 0.82, H * 0.77, 1.0, 2.1)):
        with Locations((x, z)):
            Circle(r)
        k = 0.707 * r
        Polygon((x - back, z + 0.37 * r), (x + k, z - k), (x - back, z - 2 * k - back), align=None)
    add(inside.sketch, mode=Mode.SUBTRACT)

# scrolled handle
with BuildPart() as handle:
    with BuildLine() as path:
        Bezier((R * 0.82 - 1, 0, H * 0.74), (R + 8, 0, H * 0.98), (R + 24, 0, H * 0.89), (R + 19, 0, H * 0.60))
        Bezier((R + 19, 0, H * 0.60), (R + 16, 0, H * 0.43), (R + 4, 0, H * 0.37), (R * 0.70, 0, H * 0.19))
    with BuildSketch(Plane(origin=path.wire() @ 0, z_dir=path.wire() % 0, x_dir=(0, 1, 0))):
        Ellipse(4.2, 3.3)
    sweep(path=path.wire())

    # thumb scroll on top of the handle, both ends in it
    with BuildLine() as curl:
        Bezier((R + 10.5, 0, H * 0.85), (R + 11, 0, H * 1.025), (R + 27, 0, H * 0.995), (R + 19, 0, H * 0.77))
    with BuildSketch(Plane(origin=curl.line @ 0, z_dir=curl.line % 0, x_dir=(0, 1, 0))):
        Circle(2.2)
    sweep(path=curl.line)

with BuildPart() as body:
    revolve(profile.sketch, axis=Axis.Z)
    add(handle.part - cavity)

dim('rim diameter', (-R, 0, H - lip), (R, 0, H - lip))
dim('height', 'z')
dim('overall width', 'x')
show(body, 'fancy teacup')
