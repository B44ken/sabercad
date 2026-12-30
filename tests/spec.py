"""a small test for every sentence of saber/__init__.pyi. At the end it says which sentences and names have none"""
import ast
import inspect
import io
import re
import sys
import tempfile
import tokenize
from math import cos, isclose, pi, radians, sin, sqrt
from pathlib import Path

import numpy as np

import saber
from saber import *
from saber.output import shown
from inside import mesh, vector

SPEC = Path(saber.__file__).with_name('__init__.pyi').read_text()
OUT = tempfile.mkdtemp() + '/out.stl'
tests = []


def says(*sentences):
    def add(test):
        tests.append((sentences, test))
        return test
    return add


def near(a, b, off=1e-6):
    a, b = [x if isinstance(x, tuple) else (x,) for x in (a, b)]
    assert len(a) == len(b) and all(isclose(x, y, abs_tol=off) for x, y in zip(a, b)), f'{a} is not {b}'


def box(shape, low, high, off=1e-6):
    near(shape.min, low, off)
    near(shape.max, high, off)


def fails(what, words=''):
    try:
        result = what()
    except (TypeError, ValueError) as error:
        assert words in str(error), f'{words!r} is not in {error}'
    else:
        raise AssertionError(f'no error, but {result!r}')


def area(shape):
    return sum(flat.outline.area() for flat in shape.flats)


def length(shape):
    return sum(np.linalg.norm(np.diff(curve, axis=0), axis=1).sum() for curve in shape.curves)


def same(a, b, off=1e-6):
    assert a.dimension == b.dimension
    box(a, b.min, b.max, off)
    if a.dimension == 3:
        near((a - b).volume + (b - a).volume, 0, 1e-3)
    if a.dimension == 2:
        near(area(a - b) + area(b - a), 0, 1e-3)


def count(shape):
    return len(shape.solid.decompose())


def has(shape, *place):
    """whether this place is inside"""
    return (shape & Cube(.02) * place).volume > 4e-6


L = Polygon((0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10))
SKEW = Matrix([(1, 2, 0), (0, 1, 0), (3, 0, 1)])


# ---------- the top

@says('Units are mm and degrees.')
def _():
    near((10, 0, 0) @ Turn(z=90), (0, 10, 0))


@says('XYZ is right-handed, z is up, the bed is z = 0.')
def _():
    near((1, 0, 0) @ Turn(z=90), (0, 1, 0))
    near((0, 1, 0) @ Turn(x=90), (0, 0, 1))
    near((0, 0, 1) @ Turn(y=90), (1, 0, 0))


@says('Every shape is a set of points in space and has a dimension: points (0D), curves (1D), flats (2D), solids (3D).',
      'Any set of points.')
def _():
    shapes = Point(1, 2), Circle(3), Disc(3), Sphere(3)
    assert [shape.dimension for shape in shapes] == [0, 1, 2, 3]
    assert all(isinstance(shape, Shape) for shape in shapes)


@says('Curves and flats are made in the plane z = 0.')
def _():
    for shape in (Circle(3), Disc(3), Rectangle(3, 4), Square(3), L, RegularPolygon(6, 3), Text('a', 5),
                  Arc(r=3, start=0, end=90), Slot(Line((5, 0)), 2)):
        near((shape.min[2], shape.max[2]), (0, 0))


@says('Everything is centered on the origin unless you give its points.')
def _():
    for shape in (Circle(3), Disc(3), Rectangle(3, 4), Square(3), RegularPolygon(6, 3), Text('Hag', 5), Sphere(3),
                  Cube(3), RectangularPrism(3, 4, 5), Grid(3, 2, 5), Ring(4, 5)):
        near(shape.min, tuple(-x for x in shape.max))


@says('A + B       union')
def _():
    near((Cube(10) + Cube(10) * (5, 0, 0)).volume, 1500)
    near(area(Square(10) + Square(10) * (5, 0)), 150)
    assert (Point(1, 2) + Disc(3) * (0, 0, 9)).dimension == 2


@says('A + B       union')
def touching_is_one_piece():
    dish = revolve(Polygon((0, 0), (47, 0), (47, 2.4), (0, 2.4)))
    rib = Rectangle(5, 4) * (9, 0) * Line(z=3) * (0, 0, 2.4)
    for z in range(0, 360, 21):
        both = dish + rib @ Turn(z=z)
        assert count(both) == 1
        near(both.volume, dish.volume + 60, 1e-3)
    for turn in Turn(x=90), Facing((0, -1, 0)), Turn(20, 30, 40), Facing((1, 2, 3)):
        both = (Square(4) * Line(z=1.3)) @ turn + (Square(2) * Line(z=1) * (0, 0, 1.3)) @ turn
        assert count(both) == 1


@says('A + B       union')
def the_same_edge_made_in_two_ways_leaves_no_slivers():
    cup = Disc(46) * Line(z=4) + (Disc(46) - Disc(40)) * Line(z=100)
    outer = [p for p in cup.corners if p[2] == 0 and p @ p > 45.9 ** 2]
    assert len(outer) == 108, len(outer)
    assert not [p for p in soften(cup, 1).corners if p[2] < 1e-6 and p @ p > 45.2 ** 2]


@says('A - B       difference')
def _():
    near((Cube(10) - Cube(10) * (5, 0, 0)).volume, 500)
    near(area(Square(10) - Square(5)), 75)


@says('A & B       intersection')
def _():
    near((Cube(10) & Cube(10) * (4, 0, 0)).volume, 600)
    near(area(Square(10) & Square(10) * (4, 0)), 60)


