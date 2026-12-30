"""points, lists of points, Grid and Ring: A * points puts a copy of A at each"""
from saber import *

c = Cube(2)
parts = [
    c * [(0, 0), (5, 0), (0, 5, 5)],
    c * (Point(5, 0) + Point(0, 5, 2)),
    [(5, 0), (0, 5)] * Disc(r=1) * Line(z=2),
    (5, 0) * c,
    c * Grid(4, 3, 4, 3),
    c * Grid(3, 2, 4),
    c * Ring(4, 8, start=45),
    c * Ring(5, r=8),
    c * Ring(6, radius=8, start=10),
    c * Ring(3, d=16),
    c * Ring(7, diameter=16),
    c * ((0, 0) @ Turn()),
    Disc(r=2) * Line(z=1) * Grid(3, 3, 6) * (0, 0, 3),
    sum(c * (3 * i, 0) for i in range(4)),
    sum([Cube(2) * (3 * i, 0) for i in range(3)]) + Cube(1) * (0, 4),
    c * Point(1, 2, 3),
]
export(part * (30 * (i % 4), 30 * (i // 4), 0) for i, part in enumerate(parts))
