"""a solid with dents * a line. only the faces that look along the line are swept (engine/src/change/push.rs)"""
from saber import *


def box(x, y, z, low=(0, 0, 0)):
    return RectangularPrism(x, y, z) * (x / 2, y / 2, z / 2) * tuple(low)


def checked(part, volume):
    assert abs(part.volume - volume) < 1e-2, f'{part.volume} instead of {volume}'
    return part


# a plate with six square holes, 3 thick
plate = box(20, 14, 3)
for x in range(3):
    for y in range(2):
        plate = plate - box(3, 3, 9, (3 + 6 * x, 3 + 5 * y, -3))
# a cup: 10 wide and high, the floor 2, the walls 1
cup = box(10, 10, 10) - box(8, 8, 10, (1, 1, 2))
# a round one with a handle
mug = Disc(r=5) * Line(z=1) + (Disc(r=5) - Disc(r=4)) * Line(z=10) + box(4, 2, 2, (4.5, -1, 2)) + box(4, 2, 2, (4.5, -1, 6)) + box(1.5, 2, 6, (7.5, -1, 2))
# dented every way, and turned so that no face is square to an axis
dented = (box(9, 9, 9) - box(5, 5, 12, (2, 2, -1)) - box(12, 4, 4, (-1, 3, 3)) + box(3, 3, 6, (8, 8, 6))) @ Turn(17, 29, 41)

parts = [
    checked(plate * Line(z=2), (20 * 14 - 6 * 9) * 5),  # the holes go on
    checked(plate * Line(x=1), (21 * 14 - 6 * 2 * 3) * 3),  # they get narrower
    checked(plate * Line(x=4), 24 * 14 * 3),  # and close
    checked(cup * Line(z=3), 100 * 13 - 64 * 8),  # the floor gets 3 thicker
    checked(cup * Line(x=2), 120 * 10 - 6 * 8 * 8),
    plate * Line((3, 2, 2)),
    mug * Line(z=2),
    mug * Line((2, 1.5, 3)),
    dented * Line((3, 2, 2)),
    dented * Line((0, 0, 0), (4, 0, 0), (4, 4, 0)),
    checked(cup * Line((20, 0, 0)) - cup, 30 * 10 * 10 - (100 * 10 - 64 * 8)),
]
export(part * (32 * (i % 4), 32 * (i // 4), 0) for i, part in enumerate(parts))
