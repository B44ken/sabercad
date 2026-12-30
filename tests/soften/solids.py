"""soften of solids: every sharp outward edge is rounded, those on the bed are bevelled"""
from saber import *

L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))
up = lambda shape: shape * (0, 0, -shape.min[2])
parts = [
    soften(Cube(20) * (0, 0, 10), 2),
    soften(Cube(9) * (0, 0, 4.5)),
    soften(L * Line(z=9), .5),
    soften(Square(20) * Line(z=1.2), 3),
    soften(Disc(9) * Line(z=9), .2),
    soften(Disc(9) * Line(z=9), 2),
    soften(Cube(12) * (0, 0, 6), 1.5) - Disc(2) * Line((0, 0, -9), (0, 0, 30)),
]
export(part * (30 * (i % 3), 30 * (i // 3), 0) for i, part in enumerate(parts))