@says('A * B       Minkowski sum: every point of A plus every point of B')
def _():
    near((Cube(10) * Cube(2)).volume, 12 ** 3)
    near(area(Square(10) * Square(2)), 144)
    same(Square(10) * Line(z=5), Line(z=5) * Square(10))
    near((Square(10) * (Square(4) @ Facing((1, 0, 0)))).volume, 10 * 14 * 4)
    same(Line(z=5) * Line(z=3), Line(z=8))
    near(area(Line((3, 0)) * Line((1, 4))), 12)


@says('A * B       Minkowski sum: every point of A plus every point of B')
def of_shapes_that_are_not_convex():
    near(area(L * Square(2)), area(L) + 44)
    near((L * Line(z=1) * Cube(2)).volume, (area(L) + 44) * 3)
    moved = L + L * (5, 0) + Rectangle(15, 2) * (7.5, 1) + Rectangle(7, 10) * (3.5, 5)
    near((L * Line(z=4) * Line((0, 0, 3), (5, 0, 3))).volume, area(moved) * 4)


@says('A @ M       matrix product: every point of A times a 3x3 matrix')
def _():
    near((1, 1, 1) @ SKEW, (4, 3, 1))
    near((Point(1, 1, 1) @ SKEW).max, (4, 3, 1))
    near((Line((1, 1, 1)) @ SKEW).max, (4, 3, 1))
    box(Cube(2) @ SKEW, (-4, -3, -1), (4, 3, 1))
    near((L @ SKEW * Line(z=1)).volume, area(L))
    for matrix in SKEW, Turn(20, 30, 40) @ Scale(2, 1, .5) @ SKEW:
        same(L * Line(z=5) @ matrix, L @ matrix * (Line(z=5) @ matrix))


@says('A point is a tuple, and a list of points is a set of points.')
def _():
    same(Cube(2) * [(5, 0), (0, 5)], Cube(2) * (Point(5, 0) + Point(0, 5)))
    same(Cube(2) * (5, 0), Cube(2) * Point(5, 0, 0))


@says('A * (0, 0, 5)           moves A')
def _():
    box(Cube(2) * (0, 0, 5), (-1, -1, 4), (1, 1, 6))


@says('A * [p, q, r]           puts a copy of A at each point')
def _():
    near((Cube(2) * [(0, 0), (5, 0), (0, 5, 5)]).volume, 24)


@says('flat * Line(z=5)        extrudes it')
def _():
    same(Square(4) * Line(z=5), RectangularPrism(4, 4, 5) * (0, 0, 2.5))


@says('curve * Disc(r=2)       is a band with round ends, if both lie in the same plane')
def _():
    band = Line((10, 0)) * Disc(r=2)
    assert band.dimension == 2
    near(area(band), 40 + 4 * pi, .02 * 4 * pi)


@says('curve * Sphere(r=2)     is a rod with round ends; band and rod reach 2 past the ends of the curve')
def _():
    box(Line((10, 0)) * Disc(r=2), (-2, -2, 0), (12, 2, 0))
    box(Line(z=10) * Sphere(r=2), (-2, -2, -2), (2, 2, 12))
    assert (Arc(r=9, start=0, end=90) * Sphere(r=2)).dimension == 3


@says()
def a_tube_is_what_the_capsules_of_its_lines_are():
    helix = Line(*[(10 * cos(t / 8), 10 * sin(t / 8), .15 * t) for t in range(100)])
    space = Spline((20, 0, 0), (0, 20, 8), (-20, 0, 0), (0, -20, 8), closed=True)
    for line, _ in (Arc(r=20, start=0, end=200), 1), (Circle(20), 1), (helix, 1), (space, 1), (Line((9, 0), (9, 9), (0, 9)), 0), \
                       (Circle(2), 0), (helix @ Scale(z=.4), 0):
        for ball in Sphere(2.5), Sphere(2) @ Scale(1, 1.3, 1) @ Turn(10, 20, 30) * (1, 2, 3) @ Mirror(x=True):
            points = [vector(p) for p in line.curves[0]]
            one, many = line * ball, sum(Line(p, q) * ball for p, q in zip(points, points[1:]))
            assert one.solid.genus() == many.solid.genus() and one.volume > 0
            near((one - many).volume + (many - one).volume, 0, .02 * many.volume)


@says('flat * Disc(r=2)        grows it by 2 and rounds its corners')
def _():
    grown = Square(10) * Disc(r=2)
    near(area(grown), 180 + 4 * pi, .02 * 4 * pi)
    near(area(grown - soften(Square(14), 2)), 0, .01)


@says('sum(parts) is the union of a list of shapes, as fast as one step.', 'The list itself is not a shape.')
def _():
    parts = [Cube(2) * (3 * i, 0) for i in range(4)]
    same(sum(parts), parts[0] + parts[1] + parts[2] + parts[3])
    same(Cube(1) + sum([]), Cube(1))
    line = Line(z=1)
    for some in (lambda: parts), (lambda: tuple(parts)), (lambda: map(soften, parts)):
        for wrong in (lambda: Cube(9) - some()), (lambda: Cube(9) & some()), (lambda: Cube(9) + some()), \
                     (lambda: some() - Cube(9)), (lambda: some() * line), (lambda: line * some()), (lambda: soften(some())), \
                     (lambda: shrink(some(), 1)), (lambda: twist(some(), 9)), (lambda: revolve(some())):
            fails(wrong, 'sum([...]) joins them')
    fails(lambda: parts @ Turn(z=9), 'can be turned')
    fails(lambda: Cube(9) - [(1, 2), (3, 4)], 'on both sides')
    for wrong in (lambda: Cube(9) - [5] * 400), (lambda: Cube('x' * 400)), (lambda: [5] * 400 @ Turn(z=9)):
        try:
            wrong()
        except TypeError as error:
            assert len(str(error)) < 200


@says('* and @ come before + and -, and go from left to right.')
def _():
    same(Cube(1) + Cube(2) * (5, 0) @ Turn(z=90), Cube(1) + ((Cube(2) * (5, 0)) @ Turn(z=90)))


