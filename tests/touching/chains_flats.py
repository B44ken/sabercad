"""+, - and & are worked out late: random chains of them, some looked at half way, must give the same shapes"""
import random

from saber import *

FLAT = True


def chain(seed):
    r = random.Random(seed)
    number = lambda low, high: round(r.uniform(low, high), 1)

    def piece():
        x, y = number(4, 12), number(4, 12)
        out = Square(x) * Line((y, 0)) if FLAT else r.choice([Cube(x), RectangularPrism(x, y, 5), Disc(x / 2) * Line(z=y)])
        out = out * (number(-9, 9), number(-9, 9)) if FLAT else out * tuple(number(-9, 9) for _ in range(3))
        return out if r.random() < .8 else out - piece()

    shape = Square(30) if FLAT else Cube(30)
    kept = [shape]  # steps that something else starts from too
    for _ in range(r.randint(2, 14)):
        what = r.random()
        if what < .4:
            shape = shape - piece()
        elif what < .6:
            shape = shape + piece()
        elif what < .7:
            shape = piece() + shape
        elif what < .75:
            shape = shape & (Square(28) if FLAT else Cube(28))
        elif what < .85:
            shape = shape * (number(-3, 3), number(-3, 3))
        elif what < .95:
            shape = shape @ (Turn(z=number(0, 90)) if FLAT or r.random() < .5 else Turn(90, 0, 90))
        else:
            shape = shape + kept[-1] * (5, 5)
        if r.random() < .2:
            kept.append(shape)
        if seed % 2 and r.random() < .5:
            shape.min  # it has to be worked out now
    return shape


parts = [chain(seed) for seed in [s for s in range(2, 300, 3)[:40] if s != 20]]
if FLAT:
    parts = [part * Line(z=2) for part in parts]
export(part * (70 * (i % 6), 70 * (i // 6), 0) for i, part in enumerate(parts))
