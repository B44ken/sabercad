"""rods along smooth curves, also with a ball that was turned, stretched or mirrored"""
from math import cos, sin

from saber import *

helix = Line(*[(5 * cos(t / 8), 5 * sin(t / 8), .08 * t) for t in range(100)])
space = Spline((8, 0, 0), (0, 8, 3), (-8, 0, 0), (0, -8, 3), closed=True)
curves = [Arc(r=8, start=0, end=200), Circle(8), helix, space, Circle(2), helix @ Scale(z=.4)]
balls = [Sphere(.4), Sphere(.3) @ Scale(1, 1.3, 1) @ Turn(10, 20, 30) * (1, 2, 3) @ Mirror(x=True)]
parts = [curve * balls[0] for curve in curves] + [curve * balls[1] for curve in curves[:2]]
export(part * (25 * (i % 6), 25 * (i // 6), 0) for i, part in enumerate(parts))
