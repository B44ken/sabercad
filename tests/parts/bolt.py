from math import cos, radians, sin
from saber import *


def Bolt(d=4, pitch=0.7, length=16):
    """A metric bolt, standing on its hexagonal head. The length is without the head."""
    head = 0.7 * d
    depth = 0.613 * pitch

    def radius(turn):
        """of the thread, from one crest (0) round to the next (1): 1/8 crest, 5/16 down, 1/4 root, 5/16 up"""
        away = min(turn, 1 - turn)
        return d / 2 - depth * min(1, max(0, (away - 1 / 16) / (5 / 16)))

    # cut square to its axis a thread is a slightly lopsided disc, and twisting that makes the thread
    turns = [i / 48 for i in range(48)]
    slice = Polygon([(radius(t) * cos(radians(360 * t)), radius(t) * sin(radians(360 * t))) for t in turns])
    thread = twist(slice * Line(z=length + 1), 360 * (length + 1) / pitch) * (0, 0, head - 1)

    # a 45 degree cone makes the end pointed, so that it finds its way into the nut, and another one takes the corners off the head
    top = head + length
    wide = 0.6 * d  # wider than the thread
    point = hull(Disc(r=wide), Disc(r=wide) * (0, 0, top - depth - 0.1 * d), Disc(r=d / 2 - depth) * (0, 0, top))
    hexagon = RegularPolygon(6, flats=1.75 * d) * Line(z=head)
    bevel = hull(Disc(d=1.7 * d), Disc(d=2.1 * d) * (0, 0, 0.12 * d), Disc(d=2.1 * d) * (0, 0, head))

    return (hexagon & bevel) + (thread & point)


export(Bolt(d=3, pitch=1, length=2))
