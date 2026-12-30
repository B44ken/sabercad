"""params, dimensions, and the finished model as an STL file"""
import sys
from collections.abc import Iterable
from pathlib import Path

import numpy as np

from .core.matrix import is_number, number, point, vector
from .core.shape import NAMES, Shape, mesh

shown = {'params': [], 'dims': [], 'parts': [], 'title': ''}  # for whoever runs the script


def text(x, name):
    if not isinstance(x, str):
        raise TypeError(f'{name} is a text, not {x!r}')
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
        shown['dims'].append((label, *(vector(point(p)) for p in what)))
    else:
        raise TypeError("dim takes 'x', 'y' or 'z', or two points")


def export(*parts, title='', file=None, **other):
    if other:
        raise TypeError(f'export has no {", ".join(other)}, only title and file. Rounding comes before: export(soften(part, 1))')
    text(title, 'title')
    groups = [part if isinstance(part, Iterable) else [part] for part in parts]
    parts = [part for group in groups for part in group if not (is_number(part) and part == 0)]
    if not parts:
        raise ValueError('nothing solid to print: export needs a part')
    for part in parts:
        check(part)
    shown.update(parts=parts, title=title)
    write(parts, file or (Path(sys.argv[0]).stem or 'out') + '.stl')


def submit(*_, **__):  # its old name
    raise TypeError('submit is called export now')


def check(part):
    if not isinstance(part, Shape):
        raise TypeError(f'export takes shapes, not {part!r}')
    if part.volume < 1e-9:
        raise ValueError(f'nothing solid to print: {part.name} has no volume. flat * Line(z=5) has')
    flats = [flat for flat in part.flats if not covered(flat, part.solid)]
    left = NAMES[2] if flats else NAMES[1] if part.curves else NAMES[0] if part.points else None
    if left:
        raise ValueError(f'{left} is left over next to the solid. It has no volume, so it cannot be printed')


def covered(flat, solid):
    """whether the solid touches all of the flat, on one side or the other"""
    seen = solid.translate(-flat.origin).transform(np.column_stack([flat.rows, np.zeros(3)]))
    return (flat.outline - seen.slice(1e-5) - seen.slice(-1e-5)).area() < 1e-4 * max(1, flat.outline.area())


def write(parts, file):
    corners = np.concatenate([points[triangles] for points, triangles in (mesh(part.solid) for part in parts)])
    out = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
    data = np.zeros(len(corners), [('out', '<f4', 3), ('corners', '<f4', (3, 3)), ('unused', '<u2')])
    data['out'], data['corners'] = out, corners
    with open(file, 'wb') as opened:
        opened.write(b'saber'.ljust(80, b'\0') + np.uint32(len(data)).astype('<u4').tobytes() + data.tobytes())
    size = np.ptp(corners.reshape(-1, 3), axis=0).round(1)
    volume = sum(part.volume for part in parts) / 1000
    print(f'{file}: size {size} mm, {volume:.0f} cm3, {len(data):,} triangles')
