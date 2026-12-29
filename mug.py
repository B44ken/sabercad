from saber import *

bottom = Disc(r=46)
sides = Disc(r=46) - Disc(r=40)
cup = bottom * Line((0, 0, 4)) + sides * Line((0, 0, 100))

path = Arc(start=(0, -15, -20), mid=(0, 25, 0), end=(0, -15, 20))
handle = path * Sphere(r=4) * [(0, 60, 60)]

mug = cup + handle

submit(mug, soften=1, h=0.3, file="out-mug.stl")