@says('from saber import * bottom = Disc(r=46) sides = Disc(r=46) - Disc(r=40) cup = bottom * Line(z=4) + sides * '
      'Line(z=100) handle = Arc(center=(0, 0), r=26, start=-115, end=115) @ Facing((1, 0, 0)) * Sphere(r=4) * '
      '(0, 55, 52) mug = soften(cup + handle, 1) export(mug)')
def _():
    code = re.search(r'    from saber import \*\n.*?export\(mug\)', SPEC, re.S)[0]
    exec(inspect.cleandoc(code).replace('export(mug)', 'export(mug, file=OUT)'), dict(OUT=OUT))
    cup = shown['shape']
    box(cup, (-46, -46, 0), (46, 85, 100), .1)
    assert count(cup) == 1


@says('z = 0')
def _():
    near(Point(1, 2).min, (1, 2, 0))
    near((3, 4) @ Turn(), (3, 4, 0))


# ---------- Shape

@says("There is one type for all dimensions, because * decides the dimension by the directions: Disc * Line is a flat if "
      "the line lies in the disc's plane, and a solid if it doesn't.")
def _():
    assert (Disc(2) * Line((5, 0))).dimension == 2
    assert (Disc(2) * Line((5, 0, 1))).dimension == 3
    assert (Disc(2) @ Facing((1, 0, 0)) * Line((0, 5, 5))).dimension == 2


@says('the corners of the box around it')
def _():
    box(Disc(3) * Line(z=5), (-3, -3, 0), (3, 3, 5))
    assert type(Cube(2).min) is tuple and Disc(3).volume == 0


@says('Two solids, or two flats in the same plane. Anything else is an error.', 'Like -.')
def _():
    pairs = [(Cube(2), Disc(1)), (Disc(1), Cube(2)), (Disc(1), Disc(1) * (0, 0, 1)), (Circle(2), Circle(1)),
             (Disc(1), Disc(1) @ Facing((1, 0, 0))), (Point(1, 1), Point(1, 1)), (Cube(3), (1, 1, 1)),
             ((1, 1), Disc(1)), (Cube(2) + Disc(5), Cube(1))]
    for how in (lambda a, b: a - b), (lambda a, b: a & b):
        for a, b in pairs:
            fails(lambda: how(a, b))
        how(Disc(5) @ Facing((1, 2, 3)) * (1, 2, 3), Disc(3) @ Facing((-1, -2, -3)) * (1, 2, 3))
    fails(lambda: Cube(9) - Disc(1), 'Line(z=5)')


@says('Turns around the origin, so turn first and move after.')
def _():
    near((Point(5, 0) @ Turn(z=90)).max, (0, 5, 0))


@says('points may also stand on the left')
def _():
    same((5, 0) * Cube(2), Cube(2) * (5, 0))
    same([(5, 0), (0, 5)] * Disc(1), Disc(1) * [(5, 0), (0, 5)])
    assert ((5, 0, 0) + Disc(1) * (0, 0, 1)).dimension == 2


@says('only 0, the empty set, because sum() of no shapes gives that')
def _():
    same(sum(Cube(1) * (3 * i, 0) for i in range(3)), Cube(1) * [(0, 0), (3, 0), (6, 0)])
    for shape in Cube(2), Disc(2):
        for unchanged in shape + 0, 0 + shape, shape - 0:
            same(unchanged, shape)
        for empty in 0 - shape, shape & 0, 0 & shape, shape * 0, 0 * shape:
            assert empty.volume == 0 and not any(empty.parts)
            same(shape + empty, shape)
        for wrong in (lambda: shape + 5, lambda: 5 + shape, lambda: shape - 5, lambda: 5 - shape, lambda: shape & 5,
                      lambda: shape * 5, lambda: 5 * shape):
            fails(wrong)
    fails(lambda: export(0), 'nothing solid')
    fails(lambda: submit(Cube(1)), 'export')
    export(Cube(1), 0, file=OUT)


# ---------- matrices

@says('Matrix([(0, 1, 0), (0, 0, 1), (1, 0, 0)]) sends x to y, y to z, z to x.', 'Three rows: where x, y and z go.',
      'three of them: where x, y and z go')
def _():
    matrix = Matrix([(0, 1, 0), (0, 0, 1), (1, 0, 0)])
    near((1, 0, 0) @ matrix, (0, 1, 0))
    near((0, 1, 0) @ matrix, (0, 0, 1))
    near((0, 0, 1) @ matrix, (1, 0, 0))
    assert matrix.rows[0] == (0, 1, 0)


@says('Plain rows do too, wherever a matrix is asked for.')
def _():
    rows = [(0, 1, 0), (0, 0, 1), (1, 0, 0)]
    same(L @ rows, L @ Matrix(rows))
    near((Turn(z=9) @ rows).rows[0], (Turn(z=9) @ Matrix(rows)).rows[0])


@says('A @ M @ N is A @ (M @ N).')
def _():
    m, n = Turn(10, 20, 30), Scale(1, 2, 3)
    same(L * Line(z=3) @ m @ n, L * Line(z=3) @ (m @ n))


@says('(20, 0, 0) @ Turn(z=30) is a point.')
def _():
    point = (20, 0, 0) @ Turn(z=30)
    assert type(point) is tuple
    near(point, (20 * cos(radians(30)), 10, 0))


@says('What looked up (+z) looks along direction, and its y points as far towards up as it can.')
def _():
    facing = Facing((3, 4, 5))
    near((0, 0, sqrt(50)) @ facing, (3, 4, 5))
    assert ((0, 1, 0) @ facing)[2] > .7
    near((0, 1, 0) @ Facing((0, 0, 1), up=(1, 1, 0)), (sqrt(.5), sqrt(.5), 0))
    near((1, 0, 0) @ Facing((0, -1, 0)), (1, 0, 0))  # a text on the front can be read
    near((L * Line(z=3) @ Facing((0, -1, 0))).volume, area(L) * 3)


