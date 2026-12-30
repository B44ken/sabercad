"""Text: size is the height of a capital"""
from saber import *

h = Line(z=2)
export(Text('H', 10) * h,
       Text('Hello', 10) * h * (25, 0, 0),
       Text('Hello', 10, bold=True) * h * (60, 0, 0),
       Text('Hé\nЯ', 8) * h * (0, 25, 0),
       Text('AV 0123 gjpq', 7) * h * (45, 25, 0),
       RectangularPrism(40, 2, 14) * (0, 50, 7) + Text('front', 8) @ Facing((0, -1, 0)) * Line((0, -1.5, 0)) * (0, 49.5, 7))
