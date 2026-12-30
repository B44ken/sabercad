"""a set of points of any dimension, and the operators"""
from .engine import ask, drop, make, numbers
from .matrix import Matrix, brief, is_list, is_number, is_point, number, point

started = False  # whether the script has made a shape
off = 0.0  # mm that a curve may be off, for what Python makes itself


def precision(mm=0.02):
    global off
    if started:
        raise ValueError('precision comes first, before any shape')
    off = number(mm, 'mm', 0)
    make('precision', numbers=[off])


def begin():
    """a script starts: at the import, and in the browser before each run"""
    global started
    started = False
    precision()


class Shape:
    at = 0  # its number in the engine. 0 is the empty shape

    def __init__(self, what, shapes=(), numbers=(), text='', font=b''):
        global started
        self.at = make(what, [shape.at for shape in shapes], numbers, text, font)
        started = True

    def __del__(self, drop=drop):
        if self.at:
            drop(self.at)

    @property
    def dimension(self):
        return int(numbers('dimension', self.at)[0])

    @property
    def min(self):
        return tuple(numbers('box', self.at)[:3])

    @property
    def max(self):
        return tuple(numbers('box', self.at)[3:])

    @property
    def volume(self):
        return numbers('volume', self.at)[0]

    def __repr__(self):
        name = ask('name', self.at).decode()
        size = '' if name == 'nothing' else ' x '.join(f'{b - a:.4g}' for a, b in zip(self.min, self.max))
        return f'<{name} {size}>'

    def __add__(self, other):
        return Shape('add', (self, as_shape(other)))

    def __radd__(self, other):
        return as_shape(other) + self

    def __sub__(self, other):
        return cut('cut', self, other)

    def __and__(self, other):
        return cut('common', self, other)

    def __rsub__(self, other):
        return cut('cut', other, self)

    def __rand__(self, other):
        return cut('common', other, self)

    def __mul__(self, other):
        return Shape('times', (self, as_shape(other, times=True)))

    def __rmul__(self, other):
        return as_shape(other, times=True) * self

    def __matmul__(self, matrix):
        if isinstance(matrix, Shape):
            raise TypeError('@ takes a matrix on its right. Two shapes go together with + - & *')
        if several(matrix):
            return sum(copies(self, matrix))
        return Shape('turned', [self], [x for row in Matrix(matrix).rows for x in row])


def several(matrices):
    """whether @ got a list of matrices or a generator of them, and not the three rows of one"""
    if isinstance(matrices, list):
        return not matrices or not all(map(is_point, matrices))
    return hasattr(matrices, '__next__')


def copies(shape, matrices):
    """one for each matrix"""
    out = []
    for i, one in enumerate(matrices):
        try:
            one = Matrix(one)
        except (TypeError, ValueError):
            raise TypeError(f'@ got a list, so each in it has to be a matrix, but item {i} is {brief(one)}')
        out.append(shape @ one)
    if not out:
        raise ValueError('@ got an empty list of matrices')
    return out


def cut(what, a, b):
    a, b = (points_shape([]) if is_number(x) and x == 0 else x for x in (a, b))
    for x in a, b:
        if not isinstance(x, Shape):
            if is_list(x):
                as_shape(x)  # its error says what to do with a list of shapes
            raise TypeError(f'- and & take a shape on both sides, not {brief(x)}')
    return Shape(what, (a, b))


def points_shape(points):
    return Shape('points', numbers=[x for p in points for x in p])


def as_shape(x, times=False):
    if isinstance(x, Shape):
        return x
    if is_number(x):
        if x == 0:  # what sum() of no shapes gives
            return points_shape([])
        hint = f'@ Scale({x}) makes it larger, * (0, 0, {x}) moves it' if times else 'only shapes and points can be added'
        raise TypeError(f'{x} is not a shape: {hint}')
    if isinstance(x, tuple) and x and all(map(is_number, x)):
        if len(x) > 3:
            raise TypeError(f'a point has 2 or 3 numbers, not {len(x)}: + and * of two tuples only join them')
        return points_shape([point(x)])
    if isinstance(x, (list, tuple)) and x and all(map(is_point, x)):
        return points_shape(map(point, x))
    if is_list(x) and any(isinstance(one, Shape) for one in x):
        raise TypeError('a list of shapes is not a shape. sum([...]) joins them')
    raise TypeError(f'this has to be a shape, a point or a list of points, not {brief(x)}')


def need(x, name):
    """x, if it is a shape. the engine looks at its dimension"""
    if is_list(x):
        x = as_shape(x)
    if not isinstance(x, Shape):
        raise TypeError(f'{name} takes a shape, not {brief(x)}')
    return x


begin()
