"""min, max, volume, dimension and param, built into shapes: a wrong value is a wrong shape"""
from saber import *

L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))


def boxed(shape):
    """a plate as large as the box around the shape, moved by its corners"""
    low, high = shape.min, shape.max
    size = [max(b - a, 1) for a, b in zip(low, high)]
    return RectangularPrism(*size) * tuple((a + b) / 2 for a, b in zip(low, high))


shapes = [
    Cube(2) * (3, 2, 5), Disc(3) * Line(z=5), L * Line(z=3) @ Turn(10, 20, 30), Sphere(4), Line((1, 2, 3)),
    Line((1, 1), (5, 1), (5, 7, 2)), Circle(5), Arc(r=5, start=0, end=90), Arc(center=(10, 0), r=5, start=90, end=270),
    Arc(radius=5, start=-90, end=90), Spline((0, 0), (6, 5), (12, 0)), Grid(4, 3, 3, 2), Ring(4, 5, start=45),
    Point(1, 2, 3), L, Text('H', 10), Cube(2) @ Matrix([(1, 2, 0), (0, 1, 0), (3, 0, 1)]),
]
parts = [boxed(shape) for shape in shapes]

# volumes, as the height of a bar
volumes = [Cube(10) + Cube(10) * (5, 0, 0), Cube(10) - Cube(10) * (5, 0, 0), Cube(10) & Cube(10) * (4, 0, 0),
           Sphere(5), Disc(3), Circle(2), Square(20) * Line(z=1) - Disc(4) * Line(z=3) * (0, 0, -1)]
parts += [RectangularPrism(4, 4, max(shape.volume / 50, 1)) for shape in volumes]

# dimensions, as that many cubes and one more
for shape in Point(1, 2), Circle(3), Disc(3), Sphere(3), Disc(2) * Line((5, 0)), Disc(2) * Line((5, 0, 1)), \
        Disc(2) @ Facing((1, 0, 0)) * Line((0, 5, 5)), Point(1, 2) + Disc(3) * (0, 0, 9), Line((10, 0)) * Disc(r=2):
    parts.append(sum(Cube(2) * (0, 0, 3 * i) for i in range(shape.dimension + 1)))

width = param('Width', 20, 10, 50)
wall = param('Wall', 2.4, 1, 5, .2)
count = param('Count', 3, 1, 9)
dim('width', 'x')
dim('wall', (0, 0), (wall, 0, 0))
parts.append(sum(RectangularPrism(width, wall, 5) * (0, 3 * wall * i, 0) for i in range(count)))

export(part * (40 * (i % 7), 40 * (i // 7), 0) for i, part in enumerate(parts))
