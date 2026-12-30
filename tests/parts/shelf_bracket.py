# An angle bracket for a shelf with gusset and screw holes
from saber import *

wall   = param("Wall leg height", 80, 50, 150)
shelf  = param("Shelf leg length", 100, 50, 200)
width  = param("Width", 30, 24, 50)
t      = param("Plate thickness", 5, 4, 8, 0.5)
web    = param("Gusset thickness", 5, 3, 8, 0.5)
hole   = param("Screw hole diameter", 4.5, 3, 6, 0.1)
head   = param("Screw head diameter", 9, 6, 12, 0.5)

# Side profile, lying flat on the bed:
# the wall is along the y axis, the shelf leg along the x axis
legs = Polygon((0, 0), (shelf, 0), (shelf, t), (t, t), (t, wall), (0, wall))
gusset = Polygon((0, 0), (shelf, 0), (shelf, t), (t, wall), (0, wall))

# The gusset runs along the bottom edge, so no supports are needed
body = legs * Line((0, 0, width)) + gusset * Line((0, 0, web))

# 90° countersunk hole, head face at z = 0, screw pointing down
sink = (head - hole) / 2
screw = (Cylinder(h=sink, d=hole, d2=head) * (0, 0, -sink)
         + Cylinder(h=1, d=head)                       # clears the face
         + Disc(d=hole) * Line((0, 0, -(t + 1))))      # goes through

z = web + (width - web) / 2    # centred in the space beside the gusset

wall_holes = screw @ Facing((1, 0, 0)) * [(t, t + 14, z), (t, wall - 12, z)]
shelf_holes = screw @ Facing((0, 1, 0)) * [(t + 14, t, z), (shelf - 12, t, z)]

dim("Wall leg", (0, 0, width), (0, wall, width))
dim("Shelf leg", (0, 0, width), (shelf, 0, width))
dim("Width", "z")

export(soften(body, 1) - wall_holes - shelf_holes, title="Shelf bracket")
