"""points, matrices, and clear errors for what is neither. A point is a row, and the matrix stands on its right"""
import reprlib
from collections.abc import Iterable
from math import cos, radians, sin

import numpy as np


brief = reprlib.Repr()  # a value for an error message, not longer than a line
brief.maxlist = brief.maxtuple = 3
brief.maxother = brief.maxstring = 60


def is_number(x):
    return isinstance(x, (int, float, np.number)) and not isinstance(x, bool)


def is_point(x):
    return isinstance(x, tuple) and len(x) in (2, 3) and all(map(is_number, x))


def number(x, name, above=None):
    if not is_number(x) or not np.isfinite(x):
        raise TypeError(f'{name} has to be a number, not {brief.repr(x)}')
    if above is not None and x <= above:
        raise ValueError(f'{name} has to be more than {above}, not {x}')
    return float(x)


def is_list(x):
    """anything that holds several, but one point"""
    return isinstance(x, Iterable) and not isinstance(x, (str, np.ndarray)) and not is_point(x)


def spread(shapes):
    """what a function got that takes any number of shapes: f(a, b) or f([a, b])"""
    return list(shapes[0]) if len(shapes) == 1 and is_list(shapes[0]) else shapes


def point(x, name='a point', sizes=(2, 3)):
    if not is_point(x) or len(x) not in sizes:
        raise TypeError(f'{name} is a tuple of {" or ".join(map(str, sizes))} numbers, not {brief.repr(x)}')
    return np.array([*map(float, x), 0.0][:3])


def vector(row):
    return tuple(float(x) for x in row)


class Matrix:
    def __init__(self, rows):
        if isinstance(rows, Matrix):
            rows = rows.rows
        if is_point(rows):
            raise TypeError(f'@ takes a matrix, not a direction. Use @ Facing({rows})')
        if not isinstance(rows, (list, tuple)) or len(rows) != 3 or not all(is_point(r) and len(r) == 3 for r in rows):
            raise TypeError(f'a matrix is three rows of three numbers, where x, y and z go, not {brief.repr(rows)}')
        self.rows = tuple(vector(row) for row in rows)

    @classmethod
    def of(cls, array):
        return cls([vector(row) for row in array])

    @property
    def array(self):
        return np.array(self.rows)

    def __matmul__(self, other):
        return Matrix.of(self.array @ Matrix(other).array)

    def __rmatmul__(self, left):
        if not is_point(left):
            raise TypeError(f'only a shape, a matrix or one point can be turned, not {brief.repr(left)}')
        return vector(point(left) @ self.array)

    def __repr__(self):
        return f'Matrix({[tuple(round(x, 4) for x in row) for row in self.rows]})'


def frame(direction, up=None):
    """where x, y and z go if z goes along direction and y as far towards up as it can"""
    z = direction / np.linalg.norm(direction)
    if up is None:
        up = np.array((0, 0, 1.0)) if np.hypot(z[0], z[1]) > 1e-9 else np.array((0, 1.0, 0))
    y = up - (up @ z) * z
    if np.linalg.norm(y) < 1e-9 * np.linalg.norm(up):
        raise ValueError('up lies along direction, so it does not say which way is up')
    y /= np.linalg.norm(y)
    return np.array([np.cross(y, z), y, z])


def Facing(direction, up=None):
    direction = point(direction, 'direction', (3,))
    up = None if up is None else point(up, 'up', (3,))
    if not direction.any() or up is not None and not up.any():
        raise ValueError('(0, 0, 0) is no direction')
    return Matrix.of(frame(direction, up))


def Turn(x=0, y=0, z=0):
    out = np.eye(3)
    for axis, angle in enumerate((x, y, z)):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        angle = radians(number(angle, 'an angle'))
        turn = np.eye(3)
        turn[a, a] = turn[b, b] = cos(angle)
        turn[a, b], turn[b, a] = sin(angle), -sin(angle)
        out = out @ turn
    return Matrix.of(np.where(abs(out) < 1e-15, 0, out))  # 90 degrees are exact


def Mirror(x=False, y=False, z=False):
    if not all(isinstance(axis, bool) for axis in (x, y, z)) or not (x or y or z):
        raise TypeError('say which: Mirror(x=True), y=True or z=True')
    return Matrix.of(np.diag([-1.0 if axis else 1.0 for axis in (x, y, z)]))


def Scale(*size, **axes):
    if len(size) == 1 and is_point(size[0]):
        size = size[0]
    if len(size) == 1 and not axes:
        size *= 3
    left = 'xyz'[len(size):]
    if not size and not axes or len(size) > 3 or set(axes) - set(left):
        raise TypeError('Scale(2), Scale(2, 1, 1), Scale((2, 1, 1)) or Scale(x=2)')
    return Matrix.of(np.diag([number(s, 'a scale') for s in (*size, *(axes.get(axis, 1) for axis in left))]))
