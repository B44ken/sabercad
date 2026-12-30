"""what hull, revolve, twist, shrink, soften, param and dim refuse"""
from saber import *


for wrong in [
    lambda: hull([]),
    lambda: hull((0, 0), (1, 1)),
    lambda: revolve(Disc(5) * (4, 0)),
    lambda: revolve(Disc(5) * (9, 0, 1)),
    lambda: twist(Disc(3), 90),
    lambda: shrink(Cube(3), 2),
    lambda: shrink(Square(3), 2),
    lambda: shrink(Cube(9)),
    lambda: soften(Circle(3), 1),
    lambda: soften(Cube(9), 1, inside=2),
    lambda: soften(Square(9), 1, inside=True),
    lambda: param('Width', 60, 10, 50),
    lambda: dim('w', 'q'),
    lambda: dim('w', 5),
    lambda: dim('w', (0, 0)),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
