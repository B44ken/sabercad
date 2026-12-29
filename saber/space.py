"""points, directions and places, with build123d's names and behaviour"""
from enum import Enum, auto
from math import acos, asin, atan2, cos, degrees, hypot, radians, sin, sqrt

TOLERANCE = 1e-6


class Unsupported(BaseException):
    """this layer can't do it, or can't be sure. not an Exception, so that a model's own `except` doesn't swallow it"""
    last = None

    def __init__(self, what):
        super().__init__(what)
        Unsupported.last = self


class Known:
    """asked for something of build123d that is not here, it says so in a way that a model can't swallow"""
    __slots__ = ()

    def __getattr__(self, name):
        if name[0] == '_':
            raise AttributeError(name)
        raise Unsupported(f'{type(self).__name__}.{name}')


class Align(Enum):
    MIN = auto()
    CENTER = auto()
    MAX = auto()
    NONE = None


Mode = Enum('Mode', 'ADD SUBTRACT INTERSECT REPLACE PRIVATE')
GeomType = Enum('GeomType', 'PLANE CYLINDER CONE SPHERE TORUS BEZIER BSPLINE REVOLUTION EXTRUSION OFFSET LINE CIRCLE '
                            'ELLIPSE HYPERBOLA PARABOLA OTHER')
SortBy = Enum('SortBy', 'LENGTH RADIUS AREA VOLUME DISTANCE')
Select = Enum('Select', 'ALL LAST NEW')
Kind = Enum('Kind', 'ARC INTERSECTION TANGENT')
Keep = Enum('Keep', 'ALL TOP BOTTOM BOTH INSIDE OUTSIDE')
CenterOf = Enum('CenterOf', 'GEOMETRY MASS BOUNDING_BOX')


def _three(args, kwargs=None):
    if len(args) == 1 and isinstance(args[0], Vector):
        return args[0].X, args[0].Y, args[0].Z
    if kwargs:
        if set(kwargs) - {'X', 'Y', 'Z'}:
            raise Unsupported(f'Vector({", ".join(kwargs)})')
        args = [*args, 0, 0, 0][:3]
        for i, name in enumerate('XYZ'):
            args[i] = kwargs.get(name, args[i])
    if len(args) == 1:
        args = tuple(args[0])
    if len(args) == 2:
        return float(args[0]), float(args[1]), 0.0
    if not args:
        return 0.0, 0.0, 0.0
    x, y, z = args
    return float(x), float(y), float(z)


class Vector(Known):
    __slots__ = 'X', 'Y', 'Z'

    def __init__(self, *args, **kwargs):
        if len(args) == 3 and not kwargs:
            x, y, z = args
            self.X, self.Y, self.Z = float(x), float(y), float(z)
        else:
            self.X, self.Y, self.Z = _three(args, kwargs)

    def __iter__(self):
        return iter((self.X, self.Y, self.Z))

    @property
    def length(self):
        return sqrt(self.X * self.X + self.Y * self.Y + self.Z * self.Z)

    def cross(self, other):
        x, y, z = (other.X, other.Y, other.Z) if isinstance(other, Vector) else _three((other,))
        return Vector(self.Y * z - self.Z * y, self.Z * x - self.X * z, self.X * y - self.Y * x)

    def dot(self, other):
        x, y, z = (other.X, other.Y, other.Z) if isinstance(other, Vector) else _three((other,))
        return self.X * x + self.Y * y + self.Z * z

    def __add__(self, other):
        x, y, z = _three((other,))
        return Vector(self.X + x, self.Y + y, self.Z + z)

    __radd__ = add = __add__

    def __sub__(self, other):
        x, y, z = _three((other,))
        return Vector(self.X - x, self.Y - y, self.Z - z)

    sub = __sub__

    def __mul__(self, by):
        return Vector(self.X * by, self.Y * by, self.Z * by)

    __rmul__ = multiply = __mul__

    def __truediv__(self, by):
        return Vector(self.X / by, self.Y / by, self.Z / by)

    def __neg__(self):
        return Vector(-self.X, -self.Y, -self.Z)

    reverse = __neg__

    def __abs__(self):
        return self.length

    def normalized(self):
        length = self.length
        if length < 1e-12:
            raise ValueError('a vector of no length has no direction')
        return self / length

    def center(self):
        return self

    def get_angle(self, other):
        a, b = self.normalized(), Vector(other).normalized()
        return degrees(atan2(a.cross(b).length, a.dot(b)))

    def rotate(self, axis, angle):
        return axis.turned(angle).turn(self)  # only the direction of the axis counts, as in build123d

    def _key(self):
        return round(self.X, 6) + 0.0, round(self.Y, 6) + 0.0, round(self.Z, 6) + 0.0

    def __eq__(self, other):
        if not isinstance(other, Vector):
            return NotImplemented
        return max(abs(self.X - other.X), abs(self.Y - other.Y), abs(self.Z - other.Z)) < TOLERANCE

    def __hash__(self):
        return hash(self._key())

    def __round__(self, digits=None):
        return Vector(*(round(value, digits) for value in self))

    def __repr__(self):
        return f'Vector({self.X:.6g}, {self.Y:.6g}, {self.Z:.6g})'


