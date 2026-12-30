"""Spline, open and closed"""
from saber import *

opened = [(0, 0), (10, 5), (20, 0), (30, 8, 4)]
ring = [(10, 0), (0, 10), (-10, 0), (0, -10)]
parts = [
    Spline(*opened) * Sphere(r=.4),
    Spline(*ring, closed=True) * Sphere(r=.4),
    Spline(*ring, closed=True) * Disc(r=1) * Line(z=3),
    Spline((0, 0), (10, 10)) * Sphere(r=.4),
    Spline((0, 0), (5, 9), (6, 9.5), (20, 0)) * Disc(r=1) * Line(z=3),
    Spline((20, 0, 0), (0, 20, 8), (-20, 0, 0), (0, -20, 8), closed=True) * Sphere(r=1),
    Spline(*opened) * Cube(2),
]
export(part * (60 * (i % 3), 60 * (i // 3), 0) for i, part in enumerate(parts))
