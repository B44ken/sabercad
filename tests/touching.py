"""solids that touch or are flush, straight and turned: a boolean has to leave one body with the right surface. From kai3's 9000 cases"""
import random

from manifold3d import Manifold, OpType

from saber.core.join import join


def box(x, y, z, low=(0, 0, 0)):
    return Manifold.cube((x, y, z)).translate(low)


def case(seed):
    r = random.Random(seed)
    a, b, c = [round(r.uniform(8, 30), 1) for _ in range(3)]
    turn = r.choice([(0, 0, 0), (90, 0, 0), (0, 180, 45), (30, 45, 60), [r.uniform(0, 360) for _ in range(3)]])
    move = [round(r.uniform(-90, 90), 1) for _ in range(3)]
    base, small = box(a, b, c), (a / 2, b / 2, c)
    outside = 2 * (a * b + a * c + b * c)
    kinds = {
        'notch': (box(*small, (a / 4, b / 4, 0)), OpType.Subtract, outside - a * b / 2 + (a + b) * c),
        'corner notch': (box(*small), OpType.Subtract, outside - a * b / 2),
        'box on box': (box(a, b, c, (0, 0, c)), OpType.Add, outside + 2 * (a + b) * c),
        'box on a face': (box(*small, (a / 4, b / 4, c)), OpType.Add, outside + (a + b) * c),
        'box at a side': (box(*small, (a, b / 4, 0)), OpType.Add, outside + a * b / 2 + a * c)}
    kind = list(kinds)[seed % 5]
    other, how, surface = kinds[kind]
    out = join([solid.rotate(turn).translate(move) for solid in (base, other)], how)
    if len(out.decompose()) != 1 or abs(out.surface_area() - surface) > 1e-2:
        return f'{kind}, turned by {turn}: {len(out.decompose())} bodies, surface {out.surface_area():.3f} instead of {surface:.3f}'


def run(count=600):
    wrong = [message for message in map(case, range(count)) if message]
    for message in wrong[:5]:
        print(' ', message)
    print(f'touching: {count}, {len(wrong)} bad')
    return len(wrong)
