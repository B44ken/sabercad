from saber import *


def Bolt(d=4, pitch=0.7, length=16):
    """A metric bolt, standing on its hexagonal head. The length is without the head."""
    head = 0.7 * d
    thread = Thread(d=d, pitch=pitch, length=length + 1) * (0, 0, head - 1)

    # a 45 degree cone makes the end pointed, so that it finds its way into the nut, and another one takes the corners off the head
    top = head + length
    wide = 0.6 * d  # wider than the thread
    tip = d / 2 - 0.54 * pitch  # as narrow as between its turns
    point = hull(Disc(r=wide), Disc(r=wide) * (0, 0, top - wide + tip), Disc(r=tip) * (0, 0, top))
    hexagon = RegularPolygon(6, flats=1.75 * d) * Line(z=head)
    bevel = hull(Disc(d=1.7 * d), Disc(d=2.1 * d) * (0, 0, 0.12 * d), Disc(d=2.1 * d) * (0, 0, head))

    return (hexagon & bevel) + (thread & point)


export(Bolt(d=4, pitch=0.7))
