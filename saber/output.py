"""params, dimensions, and the finished model as an STL file"""
import sys
from os.path import basename, splitext

from .core.engine import ask, numbers
from .core.matrix import brief, number, point, spread
from .core.shape import as_shape

shown = {'params': [], 'dims': [], 'shape': None, 'title': ''}  # for whoever runs the script


def text(x, name):
    if not isinstance(x, str):
        raise TypeError(f'{name} is a text, not {brief.repr(x)}')
    return x


def param(label, value, min, max, step=1):
    text(label, 'label')
    number(step, 'step', 0)
    if not number(min, 'min') <= number(value, 'value') <= number(max, 'max'):
        raise ValueError(f'{label}: {value} is not between {min} and {max}')
    shown['params'].append(dict(label=label, value=value, min=min, max=max, step=step))
    return value


def dim(label, *what):
    text(label, 'label')
    if what in (('x',), ('y',), ('z',)):
        shown['dims'].append((label, *what))
    elif len(what) == 2:
        shown['dims'].append((label, *map(point, what)))
    else:
        raise TypeError("dim takes 'x', 'y' or 'z', or two points")


def export(*parts, title='', file=None, **other):
    if other:
        raise TypeError(f'export has no {", ".join(other)}, only title and file. Rounding comes before: export(soften(part, 1))')
    text(title, 'title')
    shape = sum(map(as_shape, spread(parts)), as_shape(0))
    ask('printable', shape.at)
    shown.update(shape=shape, title=title)
    file = file or (splitext(basename(sys.argv[0]))[0] or 'out') + '.stl'
    data = ask('stl', shape.at)
    with open(file, 'wb') as opened:
        opened.write(data)
    *size, volume = numbers('size', shape.at)
    print(f'{file}: size {" x ".join(f"{x:.1f}" for x in size)} mm, {volume / 1000:.0f} cm3, {len(data) // 50 - 1:,} triangles')


def submit(*_, **__):  # its old name
    raise TypeError('submit is called export now')