@says('up is z, or y if direction is straight up or down.')
def _():
    near((0, 1, 0) @ Facing((1, 0, 0)), (0, 0, 1))
    near((0, 1, 0) @ Facing((0, 0, -1)), (0, 1, 0))


@says('Along direction it is an error.')
def _():
    fails(lambda: Facing((1, 1, 0), up=(2, 2, 0)), 'up')
    fails(lambda: Facing((0, 0, 0)))


@says()
def a_direction_is_no_matrix():
    fails(lambda: Disc(3) @ (1, 0, 0), 'Facing((1, 0, 0))')
    fails(lambda: Turn(z=3) @ (1, 0, 0), 'Facing')
    fails(lambda: Disc(3) @ Disc(3))
    fails(lambda: Disc(3) * 2, 'Scale(2)')


@says('Around the x axis, then y, then z.')
def _():
    near((1, 2, 3) @ Turn(10, 20, 30), (1, 2, 3) @ Turn(x=10) @ Turn(y=20) @ Turn(z=30))


@says('Mirror(x=True) swaps left and right.')
def _():
    near((1, 2, 3) @ Mirror(x=True), (-1, 2, 3))
    for shape in L * Line(z=1) @ Mirror(x=True), L @ Mirror(x=True) * Line(z=1):
        box(shape, (-10, 0, 0), (0, 10, 1))
        near(shape.volume, area(L))
    fails(lambda: Mirror((1, 0, 0)))


@says('Disc(r=10) @ Scale(2, 1, 1) is an ellipse.', 'Scale((2, 1, 1)) does the same.')
def _():
    assert Scale((2, 1, 1)).rows == Scale(2, 1, 1).rows
    ellipse = Disc(r=10) @ Scale(2, 1, 1)
    box(ellipse, (-20, -10, 0), (20, 10, 0))
    near(area(ellipse), 200 * pi, 2)
    same(ellipse * Line(z=3), Disc(r=10) * Line(z=3) @ Scale(x=2))
    near((Cube(1) @ Scale(2)).volume, 8)
    near((Cube(1) @ Scale(z=3)).volume, 3)
    box(Disc(r=10) @ Facing((1, 0, 0)) @ Scale(5, 2, 1), (0, -20, -10), (0, 20, 10))
    fails(lambda: Disc(1) @ Scale(1, 1, 0), 'flat')


# ---------- 0D and 1D

@says('Round things have as many sides as it takes to be at most 0.02 mm off at the final size, also after @ Scale, and '
      'at least 16.')
def _():
    for r in .5, 4, 46, 300:
        ring = Circle(r).curves[0]
        assert len(ring) >= 17 and (len(ring) - 1) % 4 == 0
        assert r - np.linalg.norm((ring[1:] + ring[:-1]) / 2, axis=1).min() <= .02
        near(Disc(r).max, (r, r, 0))
        near((soften(Disc(r) * Line(z=9), .2)).max[:2], (r, r))  # its sides are no sharp edges
        points, triangles = mesh(Sphere(r).solid)
        a, b, c = points[triangles].transpose(1, 0, 2)
        out = np.cross(b - a, c - a)
        assert r - ((a * out).sum(1) / np.linalg.norm(out, axis=1)).min() <= .0205
    for r in .3, 2, 5, 40:  # a matrix that needs no more sides draws nothing again, and one that does gets them
        for size in 1.5, 2, 2.05, 2.1, 7:
            for shape in Disc(r=r) @ Scale(size), Disc(r=r) @ Scale(size / 2) @ Scale(2), Disc(r=r) * (9, 0) @ Scale(size) * (1, 0):
                ring, = shape.flats[0].outline.to_polygons()
                assert len(ring) >= 16 and r * size * (1 - cos(pi / len(ring))) < .02 + 1e-6, (r, size, len(ring))


@says()
def also_what_is_scaled():
    small, up = Disc(1), Scale(46)
    cup = lambda r: Disc(r) * Line(z=r) - Disc(.8 * r) * Line(z=r) * (0, 0, .1 * r) + Circle(r) * Sphere(.1 * r)
    same(small @ up, Disc(46))
    near((small * Line(z=1) @ up).volume, (Disc(46) * Line(z=46)).volume, 1e-3)
    near((Sphere(1) @ up).volume, Sphere(46).volume, 1e-2)
    near((cup(1) @ up).volume, cup(46).volume, 1)
    near((cup(1) @ Scale(2) @ Turn(10, 20, 30) @ Scale(23)).volume, cup(46).volume, 1)
    near((twist(small * (1, 0) * Line(z=2), 90) @ up).volume, 2 * pi * 46 ** 3, .02 * 2 * pi * 46 * 92)
    assert len((small @ Turn(z=5)).corners) == 16
    for _ in range(3000):  # no recursion
        small = small + (0, 0)
    small @ up


@says('They take exactly one of radius, r, diameter, d.', 'The first plain number is the radius.')
def _():
    for make in (Circle, Disc, Sphere, lambda *a, **k: Ring(8, *a, **k), lambda *a, **k: RegularPolygon(8, *a, **k)):
        for four in make(4), make(r=4), make(radius=4), make(d=8), make(diameter=8):
            near(four.max[0], 4)
        for wrong in (lambda: make()), (lambda: make(4, d=8)), (lambda: make(r=4, radius=4)), (lambda: make(r=-1)):
            fails(wrong)


@says('Rarely needed, a tuple does the same.')
def _():
    near(Point(1, 2, 3).min, (1, 2, 3))


@says('nx by ny points, dx and dy apart.', 'dy is dx if left out.')
def _():
    assert len(Grid(4, 3, 10, 5).points) == 12
    box(Grid(4, 3, 10, 5), (-15, -5, 0), (15, 5, 0))
    box(Grid(4, 3, 10), (-15, -10, 0), (15, 10, 0))


