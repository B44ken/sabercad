from saber import *

count = param('cards', 8, 4, 14)
slot = param('slot width', 2.6, 2.4, 3.0, 0.1)

wall, floor = 2.0, 1.6
h = 14                      # height of each half
pitch = slot + 1.4
inner_x = 38
W = inner_x + 2 * wall
D = count * pitch + 2 + 2 * wall
r = 3.0                     # hinge knuckle
g = r + 0.4                 # axis to back wall
Y1 = g + D                  # front face


def half(sign):
    s = Pos(0, sign * (g + D / 2), 0) * extrude(RectangleRounded(W, D, 3), amount=h)
    s = chamfer(s.faces().sort_by(Axis.Z)[0].outer_wire().edges(), 1.0)
    return s


def inside(sign, z):
    return Pos(0, sign * (g + D / 2), z) * extrude(RectangleRounded(inner_x, D - 2 * wall, 1.2), amount=h)


def knuckle(sign, x0, x1):
    # profile in (y, z): round about the axis, 45 degree underside back to the wall
    pl = Plane.YZ.offset(x0)
    c = r * 0.7071
    web = make_face(Polyline(
        (0, h), (-sign * 0 + sign * c, h + 0), (sign * (g + 0.5), h),
        (sign * (g + 0.5), h - g - r * 1.414 - 0.5), (-sign * c, h - c), close=True)) if False else None
    pts = [(-sign * c, h - c), (0, h), (sign * (g + 0.5), h),
           (sign * (g + 0.5), h - (g + 0.5) - r * 1.4142)]
    face = make_face(Polyline(*[(x0, y, z) for y, z in pts], close=True))
    k = extrude(face, amount=x1 - x0, dir=(1, 0, 0))
    return k + extrude(pl * Pos(0, h) * Circle(r), amount=x1 - x0)


def cone(x, direction, extra):
    return Solid.make_cone(1.6 + extra, 0.3 + extra, 1.5,
                           Plane((x, 0, h), x_dir=(0, 1, 0), z_dir=(direction, 0, 0)))


# base: card block with slots
base = half(-1) - inside(-1, floor)
block = Pos(0, -(g + D / 2), 5) * Box(inner_x + 0.2, D - 2 * wall + 0.2, 10)
base += block
for i in range(int(count)):
    y = -(g + D / 2) + (i - (count - 1) / 2) * pitch
    base -= Pos(0, y, 2 + h / 2) * Box(32.5, slot, h)
# finger scoop across the cards
base -= Pos(0, -(g + D / 2), 14) * Box(16, D - 2 * wall, 16)

lid = half(1) - inside(1, floor)

# hinge
for a, b in ((-15, -7.4), (7.4, 15)):
    base += knuckle(-1, a, b)
lid += knuckle(1, -7, 7)
for s in (-1, 1):
    base += cone(s * 7.4, -s, 0)
    lid -= cone(s * 7.4, -s, 0.4)
    # socket mouth
    lid -= Solid.make_cylinder(1.95, 0.4, Plane((s * 7.0, 0, h), z_dir=(-s, 0, 0)))

# latch: springy tongue on the lid, groove in the base
tw = 14
tongue = Pos(0, Y1 + 0.6 + 0.7, (h + 6.5) / 2) * Box(tw, 1.4, h + 6.5)
root = Pos(0, Y1 + 0.3, 1.75) * Box(tw, 1.0, 2.5)
catch_face = make_face(Polyline((-tw / 2, Y1 + 0.7, h + 2.6), (-tw / 2, Y1 - 0.6, h + 3.9),
                                (-tw / 2, Y1 - 0.6, h + 4.1), (-tw / 2, Y1 + 0.7, h + 5.4), close=True))
tongue = fillet(tongue.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], 2.5)
lid += tongue + root + extrude(catch_face, amount=tw, dir=(1, 0, 0))
groove_face = make_face(Polyline((-tw / 2 - 0.5, -Y1 - 0.1, h - 5.7), (-tw / 2 - 0.5, -Y1 + 0.8, h - 4.8),
                                 (-tw / 2 - 0.5, -Y1 + 0.8, h - 3.2), (-tw / 2 - 0.5, -Y1 - 0.1, h - 2.3), close=True))
base -= extrude(groove_face, amount=tw + 1, dir=(1, 0, 0))

p = Compound([base, lid])

dim('width', 'x')
dim('open length', 'y')
dim('each half, height',(W / 2 - 4, -Y1 + 4, 0), (W / 2 - 4, -Y1 + 4, h))
show(p, 'sd card box')
