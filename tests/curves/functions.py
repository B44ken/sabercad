"""Curve: the curve through f(t), and shape @ [matrices]"""
from math import cos, hypot, pi, sin

from saber import *


def circle(t):
    return 10 * cos(2 * pi * t), 10 * sin(2 * pi * t)


# a full circle, closed exactly: as much in it as in a disc
disc = hull((0, 0), Curve(circle))
assert abs((disc * Line(z=1)).volume - pi * 100) < 2 * pi * 10 * 0.02, (disc * Line(z=1)).volume
assert abs(Curve(circle).max[0] - 10) < 0.02 and abs(Curve(circle).min[1] + 10) < 0.02
assert abs(Curve(circle, 0, 0.5).min[1]) < 1e-9  # only the upper half

# an S whose middle lies on the straight line between its ends, and a curve that comes by there again and again
s = Curve(lambda t: (40 * t, 5 * sin(2 * pi * t)))
assert abs(s.max[1] - 5) < 0.02 and abs(s.min[1] + 5) < 0.02, s
waves = Curve(lambda t: (40 * t, sin(16 * pi * t)))
assert abs(waves.max[1] - 1) < 0.02 and abs(waves.min[1] + 1) < 0.02, waves

# a helix as a rod: as long as it, with a ball at each end
helix = Curve(lambda t: (10 * cos(6 * pi * t), 10 * sin(6 * pi * t), 30 * t)) * Sphere(r=1)
length = hypot(60 * pi, 30)
assert abs(helix.volume - pi * length - 4 / 3 * pi) < 0.03 * helix.volume, helix.volume  # a thin rod has 16 sides

# @ a list is the sum of what @ each of them gives
peg = Cube(4) * (12, 0, 0)
turns = [Turn(z=72 * i) for i in range(5)]
assert abs((peg @ turns).volume - sum(peg @ m for m in turns).volume) < 1e-9
assert abs((peg @ turns).volume - 5 * 64) < 1e-6
assert (peg @ [I, Mirror.X]).volume == (peg + peg @ Mirror(x=True)).volume
assert (peg @ (m for m in turns)).volume == (peg @ turns).volume
assert (peg @ [(1, 0, 0), (0, 1, 0), (0, 0, 1)]).volume == peg.volume  # three rows are one matrix
assert Mirror.Y.rows == Mirror(y=True).rows and Mirror.Z.rows == Mirror(z=True).rows

export(disc * Line(z=3), s * Sphere(r=1) * (0, 20, 0), helix * (40, 0, 0), peg @ turns * (0, -30, 0))