@says('Points around the origin, the first at the angle start.')
def _():
    ring = Ring(4, r=5, start=45)
    assert len(ring.points) == 4
    near(vector(ring.points[0]), (5 * sqrt(.5), 5 * sqrt(.5), 0))


@says('From the origin to one point, or through several, with corners.', 'Anywhere in space.')
def _():
    box(Line((1, 2, 3)), (0, 0, 0), (1, 2, 3))
    assert len(Line((1, 1), (5, 1), (5, 7, 2)).curves[0]) == 3
    same(Line(start=(1, 1), end=(2, 2)), Line((1, 1), (2, 2)))
    same(Line(end=(2, 2)), Line((2, 2)))
    fails(lambda: Line([(1, 1), (2, 2)]), '*points')
    fails(lambda: Line((0, 0)))


@says('Line(z=5) is Line((0, 0, 5)), straight up.')
def _():
    same(Line(z=5), Line((0, 0, 5)))
    same(Line(x=1, y=-2), Line((1, -2)))
    for wrong in (lambda: Line()), (lambda: Line(z=0)), (lambda: Line((1, 1), z=5)), (lambda: Line(z='5')):
        fails(wrong)


@says('Through three points; or between two, the shorter way round; or around a center from one angle to another, '
      'counterclockwise from +x: start=270, end=90 is the right half.')
def _():
    half = Arc((5, 0), (0, 5), (-5, 0))
    box(half, (-5, 0, 0), (5, 5, 0), .02)
    near(length(half), 5 * pi, .02)
    same(Arc(start=(5, 0), mid=(0, 5), end=(-5, 0)), half)
    box(Arc((0, 0, 0), (5, 0, 5), (10, 0, 0)), (0, 0, 0), (10, 0, 5), .02)
    fails(lambda: Arc((0, 0), (1, 1), (2, 2)), 'straight')
    for clockwise in False, True:
        arc = Arc(start=(5, 0), end=(0, 5), r=5, clockwise=clockwise)
        near(length(arc), 2.5 * pi, .02)
        assert (arc.curves[0].sum(1).max() > 6.9) != clockwise
    fails(lambda: Arc(start=(0, 0), end=(20, 0), r=5), '20 apart')
    box(Arc(r=5, start=0, end=90), (0, 0, 0), (5, 5, 0))
    box(Arc(center=(10, 0), r=5, start=90, end=270), (5, -5, 0), (10, 5, 0))
    for start in 270, -90:
        box(Arc(radius=5, start=start, end=90), (0, -5, 0), (5, 5, 0))
    fails(lambda: Arc((0, 0), r=5, start=0, end=90))
    fails(lambda: Arc(center=(0, 0), start=0, end=90))


@says('Only the line.', 'The filled one is Disc.')
def _():
    assert Circle(5).dimension == 1 and Disc(5).dimension == 2
    near(length(Circle(5)), 10 * pi, .1)
    near(area(Circle(5) * Disc(1)), pi * 20, .02 * 20 * pi)


@says('A smooth curve through the points.')
def _():
    opened, ring = [(0, 0), (10, 5), (20, 0), (30, 8, 4)], [(10, 0), (0, 10), (-10, 0), (0, -10)]
    for points, closed in (opened, False), (ring, True):
        line = Spline(*points, closed=closed).curves[0]
        for p in points:
            assert np.linalg.norm(line - np.array((*p, 0)[:3]), axis=1).min() < 1e-9
        ways = np.diff(np.concatenate([line, line[1:2]]) if closed else line, axis=0)
        ways /= np.linalg.norm(ways, axis=1)[:, None]
        assert (ways[1:] * ways[:-1]).sum(1).min() > cos(radians(15))
    assert abs(np.linalg.norm(line, axis=1) - 10).max() < .5


# ---------- 2D and 3D

@says('With round corners: soften(Rectangle(60, 40), 5).')
def _():
    near(area(Rectangle(3, 4)), 12)
    near(area(soften(Rectangle(60, 40), 5)), 2400 - 100 + 25 * pi, .5)


@says('The corners in order, either way round, all at z = 0.')
def _():
    corners = [(0, 0), (10, 0), (0, 5)]
    near((Polygon(corners) * Line(z=2)).volume, 50)
    near((Polygon(*corners[::-1]) * Line(z=2)).volume, 50)
    same(Polygon((0, 0), (5, 0, 0), (5, 0) @ Turn(z=90)), Polygon((0, 0), (5, 0), (0, 5)))
    fails(lambda: Polygon((0, 0), (5, 5), (6, 0), (0, 5)), 'crosses')
    fails(lambda: Polygon((0, 0), (5, 5)))
    fails(lambda: Polygon((0, 0, 0), (5, 5, 0), (1, 0, 5)), 'z = 0')


@says('The first corner is at +x.', 'Size to the corners, or flats=7 from one flat side to the other, as for a nut.')
def _():
    near(RegularPolygon(5, r=5).max[0], 5)
    near(RegularPolygon(6, flats=7).max, (7 / sqrt(3), 3.5, 0))
    fails(lambda: RegularPolygon(6, 5, flats=7))


@says('The same as line * Disc(d=width).', 'The round ends reach width / 2 past the line.')
def _():
    same(Slot(Line((10, 0)), 4), Line((10, 0)) * Disc(d=4))
    box(Slot(Line((10, 0)), 4), (-2, -2, 0), (12, 2, 0))
    fails(lambda: Slot(Disc(3), 4))


@says('size is the height of a capital letter.')
def _():
    near((Text('H', 10).min[1], Text('H', 10).max[1]), (-5, 5))
    assert area(Text('Hello', 10, bold=True)) > 1.2 * area(Text('Hello', 10))
    assert Text('Hé\nЯ', 8).max[1] > 9
    fails(lambda: Text('', 5))


