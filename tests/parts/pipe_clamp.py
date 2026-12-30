# A pipe clamp for a 25 mm pipe with two M4 screws
from saber import *

pipe = param("Pipe diameter", 25, 10, 60, 0.5)
width = param("Clamp width", 16, 10, 40)
wall = param("Thickness", 4, 3, 8, 0.5)
screw = param("Screw hole", 4.5, 4.2, 5, 0.1)
squeeze = param("Squeeze", 0.5, 0, 1.5, 0.1)

ri = pipe / 2 + 0.1           # inside radius
ro = ri + wall                # outside radius
cy = pipe / 2 - squeeze       # pipe center above the mounting face
hole_x = ro + 5               # leaves room for an M4 washer
length = 2 * (hole_x + 7)

# Side profile: the mounting face is y = 0, the pipe runs along z
arch = Disc(r=ro) * (0, cy) + Rectangle(2 * ro, cy) * (0, cy / 2)
flanges = Rectangle(length, wall) * (0, wall / 2)
inside = Disc(r=ri) * (0, cy) + Rectangle(2 * ri, cy) * (0, cy / 2)
above = Rectangle(length, cy + ro) * (0, (cy + ro) / 2)

profile = ((arch + flanges) & above) - inside
body = profile * Line((0, 0, width))

# Screw holes run along y
hole = Disc(d=screw) * Line((0, 0, wall + 2)) @ Facing((0, 1, 0))
holes = hole * [(-hole_x, -1, width / 2), (hole_x, -1, width / 2)]

dim("Length", "x")
dim("Height", "y")
dim("Width", "z")
dim("Screw spacing", (-hole_x, wall, width / 2), (hole_x, wall, width / 2))

export(soften(body, 1) - holes, title="25 mm pipe clamp")
