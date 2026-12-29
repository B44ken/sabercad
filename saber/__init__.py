import math
import os
import sys
from math import *
from pathlib import Path

from build123d import *

params, dims, shown = {}, [], {}


def param(label, value, min, max, step=1):
    params[label] = {'label': label, 'value': value, 'min': min, 'max': max, 'step': step}
    return value


def dim(label, *what):
    dims.append((label, what))


def show(part, title, place=None):
    shape = part.part if isinstance(part, BuildPart) else part
    if isinstance(shape, (list, tuple)):
        shape = Compound(list(shape))
    shown.update(shape=shape, title=title, place=place)
    folder = os.environ.get('SABER_EXPORT')
    if folder:
        os.makedirs(folder, exist_ok=True)
        export_stl(shape, Path(folder, Path(sys.argv[0]).stem + '.stl'))
