"""twist, where walls lie on each other or a corner only touches a wall: both sides have to turn the same way, or they cross"""
from saber import *

block = Square(20) * Line(z=12)
hexagon = RegularPolygon(6, r=3) * Line(z=30)
parts = [
    block - hexagon * (7, 0, 4),  # its corner touches the wall from inside, where that has no corner
    block + Square(8) * Line(z=6) * (6, 6, 12) + Rectangle(4, 20) * Line(z=3) * (-8, 0, 12),  # walls that go on, and some that don't
    block - Rectangle(6, 30) * Line(z=5) - Disc(4) * Line(z=20) * (6, 6, 7),  # a bridge, and a hole that touches two walls
]
export(twist(part, 60) * (40 * i, 0, 0) for i, part in enumerate(parts))
