"""+ - & of solids and of flats"""
from saber import *

a, b = Cube(10), Cube(10) * (5, 3, 2)
union = a + b
difference = a - b
common = a & b
pieces = Cube(10) + Cube(10) * (15, 0, 0)  # two bodies
drilled = RectangularPrism(20, 20, 6) - Disc(r=3) * Line(z=9) * (0, 0, -4)

flat_union = (Square(10) + Square(10) * (5, 3)) * Line(z=3)
flat_difference = (Square(10) - Square(5)) * Line(z=3)
flat_common = (Square(10) & Disc(r=6) * (4, 0)) * Line(z=3)

# flats in a plane that is not z = 0
tilted = (Disc(r=5) @ Facing((1, 2, 3)) * (1, 2, 3)) - (Disc(r=3) @ Facing((-1, -2, -3)) * (1, 2, 3))

# nothing: 0, and what sum() of no shapes gives
same = Cube(6) + 0 - 0 + sum([])
nothing = (0 - Cube(6)) + (Cube(6) & 0) + Cube(6) * 0

export(union, difference * (30, 0, 0), common * (55, 0, 0), pieces * (0, 25, 0), drilled * (45, 25, 0),
       flat_union * (0, 50, 0), flat_difference * (25, 50, 0), flat_common * (45, 50, 0), tilted * Line(z=2) * (65, 50, 0),
       (same + nothing) * (70, 25, 0))
