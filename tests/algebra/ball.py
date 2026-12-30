"""solids with dents times a ball, and shrunk"""
from saber import *

half = hull(*[Sphere(8 - 6 * t) * (6 * (1 - t), 0, -18 * t) for t in (0, .3, .6, 1)])
heart = half + half @ Mirror(x=True)  # two round halves with a sharp crease between them
steps = Cube(10) + Cube(10) @ Turn(20, 30, 40) * (6, 3, 2) - Disc(2) * Line(z=40) * (0, 0, -20)
parts = [
    heart * Sphere(3),
    shrink(heart * Sphere(3), 3),  # the heart again, with a round crease
    steps * Sphere(1),
    shrink(steps, 1),
    steps * (Sphere(1) @ Scale(3, 1, 1) @ Turn(z=30)),  # a stretched ball
    Sphere(1) * steps,
]
export(part * (45 * (i % 3), 45 * (i // 3), 0) for i, part in enumerate(parts))
