from saber import *


def Bolt(d=4, pitch=0.7, length=16):
    """A metric bolt, standing on its hexagonal head. The length is without the head."""
    head = 0.7 * d
    thread = Thread(d=d, pitch=pitch, length=length + 1) * (0, 0, head - 1)

    # a 45 degree cone makes the end pointed, so that it finds its way into the nut, and another one takes the corners off the head
    top = head + length
    tip = d / 2 - 0.54 * pitch  # as narrow as between its turns
    hexagon = RegularPolygon(6, flats=1.75 * d) * Line(z=head)

    return (hexagon & Cylinder(h=head, d=1.7 * d, d2=4 * d)) + (thread & Cylinder(h=top, r=tip + top, r2=tip))


export(Bolt(d=4, pitch=0.7))
