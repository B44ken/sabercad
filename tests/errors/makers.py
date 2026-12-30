"""what the flats and solids to start from refuse"""
from saber import *


for wrong in [
    lambda: Circle(),
    lambda: Circle(4, d=8),
    lambda: Circle(r=4, radius=4),
    lambda: Circle(r=-1),
    lambda: Disc(),
    lambda: Disc(4, d=8),
    lambda: Disc(r=4, radius=4),
    lambda: Disc(r=-1),
    lambda: Sphere(),
    lambda: Sphere(4, d=8),
    lambda: Sphere(r=4, radius=4),
    lambda: Sphere(r=-1),
    lambda: Ring(8),
    lambda: Ring(8, 4, d=8),
    lambda: RegularPolygon(8, r=-1),
    lambda: RegularPolygon(6, 5, flats=7),
    lambda: Cube(0),
    lambda: Polygon((0, 0), (5, 5), (6, 0), (0, 5)),
    lambda: Polygon((0, 0), (5, 5)),
    lambda: Polygon((0, 0, 0), (5, 5, 0), (1, 0, 5)),
    lambda: Slot(Disc(3), 4),
    lambda: Text('', 5),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
