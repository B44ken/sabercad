"""Line in every way, as rods and bands"""
from saber import *

rod = Sphere(r=.4)
parts = [
    Line((10, 6, 4)) * rod,
    Line((1, 1), (8, 1), (8, 9, 5)) * rod,
    Line(start=(1, 1), end=(9, 7)) * rod,
    Line(end=(7, 2)) * rod,
    Line(z=10) * Sphere(r=2),
    Line(x=8, y=-5) * rod,
    Line((10, 0)) * Disc(r=2) * Line(z=3),
    Slot(Line((10, 0)), 4) * Line(z=3),
    Line((0, 0), (10, 0), (10, 10)) * Disc(r=1) * Line(z=3),
    Line((0, 0), (10, 0), (5, 8), (0, 0)) * Disc(r=1) * Line(z=3),
    Line((0, 0), (10, 10), (10, 0), (0, 10)) * rod,
    Line((0, 0, 0), (0, 0, 8), (8, 0, 8), (8, 8, 8)) * Cube(2),
    Line((9, 0)) * (Disc(r=2) @ Facing((1, 0, 1))),
    Line((0, 0), (9, 9), (0, 9)) * Sphere(2.5),
]
export(part * (30 * (i % 4), 30 * (i // 4), 0) for i, part in enumerate(parts))