@says()
def solids():
    near(Sphere(5).volume, 500 / 3 * pi, 314 * .02)
    near(Cube(3).volume, 27)
    near(RectangularPrism(1, 2, 3).max, (.5, 1, 1.5))
    fails(lambda: Cube(0))


@says('The smallest convex solid around all of them, or flat if they all lie in one plane.', 'hull(parts) takes a list too.',
      'hull(Disc(r=5), Disc(r=2) * (0, 0, 3)) is a cone, and this cuts a countersunk hole from the top at z = 0: '
      'Disc(d=4.5) * Line(z=-20) + hull(Disc(d=9), Disc(d=4.5) * (0, 0, -2.25))')
def _():
    near(hull(Disc(r=5), Disc(r=2) * (0, 0, 3)).volume, pi * 39, .02 * 21 * pi)
    near(hull(Cube(2), (0, 0, 7)).volume, 16)
    near(hull([Cube(2), (0, 0, 7)]).volume, 16)
    near(hull(cube * (0, 0, z) for cube, z in ((Cube(2), 0), (Cube(2), 7))).volume, 36)
    fails(lambda: hull([]), 'hull needs')
    near(hull([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]).volume, 1 / 6)
    hole = Disc(d=4.5) * Line(z=-20) + hull(Disc(d=9), Disc(d=4.5) * (0, 0, -2.25))
    plate = Square(20) * Line(z=-6)
    cone = pi * 2.25 / 3 * (4.5 ** 2 + 4.5 * 2.25 + 2.25 ** 2)
    near((plate & hole).volume, pi * 2.25 ** 2 * 3.75 + cone, 2)
    near(area(hull(Disc(2), Disc(2) * (9, 0)) - Slot(Line((9, 0)), 4)), 0, 1e-3)
    assert hull(Disc(2) @ SKEW, (Disc(2) * (9, 0)) @ SKEW).dimension == 2
    fails(lambda: hull((0, 0), (1, 1)))


@says("Around the flat's y axis, which becomes z: x is the distance from the axis, y the height.")
def _():
    ring = revolve(Rectangle(2, 10) * (6, 5))
    box(ring, (-7, -7, 0), (7, 7, 10))
    near(ring.volume, pi * 240, 5)
    box(revolve(Rectangle(2, 10) * (6, 5), 90), (0, 0, 0), (7, 7, 10))


@says('The flat has to lie in the plane z = 0, at x >= 0.')
def _():
    fails(lambda: revolve(Disc(5) * (4, 0)), 'x >= 0')
    fails(lambda: revolve(Disc(5) * (9, 0, 1)), 'z = 0')
    revolve(Disc(5) * (5, 0))


@says('Each point turns around the z axis, counterclockwise, by an angle that grows evenly with its height: 0 at the lowest '
      'point, angle at the highest.', 'A gear * Line(z=15) twisted by 16 is a helical gear.')
def _():
    bar = Square(4) * (10, 0) * Line(z=20) * (0, 0, 5)
    turned = twist(bar, 90)
    near(turned.volume, bar.volume, 2)
    for z, angle in (5.02, 0), (15, 45), (24.98, 90):
        middle = 10 * cos(radians(angle)), 10 * sin(radians(angle)), z
        assert has(turned, *middle) and not has(turned, middle[0], -middle[1] - 5, z)
    near((turned.min[2], turned.max[2]), (5, 25))
    same(twist(bar, 0), bar)
    near(twist(Disc(20) * Line(z=5), 300).volume, (Disc(20) * Line(z=5)).volume, 6)
    fails(lambda: twist(Disc(3), 90))
    plate = Disc(20) - Square(6) * [(9, 0), (-9, 3)]
    for angle in 200, -200:  # a flat pushed straight up is made layer by layer, with its holes
        whole = twist(plate * Line(z=30), angle)
        near(whole.volume, area(plate) * 30, .02 * (40 * pi + 48) * 30)
        assert whole.solid.genus() == 2 and len(whole.solid.to_mesh64().tri_verts) < 20000
        near(area(plate), whole.solid.slice(11).area(), .02 * (40 * pi + 48))
    same(twist(Square(10) * Line(z=20), 90), twist(Square(10) * Line(z=20) @ Mirror(x=True), 90))


@says('Takes away everything closer than by to the outside, of a flat or a solid.')
def _():
    near(area(shrink(Square(10), 2)), 36)
    near(shrink(Cube(10), 2).volume, 216, 1e-3)
    small, inner = shrink(L * Line(z=10), .5), shrink(L, .5) * Line(z=9) * (0, 0, .5)
    box(small, inner.min, inner.max, 1e-3)
    near((small - inner).volume + (inner - small).volume, 0, .1)
    near(shrink((Disc(10) - Disc(4)) * Line(z=20), 1).volume, pi * 56 * 18, 25)
    fails(lambda: shrink(Cube(3), 2), 'nothing is left')
    fails(lambda: shrink(Square(3), 2))


@says('body - shrink(body, 2) is hollow, with walls of 2.')
def _():
    near((Cube(20) - shrink(Cube(20), 2)).volume, 8000 - 4096, 1e-3)
    body = Disc(20) * Line(z=30) + Cube(20) * (20, 0, 10)
    hollow = body - shrink(body, 2)
    assert has(hollow, 0, 0, 1) and not has(hollow, 0, 0, 3) and has(hollow, 29, 0, 10) and not has(hollow, 27, 0, 10)


# ---------- soften

@says('Rounds the outward corners of a flat, or every sharp outward edge of a solid, and bevels those on the bed.',
      'The size stays.')
