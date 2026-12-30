"""revolve and twist"""
from saber import *

L = Polygon((0, 0), (5, 0), (5, 1), (1, 1), (1, 5), (0, 5))
plate = Disc(8) - Square(2.5) * [(3.5, 0), (-3.5, 1)]
parts = [
    revolve(Rectangle(1, 5) * (3, 2.5)),
    revolve(Rectangle(1, 5) * (3, 2.5), 90),
    revolve(Rectangle(1, 5) * (3, 2.5), 270),
    revolve(Disc(2.5) * (2.5, 0)),
    revolve(Disc(1.5) * (4.5, 0)),
    revolve(L),
    twist(Square(2) * (5, 0) * Line(z=8) * (0, 0, 2), 90),
    twist(Square(5) * Line(z=8), 0),
    twist(Disc(4) * Line(z=2), 120),
    twist(plate * Line(z=8), 80),
    twist(plate * Line(z=4), -40),
    twist(Square(5) * Line(z=8), 90),
    twist(Square(5) * Line(z=8) @ Mirror(x=True), 90),
    twist(L * Line(z=6) + Cube(2) * (2.5, 2.5, 7), 90),
]
export(part * (30 * (i % 4), 30 * (i // 4), 0) for i, part in enumerate(parts))
