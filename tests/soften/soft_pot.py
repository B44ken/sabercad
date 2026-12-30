"""a small plant pot with a saucer: every edge gets round, on all six ribs too"""
from saber import *

top_d  = param("Pot top diameter", 120, 70, 200, 5)
height = param("Pot height", 105, 60, 180, 5)
hole_d = param("Drain hole diameter", 8, 4, 12, 1)

wall  = 2.4
floor = 3

rt = top_d / 2          # pot radius at the top
rb = rt * 0.75          # pot radius at the bottom
slope = (rt - rb) / height

def outer(z):
    return rb + slope * z

# ---- pot ----
body = revolve(Polygon((0, 0), (rb, 0), (rt, height), (0, height)))

# rim, sloped underneath so it prints without supports
rim = revolve(Polygon(
    (outer(height - 11) - 1, height - 11),
    (rt + 2, height - 7),
    (rt + 2, height),
    (rt - 1, height),
))

cavity = revolve(Polygon(
    (0, floor),
    (outer(floor) - wall, floor),
    (outer(height + 1) - wall, height + 1),
    (0, height + 1),
))

drill = Disc(d=hole_d) * Line((0, 0, floor + 2)) * (0, 0, -1)
holes = drill * (0, 0, 0) + drill * Ring(6, r=rb * 0.55)

pot = body + rim - cavity - holes

# ---- saucer ----
s_floor  = 2.4
s_height = 15
rs = rb + 4             # inner radius, leaves room around the pot

dish = revolve(Polygon(
    (0, 0),
    (rs + wall, 0),
    (rs + wall + 3, s_height),
    (rs + 3, s_height),
    (rs, s_floor),
    (0, s_floor),
))

# ribs hold the pot above the drained water
rib = Rectangle(rb * 0.5, 4) * (rb * 0.6, 0) * Line((0, 0, 3)) * (0, 0, s_floor)
for i in range(6):
    dish = dish + rib @ Turn(z=30 + 60 * i)

# place the saucer beside the pot
saucer = dish * (rt + 2 + rs + wall + 3 + 10, 0, 0)

dim("Top diameter", (-rt, 0, height), (rt, 0, height))
dim("Height", "z")

export(soften(pot @ Scale(.2), 0.16), soften(saucer @ Scale(.2), 0.16), title="Plant pot and saucer")
