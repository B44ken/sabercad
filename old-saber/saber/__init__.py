import math
import os
import sys
from math import *
from pathlib import Path

ON_BUILD123D = 'SABER_BUILD123D' in os.environ
if ON_BUILD123D:
    from build123d import *
else:
    from .cad import *

params, dims, shown = {}, [], {}
_folder = os.getcwd()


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


def _say(kind, problem):
    if kind is NameError:  # most likely a name of build123d that is not here
        problem = problem.name
    why = f'not supported: {problem}' if kind.__name__ in ('Unsupported', 'NameError') else (
        f'after an error, in the model or in saber: {kind.__name__}: {problem}')
    print(f'saber: falling back to build123d, {why}', file=sys.stderr, flush=True)


def _again(kind, problem, trace):
    """what the small layer can't do starts over on build123d. so does what fails, which then fails for real or doesn't"""
    if issubclass(kind, (KeyboardInterrupt, SyntaxError)) or kind.__name__ == 'Mistake' or sys.argv[0] in ('', '-'):  # typed or piped in, it can't start over
        return sys.__excepthook__(kind, problem, trace)
    _say(kind, problem)
    os.chdir(_folder)
    os.execve(sys.executable, [sys.executable, *sys.orig_argv[1:]], os.environ | {'SABER_BUILD123D': '1'})


if not ON_BUILD123D:
    sys.excepthook = _again
