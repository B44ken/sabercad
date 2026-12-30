"""a helical gear"""
import math

from saber import *

teeth, module, width, helix, bore = 20, 2, 15, 20, 8

pitch = teeth * module / 2
tip, root = pitch + module, pitch - 1.25 * module
base = pitch * math.cos(math.radians(20))                    # 20 degree pressure angle


def half_angle(r):
    """from the middle of a tooth to its side, at the distance r: an involute"""
    inv = lambda q: math.tan(math.acos(min(1, base / q))) - math.acos(min(1, base / q))
    return math.pi / 2 / teeth + inv(pitch) - inv(r)


def side(r):
    return r * math.cos(half_angle(r)), r * math.sin(half_angle(r))


radii = [root + (tip - root) * i / 12 for i in range(13)]
left = [side(r) for r in radii]
right = [(x, -y) for x, y in left]
tooth = Polygon(right + left[::-1])

ring = Disc(r=root + 0.3) - Disc(r=bore / 2)
flat = ring + sum(tooth @ Turn(z=360 * k / teeth) for k in range(teeth))

turn = math.degrees(width * math.tan(math.radians(helix)) / pitch)
gear = twist(flat * Line(z=width), turn)

submit(gear, soften=0.5)
