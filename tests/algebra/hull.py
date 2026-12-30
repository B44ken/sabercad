"""hull, also of lists, and the countersunk hole of the spec"""
from saber import *

hole = Disc(d=4.5) * Line(z=-20) + hull(Disc(d=9), Disc(d=4.5) * (0, 0, -2.25))
parts = [
    hull(Disc(r=5), Disc(r=2) * (0, 0, 3)),
    hull(Cube(2), (0, 0, 7)),
    hull([Cube(2) * (4, 0, 0), (0, 0, 7)]),
    hull(Cube(2) * (0, 0, z) for z in (0, 7)),
    hull([(0, 0, 0), (8, 0, 0), (0, 8, 0), (0, 0, 8)]),
    Square(20) * Line(z=-6) - hole,
    Square(20) * Line(z=-6) & hole,
    hull(Disc(2), Disc(2) * (9, 0)) * Line(z=2),
    hull(Sphere(3), Sphere(1) * (10, 0, 0), Cube(2) * (0, 8, 0)),
]
export(part * (30 * (i % 3), 30 * (i // 3), 0) for i, part in enumerate(parts))
