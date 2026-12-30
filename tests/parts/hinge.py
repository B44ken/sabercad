# A door hinge with three knuckles and a separate pin, two leaves 60 mm tall, with countersunk screw holes
from saber import *

H = param("Hinge height", 60, 40, 120)
W = param("Leaf width, from pin axis", 32, 24, 60)
T = param("Leaf thickness", 4, 3.5, 4.5, 0.5)
pin_d = param("Pin diameter", 4.8, 4, 5.5, 0.1)
clear = param("Pin clearance", 0.5, 0.2, 0.8, 0.05)
screw = param("Screw hole", 4.5, 3, 5, 0.5)
head = param("Screw head", 8.5, 6, 10, 0.5)

R = 5            # knuckle radius, also the height of the pin axis
gap = 0.4        # between knuckles
reach = R + 0.6  # where a leaf clears the other leaf's knuckle
L = (H - 2 * gap) / 3

low = (-H / 2, -H / 2 + L)
mid = (-L / 2, L / 2)
high = (H / 2 - L, H / 2)

# knuckle cross section (x, height), with 45 degree sides down to a flat on the bed
s = R * 0.7071
a = R * 0.4142
profile = Disc(r=R) * (0, R) + Polygon((-a, 0), (a, 0), (s, R - s), (-s, R - s))


def along_y(flat, y0, y1):
    return flat * Line((0, 0, y1 - y0)) @ Turn(x=90) * (0, y1, 0)


def block(x0, x1, y0, y1):
    return RectangularPrism(x1 - x0, y1 - y0, T) * ((x0 + x1) / 2, (y0 + y1) / 2, T / 2)


# countersunk (90 degree) screw hole, head on the faces that meet when closed
sink = (head - screw) / 2
hole = Disc(d=screw) * Line((0, 0, -1), (0, 0, T + 1)) + hull(
    Disc(d=screw) * (0, 0, T - sink),
    Disc(d=head) * (0, 0, T),
    Disc(d=head) * (0, 0, T + 1),
)
holes = hole * [(18, -H / 2 + 10, 0), (W - 8, 0, 0), (18, H / 2 - 10, 0)]


def leaf(knuckles):
    body = block(reach, W, -H / 2, H / 2)
    for y0, y1 in knuckles:
        body = body + block(0, reach + 0.1, y0, y1) + along_y(profile, y0, y1)
    return soften(body, 0.8) - holes


def bore(d, y0, y1):
    return along_y(Disc(d=d) * (0, R), y0, y1)


# outer leaf: the knuckle at the far end from the pin head grips the pin
outer = (leaf([low, high])
         - bore(pin_d + 0.05, low[0] - 1, low[1] + 1)
         - bore(pin_d + clear, high[0] - 1, high[1] + 1))

# inner leaf: turns freely
inner = leaf([mid]) - bore(pin_d + clear, mid[0] - 1, mid[1] + 1)

# pin, lying down with a small flat
flat = pin_d / 2 - 0.4
pin = (Disc(d=pin_d) * Line((0, 0, H)) + Disc(d=9) * Line((0, 0, -2.5), (0, 0, 0))) @ Turn(x=90)
pin = pin * (0, H / 2, 0) - RectangularPrism(20, H + 20, 10) * (0, 0, -flat - 5)
pin = pin * (0, 0, flat)

dim("Height", (W + 8, -H / 2, 0), (W + 8, H / 2, 0))

submit(
    outer * (8, 0, 0),
    inner @ Mirror(x=True) * (-8, 0, 0),
    pin * (-W - 18, 0, 0),
    title="Three-knuckle hinge",
)
