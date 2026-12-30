# A coffee mug with a thick, comfortable handle
from saber import *

diameter = param("Mug diameter", 86, 70, 100)
height = param("Mug height", 95, 75, 120)
grip = param("Handle thickness", 15, 12, 18)

wall = 3.5
floor = 5
R = diameter / 2
inner = R - wall

body = Disc(r=R) * Line((0, 0, height))
cavity = Disc(r=inner) * Line(start=(0, 0, floor), end=(0, 0, height + 10))

# handle path: x = distance from the mug's axis, y = height (stood upright by Turn)
path = Spline(
    (R - 2, height - 17),
    (R + 17, height - 14),
    (R + 33, height - 26),
    (R + 37, height * 0.52),
    (R + 29, height * 0.33),
    (R + 14, 21),
    (R - 2, 18),
) @ Turn(x=90)

# oval cross-section, wider side to side so it doesn't dig into your fingers
handle = path * (Sphere(d=grip) @ Scale(1, 1.35, 1))

# cutting the cavity last keeps the handle ends out of the inside
mug = body + handle - cavity

dim("Height", "z")
dim("Inside diameter", (-inner, 0, height), (inner, 0, height))
dim("Finger room", (R, 0, height * 0.52), (R + 37 - grip / 2, 0, height * 0.52))

export(soften(mug @ Scale(.25), 0.4), title="Comfort-grip coffee mug")
