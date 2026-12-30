# a solid of which all was cut away is nothing, whatever happens to it
from saber import *

nothing = Cube(1) - Cube(2)
body = Cube(5) - nothing * Cube(1) - Cube(1) * nothing - nothing * Sphere(1)
assert abs(body.volume - 125) < 1e-9, body.volume
export(body + twist(nothing, 40) + soften(nothing, 1) + nothing @ Scale(3))
