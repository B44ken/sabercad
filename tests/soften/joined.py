"""soften of what was put together"""
from saber import *

bottom = Disc(r=46)
sides = Disc(r=46) - Disc(r=40)
cup = bottom * Line(z=4) + sides * Line(z=40)
handle = Arc(center=(0, 0), r=14, start=-115, end=115) @ Facing((1, 0, 0)) * Sphere(r=4) * (0, 52, 22)
step = RectangularPrism(30, 20, 6) * (0, 0, 3) + RectangularPrism(14, 20, 12) * (0, 0, 6)
boss = RectangularPrism(30, 30, 4) * (0, 0, 2) + Disc(6) * Line(z=10)
export(soften(cup + handle, 1), soften(step, 1.5) * (75, 0, 0), soften(boss, 1) * (75, 45, 0),
       *map(soften, [Cube(8) * (75, -35, 4), Cube(6) * (90, -35, 3)]))
