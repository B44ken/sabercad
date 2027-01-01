# a solid with many dents times others, and solids that only touch
from saber import *

gear = Disc(12) + Rectangle(1, 8) * (0, 12, 0) @ [Turn(z=i * 30) for i in range(12)]
twisted = twist(gear * Line(z=4), 30)
steps = Cube(4) + Cube(4) * (4, 4, 0) + Cube(4) * (0, 8, 4) + Cube(2) * (3, -1, 3)
others = [Sphere(1), Cube(1), Cube(1) @ Turn(30, 40, 50), Disc(1), Sphere(4)]
export([twisted * other * (45 * i, 0, 0) for i, other in enumerate(others)]
       + [steps * other * (45 * i, 40, 0) for i, other in enumerate(others)])
