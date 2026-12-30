"""shrink: walls of the same thickness everywhere"""
from saber import *

L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))
cut = lambda shape: shape - Cube(100) * (0, -50, 0)  # to see inside
body = Disc(20) * Line(z=30) + Cube(20) * (20, 0, 10)
parts = [
    shrink(Square(10), 2) * Line(z=2),
    shrink(Cube(10), 2),
    shrink(L * Line(z=10), .5),
    shrink(L, .5) * Line(z=9),
    shrink((Disc(10) - Disc(4)) * Line(z=20), 1),
    cut(Cube(20) - shrink(Cube(20), 2)),
    Cube(20) - shrink(Cube(20), 2),  # a cavity that is closed all around
    cut(Sphere(7) - shrink(Sphere(7), 1.5)),
    cut(body - shrink(body, 2)),  # the reference is from Blood: the old engine leaves a skin of no thickness here
    shrink(Sphere(8) & Square(30) * Line(z=9), 1.5),  # small pieces at its rim lie whole inside others
]
export(part * (60 * (i % 3), 60 * (i // 3), 0) for i, part in enumerate(parts))
