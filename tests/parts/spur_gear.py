# A spur gear with 20 teeth, module 2, 8 mm thick, with a 6 mm bore and a keyway
from math import acos, cos, sin, tan, pi, radians
from saber import *

teeth     = int(param("Teeth", 20, 12, 60))
module    = param("Module", 2, 1.5, 4, 0.5)
thickness = param("Thickness", 8, 3, 30)
bore      = param("Bore", 6, 4, 8, 0.5)
key_w     = param("Keyway width", 2, 1, 3, 0.5)
key_d     = param("Keyway depth", 1, 0.5, 1.5, 0.1)
fit       = param("Bore clearance", 0.2, 0, 0.6, 0.05)
backlash  = param("Backlash", 0.15, 0, 0.5, 0.05)

pressure = radians(20)
rp = module * teeth / 2          # pitch radius
rb = rp * cos(pressure)          # base radius
ra = rp + module                 # tip radius
rf = rp - 1.25 * module          # root radius

def inv(a):
    return tan(a) - a

def half_angle(r):               # half the tooth thickness at radius r, as an angle
    return pi / (2 * teeth) - backlash / (2 * rp) + inv(pressure) - inv(acos(min(1, rb / r)))

def polar(r, a):
    return (r * cos(a), r * sin(a))

r0 = max(rb, rf)
flank = [r0 + (ra - r0) * (i / 10) ** 1.5 for i in range(11)]
if rf < rb:
    flank = [rf] + flank         # straight part below the base circle

points = []
for k in range(teeth):
    c = 2 * pi * k / teeth
    points += [polar(r, c - half_angle(r)) for r in flank]
    points += [polar(ra, c)]
    points += [polar(r, c + half_angle(r)) for r in reversed(flank)]
    points += [polar(rf, c + pi / teeth)]   # middle of the gap

body = Polygon(points) * Line((0, 0, thickness))

# bore and keyway, cut after softening so they stay sharp
r_bore = (bore + fit) / 2
top = r_bore + key_d
hole = Disc(r=r_bore) + Rectangle(key_w + fit / 2, top) * (0, top / 2)
hole = hole * Line((0, 0, thickness))

dim("Outside diameter", (-ra, 0, thickness), (ra, 0, thickness))
dim("Thickness", "z")
dim("Bore", (-r_bore, 0, thickness), (r_bore, 0, thickness))

submit(soften(body, 0.4) - hole, title="Spur gear")
