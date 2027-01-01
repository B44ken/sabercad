"""what saber refuses, and what it says. The last error is not caught, so it ends the program"""
from math import inf, nan, tan

from saber import *

precision(0.05)  # as often as one likes before the first shape
precision(0.02)
parts = [Cube(2) * (3 * i, 0) for i in range(4)]

for wrong in [
    lambda: precision(0.01),
    # algebra
    lambda: Cube(2) - Disc(1),
    lambda: Disc(1) - Cube(2),
    lambda: Disc(1) - Disc(1) * (0, 0, 1),
    lambda: Circle(2) - Circle(1),
    lambda: Point(1, 1) - Point(1, 1),
    lambda: Cube(3) - (1, 1, 1),
    lambda: (1, 1) - Disc(1),
    lambda: Cube(2) + Disc(5) - Cube(1),
    lambda: Cube(2) + 5,
    lambda: Cube(2) - 5,
    lambda: Disc(3) * 2,
    lambda: Disc(3) @ (1, 0, 0),
    lambda: Disc(3) @ Disc(3),
    lambda: Disc(1) @ Scale(1, 1, 0),
    # lists
    lambda: Cube(9) - parts,
    lambda: parts @ Turn(z=9),
    lambda: Cube(9) - [(1, 2), (3, 4)],
    lambda: Cube(9) - [5] * 400,
    lambda: Cube('x' * 400),
    lambda: [5] * 400 @ Turn(z=9),
    # makers
    lambda: Disc(),
    lambda: Disc(r=-1),
    lambda: RegularPolygon(6, 5, flats=7),
    lambda: Cube(0),
    lambda: Polygon((0, 0), (5, 5), (6, 0), (0, 5)),
    lambda: Polygon((0, 0), (5, 5)),
    lambda: Polygon((0, 0, 0), (5, 5, 0), (1, 0, 5)),
    lambda: Slot(Disc(3), 4),
    lambda: Text('', 5),
    # cylinder
    lambda: Cylinder(10, 5),
    lambda: Cylinder(r=5),
    lambda: Cylinder(h=0, r=5),
    lambda: Cylinder(h=-10, r=5),
    lambda: Cylinder(h=10, r=5, r2=2, d2=4),
    lambda: Cylinder(h=10, r=5, r2=-1),
    lambda: Cylinder(h=10, r=0),
    lambda: Cylinder(h='tall', r=5),
    # curves
    lambda: Line([(1, 1), (2, 2)]),
    lambda: Line((0, 0)),
    lambda: Line((1, 1), z=5),
    lambda: Line(z='5'),
    lambda: Arc((0, 0), (1, 1), (2, 2)),
    lambda: Arc(start=(0, 0), end=(20, 0), r=5),
    lambda: Arc((0, 0), r=5, start=0, end=90),
    lambda: Facing((1, 1, 0), up=(2, 2, 0)),
    lambda: Facing((0, 0, 0)),
    lambda: Mirror((1, 0, 0)),
    # curve
    lambda: Curve(3),
    lambda: Curve(lambda t: t),
    lambda: Curve(lambda t: (t, 1, 2, 3)),
    lambda: Curve(lambda t: (t, 'y')),
    lambda: Curve(lambda t: (t, nan if t > 0.5 else 0)),
    lambda: Curve(lambda t: (t, inf)),
    lambda: Curve(lambda t: (t, t), 1, 1),
    lambda: Curve(lambda t: (t, t), 0, 'end'),
    lambda: Curve(lambda t: (t, 0 if t < 0.3 else 5)),
    lambda: Cube(1) @ [I, 3],
    lambda: Cube(1) @ [],
    lambda: Cube(1) @ [[I]],
    # svg
    lambda: SVGPath('M0 0L5'),
    lambda: SVGPath('L5 5'),
    lambda: SVGPath('M0 0 X'),
    lambda: SVGPath('M0 0 a5 5 0 2 0 9 9'),
    lambda: SVGPath('M0 0H9V9Z M20 0H30'),
    lambda: SVGPath('M0 0'),
    # hull, revolve, twist, shrink, soften, param, dim
    lambda: hull([]),
    lambda: hull((0, 0), (1, 1)),
    lambda: revolve(Disc(5) * (4, 0)),
    lambda: revolve(Disc(5) * (9, 0, 1)),
    lambda: twist(Disc(3), 90),
    lambda: shrink(Cube(3), 2),
    lambda: shrink(Cube(9)),
    lambda: soften(Circle(3), 1),
    lambda: soften(Square(20) * Line(z=3), 2),
    lambda: soften(Rectangle(60, 4), 3),
    lambda: soften(Cube(9), 1, inside=2),
    lambda: soften(Square(9), 1, inside=True),
    lambda: param('Width', 60, 10, 50),
    lambda: dim('w', 'q'),
    # export
    lambda: export(0),
    lambda: export(Disc(4)),
    lambda: export(Cube(2), Disc(4)),
    lambda: export(Cube(2) - Cube(3)),
    lambda: export(Cube(2) + Line((9, 9))),
    lambda: export(Cube(2) + (9, 9)),
    lambda: export(Cube(20), soften=2),
    lambda: submit(Cube(1)),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')

export(Cube(5) - Disc(2))
