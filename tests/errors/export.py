"""what export refuses"""
from saber import *


for wrong in [
    lambda: export(0),
    lambda: export(),
    lambda: export(Disc(4)),
    lambda: export(Cube(2), Disc(4)),
    lambda: export([]),
    lambda: export(iter(())),
    lambda: export([[Cube(2)]]),
    lambda: export([Cube(2), 5]),
    lambda: export(Cube(2), [Cube(1)], 5),
    lambda: export(5),
    lambda: export(Cube(2) - Cube(3)),
    lambda: export(Cube(2) + Disc(4)),
    lambda: export(Cube(2) + Line((9, 9))),
    lambda: export(Cube(2) + (9, 9)),
    lambda: export(Line((0, 0), (0, 0, 5), (5, 0, 5)) * Disc(1)),
    lambda: export(Cube(20), soften=2),
    lambda: submit(Cube(1)),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
