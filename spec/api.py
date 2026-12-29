"""Saber: 3D models for printing, as algebra on sets of points.

Units are mm and degrees. XYZ is right-handed, z is up, the bed is z = 0.
Every shape is a set of points in space and has a dimension: points (0D), curves (1D), flats (2D), solids (3D).
Curves and flats are made in the plane z = 0. Everything is centered on the origin unless you give its points.

    A + B       union
    A - B       difference
    A & B       intersection
    A * B       Minkowski sum: every point of A plus every point of B
    A @ M       matrix product: every point of A times a 3x3 matrix

A point is a tuple, and a list of points is a set of points. So with *

    A * (0, 0, 5)           moves A
    A * [p, q, r]           puts a copy of A at each point
    flat * Line((0, 0, 5))  extrudes it
    curve * Disc(r=2)       is a band with round ends, if both lie in the same plane
    curve * Sphere(r=2)     is a rod with round ends
    flat * Disc(r=2)        grows it by 2 and rounds its corners

* and @ come before + and -, and go from left to right.

    from saber import *

    bottom = Disc(r=46)
    sides = Disc(r=46) - Disc(r=40)
    cup = bottom * Line((0, 0, 4)) + sides * Line((0, 0, 100))
    handle = Arc(center=(0, 0), r=26, start=-115, end=115) @ Facing((1, 0, 0)) * Sphere(r=4) * (0, 55, 52)
    submit(cup + handle, soften=1)
"""

from __future__ import annotations

from collections.abc import Sequence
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

    def __add__(self, other: SetLike) -> Shape: ...
    def __sub__(self, other: Shape) -> Shape:
        """Two solids, or two flats in the same plane. Anything else is an error."""
        ...
    def __and__(self, other: Shape) -> Shape:
        """Like -."""
        ...
    def __mul__(self, other: SetLike) -> Shape: ...
    def __matmul__(self, matrix: Matrix | Rows) -> Shape:
        """Turns around the origin, so turn first and move after."""
        ...

    # so that points may also stand on the left, and sum() works
    def __radd__(self, other: PointLike | int) -> Shape: ...  # the int is the 0 that sum() starts with
    def __rmul__(self, other: PointLike) -> Shape: ...


PointLike = Vec | Sequence[Vec]
SetLike = Shape | PointLike


class Matrix:
    """Three rows: where x, y and z go. Matrix([(0, 1, 0), (0, 0, 1), (1, 0, 0)]) sends x to y, y to z, z to x.
    Plain rows do too, wherever a matrix is asked for. A @ M @ N is A @ (M @ N)."""

    rows: tuple[Vec3, Vec3, Vec3]

    def __init__(self, rows: Rows) -> None: ...
    def __matmul__(self, other: Matrix | Rows) -> Matrix: ...
    def __rmatmul__(self, point: Vec) -> Vec3:
        """(20, 0, 0) @ Turn(z=30) is a point."""
        ...


def Facing(direction: Vec3, up: Vec3 | None = None) -> Matrix:
    """What looked up (+z) looks along direction, and its y points as far towards up as it can.
    up is z, or y if direction is straight up or down. Along direction it is an error."""
    ...


def Turn(x: float = 0, y: float = 0, z: float = 0) -> Matrix:
    """Around the x axis, then y, then z."""
    ...


def Mirror(x: bool = False, y: bool = False, z: bool = False) -> Matrix:
    """Mirror(x=True) swaps left and right."""
    ...


@overload
def Scale(size: float, /) -> Matrix: ...
@overload
def Scale(x: float = 1, y: float = 1, z: float = 1) -> Matrix: ...
def Scale(*size: float, **axes: float) -> Matrix:
    """Disc(r=10) @ Scale(2, 1, 1) is an ellipse."""
    ...


# Round things take exactly one of radius, r, diameter, d. The first plain number is the radius.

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
def Line(*points: Vec, **ends: Vec) -> Shape:
    """From the origin to one point, or through several, with corners. Anywhere in space."""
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
    another, counterclockwise from +x."""
    ...


def Circle(radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
           d: float | None = None) -> Shape:
    """Only the line. The filled one is Disc."""
    ...


def Spline(*points: Vec, closed: bool = False) -> Shape:
    """A smooth curve through the points."""
    ...


# ---------------------------------------------------------------- 2D


def Disc(radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
         d: float | None = None) -> Shape: ...


def Rectangle(width: float, height: float) -> Shape:
    """With round corners: soften(Rectangle(60, 40), 5)."""
    ...


def Square(size: float) -> Shape: ...


@overload
def Polygon(points: Sequence[Vec2], /) -> Shape: ...
@overload
def Polygon(*points: Vec2) -> Shape: ...
def Polygon(*points: object) -> Shape:
    """The corners in order, either way round."""
    ...


def RegularPolygon(sides: int, radius: float | None = None, *, r: float | None = None, diameter: float | None = None,
                   d: float | None = None, flats: float | None = None) -> Shape:
    """Size to the corners, or flats=7 from one flat side to the other, as for a nut."""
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


def Cube(size: float) -> Shape: ...


def RectangularPrism(x: float, y: float, z: float) -> Shape: ...


# ---------------------------------------------------------------- what the operators can't say


def hull(*shapes: SetLike) -> Shape:
    """The smallest convex solid around all of them. hull(Disc(r=5), Disc(r=2) * (0, 0, 3)) is a cone."""
    ...


def revolve(flat: Shape, angle: float = 360) -> Shape:
    """Around the flat's y axis, which becomes z: x is the distance from the axis, y the height.
    The flat has to lie at x >= 0."""
    ...


def shrink(shape: Shape, by: float) -> Shape:
    """Takes away everything closer than by to the outside, of a flat or a solid.
    body - shrink(body, 2) is hollow, with walls of 2."""
    ...


def soften(shape: Shape, by: float) -> Shape:
    """Rounds the outward corners of a flat, or every sharp outward edge of a solid, and bevels those on the bed.
    The size stays. Where by doesn't fit it takes less.
    What must stay sharp is added or cut afterwards: soften(body, 2) - holes."""
    ...


# ---------------------------------------------------------------- in and out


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


def submit(*parts: Shape, title: str = "", soften: float = 0) -> None:
    """The last line of a model. Several parts are printed as separate pieces.
    An error if there is nothing solid, or something flat is left over."""
    ...
