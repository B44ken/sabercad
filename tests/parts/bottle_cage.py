# A bicycle bottle cage
from saber import *

bottle = param("Bottle diameter", 73, 60, 80, 0.5)
opening = param("Opening angle", 120, 100, 140, 5)   # smaller grips harder
wall = param("Wall", 3.5, 2.5, 5, 0.5)

H = 130                  # height of the cage
floor = 4
bolts = 64               # spacing of the frame's bosses
r = bottle / 2
R = r + wall
a = opening / 2          # measured each side of +y, the front

# footprint: a C around the bottle, open to the front
gap = Polygon((0, 0), (3*R, 0) @ Turn(z=90 - a), (3*R, 0) @ Turn(z=90 + a))
c = Disc(r=R) - Disc(r=r) - gap
tip = (r + wall/2, 0)
tips = Disc(d=wall + 1.5) * [tip @ Turn(z=90 - a), tip @ Turn(z=90 + a)]

# flat back that sits against the frame tube
back = Rectangle(22, 12) * (0, -(r + 3)) - Disc(r=r)

# ledge the bottle stands on
ledge = Disc(r=R) - Disc(r=r - 12) - gap

body = (c + tips + back) * Line((0, 0, H)) + ledge * Line((0, 0, floor))

# side windows, pointed top and bottom so they print without support
hexagon = Polygon((0, 20), (16, 36), (16, H - 36), (0, H - 20), (-16, H - 36), (-16, 36))
window = hexagon @ Turn(x=90) * Line((0, R + 5, 0))
body = body - window @ Turn(z=120) - window @ Turn(z=-120)

body = soften(body, 1)

# M5 bolts: slotted 6 mm up and down, heads sunk below the bottle
slot = Line((0, 0, -3), (0, 0, 3))
hole = slot * Disc(d=5.6) @ Turn(x=90)
head = slot * Disc(d=10.5) @ Turn(x=90)
for z in (H/2 - bolts/2, H/2 + bolts/2):
    body -= slot * Sphere(d=5.6) * Line((0, -(r + 12), 0), (0, -r + 5, 0)) * (0, 0, z)
    body -= slot * Sphere(d=10.5) * Line((0, -(r + 5) + 5.25, 0), (0, -r + 8, 0)) * (0, 0, z)

dim("Bolt spacing", (0, -(r + 9), H/2 - bolts/2), (0, -(r + 9), H/2 + bolts/2))
dim("Height", "z")
dim("Width", "x")

export(body @ Scale(.14), title="Bottle cage")
