"""the same edge made in two ways leaves no slivers: a rib turned onto a dish, pegs on turned plates, a cup"""
from saber import *

dish = revolve(Polygon((0, 0), (47, 0), (47, 2.4), (0, 2.4)))
rib = Rectangle(5, 4) * (9, 0) * Line(z=3) * (0, 0, 2.4)
parts = [dish + rib @ Turn(z=z) for z in range(0, 360, 21)]
export(part * (100 * (i % 6), 100 * (i // 6), 0) for i, part in enumerate(parts))
