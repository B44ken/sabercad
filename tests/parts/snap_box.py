# A box 70 x 50 x 30 mm with a separate lid that snaps on
from saber import *

wall = 2
floor = 2
plate = 3                                   # lid thickness
body_h = 30 - plate
gap = param("Lid clearance", 0.2, 0.1, 0.4, 0.05)
snap = param("Snap strength", 0.4, 0.2, 0.6, 0.05)   # bump overlap with the wall

outline = soften(Rectangle(70, 50), 5)
up = lambda h: Line((0, 0, h))

# box
body = outline * up(body_h) - shrink(outline, wall) * up(body_h) * (0, 0, floor)

# lid lip
lip_out = shrink(outline, wall + gap)
lip_t = 1.4
lip_h = 6
lip = (lip_out - shrink(lip_out, lip_t)) * up(lip_h) * (0, 0, plate)

# snap positions
inner_y = 25 - wall
bump_r = 1
bump_y = inner_y + snap - bump_r
snap_depth = 3.5                            # below the underside of the lid

# grooves in the long walls
groove = Line((-12, 0, 0), (12, 0, 0)) * Sphere(r=1.1)
body -= groove * [(0, y, body_h - snap_depth) for y in (-bump_y - 0.1, bump_y + 0.1)]

# fingernail notch under the lid
body -= RectangularPrism(2, 14, 3) * (35, 0, body_h)

# slits turn the long sides of the lip into springy tongues
slit = RectangularPrism(1, 8, lip_h)
lip -= slit * [(x, y, plate + lip_h / 2) for x in (-13.5, 13.5) for y in (-22, 22)]

bump = Line((-11.5, 0, 0), (11.5, 0, 0)) * Sphere(r=bump_r)
lid = outline * up(plate) + lip + bump * [(0, y, plate + snap_depth) for y in (-bump_y, bump_y)]

dim("Length", (-35, -25, 0), (35, -25, 0))
dim("Width", (35, -25, 0), (35, 25, 0))
dim("Box height", (-35, -25, 0), (-35, -25, body_h))

submit(body, lid * (0, 60, 0), title="Snap-lid box")
