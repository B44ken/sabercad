"""points, matrices, and clear errors for what is neither. A point is a row, and the matrix stands on its right"""
from math import cos, hypot, isfinite, radians, sin


def brief(x):
    """a value for an error message, not longer than a line"""
    from reprlib import Repr  # only here: most scripts have no mistake, and it takes time to load
    short = Repr()
    short.maxlist = short.maxtuple = 3
    short.maxother = short.maxstring = 60
    return short.repr(x)


def is_number(x):
    return hasattr(type(x), '__float__') and not isinstance(x, bool) and not hasattr(x, '__len__')


def is_point(x):
    return isinstance(x, tuple) and len(x) in (2, 3) and all(map(is_number, x))


def number(x, name, above=None):
    if not is_number(x) or not isfinite(x):
        raise TypeError(f'{name} has to be a number, not {brief(x)}')
    if above is not None and x <= above:
        raise ValueError(f'{name} has to be more than {above}, not {x}')
    return float(x)


def is_list(x):
    """anything that holds several, but one point"""
    return hasattr(type(x), '__iter__') and not isinstance(x, str) and not is_point(x)


def spread(shapes):
    """what a function got that takes any number of shapes: f(a, b) or f([a, b])"""
    return list(shapes[0]) if len(shapes) == 1 and is_list(shapes[0]) else shapes


def point(x, name='a point', sizes=(2, 3)):
    if not is_point(x) or len(x) not in sizes:
        raise TypeError(f'{name} is a tuple of {" or ".join(map(str, sizes))} numbers, not {brief(x)}')
    return (*map(float, x), 0.0)[:3]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


class Matrix:
    def __init__(self, rows):
        if isinstance(rows, Matrix):
            rows = rows.rows
        if is_point(rows):
            raise TypeError(f'@ takes a matrix, not a direction. Use @ Facing({rows})')
        if not isinstance(rows, (list, tuple)) or len(rows) != 3 or not all(is_point(r) and len(r) == 3 for r in rows):
            raise TypeError(f'a matrix is three rows of three numbers, where x, y and z go, not {brief(rows)}')
        self.rows = tuple(point(row) for row in rows)

    def of(self, point):
        return tuple(dot(point, column) for column in zip(*self.rows))

    def __matmul__(self, other):
        other = Matrix(other)
        return Matrix([other.of(row) for row in self.rows])

    def __rmatmul__(self, left):
        if not is_point(left):
            raise TypeError(f'only a shape, a matrix or one point can be turned, not {brief(left)}')
        return self.of(point(left))

    def __repr__(self):
        return f'Matrix({[tuple(round(x, 4) for x in row) for row in self.rows]})'


SHARE = 1e-9  # as in engine/core/fineness.blood


def Facing(direction, up=None):
    direction = point(direction, 'direction', (3,))
    up = None if up is None else point(up, 'up', (3,))
    if not any(direction) or up is not None and not any(up):
        raise ValueError('(0, 0, 0) is no direction')
    z = tuple(x / hypot(*direction) for x in direction)
    up = up or ((0, 0, 1) if hypot(z[0], z[1]) > SHARE else (0, 1, 0))
    y = tuple(a - dot(up, z) * b for a, b in zip(up, z))
    if hypot(*y) < SHARE * hypot(*up):
        raise ValueError('up lies along direction, so it does not say which way is up')
    y = tuple(x / hypot(*y) for x in y)
    return Matrix([cross(y, z), y, z])


I = Matrix([(1, 0, 0), (0, 1, 0), (0, 0, 1)])


def Turn(x=0, y=0, z=0):
    out = Matrix([(1, 0, 0), (0, 1, 0), (0, 0, 1)])
    for axis, angle in enumerate((x, y, z)):
        angle = radians(number(angle, 'an angle'))
        a, b = (axis + 1) % 3, (axis + 2) % 3
        turn = [[float(i == k) for k in range(3)] for i in range(3)]
        turn[a][a] = turn[b][b] = cos(angle)
        turn[a][b], turn[b][a] = sin(angle), -sin(angle)
        out = out @ [tuple(row) for row in turn]
    return Matrix([tuple(0.0 if abs(x) < SHARE else x for x in row) for row in out.rows])  # 90 degrees are exact


class Reflections:  # no plain function: MicroPython's can't hold X, Y and Z
    def __call__(self, x=False, y=False, z=False):
        if not all(isinstance(axis, bool) for axis in (x, y, z)) or not (x or y or z):
            raise TypeError('say which: Mirror(x=True), y=True or z=True')
        return Scale(*(-1 if axis else 1 for axis in (x, y, z)))


def Scale(*size, **axes):
    if len(size) == 1 and is_point(size[0]):
        size = size[0]
    if len(size) == 1 and not axes:
        size *= 3
    left = 'xyz'[len(size):]
    if not size and not axes or len(size) > 3 or set(axes) - set(left):
        raise TypeError('Scale(2), Scale(2, 1, 1), Scale((2, 1, 1)) or Scale(x=2)')
    x, y, z = (number(s, 'a scale') for s in (*size, *(axes.get(axis, 1) for axis in left)))
    return Matrix([(x, 0, 0), (0, y, 0), (0, 0, z)])



Mirror = Reflections()
Mirror.X, Mirror.Y, Mirror.Z = Mirror(x=True), Mirror(y=True), Mirror(z=True)
