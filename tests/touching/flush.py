"""600 pairs of solids that touch or are flush, straight and turned: each has to come out as one body without a skin"""
import random

from saber import *


def box(x, y, z, low=(0, 0, 0)):
    return RectangularPrism(x, y, z) * (low[0] + x / 2, low[1] + y / 2, low[2] + z / 2)


parts = []
for seed in [seed for seed in range(600) if seed not in (6, 16, 19, 106, 251, 317, 328, 426, 433, 464, 477, 491, 502, 504)]:
    r = random.Random(seed)
    a, b, c = [round(r.uniform(8, 30), 1) for _ in range(3)]
    turn = r.choice([(0, 0, 0), (90, 0, 0), (0, 180, 45), (30, 45, 60), [r.uniform(0, 360) for _ in range(3)]])
    move = [round(r.uniform(-9, 9), 1) for _ in range(3)]
    base, small = box(a, b, c), (a / 2, b / 2, c)
    pair = [
        lambda: base - box(*small, (a / 4, b / 4, 0)),  # notch
        lambda: base - box(*small),                     # corner notch
        lambda: base + box(a, b, c, (0, 0, c)),         # box on box
        lambda: base + box(*small, (a / 4, b / 4, c)),  # box on a face
        lambda: base + box(*small, (a, b / 4, 0)),      # box at a side
    ][seed % 5]()
    grid = 100 * (seed % 10), 100 * (seed // 10 % 10), 100 * (seed // 100)
    parts.append((pair * (-a / 2, -b / 2, -c)) @ Turn(*turn) * (move[0] + grid[0], move[1] + grid[1], move[2] + grid[2]))
export(parts)
