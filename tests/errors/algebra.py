"""what + - & * @ refuse"""
from saber import *


for wrong in [
    lambda: Cube(2) - Disc(1),
    lambda: Disc(1) - Cube(2),
    lambda: Disc(1) - Disc(1) * (0, 0, 1),
    lambda: Circle(2) - Circle(1),
    lambda: Disc(1) - Disc(1) @ Facing((1, 0, 0)),
    lambda: Point(1, 1) - Point(1, 1),
    lambda: Cube(3) - (1, 1, 1),
    lambda: (1, 1) - Disc(1),
    lambda: Cube(2) + Disc(5) - Cube(1),
    lambda: Cube(9) & Disc(1),
    lambda: Circle(2) & Circle(1),
    lambda: Cube(9) - Disc(1),
    lambda: Cube(2) + 5,
    lambda: 5 + Cube(2),
    lambda: Cube(2) - 5,
    lambda: Cube(2) & 5,
    lambda: Disc(3) * 2,
    lambda: 5 * Cube(2),
    lambda: Disc(3) @ (1, 0, 0),
    lambda: Turn(z=3) @ (1, 0, 0),
    lambda: Disc(3) @ Disc(3),
    lambda: Disc(1) @ Scale(1, 1, 0),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