class Location(Known):
    """a turn, as the three rows of a matrix, and then a move"""
    __slots__ = 'rows', 'at'
    ONE = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)

    def __init__(self, *args):
        self.rows, self.at = self.ONE, (0.0, 0.0, 0.0)
        if not args:
            return
        first = args[0]
        if isinstance(first, Plane):
            first = first.location
        if isinstance(first, Location) and len(args) == 1:
            self.rows, self.at = first.rows, first.at
        elif isinstance(first, Location) or len(args) > 2:
            raise Unsupported('Location made from these arguments')
        else:
            self.at = _three((first,))
            if len(args) == 2:
                turn = args[1]
                self.rows = _euler(0, 0, turn) if isinstance(turn, (int, float)) else _euler(*_three((turn,)))

    @classmethod
    def of(cls, rows, at):
        new = Location()
        new.rows, new.at = rows, at
        return new

    @property
    def position(self):
        return Vector(*self.at)

    @property
    def orientation(self):
        (a, b, c), (_, _, f), (_, _, i) = self.rows
        if abs(c) > 1 - 1e-12:
            raise Unsupported('orientation of a location turned 90 degrees about y')
        return Vector(degrees(atan2(-f, i)), degrees(asin(c)), degrees(atan2(-b, a)))

    def axis(self, column):
        return Axis(self.at, tuple(row[column] for row in self.rows))

    x_axis = property(lambda self: self.axis(0))
    y_axis = property(lambda self: self.axis(1))
    z_axis = property(lambda self: self.axis(2))

    def turn(self, vector):
        x, y, z = _three((vector,))
        return Vector(*(a * x + b * y + c * z for a, b, c in self.rows))

    def point(self, vector):
        x, y, z = _three((vector,))
        return Vector(*(a * x + b * y + c * z + d for (a, b, c), d in zip(self.rows, self.at)))

    def inverse(self):
        rows = tuple(zip(*self.rows))
        x, y, z = self.at
        return Location.of(rows, tuple(-(a * x + b * y + c * z) for a, b, c in rows))

    def __mul__(self, other):
        if isinstance(other, Location):
            columns = tuple(zip(*other.rows))
            rows = tuple(tuple(a * x + b * y + c * z for x, y, z in columns) for a, b, c in self.rows)
            return Location.of(rows, tuple(self.point(other.at)))
        if isinstance(other, Plane):
            return other.moved(self)
        if hasattr(type(other), 'moved'):
            return other.moved(self)
        if isinstance(other, (list, tuple)) and not all(isinstance(item, (int, float)) for item in other):
            return [self * item for item in other]
        raise Unsupported(f'Location * {type(other).__name__}')

    def __eq__(self, other):
        if not isinstance(other, Location):
            return NotImplemented
        mine, theirs = [*self.at, *sum(self.rows, ())], [*other.at, *sum(other.rows, ())]
        return all(abs(a - b) < TOLERANCE for a, b in zip(mine, theirs))

    def __hash__(self):
        return hash(self.position)

    def center(self):
        return self.position

    def __repr__(self):
        return f'Location({self.position}, {self.rows})'

    @property
    def still(self):
        return self.rows == self.ONE


