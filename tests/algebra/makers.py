"""every flat and solid to start from, and every way to give a radius"""
from saber import *

h = Line(z=3)
flats = [
    Disc(4), Disc(r=4), Disc(radius=4), Disc(d=8), Disc(diameter=8),
    Rectangle(8, 5), Square(7),
    Polygon([(0, 0), (8, 0), (0, 5)]), Polygon((0, 5), (8, 0), (0, 0)),
    Polygon((0, 0), (5, 0, 0), (5, 0) @ Turn(z=90)),
    RegularPolygon(5, 5), RegularPolygon(3, r=5), RegularPolygon(8, d=10), RegularPolygon(6, diameter=10),
    RegularPolygon(6, flats=7),
    Slot(Line((8, 0)), 4), Slot(Arc(r=5, start=0, end=200), 3),
    hull(Disc(2), Disc(3) * (8, 2)),
    hull(Disc(2) @ Matrix([(1, 2, 0), (0, 1, 0), (3, 0, 1)]), Disc(2) * (9, 0)),
]
solids = [
    Sphere(5), Sphere(r=4), Sphere(radius=3), Sphere(d=7), Sphere(diameter=6),
    Cube(7), RectangularPrism(3, 6, 9),
]
parts = [flat * h for flat in flats] + solids
export(part * (22 * (i % 6), 22 * (i // 6), 0) for i, part in enumerate(parts))
