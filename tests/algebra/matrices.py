"""A @ M: turns, mirrors, scales, any three rows"""
from saber import *

L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))
SKEW = Matrix([(1, 2, 0), (0, 1, 0), (3, 0, 1)])
peg = L * Line(z=3) + Cube(2) * (8, 0, 3)

parts = [
    peg,
    peg @ Turn(z=90),
    peg @ Turn(x=90),
    peg @ Turn(y=90),
    peg @ Turn(10, 20, 30),
    peg @ Facing((3, 4, 5)),
    peg @ Facing((0, -1, 0)),
    peg @ Facing((1, 0, 0)),
    peg @ Facing((0, 0, -1)),
    peg @ Facing((0, 0, 1), up=(1, 1, 0)),
    peg @ Mirror(x=True),
    peg @ Mirror(y=True, z=True),
    peg @ Scale(1.5),
    peg @ Scale(2, 1, .5),
    peg @ Scale((2, 1, .5)),
    peg @ Scale(z=3),
    peg @ Scale(x=2),
    peg @ SKEW,
    L @ SKEW * Line(z=2),
    Cube(6) @ SKEW,
    peg @ [(0, 1, 0), (0, 0, 1), (1, 0, 0)],
    peg @ Matrix([(0, 1, 0), (0, 0, 1), (1, 0, 0)]),
    peg @ Turn(10, 20, 30) @ Scale(1, 2, 1),
    peg @ (Turn(z=9) @ [(0, 1, 0), (0, 0, 1), (1, 0, 0)]),
    L * Line(z=5) @ (Turn(20, 30, 40) @ Scale(2, 1, .5) @ SKEW),
    L @ (Turn(20, 30, 40) @ SKEW) * (Line(z=5) @ (Turn(20, 30, 40) @ SKEW)),
    Disc(r=5) @ Scale(2, 1, 1) * Line(z=3),
    Disc(r=2) @ Facing((1, 0, 0)) @ Scale(5, 2, 1) * Line((2, 0, 0)),
    Cube(2) + Cube(3) * (5, 0, 0) @ Turn(z=90),  # @ before +
    Cube(3) * ((20, 0, 0) @ Turn(z=30) @ Scale(.2)),  # a point can be turned
]
export(part * (50 * (i % 6), 50 * (i // 6), 0) for i, part in enumerate(parts))
