# An electronics box 80 x 50 x 25 mm with screw posts and a separate lid
from saber import *

width  = param("Width", 80, 50, 160)
depth  = param("Depth", 50, 35, 120)
height = param("Height with lid", 25, 15, 60)
wall   = param("Wall", 2, 1.2, 3, 0.2)
pilot  = param("Screw pilot hole", 2.5, 2, 3, 0.1)

lid_t = 3
base_h = height - lid_t
corner = 4
gap = 0.25  # lid fit, per side

posts = Grid(2, 2, width - 10, depth - 10)
up = lambda h: Line((0, 0, h))

# base
outline = soften(Rectangle(width, depth), corner)
inside = soften(Rectangle(width - 2*wall, depth - 2*wall), corner - wall)

base = soften(outline * up(base_h), 0.8) - inside * up(base_h) * (0, 0, wall)
base += Disc(d=7) * posts * up(base_h - wall) * (0, 0, wall)
base -= Disc(d=pilot) * posts * up(10) * (0, 0, base_h - 10)

# lid, printed with its outer face on the bed and the lip pointing up
lip_outline = soften(Rectangle(width - 2*wall - 2*gap, depth - 2*wall - 2*gap),
                     corner - wall - gap)
lip = (lip_outline - shrink(lip_outline, 1.2)) * up(2) * (0, 0, lid_t)
lip -= Disc(d=7.6) * posts * up(2) * (0, 0, lid_t)  # clear the posts

lid = soften(outline * up(lid_t), 0.8) + lip
lid -= Disc(d=3.4) * posts * up(lid_t)   # M3 clearance
lid -= Disc(d=6) * posts * up(1.8)       # counterbore for the screw heads

dim("Width", "x")
dim("Height without lid", (width/2, -depth/2, 0), (width/2, -depth/2, base_h))

submit(base, lid * (0, depth + 10, 0), title="Electronics box")
