"""export takes parts, lists and 0"""
from saber import *

a, b, c = Cube(9), Cube(8) * (20, 0), Cube(5) * (3, 0, 4)
flat = Disc(4) * Line(z=3) + Disc(2) * (0, 0, 3)  # a flat that is part of the solid is fine
export([a, b, c, 0, *(one * (0, 20, 0) for one in [a, b]), *map(soften, [a * (0, 40, 0), b * (0, 40, 0)]), flat * (40, 0)])
