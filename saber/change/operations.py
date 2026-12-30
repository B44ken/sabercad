"""what the operators can't say"""
from ..core.matrix import is_number, number, spread
from ..core.shape import Shape, as_shape, need


def hull(*shapes):
    shapes = spread(shapes)
    if not shapes:
        raise TypeError('hull needs a shape')
    return Shape('hull', [as_shape(shape) for shape in shapes])


def revolve(flat, angle=360):
    if number(angle, 'angle', 0) > 360:
        raise ValueError('angle goes up to 360')
    return Shape('revolve', [need(flat, 'revolve')], [angle])


def twist(solid, angle):
    return Shape('twist', [need(solid, 'twist')], [number(angle, 'angle')])


def shrink(shape, by):
    return Shape('shrink', [need(shape, 'shrink')], [number(by, 'by', 0)])


def soften(shape, by=1):
    if is_number(shape) and shape == 0:
        return as_shape(0)
    return Shape('soften', [need(shape, 'soften')], [number(by, 'by', 0)])
