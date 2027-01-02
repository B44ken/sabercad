# a hollow stays one, whatever happens to the solid around it
from saber import *

block = Cube(20) - Sphere(8)
parts = [
    block,
    block * Cube(1),
    block * (Cube(2) @ Turn(30, 40, 50)),
    soften(block, .9),
    shrink(block, .5),
    block + Cube(6),
    (block + Cube(6)) * Disc(1),
]
front = RectangularPrism(40, 20, 40) * (0, -10, 0)  # gone, so that one can look inside
export((part - front) * (30 * i, 0, 0) for i, part in enumerate(parts))
