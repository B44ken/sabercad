"""Arc in every way, and Circle"""
from saber import *

rod = Sphere(r=.4)
arcs = [
    Arc((5, 0), (0, 5), (-5, 0)),
    Arc(start=(5, 0), mid=(0, 5), end=(-5, 0)),
    Arc((0, 0, 0), (5, 0, 5), (10, 0, 0)),
    Arc(start=(5, 0), end=(0, 5), r=5),
    Arc(start=(5, 0), end=(0, 5), r=5, clockwise=True),
    Arc(start=(0, 0), end=(8, 0), radius=4),
    Arc(r=5, start=0, end=90),
    Arc(center=(10, 0), r=5, start=90, end=270),
    Arc(radius=5, start=270, end=90),
    Arc(radius=5, start=-90, end=90),
    Arc(r=5, start=30, end=-30),
    Circle(5),
    Circle(d=8),
    Circle(6),
]
parts = [arc * rod for arc in arcs]
parts += [Circle(5) * Disc(1) * Line(z=2), Arc(r=9, start=0, end=90) * Disc(r=2) * Line(z=2), Arc(r=9, start=0, end=300) * Cube(2)]
export(part * (36 * (i % 4), 36 * (i // 4), 0) for i, part in enumerate(parts))
