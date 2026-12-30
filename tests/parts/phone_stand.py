# A phone stand at 65 degrees with a cable hole
from math import sin, cos, radians
from saber import *

width = param("Stand width", 75, 60, 110)
T = param("Phone thickness with case", 12, 8, 16, 0.5)
hole = param("Cable hole width", 14, 10, 22)

angle = radians(65)
h = 30  # height of the phone's bottom back corner, leaves room for the plug


def at(s, k, base=(0, h)):
    """From base: s up along the phone's back, k backwards, away from the phone."""
    return (base[0] + s * cos(angle) + k * sin(angle),
            base[1] + s * sin(angle) - k * cos(angle))


P = at(0, 0)          # bottom back corner of the phone
F = at(0, -T)         # bottom front corner
C = at(0, -T / 2)     # middle of the charging port
front = F[0] - 7
back = 70

side = Polygon([
    (front, 0), (back, 0), (back, 6),
    at(85, 6), at(85, 0),   # backrest
    P, F,                   # seat
    at(8, -T), at(8, -T - 4),  # front lip
    (front, 14),
])

# plug opening through the seat, down to the table
plug = Polygon([
    at(3, -4, C), at(3, 4, C), at(-6, 4, C),
    (C[0] + 6, 12), (C[0] + 6, -1), (C[0] - 6, -1), (C[0] - 6, 12),
    at(-6, -4, C),
])

# cable groove in the underside, out the back
groove = Polygon([(C[0], -1), (back + 2, -1), (back + 2, 8), (C[0], 8)])

# stand the side view up: depth becomes y, height becomes z, extrusion becomes x
upright = Matrix([(0, 1, 0), (0, 0, 1), (1, 0, 0)])


def extrude(flat, w):
    return (flat * Line((0, 0, w))) @ upright * (-w / 2, 0, 0)


stand = extrude(side, width) - extrude(plug + groove, hole)

dim("Width", "x")
dim("Depth", "y")
dim("Height", "z")

export(soften(stand, 1), title="Phone stand, 65°")
