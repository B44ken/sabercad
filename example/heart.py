from math import cos, pi, sin
from saber import *


def ellipse(x, y, middle, z):
    return Disc(r=1) @ Scale(x, y, 1) * (middle, 0, z)


# half a heart is one bulging shape, wrapped around thin slices
slices = []
for i in range(1, 60):
    down, out = 1 - cos(i / 60 * pi / 2), sin(i / 60 * pi / 2)
    slices.append(ellipse(26 * out, 24 * out, 22, 46 - 26 * down))  # the lobe, from its top to the widest point
    side = 48 * (1 - out**1.8) ** 0.8  # from there to the tip the outside runs in
    middle = 22 * (1 - out) ** 2.5  # and the halves melt into one
    slices.append(ellipse(side - middle, side / 2, middle, 20 - 66 * out))
half = hull(*slices)

submit(half + half @ Mirror(x=True), file="heart.stl")
