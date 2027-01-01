"""Saber: 3D models for printing, as algebra on sets of points.

Units are mm and degrees. XYZ is right-handed, z is up, the bed is z = 0.
Every shape is a set of points in space and has a dimension: points (0D), curves (1D), flats (2D), solids (3D).
Curves and flats are made in the plane z = 0. Everything is centered on the origin unless you give its points.

    A + B       union
    A - B       difference
    A & B       intersection
    A * B       Minkowski sum: every point of A plus every point of B
    A @ M       matrix product: every point of A times a 3x3 matrix
    A @ [M, N]  a copy of A for each matrix, all joined

A point is a tuple, and a list of points is a set of points. So with *

    A * (0, 0, 5)           moves A
    A * [p, q, r]           puts a copy of A at each point
    flat * Line(z=5)        extrudes it
    curve * Disc(r=2)       is a band with round ends, if both lie in the same plane
    curve * Sphere(r=2)     is a rod with round ends; band and rod reach 2 past the ends of the curve
    flat * Disc(r=2)        grows it by 2 and rounds its corners

sum(parts) is the union of a list of shapes, as fast as one step. The list itself is not a shape.
* and @ come before + and -, and go from left to right.

    from saber import *

    bottom = Disc(r=46)
    sides = Disc(r=46) - Disc(r=40)
    cup = bottom * Line(z=4) + sides * Line(z=100)
    handle = Arc(center=(0, 0), r=26, start=-115, end=115) @ Facing((1, 0, 0)) * Sphere(r=4) * (0, 55, 52)
    mug = soften(cup + handle, 1)
    export(mug)
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Literal, overload

Vec2 = tuple[float, float]  # z = 0
Vec3 = tuple[float, float, float]
Vec = Vec2 | Vec3
Rows = Sequence[Vec3]  # three of them: where x, y and z go


# ---------------------------------------------------------------- the algebra


class Shape:
    """Any set of points. There is one type for all dimensions, because * decides the dimension by the
    directions: Disc * Line is a flat if the line lies in the disc's plane, and a solid if it doesn't."""

    dimension: Literal[0, 1, 2, 3]
    min: Vec3  # the corners of the box around it
    max: Vec3
    volume: float

    def __add__(self, other: SetLike | Zero) -> Shape: ...
    def __sub__(self, other: Shape | Zero) -> Shape:
        """Two solids, or two flats in the same plane. Anything else is an error."""
        ...
    def __and__(self, other: Shape | Zero) -> Shape:
        """Like -."""
        ...
    def __mul__(self, other: SetLike | Zero) -> Shape: ...
    @overload
    def __matmul__(self, matrix: Matrix | Rows) -> Shape:
        """Turns around the origin, so turn first and move after."""
        ...
    @overload
    def __matmul__(self, matrices: Iterable[Matrix | Rows]) -> Shape:
        """The union of A @ M for each: tooth @ [Turn(z=360 * k / 20) for k in range(20)]."""
        ...

    # points may also stand on the left
    def __radd__(self, other: PointLike | Zero) -> Shape: ...
    def __rsub__(self, other: Zero) -> Shape: ...
    def __rand__(self, other: Zero) -> Shape: ...
    def __rmul__(self, other: PointLike | Zero) -> Shape: ...


PointLike = Vec | Sequence[Vec]
SetLike = Shape | PointLike
Zero = int  # only 0, the empty set, because sum() of no shapes gives that


class Matrix:
    """Three rows: where x, y and z go. Matrix([(0, 1, 0), (0, 0, 1), (1, 0, 0)]) sends x to y, y to z, z to x.
    Plain rows do too, wherever a matrix is asked for. A @ M @ N is A @ (M @ N)."""

    rows: tuple[Vec3, Vec3, Vec3]

    def __init__(self, rows: Rows) -> None: ...
    def __matmul__(self, other: Matrix | Rows) -> Matrix: ...
    def __rmatmul__(self, point: Vec) -> Vec3:
        """(20, 0, 0) @ Turn(z=30) is a point."""
        ...


I: Matrix  # changes nothing: half @ [I, Mirror.Y] is a half and its mirror image


def Facing(direction: Vec3, up: Vec3 | None = None) -> Matrix:
    """What looked up (+z) looks along direction, and its y points as far towards up as it can.
    up is z, or y if direction is straight up or down. Along direction it is an error."""
    ...


def Turn(x: float = 0, y: float = 0, z: float = 0) -> Matrix:
    """Around the x axis, then y, then z."""
    ...


class Mirror:
    """Mirror(x=True) swaps left and right. Mirror.X is short for it, and so are Mirror.Y and Mirror.Z."""

    X: Matrix
    Y: Matrix
    Z: Matrix

    def __new__(cls, x: bool = False, y: bool = False, z: bool = False) -> Matrix: ...


@overload
def Scale(size: float, /) -> Matrix: ...
@overload
def Scale(size: Vec3, /) -> Matrix: ...
@overload
def Scale(x: float = 1, y: float = 1, z: float = 1) -> Matrix: ...
def Scale(*size: float | Vec3, **axes: float) -> Matrix:
    """Disc(r=10) @ Scale(2, 1, 1) is an ellipse. Scale((2, 1, 1)) does the same."""
    ...


def precision(mm: float = 0.02) -> None:
    """How far a curve may be off, at its final size. It holds for the whole script,
    so it comes first, before any shape."""
    ...


# Round things have as many sides as it takes to be at most precision mm off at the final size, also after
# @ Scale, and at least 16. They take exactly one of radius, r, diameter, d. The first plain number is the radius.

# ---------------------------------------------------------------- 0D


def Point(x: float, y: float, z: float = 0) -> Shape:
    """Rarely needed, a tuple does the same."""
    ...


def Grid(nx: int, ny: int, dx: float, dy: float | None = None) -> Shape:
    """nx by ny points, dx and dy apart. dy is dx if left out."""
    ...


def Ring(count: int, radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
         d: float | None = None, start: float = 0) -> Shape:
    """Points around the origin, the first at the angle start."""
    ...


# ---------------------------------------------------------------- 1D


@overload
def Line(end: Vec, /) -> Shape: ...
@overload
def Line(*points: Vec) -> Shape: ...
@overload
def Line(*, start: Vec = (0, 0, 0), end: Vec) -> Shape: ...
@overload
def Line(*, x: float = 0, y: float = 0, z: float = 0) -> Shape: ...
def Line(*points: Vec, **how: object) -> Shape:
    """From the origin to one point, or through several, with corners. Anywhere in space.
    Line(z=5) is Line((0, 0, 5)), straight up."""
    ...


@overload
def Arc(start: Vec, mid: Vec, end: Vec) -> Shape: ...
@overload
def Arc(*, start: Vec, end: Vec, radius: float, clockwise: bool = False) -> Shape: ...
@overload
def Arc(*, start: Vec, end: Vec, r: float, clockwise: bool = False) -> Shape: ...
@overload
def Arc(*, center: Vec = (0, 0), radius: float, start: float, end: float) -> Shape: ...
@overload
def Arc(*, center: Vec = (0, 0), r: float, start: float, end: float) -> Shape: ...
def Arc(*points: Vec, **how: object) -> Shape:
    """Through three points; or between two, the shorter way round; or around a center from one angle to
    another, counterclockwise from +x: start=270, end=90 is the right half."""
    ...


def Circle(radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
           d: float | None = None) -> Shape:
    """Only the line. The filled one is Disc."""
    ...


def Spline(*points: Vec, closed: bool = False) -> Shape:
    """A smooth curve through the points."""
    ...


def Curve(f: Callable[[float], Vec], start: float = 0, end: float = 1) -> Shape:
    """The curve through f(t) for t from start to end, within precision. @ Scale afterwards scales that too.
    One that ends where it starts is closed. It may not jump. A gear's tooth, its side an involute from
    the circle b to the radius tip, where w is half its angle at b:
    def side(i):
        t = i * sqrt((tip / b) ** 2 - 1)
        return b * (cos(w - t) - t * sin(w - t)), b * (sin(w - t) + t * cos(w - t))
    tooth = hull((0, 0), Curve(side) @ [I, Mirror.Y])"""
    ...


def SVGPath(d: str) -> Shape:
    """The d of an SVG path, as an icon has it: curves, or filled flats if closed with Z, holes as SVG fills them.
    y is turned up, so it stands as on screen. This times Line(z=5) is a heart:
    SVGPath('M0 -3C2 -7 9 -5 8 0C7 4 2 6 0 9C-2 6 -7 4 -8 0C-9 -5 -2 -7 0 -3Z')"""
    ...


# ---------------------------------------------------------------- 2D


def Disc(radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
         d: float | None = None) -> Shape: ...


def Rectangle(width: float, height: float) -> Shape:
    """With round corners: soften(Rectangle(60, 40), 5)."""
    ...


def Square(size: float) -> Shape: ...


@overload
def Polygon(points: Sequence[Vec], /) -> Shape: ...
@overload
def Polygon(*points: Vec) -> Shape: ...
def Polygon(*points: object) -> Shape:
    """The corners in order, either way round, all at z = 0."""
    ...


def RegularPolygon(sides: int, radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
                   d: float | None = None, flats: float | None = None) -> Shape:
    """The first corner is at +x. Size to the corners, or flats=7 from one flat side to the other, as for a nut."""
    ...


def Slot(line: Shape, width: float) -> Shape:
    """The same as line * Disc(d=width). The round ends reach width / 2 past the line."""
    ...


def Text(text: str, size: float, *, bold: bool = False) -> Shape:
    """size is the height of a capital letter."""
    ...


# ---------------------------------------------------------------- 3D


def Sphere(radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
           d: float | None = None) -> Shape: ...


def Cylinder(*, h: float, r: float | None = None, r2: float | None = None, d: float | None = None,
             d2: float | None = None) -> Shape:
    """On z = 0, r at the bottom and r2 at z = h, which is r if left out; 0 is a point. d and d2 do too.
    A countersunk hole: Disc(d=4.5) * Line(z=-20) + Cylinder(h=2.25, d=4.5, d2=9) * (0, 0, -2.25)"""
    ...


def Cube(size: float) -> Shape: ...


def RectangularPrism(x: float, y: float, z: float) -> Shape: ...


def Thread(radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
           d: float | None = None, pitch: float, length: float) -> Shape:
    """The threaded core of a screw, right-handed, from z = 0 up. Metric: M10 is Thread(d=10, pitch=1.5, length=20).
    A nut is cut with a little more room: part - Thread(d=10.4, pitch=1.5, length=20)."""
    ...


# ---------------------------------------------------------------- what the operators can't say


@overload
def hull(shapes: Iterable[SetLike], /) -> Shape: ...
@overload
def hull(*shapes: SetLike) -> Shape: ...
def hull(*shapes: object) -> Shape:
    """The smallest convex solid around all of them, or flat if they all lie in one plane. hull(parts) takes a list too.
    hull(Sphere(r=5), Sphere(r=2) * (20, 0, 0)) is a rounded arm that gets thinner."""
    ...


def revolve(flat: Shape, angle: float = 360) -> Shape:
    """Around the flat's y axis, which becomes z: x is the distance from the axis, y the height.
    The flat has to lie in the plane z = 0, at x >= 0."""
    ...


def twist(solid: Shape, angle: float) -> Shape:
    """Each point turns around the z axis, counterclockwise, by an angle that grows evenly with its height: 0 at the lowest
    point, angle at the highest. A gear * Line(z=15) twisted by 16 is a helical gear."""
    ...


def shrink(shape: Shape, by: float) -> Shape:
    """Takes away everything closer than by to the outside, of a flat or a solid.
    body - shrink(body, 2) is hollow, with walls of 2."""
    ...


def soften(shape: Shape | Zero, by: float = 1, inside: bool = False) -> Shape:
    """All that a ball inside of a solid gets to: shrink(body, by) * Sphere(by). Of a flat, all that a disc gets to.
    Outward corners and edges get round, flat sides stay where they are, and what is thinner than 2 * by goes.
    Without by it is 1 mm.
    inside=True fills what a ball outside doesn't get into as well: shrink(body * Sphere(by), 2 * by) * Sphere(by).
    So inward edges get round too, and gaps narrower than 2 * by close.
    What must stay sharp is added or cut afterwards: soften(body, 2) - holes."""
    ...


# ---------------------------------------------------------------- in and out


@overload
def param(label: str, value: int, min: int, max: int, step: int = 1) -> int: ...
@overload
def param(label: str, value: float, min: float, max: float, step: float = 1) -> float: ...
def param(label: str, value: float, min: float, max: float, step: float = 1) -> float:
    """A number the customer can change. Gives back the value."""
    ...


@overload
def dim(label: str, axis: Literal["x", "y", "z"], /) -> None: ...
@overload
def dim(label: str, start: Vec, end: Vec, /) -> None: ...
def dim(label: str, *what: object) -> None:
    """Shows a size in the picture: the overall one along an axis, or from one point to another."""
    ...


@overload
def export(parts: Iterable[Shape | Zero], /, *, title: str = "", file: str | None = None) -> None: ...
@overload
def export(*parts: Shape | Zero, title: str = "", file: str | None = None) -> None: ...
def export(*parts: object, title: str = "", file: str | None = None) -> None:
    """The last line of a model. export(a, b) is export(a + b). Pieces that don't touch are printed separately.
    It takes a list of parts too: export(map(soften, parts)).
    An error if there is nothing solid, or something flat is left over.
    Writes file, or without it an STL named after the script: gear.py gives gear.stl."""
    ...
