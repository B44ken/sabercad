# A desk organizer with a honeycomb of 7 hexagonal pen tubes of different heights
from saber import *

inside = param("Tube width (flat to flat)", 30, 18, 45)
wall = param("Wall", 2, 1.2, 4, 0.2)
floor = param("Floor", 3, 1.6, 8, 0.2)
tallest = param("Tallest tube", 110, 70, 180, 5)
shortest = param("Shortest tube", 50, 25, 70, 5)

outside = inside + 2 * wall
spacing = inside + wall   # neighbours share one wall


def hexagon(flats):
    """Corners left and right, flat sides front and back."""
    corner = (flats / 3**0.5, 0, 0)
    return Polygon([(corner @ Turn(z=60 * i))[:2] for i in range(6)])


middle = (0, 0, 0)


def around(angle):
    return (spacing, 0, 0) @ Turn(z=angle)


# from back (tallest) to front (shortest)
places = [around(90), around(150), around(30), middle,
          around(210), around(330), around(270)]
step = (tallest - shortest) / 6
heights = [tallest - i * step for i in range(7)]

body = sum(hexagon(outside) * Line((0, 0, h)) * p
           for p, h in zip(places, heights))
holes = sum(hexagon(inside) * Line((0, 0, h)) * p * (0, 0, floor)
            for p, h in zip(places, heights))

dim("Width", "x")
dim("Depth", "y")
dim("Height", "z")

export(soften(body - holes, 0.6), title="Honeycomb desk organizer")