def _euler(x, y, z):
    """turned about x, then about the new y, then about the new z"""
    # quarter turns come out exact, so that flat stays flat
    def both(angle):
        quarter = angle / 90
        if quarter == int(quarter):
            return ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0))[int(quarter) % 4]
        return cos(radians(angle)), sin(radians(angle))
    (cx, sx), (cy, sy), (cz, sz) = both(x), both(y), both(z)
    return ((cy * cz, -cy * sz, sy),
            (cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy),
            (sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy))


class Pos(Location):
    __slots__ = ()

    def __init__(self, *args, **kwargs):
        super().__init__(_three(args, kwargs))


class Rotation(Location):
    __slots__ = ()

    def __init__(self, *args, **kwargs):
        super().__init__((0, 0, 0), _three(args, kwargs))


Rot = Rotation


class _Axes(type):
    X = property(lambda cls: cls((0, 0, 0), (1, 0, 0)))
    Y = property(lambda cls: cls((0, 0, 0), (0, 1, 0)))
    Z = property(lambda cls: cls((0, 0, 0), (0, 0, 1)))


class Axis(Known, metaclass=_Axes):
    def __init__(self, origin=None, direction=None):
        if direction is None:
            if getattr(origin, 'geom_type', None) != GeomType.LINE:
                raise Unsupported('Axis made from this')
            origin, direction = origin.position_at(0), origin.tangent_at(0)
        self.position, self.direction = Vector(origin), Vector(direction).normalized()

    @property
    def location(self):
        return Plane(self).location

    def turned(self, angle):
        """the location that turns things about this axis"""
        x, y, z = self.direction
        c, s = _euler(0, 0, angle)[0][0], _euler(0, 0, angle)[1][0]
        k = 1 - c
        rows = ((c + x * x * k, x * y * k - z * s, x * z * k + y * s),
                (y * x * k + z * s, c + y * y * k, y * z * k - x * s),
                (z * x * k - y * s, z * y * k + x * s, c + z * z * k))
        turn = Location.of(rows, (0.0, 0.0, 0.0))
        return Location.of(rows, tuple(self.position - turn.point(self.position)))

    def along(self, point):
        return (Vector(point) - self.position).dot(self.direction)

    def is_parallel(self, other, angular_tolerance=1e-5):
        return self.direction.cross(other.direction).length <= radians(angular_tolerance)

    def is_coaxial(self, other, angular_tolerance=1e-5, linear_tolerance=1e-5):
        away = other.position - self.position
        return self.is_parallel(other, angular_tolerance) and away.cross(self.direction).length <= linear_tolerance

    def reverse(self):
        return Axis(self.position, -self.direction)

    __neg__ = reverse

    def __repr__(self):
        return f'Axis({self.position}, {self.direction})'


def _any_x(z):
    """the x direction OCC picks for a plane that was only given its normal"""
    x, y, z = z
    a, b, c = abs(x), abs(y), abs(z)
    if b <= a and b <= c:
        return Vector(-z, 0, x) if a > c else Vector(z, 0, -x)
    if a <= b and a <= c:
        return Vector(0, -z, y) if b > c else Vector(0, z, -y)
    return Vector(-y, x, 0) if a > b else Vector(y, -x, 0)


class _Planes(type):
    pass


for _names, _x, _z in (('XY top', (1, 0, 0), (0, 0, 1)), ('YZ right', (0, 1, 0), (1, 0, 0)), ('ZX', (0, 0, 1), (0, 1, 0)),
                       ('XZ front', (1, 0, 0), (0, -1, 0)), ('YX', (0, 1, 0), (0, 0, -1)), ('ZY', (0, 0, 1), (-1, 0, 0)),
                       ('back', (-1, 0, 0), (0, 1, 0)), ('left', (0, -1, 0), (-1, 0, 0)), ('bottom', (1, 0, 0), (0, 0, -1))):
    for _name in _names.split():
        setattr(_Planes, _name, property(lambda cls, x=_x, z=_z: cls((0, 0, 0), x, z)))


