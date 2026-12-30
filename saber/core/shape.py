"""a set of points of any dimension, and the operators"""
from functools import reduce

import numpy as np

from .again import drawn_again, remember
from .flat import merged, rings
from .later import Later
from .matrix import Matrix, brief, is_list, is_number, is_point, point, vector
from .solids import ADD, COMMON, CUT

NAMES = 'points', 'a curve', 'a flat', 'a solid'


class Shape:
    """points: arrays of three numbers. curves: arrays of points, joined by straight lines. flats: one for each plane.
    later: a solid that may still have to be worked out, or None. ball: if it is one, a matrix and a center: the ball of radius 1 times the matrix, moved there"""
    ball = recipe = None  # recipe and fine: see again.py
    fine = np.inf
    __array_ufunc__ = None  # so that numpy leaves the operators to this class

    def __init__(self, points=(), curves=(), flats=(), solids=()):  # solids can be done or not
        self.points = [np.array(p) for p in dict.fromkeys(map(vector, points))]
        self.curves, self.flats, solids = list(curves), merged(flats), list(solids)
        solids = [solid if isinstance(solid, Later) else Later(solid) for solid in solids]
        self.later = reduce(lambda a, b: a.step(ADD, b), solids) if solids else None

    @property
    def solid(self):
        return self.later and self.later.done

    @property
    def parts(self):
        """what it has of each dimension"""
        return self.points, self.curves, self.flats, [] if self.later is None else [self.later]

    @property
    def name(self):
        return ' and '.join(name for name, part in zip(NAMES, self.parts) if part) or 'nothing'

    @property
    def dimension(self):
        return max((i for i, part in enumerate(self.parts) if part), default=0)

    @property
    def corners(self):
        flats = [flat.in_space(ring) for flat in self.flats for ring in rings(flat.outline)]
        solids = [mesh(self.solid)[0]] if self.later else []
        out = np.concatenate([np.reshape(self.points, (-1, 3)), *self.curves, *flats, *solids])
        if not len(out):
            raise ValueError('nothing is left of this shape')
        return out

    @property
    def min(self):
        return vector(self.corners.min(0))

    @property
    def max(self):
        return vector(self.corners.max(0))

    @property
    def volume(self):
        return self.solid.volume() if self.later else 0.0

    def __repr__(self):
        size = ' x '.join(f'{b - a:.4g}' for a, b in zip(self.min, self.max)) if any(self.parts) else ''
        return f'<{self.name} {size}>'

    def __add__(self, other):
        return added(self, as_shape(other))

    def __radd__(self, other):
        return as_shape(other) + self

    def __sub__(self, other):
        return cut(self, other, CUT)

    def __and__(self, other):
        return cut(self, other, COMMON)

    def __rsub__(self, other):
        return cut(other, self, CUT)

    def __rand__(self, other):
        return cut(other, self, COMMON)

    def __mul__(self, other):
        from ..change.product import product
        return product(self, as_shape(other, times=True))

    def __rmul__(self, other):
        return as_shape(other, times=True) * self

    def __matmul__(self, matrix):
        if isinstance(matrix, Shape):
            raise TypeError('@ takes a matrix on its right. Two shapes go together with + - & *')
        matrix = Matrix(matrix).array
        if abs(np.linalg.det(matrix)) < 1e-12:
            raise ValueError('this matrix presses everything flat')
        scale = np.linalg.norm(matrix, 2)
        larger = self.recipe and scale > max(1.001, self.fine)
        return turned(drawn_again(self, scale) if larger else self, matrix)


@remember
def added(a, b):
    return Shape(*(x + y for x, y in zip(a.parts, b.parts)))


@remember
def turned(shape, matrix):
    out = Shape([p @ matrix for p in shape.points], [curve @ matrix for curve in shape.curves],
                [flat.turned(matrix) for flat in shape.flats], [solid.moved(matrix) for solid in shape.parts[3]])
    out.ball = shape.ball and tuple(part @ matrix for part in shape.ball)
    return out


def as_shape(x, times=False):
    if isinstance(x, Shape):
        return x
    if is_number(x):
        if x == 0:  # what sum() of no shapes gives
            return Shape()
        hint = f'@ Scale({x}) makes it larger, * (0, 0, {x}) moves it' if times else 'only shapes and points can be added'
        raise TypeError(f'{x} is not a shape: {hint}')
    if isinstance(x, tuple) and x and all(map(is_number, x)):
        if len(x) > 3:
            raise TypeError(f'a point has 2 or 3 numbers, not {len(x)}: + and * of two tuples only join them')
        return Shape([point(x)])
    if isinstance(x, (list, tuple)) and x and all(map(is_point, x)):
        return Shape(map(point, x))
    if is_list(x) and any(isinstance(one, Shape) for one in x):
        raise TypeError('a list of shapes is not a shape. sum([...]) joins them')
    raise TypeError(f'this has to be a shape, a point or a list of points, not {brief.repr(x)}')


def need(x, name, *dimensions):
    """x, if it is a shape of one of these dimensions and nothing else"""
    wanted = ' or '.join(NAMES[d] for d in dimensions)
    if is_list(x):
        x = as_shape(x)
    if not isinstance(x, Shape):
        raise TypeError(f'{name} takes {wanted}, not {brief.repr(x)}')
    if x.dimension not in dimensions or sum(map(bool, x.parts)) != 1:
        raise ValueError(f'{name} takes {wanted}, not {x.name}')
    return x


@remember
def cut(a, b, how):
    """a - b or a & b"""
    a, b = [Shape() if is_number(x) and x == 0 else x for x in (a, b)]
    for x in a, b:
        if not isinstance(x, Shape):
            if is_list(x):
                as_shape(x)  # its error says what to do with a list of shapes
            raise TypeError(f'- and & take a shape on both sides, not {brief.repr(x)}')
    if not any(a.parts) or not any(b.parts):
        return a if how == CUT else Shape()
    if a.dimension != b.dimension or a.dimension < 2 or any(sum(map(bool, x.parts)) > 1 for x in (a, b)):
        raise ValueError(f'- and & need two solids, or two flats in the same plane, not {a.name} and {b.name}. '
                         'flat * Line(z=5) is a solid')
    if a.dimension == 3:
        return Shape(solids=[a.later.step(how, b.later)])
    one, *more = a.flats + b.flats
    if len(more) != 1 or not one.same_plane(more[0]):
        raise ValueError('- and & need two flats in the same plane, and these lie in different ones')
    return Shape(flats=[one.step(how, more[0])])


def bodies(solid):
    """its separate pieces, without crumbs that a boolean left"""
    return [body for body in solid.decompose() if body.volume() > 1e-6]


def mesh(solid):
    """corners, and the three of each triangle"""
    data = solid.to_mesh64()
    return np.array(data.vert_properties[:, :3]), np.array(data.tri_verts, 'i8')
