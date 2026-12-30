"""what Curve and @ a list refuse"""
from math import inf, nan, tan

from saber import *


for wrong in [
    lambda: Curve(3),
    lambda: Curve(lambda t: t),
    lambda: Curve(lambda t: (t, 1, 2, 3)),
    lambda: Curve(lambda t: (t, 'y')),
    lambda: Curve(lambda t: (t, nan if t > 0.5 else 0)),
    lambda: Curve(lambda t: (t, inf)),
    lambda: Curve(lambda t: (t, t), 1, 1),
    lambda: Curve(lambda t: (t, t), 0, 'end'),
    lambda: Curve(lambda t: (t, 0 if t < 0.3 else 5)),
    lambda: Curve(lambda t: (t, tan(t)), 0, 3),
    lambda: Curve(lambda t: (1, 1)),
    lambda: Cube(1) @ [I, 3],
    lambda: Cube(1) @ [],
    lambda: Cube(1) @ (m for m in []),
    lambda: Cube(1) @ [[I]],
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
