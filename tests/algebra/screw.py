"""Thread: as much in it as its profile says, and a screw turns in its nut"""
from math import pi

from saber import *


def profile(r, pitch):
    """the area of a cut square to the axis: 1/8 crest, 1/4 root and two flanks of 5/16"""
    root = r - 5 / 16 * 3 ** .5 * pitch
    return pi * (r * r / 8 + root * root / 4 + 5 / 8 * (r * r + r * root + root * root) / 3)


# the last ones: shorter than a crest, thinner than its sides are fine, and made larger afterwards
threads = [Thread(d=10, pitch=1.5, length=20), Thread(4, pitch=0.7, length=9.3), Thread(diameter=30, pitch=3.5, length=7),
           Thread(r=6, pitch=2, length=0.2), Thread(d=1, pitch=0.25, length=2), Thread(d=2, pitch=0.5, length=3) @ Scale(5)]
sizes = [(5, 1.5, 20), (4, 0.7, 9.3), (15, 3.5, 7), (6, 2, 0.2), (0.5, 0.25, 2), (5, 2.5, 15)]
for thread, (r, pitch, length) in zip(threads, sizes):
    missing = profile(r, pitch) * length - thread.volume
    assert 0 < missing < 0.02 * 2 * pi * r * length, (r, pitch, length, missing)  # its sides are at most 0.02 mm too deep
    assert abs(thread.min[2]) < 1e-9 and abs(thread.max[2] - length) < 1e-9

screw = Thread(d=10, pitch=1.5, length=20)
nut = RegularPolygon(6, flats=16) * Line(z=8) - Thread(d=10.4, pitch=1.5, length=8)
for angle in range(0, 361, 24):
    assert (screw @ Turn(z=angle) * (0, 0, 1.5 * angle / 360 - 6) & nut).volume == 0, angle
assert (screw * (0, 0, 0.75 - 6) & nut).volume > 40  # half a pitch higher it doesn't fit

parts = [*threads, nut, Cube(20) * (0, 0, -10) + screw]
export(part * (40 * (i % 4), 40 * (i // 4), 0) for i, part in enumerate(parts))
