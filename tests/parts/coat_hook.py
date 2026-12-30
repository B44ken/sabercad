# A wall hook for a coat with two countersunk screw holes
from saber import *

width = param("Width", 20, 14, 40)
height = param("Plate height", 92, 80, 130)
opening = param("Hook opening", 22, 15, 40)
screw = param("Screw hole", 4.5, 3, 6, 0.5)
head = param("Screw head", 9, 6, 12, 0.5)

plate_t = 6   # back plate thickness
arm = 10      # hook thickness

# side profile: x = out from the wall, y = up
r = (opening + arm) / 2
cy = r + arm / 2          # hook bottom lands level with the plate bottom
cx = arm / 2 + r
end = (cx + r, cy)
tip = (cx + r + 3, cy + 14)

plate = soften(Polygon((0, 0), (plate_t, 0), (plate_t, height), (0, height)), 2.5)
path = Arc(center=(cx, cy), r=r, start=180, end=360) + Line(end, tip)
profile = plate + path * Disc(d=arm)

# extruded sideways, so the layers run along the hook and it won't snap between them
body = soften(profile * Line((0, 0, width)), 1.5)

# countersunk hole (90 degrees), built along z with the plate's front face at z = 0
sink = (head - screw) / 2
hole = (Disc(d=screw) * Line((0, 0, -plate_t - 1), (0, 0, 0))
        + hull(Disc(d=screw) * (0, 0, -sink), Disc(d=head))
        + Disc(d=head) * Line((0, 0, 1)))

holes = hole @ Facing((1, 0, 0)) * [(plate_t, height - 12, width / 2),
                                    (plate_t, height - 40, width / 2)]

dim("Height", "y")
dim("Depth", "x")
dim("Width", "z")

export(body - holes, title="Coat hook")
