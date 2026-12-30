"""export takes parts, lists and 0"""
import os

from saber import *

# a line on the border of a flat adds nothing. at these sizes and angles rounding leaves a sliver beside it
for x, angle in (2.2842741568815867, 51.66660968176498), (2.4118072724095794, 29.811183113166962), (2.273089061494484, 255.05904572422088):
    turn = Turn(z=angle)
    edge = Polygon([(0, 0), (x, 0), (x, .6 * x), (0, .6 * x)]) @ turn + Line((0, 0), (x, 0)) @ turn
    export(edge * Line(z=1), file=os.devnull)

a, b, c = Cube(9), Cube(8) * (20, 0), Cube(5) * (3, 0, 4)
flat = Disc(4) * Line(z=3) + Disc(2) * (0, 0, 3)  # a flat that is part of the solid is fine
export([a, b, c, 0, *(one * (0, 20, 0) for one in [a, b]), *map(soften, [a * (0, 40, 0), b * (0, 40, 0)]), flat * (40, 0)])