def _():
    round_ = soften(L, .5)
    box(round_, (0, 0, 0), (10, 10, 0), 1e-3)
    near(area(L) - area(round_), 5 * (1 - pi / 4) * .25, .02 * 1.25 * pi)  # five outward corners, the inward one stays
    near(area(soften(Square(20) - Square(10), 2)), 300 - (4 - pi) * 4, .2)
    same(soften(Disc(9), 2), Disc(9))
    cube = soften(Cube(20) * (0, 0, 10), 2)
    box(cube, (-10, -10, 0), (10, 10, 20), 1e-3)
    assert has(cube, 9.35, 0, 19.35) and not has(cube, 9.5, 0, 19.5) and not has(cube, 9.5, 9.5, 10)
    assert has(cube, 9.1, 0, 1.2) and not has(cube, 9.1, 0, .8)  # 45 degrees on the bed
    assert not has(soften(L * Line(z=9), .5), 2.05, 2.05, 5)
    fails(lambda: export(Cube(20), soften=2, file=OUT), 'export(soften(part, 1))')


@says('Without by it is 1 mm.')
def _():
    same(soften(L), soften(L, 1))
    assert soften(Cube(9)).volume == soften(Cube(9), 1).volume
    fails(lambda: shrink(Cube(9)))
    assert not any(soften(sum([])).parts)


@says()
def a_loose_crumb_is_no_error():
    crumb = Cube(9) + Cube(.01) * (20, 0)
    near(soften(crumb).volume, soften(Cube(9)).volume, 1e-4)


@says("Where by doesn't fit it takes less.")
def _():
    arms = soften(L, 3)  # they are 2 wide: round ends, and as long as before
    box(arms, (0, 0, 0), (10, 10, 0), .01)
    near(area(L) - area(arms), (1 - pi / 4) * (4 + (4 - 2 * sqrt(2)) ** 2), .04)
    near(area(soften(Square(10), 9)), 25 * pi, .3)
    assert soften(Polygon((0, 0), (40, 2), (0, 4)), 2).max[0] > 37.5
    thin = soften(Square(20) * Line(z=1.2), 3)
    box(thin, (-10, -10, 0), (10, 10, 1.2), .02)
    assert thin.volume > 400


@says('What must stay sharp is added or cut afterwards: soften(body, 2) - holes.')
def _():
    body, hole = soften(Cube(9), 1), Disc(2) * Line((0, 0, -9), (0, 0, 9))
    near((body - hole).volume, body.volume - area(Disc(2)) * 9, 1e-2)
    fails(lambda: soften(Circle(3), 1))


# ---------- in and out

@says('A number the customer can change.', 'Gives back the value.')
def _():
    assert param('Width', 20, 10, 50) == 20 and param('Wall', 2.4, 1, 5, .2) == 2.4
    assert shown['params'][-1] == dict(label='Wall', value=2.4, min=1, max=5, step=.2)
    assert isinstance(param('Count', 3, 1, 9), int)
    fails(lambda: param('Width', 60, 10, 50), '60')


@says('Shows a size in the picture: the overall one along an axis, or from one point to another.')
def _():
    dim('w', 'x')
    dim('hole', (0, 0), (5, 0, 2))
    assert shown['dims'][-2:] == [('w', 'x'), ('hole', (0, 0, 0), (5, 0, 2))]
    for wrong in (lambda: dim('w', 'q')), (lambda: dim('w', 5)), (lambda: dim('w', (0, 0))):
        fails(wrong)


@says('The last line of a model.', 'export(a, b) is export(a + b).', "Pieces that don't touch are printed separately.",
      'It takes a list of parts too: export(map(soften, parts)).')
def _():
    def written(*parts):
        export(*parts, title='Two', file=OUT)
        assert shown['title'] == 'Two'
        return Path(OUT).read_bytes()

    a, b, c = Cube(9), Cube(8) * (20, 0), Cube(5) * (3, 0, 4)
    whole = written(a + b + c)
    assert count(shown['shape']) == 2
    assert whole == written(a, b, c) == written([a, b, c]) == written(one for one in (a, 0, b, c))
    assert written(map(soften, [a, b])) == written(soften(a) + soften(b))


@says('An error if there is nothing solid, or something flat is left over.')
def _():
    for wrong in (Disc(4),), (), (Cube(2), Disc(4)), ([],), (iter(()),), ([[Cube(2)]],), ([Cube(2), 5],), (Cube(2), [Cube(1)]), (5,), (Cube(2) - Cube(3),):
        fails(lambda: export(*wrong, file=OUT))
    for left in Disc(4), Line((9, 9)), (9, 9):
        fails(lambda: export(Cube(2) + left, file=OUT), 'left over')
    fails(lambda: export(Line((0, 0), (0, 0, 5), (5, 0, 5)) * Disc(1), file=OUT), 'left over')
    export(Disc(4) * Line(z=3) + Disc(2) * (0, 0, 3), file=OUT)  # a flat that is part of the solid is fine


@says('Writes file, or without it an STL named after the script: gear.py gives gear.stl.')
def _():
    import os, struct
    argv, folder = sys.argv, os.getcwd()
    try:
        sys.argv = ['some/where/gear.py']
        os.chdir(tempfile.mkdtemp())
        export(Cube(2))
        data = open('gear.stl', 'rb').read()
    finally:
        sys.argv = argv
        os.chdir(folder)
    count, = struct.unpack('<I', data[80:84])
    assert count == 12 and len(data) == 84 + 50 * count
    first = np.frombuffer(data[84:134], '<f4', 12).reshape(4, 3)
    near(float(first[0] @ np.cross(first[2] - first[1], first[3] - first[1])), 4)


# ---------- SVGPath

HEART = 'M0 -3C2 -7 9 -5 8 0C7 4 2 6 0 9C-2 6 -7 4 -8 0C-9 -5 -2 -7 0 -3Z'


