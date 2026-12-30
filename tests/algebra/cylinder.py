"""Cylinder: a column, a cone, a point at one end"""
from math import pi

from saber import *

straight = Cylinder(h=10, r=5)
assert straight.volume == (Disc(r=5) * Line(z=10)).volume
assert straight.min[2] == 0 and straight.max[2] == 10
assert Cylinder(height=10, diameter=10).volume == Cylinder(h=10, d=10, d2=10).volume == straight.volume

# as hull of its two ends, but the small one has as many sides as the large one
narrow = Cylinder(h=10, r=5, r2=2)
assert abs(narrow.volume - hull(Disc(r=5), Disc(r=2) * (0, 0, 10)).volume) < 0.005 * narrow.volume
assert abs(narrow.volume - pi * 10 / 3 * (25 + 10 + 4)) < 0.01 * narrow.volume

point = Cylinder(h=6, r=3, r2=0)
assert point.max[2] == 6 and abs(point.volume - pi * 9 * 6 / 3) < 0.02 * point.volume
assert abs(Cylinder(h=6, r=0, r2=3).volume - point.volume) < 1e-6

# after @ Scale the sides are as fine as for a cone made that large
large = Cylinder(h=1, r=1, r2=0.5) @ Scale(20)
assert abs(large.volume - Cylinder(h=20, r=20, r2=10).volume) < 1e-3 * large.volume, large.volume

sunk = Cube(20) * (0, 0, -20) - (Disc(d=4.5) * Line(z=-20) + Cylinder(h=2.25, d=4.5, d2=9) * (0, 0, -2.25))
export(straight, narrow * (20, 0, 0), point * (40, 0, 0), large * (80, 0, 0), sunk * (0, 40, 0))
