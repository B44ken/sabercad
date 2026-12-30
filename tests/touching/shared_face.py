"""two blocks that share the face x = 0, the first made as a Rectangle and as a RectangularPrism: its face is put there
by a move, and it has to stay closed also for who takes corners 1e-8 apart for one"""
from saber import *

wide = 2 * 300 ** .5  # not on the outline grid
other = Rectangle(10, 10) * Line(z=8) * (5, 2, 0)
flat = Rectangle(wide, 10) * Line(z=5) * (-wide / 2, 0, 0)
solid = RectangularPrism(wide, 10, 5) * (-wide / 2, 0, 2.5)
export(flat + other, (solid + other) * (0, 30, 0))
