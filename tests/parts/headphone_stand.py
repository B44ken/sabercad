# A headphone stand
from saber import *
from math import sqrt

height = param("Height under headband", 240, 200, 290, 5)
width = param("Saddle width", 90, 70, 110, 5)
band = param("Headband room", 50, 30, 70, 2)
base_x = param("Base width", 140, 110, 180, 5)
base_y = param("Base depth", 120, 90, 160, 5)

base_h = 12
lip, lip_h = 4, 6
post_x, post_y = 30, 20
curve_r = 90                        # curve of the top, roughly that of a headband

half = width / 2
rise = half - post_x / 2            # 45 degree underside, so no supports
end = rise + 4                      # top of the saddle at its tips
crest = end + curve_r - sqrt(curve_r**2 - half**2)
z0 = height - crest                 # where the post ends and the saddle starts
depth = band + 2 * lip

# base
base = soften(Rectangle(base_x, base_y), 25) * Line((0, 0, base_h))

# post, with a wider foot
section = soften(Rectangle(post_x, post_y), 6)
post = section * Line((0, 0, z0))
foot = hull(soften(Rectangle(post_x + 24, post_y + 24), 14) * (0, 0, base_h),
            section * (0, 0, base_h + 18))

# saddle: seen from the front, extruded front to back
def profile(lift):
    top = []
    for i in range(25):
        x = half - width * i / 24
        z = end + sqrt(curve_r**2 - x**2) - sqrt(curve_r**2 - half**2)
        top.append((x, z + lift))
    return Polygon([(-half, rise), (half, rise)] + top)

def slab(lift, thick, y):
    return profile(lift) @ Turn(x=90) * Line((0, thick, 0)) * (0, y, z0)

saddle = hull(section * (0, 0, z0), slab(0, depth, -depth / 2))
lips = slab(lip_h, lip, -depth / 2) + slab(lip_h, lip, depth / 2 - lip)

dim("Height under headband", (0, 0, 0), (0, 0, height))
dim("Base width", "x")
dim("Headband room", (0, -band / 2, height + lip_h), (0, band / 2, height + lip_h))

export(soften(base + foot + post + saddle + lips, 1.5), title="Headphone stand")