@says('The d of an SVG path, as an icon has it: curves, or filled flats if closed with Z, holes as SVG fills them.')
def _():
    near(area(SVGPath('M0 0H10V10H0Z')), 100)
    near(area(SVGPath('m0 0h10v10h-10z m2 2v6h6v-6z')), 64)  # the other way round is a hole
    near(area(SVGPath('M0 0H10V10H0Z M2 2H8V8H2Z')), 100)  # the same way round is not
    near(area(SVGPath('M0 0L10 0 10 10 0 10 0 0')), 100)  # ends at its start
    curve = SVGPath('M0 0 C 10 0 10 10 20 10')
    assert curve.dimension == 1 and (curve * Sphere(r=2)).dimension == 3
    same(SVGPath('M0 0Q5 0 5 5T10 10'), SVGPath('M0 0q5 0 5 5 0 5 5 5'))
    same(SVGPath('M0 0C0 5 5 5 5 0S10-5 10 0'), SVGPath('M0 0c0 5 5 5 5 0 0-5 5-5 5 0'))
    near(area(SVGPath('M.5.5-3 4L9e0 9 2E1-1z')), area(SVGPath('M 0.5 0.5 L -3 4 L 9 9 L 20 -1 Z')))
    circle = 'M0 0a5 5 0 1110 0 5 5 0 11-10 0z'  # flags run together
    near(area(SVGPath(circle) @ Scale(10)), pi * 2500, 7)
    ring = (SVGPath(circle) @ Scale(10)).flats[0].outline.to_polygons()[0]
    middles = (ring + np.roll(ring, 1, 0)) / 2
    off = 50 - np.linalg.norm(middles - (50, 0), axis=1)
    assert .01 < off.max() <= .0201, off.max()  # as far off as allowed, and no more
    near(area(SVGPath('M0 0A1 1 0 0 1 20 0Z')), pi * 50, 1)  # radii too small to reach grow
    fails(lambda: SVGPath('M0 0L5'), 'L needs a number at position 6')
    fails(lambda: SVGPath('L5 5'), 'starts with M')
    fails(lambda: SVGPath('M0 0 X'), "no command 'X'")
    fails(lambda: SVGPath('M0 0 a5 5 0 2 0 9 9'), '0 or 1')
    fails(lambda: SVGPath('M0 0H9V9Z M20 0H30'), 'closed and some are not')
    fails(lambda: SVGPath('M0 0'), 'nothing is drawn')


@says('y is turned up, so it stands as on screen. This times Line(z=5) is a heart:',
      "SVGPath('M0 -3C2 -7 9 -5 8 0C7 4 2 6 0 9C-2 6 -7 4 -8 0C-9 -5 -2 -7 0 -3Z')")
def _():
    box(SVGPath('M1 2H4V6Z'), (1, -6, 0), (4, -2, 0))
    heart = SVGPath(HEART)
    near(heart.min[1], -9)  # the tip is at the bottom
    assert 4 < heart.max[1] < 6
    assert (heart * Line(z=5)).dimension == 3


@says()
def shapes_work_in_every_thread():
    from threading import Thread
    done = []
    work = lambda: [done.append((soften(Cube(9 + i) - Disc(1) * Line(z=20)) + Cube(1)).volume) for i in range(9)]
    threads = [Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(done) == 36 and len({round(volume, 9) for volume in done}) == 9


# ---------- running them

def sentences_without_a_test():
    tree = ast.parse(SPEC)
    kinds = ast.Module, ast.ClassDef, ast.FunctionDef
    text = [ast.get_docstring(node) or '' for node in ast.walk(tree) if isinstance(node, kinds)]
    tokens = tokenize.generate_tokens(io.StringIO(SPEC).readline)
    text += [token.string.lstrip('# ') for token in tokens if token.type == tokenize.COMMENT and '----' not in token.string]
    text = re.sub(r'\s+', ' ', ' | '.join(text)).replace('also after | @', 'also after @').replace('at least 16. They', 'at least 16. | They')
    quotes = sorted({re.sub(r'\s+', ' ', quote) for group, _ in tests for quote in group}, key=len, reverse=True)
    for quote in quotes:
        assert quote in text, f'not in the spec: {quote}'
        text = text.replace(quote, '|')
    no_test_needed = '', 'So with', 'So with *', 'Saber: 3D models for printing, as algebra on sets of points'
    return [rest.strip() for rest in text.split('|') if rest.strip(' .,;') not in no_test_needed]


def names_that_differ():
    spec = {node.name: node for node in ast.parse(SPEC).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    out = sorted(set(spec) ^ set(saber.__all__) - {'submit'})  # that is only an error
    for name, node in spec.items():  # of overloads this is the last one
        if isinstance(node, ast.FunctionDef) and name not in out:
            real, args = inspect.getfullargspec(inspect.unwrap(getattr(saber, name))), node.args
            wanted = [a.arg for a in args.args], args.vararg and args.vararg.arg, [a.arg for a in args.kwonlyargs]
            if wanted != (real.args, real.varargs, real.kwonlyargs):
                out.append(f'{name}: {wanted} in the spec, {real.args, real.varargs, real.kwonlyargs} in the code')
    return out


def run():
    import contextlib
    bad = 0
    for sentences, test in tests:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                test()
        except Exception as error:
            bad += 1
            frames = [f for f in inspect.getinnerframes(error.__traceback__) if f.filename == __file__ and f.function not in ('near', 'box', 'same', 'fails', 'run')]
            print(f'  line {frames[-1].lineno if frames else 0}: {type(error).__name__} {error} | {" ".join(sentences)[:70]}')
    untested, differ = sentences_without_a_test(), names_that_differ()
    print(f'spec: {len(tests)} tests, {bad} bad', *(['| no test for', untested] if untested else []),
          *(['| not the same in spec and code:', differ] if differ else []))
    return bad + len(untested) + len(differ)
