"""+, - and & are worked out late and in batches. random chains of them have to give what they give one step at a time"""
import random

import inside

from saber import Cube, Disc, Line, RectangularPrism, Square, Turn


def chain(seed, at_once):
    r = random.Random(seed)
    flat = seed % 3 == 0
    number = lambda low, high: round(r.uniform(low, high), 1)

    def piece():
        x, y = number(4, 12), number(4, 12)
        out = Square(x) * Line((y, 0)) if flat else r.choice([Cube(x), RectangularPrism(x, y, 5), Disc(x / 2) * Line(z=y)])
        out = out * (number(-9, 9), number(-9, 9)) if flat else out * tuple(number(-9, 9) for _ in range(3))
        return out if r.random() < .8 else out - piece()

    shape = first = Square(30) if flat else Cube(30)
    kept = [first]  # steps that something else starts from too
    for _ in range(r.randint(2, 14)):
        what = r.random()
        if what < .4:
            shape = shape - piece()
        elif what < .6:
            shape = shape + piece()
        elif what < .7:
            shape = piece() + shape
        elif what < .75:
            shape = shape & (Square(28) if flat else Cube(28))
        elif what < .85:
            shape = shape * (number(-3, 3), number(-3, 3))
        elif what < .95:
            shape = shape @ (Turn(z=number(0, 90)) if flat or r.random() < .5 else Turn(90, 0, 90))
        else:
            shape = shape + kept[-1] * (5, 5)
        if r.random() < .2:
            kept.append(shape)
        if at_once and shape.later:
            shape.volume
        for one in shape.flats if at_once else ():
            one.outline.area()
    return shape


def size(shape):
    return sum(flat.outline.area() for flat in shape.flats) or shape.volume


def run(count=300):
    bad = 0
    for seed in range(count):
        late, at_once = chain(seed, False), chain(seed, True)
        off = size(late - at_once) + size(at_once - late)
        bodies = [len(shape.solid.decompose()) if shape.later else 1 for shape in (late, at_once)]
        if off > 1e-2 or bodies[0] != bodies[1]:
            bad += 1
            print(f'  chain {seed}: {off:.4f} mm3 or mm2 differ, {bodies} bodies')
    print(f'order: {count}, {bad} bad')
    return bad
