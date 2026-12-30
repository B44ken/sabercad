"""a list is not a shape"""
from saber import *

parts = [Cube(2) * (3 * i, 0) for i in range(4)]

for wrong in [
    lambda: Cube(9) - parts,
    lambda: Cube(9) & parts,
    lambda: Cube(9) + parts,
    lambda: parts - Cube(9),
    lambda: parts * Line(z=1),
    lambda: Line(z=1) * parts,
    lambda: soften(parts),
    lambda: shrink(parts, 1),
    lambda: twist(parts, 9),
    lambda: revolve(parts),
    lambda: Cube(9) - tuple(parts),
    lambda: Cube(9) + map(soften, parts),
    lambda: parts @ Turn(z=9),
    lambda: Cube(9) - [(1, 2), (3, 4)],
    lambda: Cube(9) - [5] * 400,
    lambda: Cube('x' * 400),
    lambda: [5] * 400 @ Turn(z=9),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
