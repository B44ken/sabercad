"""a helical gear"""
from math import *

from saber import *

teeth, module, width, helix, bore = 20, 2, 15, 20, 8
slope = radians(20)  # pressure angle

pitch = teeth * module / 2
tip, root = pitch + module, pitch - 1.25 * module
base = pitch * cos(slope)


def half(i):
    """one side of a tooth, from the base circle to the tip: an involute"""
    t = i * sqrt((tip / base) ** 2 - 1)
    a = pi / 2 / teeth + tan(slope) - slope - t
    return base * (cos(a) - t * sin(a)), base * (sin(a) + t * cos(a))


tooth = hull((0, 0), Curve(half) @ [I, Mirror.Y])
flat = Disc(r=root) + tooth @ [Turn(z=360 * k / teeth) for k in range(teeth)] - Disc(d=bore)
gear = twist(flat * Line(z=width), degrees(width * tan(radians(helix)) / pitch))

export(soften(gear, 0.5))
