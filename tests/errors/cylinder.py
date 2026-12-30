"""what Cylinder refuses"""
from saber import *


for wrong in [
    lambda: Cylinder(10, 5),
    lambda: Cylinder(r=5),
    lambda: Cylinder(h=10),
    lambda: Cylinder(h=10, height=10, r=5),
    lambda: Cylinder(h=0, r=5),
    lambda: Cylinder(h=-10, r=5),
    lambda: Cylinder(h=10, r=5, d=10),
    lambda: Cylinder(h=10, r=5, r2=2, d2=4),
    lambda: Cylinder(h=10, r=-5),
    lambda: Cylinder(h=10, r=5, r2=-1),
    lambda: Cylinder(h=10, r=0),
    lambda: Cylinder(h=10, r=0, r2=0),
    lambda: Cylinder(h=10, r2=3),
    lambda: Cylinder(h='tall', r=5),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