class Plane(Known, metaclass=_Planes):
    def __init__(self, origin=(0, 0, 0), x_dir=None, z_dir=(0, 0, 1)):
        if isinstance(origin, Plane):
            origin = origin.location
        if isinstance(origin, Location):
            if x_dir is not None:
                raise Unsupported('Plane(location, x_dir)')
            self.location = Location.of(origin.rows, origin.at)
            return
        if isinstance(origin, Axis):
            origin, z_dir = origin.position, origin.direction
        elif hasattr(type(origin), 'workplane'):
            origin, own, z_dir = origin.workplane()
            x_dir = own if x_dir is None else x_dir
        z = Vector(z_dir).normalized()
        x = _any_x(z) if x_dir is None else Vector(x_dir)
        y = z.cross(x)  # a slanted x_dir is laid flat into the plane, like gp_Ax3 does
        if y.length < 1e-9:
            raise ValueError('x_dir and z_dir must not be parallel')
        y = y.normalized()
        x = y.cross(z)
        self.location = Location.of(tuple(zip(x, y, z)), _three((origin,)))

    origin = property(lambda self: self.location.position)
    x_dir = property(lambda self: self.location.x_axis.direction)
    y_dir = property(lambda self: self.location.y_axis.direction)
    z_dir = property(lambda self: self.location.z_axis.direction)

    def offset(self, amount):
        return Plane(self.origin + self.z_dir * amount, self.x_dir, self.z_dir)

    def rotated(self, rotation=(0, 0, 0), ordering=None):
        if ordering is not None:
            raise Unsupported('Plane.rotated(ordering)')
        return Plane(self.location * (rotation if isinstance(rotation, Location) else Rotation(*rotation)))

    def moved(self, location):
        return Plane(self.location * Location(location))  # in the plane's own frame, as in build123d

    def shift_origin(self, point):
        point = Vector(point)
        if abs((point - self.origin).dot(self.z_dir)) > TOLERANCE:
            raise ValueError('the point is not on the plane')
        return Plane(point, self.x_dir, self.z_dir)

    def __neg__(self):
        return Plane(self.origin, self.x_dir, -self.z_dir)

    reverse = __neg__

    def __mul__(self, other):
        return self.location * other

    def _through(self, location, thing):
        if isinstance(thing, (Plane, Axis)):
            raise Unsupported(f'{type(thing).__name__} to or from local coordinates')
        if hasattr(type(thing), 'moved'):
            return thing.moved(location)
        return location * thing if isinstance(thing, Location) else location.point(thing)

    def to_local_coords(self, thing):
        return self._through(self.location.inverse(), thing)

    def from_local_coords(self, thing):
        return self._through(self.location, thing)

    def contains(self, point, tolerance=TOLERANCE):
        if isinstance(point, Axis):
            raise Unsupported('Plane.contains(axis)')
        return abs((Vector(point) - self.origin).dot(self.z_dir)) <= tolerance

    def __eq__(self, other):
        return self.location == other.location if isinstance(other, Plane) else NotImplemented

    def __hash__(self):
        return hash(self.location)

    def __repr__(self):
        return f'Plane({self.origin}, {self.x_dir}, {self.z_dir})'


class BoundBox(Known):
    def __init__(self, low, high):
        self.min, self.max = Vector(low), Vector(high)

    size = property(lambda self: self.max - self.min)
    diagonal = property(lambda self: self.size.length)

    def center(self):
        return (self.min + self.max) / 2

    def to_align_offset(self, align):
        out = []
        for low, high, how in zip(self.min, self.max, align if isinstance(align, tuple) else (align,) * 3):
            out.append({Align.MIN: -low, Align.CENTER: -(low + high) / 2, Align.MAX: -high}.get(how, 0.0))
        return Vector(*out)

    def __repr__(self):
        return f'BoundBox({self.min}, {self.max})'
