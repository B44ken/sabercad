"""soften knows no up or down: a part that is turned over gives the same shape turned over, with the edges at z = 0 as round as
the ones at the top"""
from saber import *

over = Turn(x=180)
box = Cube(20) * (0, 0, 10)
cup = Disc(r=15) * Line(z=3) + (Disc(r=15) - Disc(r=12)) * Line(z=30)
mug = cup + Arc(start=(0, -5, -8), mid=(0, 9, 0), end=(0, -5, 8)) * Sphere(r=2) * [(0, 19, 16)]
tooth = Polygon((8, -2), (12, -1), (12, 1), (8, 2))
gear = twist((Disc(r=9) - Disc(r=3) + sum(tooth @ Turn(z=36 * k) for k in range(10))) * Line(z=10), 20)
plate = Square(24) * Line(z=4) + Square(10) * Line(z=12)


def same(part, by, inside=False):
    one, two = soften(part, by, inside) @ over, soften(part @ over, by, inside)
    apart = (one - two).volume + (two - one).volume
    assert apart < .02 * abs(part.volume - one.volume), f'{apart} mm3 differ when it is turned over'  # triangles of a round corner lie a little apart
    return one


# inside=True isn't in here for every part: where a radius doesn't fit, the order of the edges can still decide what gives way
parts = [same(part, by, inside) for inside in (False, True) for part, by in ((box, 2), (mug, 1), (gear, .5), (plate, 2))]
export(part * (36 * (i % 4), 44 * (i // 4), 0) for i, part in enumerate(parts))
