"""A * B, also of shapes that are not convex"""
from saber import *

L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))

parts = [
    Cube(10) * Cube(2),
    Square(10) * Square(2) * Line(z=2),
    L * Square(2) * Line(z=2),
    L * Line(z=1) * Cube(2),
    L * Line(z=4) * Line((0, 0, 3), (5, 0, 3)),
    Square(10) * Line(z=5) * Line(z=3),
    Line(z=4) * Square(8),
    Square(10) * (Square(4) @ Facing((1, 0, 0))),
    Line((3, 0)) * Line((1, 4)) * Line(z=2),
    Line((10, 0)) * Disc(r=2) * Line(z=2),
    Square(10) * Disc(r=2) * Line(z=2),
    L * Disc(r=1) * Line(z=2),
    Cube(8) * Sphere(r=2),
    Disc(r=5) * Sphere(r=2),
    L * Line(z=6) * Sphere(r=1),
    Disc(r=6) * Line(z=3) * Disc(r=2),
]
export(part * (20 * (i % 4), 20 * (i // 4), 0) for i, part in enumerate(parts))
