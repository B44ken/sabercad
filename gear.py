"""a helical gear"""
from functools import reduce
from math import *
from operator import add

from saber import *

teeth, module, width, helix, bore = 20, 2, 15, 20, 8

pitch = teeth * module / 2
tip, root = pitch + module, pitch - 1.25 * module
base = pitch * cos(radians(20))                    # 20 degree pressure angle


def half_angle(r):
    """from the middle of a tooth to its side, at the distance r: an involute"""
    inv = lambda q: tan(acos(min(1, base / q))) - acos(min(1, base / q))
    return pi / 2 / teeth + inv(pitch) - inv(r)


def turned(shape, a):
    return shape.apply([[cos(a), -sin(a), 0], [sin(a), cos(a), 0], [0, 0, 1]])


def across(r):
    """a line from one side of the tooth to the other"""
    x, y = r * cos(half_angle(r)), r * sin(half_angle(r))
    return Line((x, -y, 0), (x, y, 0))


rows = ceil((tip - root) / 0.15)
tooth = reduce(add, (across(root + (tip - root) * i / rows) for i in range(rows + 1)))

# slanted a bit further round at each step up, which is where the helix comes from
steps = 6
rise = width / steps
round_ = rise * tan(radians(helix))                # mm along the pitch circle
wedge = tooth * Line((0, -round_ / 2, 0), (0, round_ / 2, rise))
one = reduce(add, (turned(wedge, (i + 0.5) * round_ / pitch) * (0, 0, i * rise) for i in range(steps)))

body = (Disc(r=root + 0.3) - Disc(r=bore / 2)) * Line((0, 0, width))
gear = body + reduce(add, (turned(one, 2 * pi * k / teeth) for k in range(teeth)))

submit(gear, soften=0.5, h=0.25, file="out-gear.stl")
