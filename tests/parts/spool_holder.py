# A wall mounted spool holder with an arm that curves up at the end and a triangular brace
from saber import *

spool_width = param("Spool width", 70, 40, 100)
bore = param("Spool hole diameter", 52, 45, 60)
width = param("Holder thickness", 20, 14, 30)
brace = param("Brace size", 60, 40, 80)

arm = 12      # arm height
plate = 6     # wall plate thickness
bend = 11     # radius of the upward curve
tip = 4       # straight part after the curve

# gap between plate and spool, so the brace clears the spool hole
standoff = max(3, brace + arm/2 + 8 - bore)
reach = standoff + spool_width + 3
end = plate + reach

top = arm/2 + 22
bottom = -brace - 24

# side view: x = out from the wall, y = up
wall = Rectangle(plate, top - bottom) * (plate/2, (top + bottom)/2)

hook = (Line((plate/2, 0), (end, 0))
        + Arc(center=(end, bend), r=bend, start=-90, end=0)
        + Line((end + bend, bend), (end + bend, bend + tip)))

strut = Line((plate, -brace), (plate + brace, 0))

profile = wall + hook * Disc(d=arm) + strut * Disc(d=8)
body = soften(profile * Line((0, 0, width)), 1.2)

# countersunk screw hole, head on the +z side, then turned to face out from the wall
screw = (Disc(d=4.5) * Line((0, 0, -plate - 1), (0, 0, 0))
         + hull(Disc(d=4.5) * (0, 0, -2.5), Disc(d=9.5))
         + Disc(d=9.5) * Line((0, 0, 1))) @ Facing((1, 0, 0))

holes = screw * [(plate, arm/2 + 12, width/2), (plate, -brace - 14, width/2)]

dim("Arm reach", (plate, arm/2, width), (end, arm/2, width))
dim("Height", "y")

submit(body - holes, title="Wall spool holder")
