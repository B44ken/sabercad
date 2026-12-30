"""precision(0.005): coarser than without, and everything still that close"""
from math import pi

from saber import *

precision(0.005)

r, h = 20, 10
post = Disc(r=r) * Line(z=h)
# the sides lie inside the circle, at most 0.005 mm
assert pi * (r - 0.005) ** 2 * h < post.volume < pi * r * r * h, post.volume
assert post.volume > pi * r * r * h - 5, post.volume  # really finer than with 0.02
ball = Sphere(r=10)
assert abs(ball.max[2] - 10) < 0.005 and 4 / 3 * pi * 9.99 ** 3 < ball.volume < 4 / 3 * pi * 1000

export(post, ball * (50, 0, 0), soften(Cube(20), 3) * (0, 50, 0))
