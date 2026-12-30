"""python3 tests/speed.py: how long big models take. it only prints, the times depend on the computer"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from saber import Cube, Disc, Grid, Line, Rectangle, RectangularPrism, Scale, Sphere, Square, Turn, soften

PLATE = Rectangle(200, 200) * Line(z=5)
DRILL = Disc(d=3) * Line((0, 0, -1), (0, 0, 9))
PLACES = [(x * 9.5 - 90, y * 9.5 - 90, 0) for x in range(20) for y in range(20)]


def drilled_one_by_one():
    part = PLATE
    for place in PLACES:
        part = part - Disc(d=3) * Line((0, 0, -1), (0, 0, 9)) * place
    return part


def drilled_flat_one_by_one():
    flat = Square(200)
    for place in PLACES:
        flat = flat - Disc(d=3) * place
    return flat * Line(z=5)


def scaled_copies():
    holes = [Disc(d=3) * Line((0, 0, -1), (0, 0, 9)) * place for place in PLACES]
    return PLATE - sum(map(lambda hole: hole @ Scale(1, 1.02, 1), holes))


def pegs_one_by_one():
    part = PLATE
    for place in PLACES:
        part = part + Disc(d=3) * Line(z=4) * place * (0, 0, 5)
    return part


def turned_and_drilled():
    part = PLATE
    for _ in range(300):
        part = (part - DRILL * (50, 0, 0)) @ Turn(z=1.2)
    return part


MODELS = {
    '400 holes in a loop': drilled_one_by_one,
    '400 holes in a flat, in a loop': drilled_flat_one_by_one,
    '400 holes, each scaled': scaled_copies,
    '400 pegs in a loop': pegs_one_by_one,
    '300 holes, turned after each': turned_and_drilled,
    '2025 holes at once': lambda: PLATE - DRILL * Grid(45, 45, 4),
    '2025 holes at once, in a flat': lambda: (Square(200) - Disc(d=3) * Grid(45, 45, 4)) * Line(z=5),
    '400 balls on a block': lambda: RectangularPrism(100, 100, 10) + Sphere(r=3) * Grid(20, 20, 5) * (0, 0, 5),
    '256 holes, softened': lambda: soften(RectangularPrism(200, 200, 6) - Disc(d=8) * Line((0, 0, -5), (0, 0, 5)) * Grid(16, 16, 12), 1),
    'a T profile * a ball': lambda: (RectangularPrism(40, 40, 4) + RectangularPrism(4, 40, 30)) * Sphere(r=2),
    'a cube minus a ball, 50 times': lambda: sum((Cube(10) - Sphere(6)) * (12 * i, 0) for i in range(50))}


def run():
    print('speed:')
    for name, model in MODELS.items():
        start = time.perf_counter()
        volume = model().volume
        print(f'  {name:32}{time.perf_counter() - start:6.2f} s   {volume:10.0f} mm3')


if __name__ == '__main__':
    run()
