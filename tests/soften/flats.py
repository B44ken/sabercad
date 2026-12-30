"""soften of flats: outward corners only, less where it does not fit"""
from saber import *

L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))
flats = [
    soften(L, .5), soften(L), soften(L, 3), soften(Rectangle(60, 40), 5), soften(Square(20) - Square(10), 2),
    soften(Disc(9), 2), soften(Square(10), 9), soften(Polygon((0, 0), (40, 2), (0, 4)), 2),
    soften(Square(20), 2) - Disc(3), soften(RegularPolygon(3, 10), 1.5),
    soften(Square(12) + Disc(4) * (6, 0), 1), soften(Text('E', 14), .6),
]
export(flat * Line(z=2) * (65 * (i % 4), 65 * (i // 4), 0) for i, flat in enumerate(flats))
