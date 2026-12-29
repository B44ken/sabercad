from saber import *

teeth = 12
m = 4                       # tooth size
pa = radians(25)
thick = param('gear thickness', 10, 8, 14)
plate = param('board thickness', 6, 5, 10)
margin = param('border', 8, 6, 15)
play = param('axle play', 0.5, 0.4, 0.7, 0.05)

rp = m * teeth / 2
ra, rf, rb = rp + 0.9 * m, rp - 1.15 * m, rp * cos(pa)
cd = 2 * rp + 0.6           # centre distance
gap = 0.4                   # under the gears
axle, cap, cone = 7, 11.5, 4.5


def inv(a):
    return tan(a) - a


def profile():
    half = (pi * m / 2 - 0.5) / (2 * rp)
    pts = []
    for i in range(teeth):
        c = 2 * pi * i / teeth
        side = []
        for k in range(7):
            r = max(rb, rf) + (ra - max(rb, rf)) * k / 6
            side.append((r, half + inv(pa) - inv(acos(min(1, rb / r)))))
        flank = [(rf, side[0][1])] + side
        pts += [(r * cos(c - a), r * sin(c - a)) for r, a in flank]
        pts += [(r * cos(c + a), r * sin(c + a)) for r, a in reversed(flank)]
    return pts


def gear():
    with BuildPart() as g:
        with BuildSketch():
            Polygon(*profile(), align=None)
            tips = [v for v in vertices() if abs(hypot(v.X, v.Y) - ra) < 0.01]
            fillet(tips, 1.1)
        extrude(amount=thick)
        chamfer(g.faces().filter_by(Axis.Z).edges(), 0.6)
    z = thick - cone
    bore = Cylinder(axle + play, thick, align=(Align.CENTER, Align.CENTER, Align.MIN))
    sink = Pos(0, 0, z) * Cone(axle + play, cap + play, cone, align=(Align.CENTER, Align.CENTER, Align.MIN))
    body = g.part - bore - sink
    for i in range(3):
        a = 2 * pi * i / 3 + pi / 2
        body -= Pos(16 * cos(a), 16 * sin(a), thick + 2) * Sphere(3.8)
    return body


xs = [-cd, 0, cd]
length = 2 * cd + 2 * ra + 2 * margin
width = 2 * ra + 2 * margin

with BuildPart() as b:
    with BuildSketch():
        RectangleRounded(length, width, 20)
    extrude(amount=plate)
    chamfer(b.faces().sort_by(Axis.Z)[-1].edges(), 2)
    chamfer(b.faces().sort_by(Axis.Z)[0].edges(), 0.6)
board = b.part
z0 = plate + gap
for x in xs:
    h = gap + thick - cone
    pin = Pos(x, 0, plate) * Cylinder(axle, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
    head = Pos(x, 0, plate + h) * Cone(axle, cap, cone, align=(Align.CENTER, Align.CENTER, Align.MIN))
    board += pin + head

gears = [Pos(x, 0, z0) * Rot(0, 0, 15 if x == 0 else 0) * gear() for x in xs]
toy = Compound(children=[board] + gears)

dim('length', 'x')
dim('width', 'y')
dim('height', 'z')
show(toy, 'baby gear board')
