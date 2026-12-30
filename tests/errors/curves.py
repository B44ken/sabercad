"""what Line, Arc, Spline and the matrices refuse"""
from saber import *


for wrong in [
    lambda: Line([(1, 1), (2, 2)]),
    lambda: Line((0, 0)),
    lambda: Line(),
    lambda: Line(z=0),
    lambda: Line((1, 1), z=5),
    lambda: Line(z='5'),
    lambda: Arc((0, 0), (1, 1), (2, 2)),
    lambda: Arc(start=(0, 0), end=(20, 0), r=5),
    lambda: Arc((0, 0), r=5, start=0, end=90),
    lambda: Arc(center=(0, 0), start=0, end=90),
    lambda: Facing((1, 1, 0), up=(2, 2, 0)),
    lambda: Facing((0, 0, 0)),
    lambda: Mirror((1, 0, 0)),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
