"""round things are at most 0.02 mm off at their final size, also after @ Scale"""
from saber import *

parts = [
    Disc(.5) * Line(z=2),
    Disc(4) * Line(z=2),
    Disc(30) * Line(z=1),
    Disc(1) * Line(z=1) @ Scale(30),  # drawn again, finer
    Disc(.3) @ Scale(40) * Line(z=2),
    Disc(5) @ Scale(2) @ Scale(2) * Line(z=2),
    (Disc(2) * (9, 0) @ Scale(7) * (1, 0)) * Line(z=2),
    Sphere(1) @ Scale(8),
    Sphere(6),
    Sphere(.5),
]
# a cup made at radius 1 and scaled up, with turns in between
cup = Disc(1) * Line(z=1) - Disc(.8) * Line(z=1) * (0, 0, .1) + Circle(1) * Sphere(.1)
parts += [cup @ Scale(10), cup @ Scale(2) @ Turn(10, 20, 30) @ Scale(5), twist(Disc(1) * (1, 0) * Line(z=2), 90) @ Scale(6)]

small = Disc(1)
for _ in range(3000):
    small = small + Disc(.5)
parts.append((small * Line(z=1)) @ Scale(20))

export(part * (100 * (i % 4), 100 * (i // 4), 0) for i, part in enumerate(parts))
