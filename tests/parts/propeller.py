# A propeller with three twisted blades, 120 mm across, on a 5 mm shaft
from math import atan, cos, sin, pi, hypot
from saber import *

pitch = param("Pitch (advance per turn)", 80, 40, 120, 5)
bore = param("Bore diameter", 5.1, 4.8, 5.4, 0.05)

R = 60          # 120 mm across
hub_r = 10
hub_h = 12

# blade stations: radius, chord, thickness
stations = [
    (7,  12,   3.2),
    (12, 14,   3.0),
    (16, 15.5, 2.8),
    (20, 17,   2.6),
    (25, 17.7, 2.4),
    (30, 18,   2.3),
    (35, 18,   2.2),
    (40, 17.2, 2.0),
    (45, 16,   1.9),
    (50, 15,   1.7),
    (55, 13,   1.5),
    (61, 9,    1.4),   # just past the tip, trimmed to R below
]

def section(r, chord, thick):
    a = atan(pitch / (2 * pi * r))          # twist: steep at the root, flat at the tip
    low = hypot(chord / 2 * sin(a), thick / 2 * cos(a))
    z0 = low - 0.4                          # lower edge sits on the bed
    points = []
    for i in range(24):
        t = 2 * pi * i / 24
        u, v = chord / 2 * cos(t), thick / 2 * sin(t)
        points.append((r, u * cos(a) - v * sin(a), z0 + u * sin(a) + v * cos(a)))
    return points

blade = sum(hull(section(*p), section(*q)) for p, q in zip(stations, stations[1:]))

# trims the tips to 120 mm and the underside flat to the bed
blade = blade & Disc(r=R) * Line((0, 0, 30))

hub = Disc(r=hub_r) * Line((0, 0, hub_h))
prop = hub + sum(blade @ Turn(z=k * 120) for k in range(3))
prop = prop - Disc(d=bore) * Line((0, 0, -1), (0, 0, 30))

dim("Tip radius", (0, 0, 0), (R, 0, 0))
dim("Hub height", (0, 0, 0), (0, 0, hub_h))
dim("Bore", (-bore / 2, 0, hub_h), (bore / 2, 0, hub_h))

export(prop, title="Three-blade propeller")
