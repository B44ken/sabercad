# A round jar 60 mm wide with a screw thread, and a separate lid that screws onto it
from saber import *

H = param("Jar height to the shoulder", 60, 25, 120)
gap = param("Thread clearance", 0.35, 0.2, 0.6, 0.05)

R = 30          # jar and lid radius
wall = 2.4
floor = 3
neck = 25.5     # neck radius under the thread
neck_h = 12
bore = neck - wall
depth = 1.5     # thread depth
pitch = 4
top = 3         # thickness of the lid's top
lid_h = top + neck_h


def helix(r, z, turns):
    """A right-handed helix, 36 points per turn."""
    return Line(*[(r, 0, z + pitch * i / 36) @ Turn(z=10 * i)
                  for i in range(int(turns * 36) + 1)])


# Thread cross-section with 45 degree flanks, so it prints without support
tooth = hull(Disc(r=depth), (0, 0, depth), (0, 0, -depth))

# ---- jar
outside = soften(Disc(r=R) * Line((0, 0, H)), 1.5) + Disc(r=neck) * Line((0, 0, neck_h)) * (0, 0, H)

# 45 degree slope under the shoulder
inside = (hull(Disc(r=R - wall) * (0, 0, floor),
               Disc(r=R - wall) * (0, 0, H - 6),
               Disc(r=bore) * (0, 0, H - 1.5))
          + Disc(r=bore) * Line((0, 0, neck_h + 2)) * (0, 0, H - 1.5))

jar = outside + helix(neck, H + 3.5, 1.5) * tooth - inside

# ---- lid, printed with its top on the bed
lid_r = neck + depth + gap   # inside radius of the skirt

shell = soften(Disc(r=R) * Line((0, 0, lid_h)), 1)
grooves = Disc(r=1) * Ring(36, r=R + 0.4) * Line((0, 0, lid_h))
hollow = Disc(r=lid_r) * Line((0, 0, neck_h + 1)) * (0, 0, top)

lid = shell - grooves - hollow + helix(lid_r, top + 2.5, 1.5) * tooth

dim("Width", (-R, 0, 0), (R, 0, 0))
dim("Jar height", (-R, 0, 0), (-R, 0, H + neck_h))

submit(jar, lid * (R * 2 + 8, 0, 0), title="Screw-top jar")
