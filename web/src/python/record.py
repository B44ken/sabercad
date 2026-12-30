"""runs a script and writes down every step in it that gives a shape. run/translate.ts put a call of op, call or update around
each place where that can happen, with the number of the place. They do just what stood there before"""
import io
import json
import sys
from collections import OrderedDict

import js
import saber
from saber import Matrix, Shape, export, hull, param
from saber.core.matrix import is_point, point
from saber.output import shown

MAKERS = {getattr(saber, name): name for name in saber.__all__ if callable(getattr(saber, name))}
MOST = 20000  # steps that are written down

notes, params, paths = [], [], {}
running = []  # the places that are being worked out right now
path = ()  # the calls that led here


def op(place, a, sign, b):
    running.append(place)
    if sign == '@':
        out = a @ b
    elif sign == '*':
        out = a * b
    elif sign == '+':
        out = a + b
    elif sign == '-':
        out = a - b
    else:
        out = a & b
    running.pop()
    if isinstance(out, Shape):
        note(place, sign, (a, Matrix(b) if sign == '@' else b), out)
    elif isinstance(out, Matrix):
        out.said = said(a) + said(b)
    return out


def update(place, a, sign, b):
    """a += b"""
    if isinstance(a, Shape) or isinstance(b, Shape) or isinstance(a, Matrix):
        return op(place, a, sign, b)
    if sign == '+':
        a += b
    elif sign == '*':
        a *= b
    elif sign == '-':
        a -= b
    elif sign == '&':
        a &= b
    else:
        a @= b
    return a


def call(*args, **more):
    global path
    place, f, *args = args
    depth, before = len(running), path
    running.append(place)
    name = MAKERS.get(f) if hashable(f) else None
    seen = None
    if f is sum or f is hull or f is export:
        if args and not isinstance(args[0], (Shape, list, tuple)) and hasattr(type(args[0]), '__iter__'):
            seen = []
            args[0] = passing(args[0], seen)
    elif f is map and hashable(args[0]) and args[0] in MAKERS:
        args[0] = named(place, args[0])
    elif not name:
        path = (path[:path.index(place)] if place in path else path) + (place,)
    out = f(*args, **more)
    path = before
    del running[depth:]
    if f is param:
        params.append((place, *args, more))
    if seen is not None:
        args[0] = seen
    if f is export:
        note(place, 'export', args, shown['shape'])
    elif isinstance(out, Shape) and (name or f is sum):
        note(place, name or 'sum', args, out, more)
    elif isinstance(out, Matrix) and name:
        out.said = [[name, [plain(x) for x in args], {key: plain(x) for key, x in more.items()}]]
    return out


def passing(items, seen):
    for one in items:
        seen.append(one)
        yield one


def named(place, f):
    return lambda *args: call(place, f, *args)


def hashable(f):
    return not isinstance(f, (list, dict, set, Shape))


def said(x):
    """the turns that made a matrix, as they stand in the script"""
    return getattr(x, 'said', None) or [['Matrix', [[list(row) for row in Matrix(x).rows]], {}]]


def plain(x):
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    if isinstance(x, (list, tuple)):
        return [plain(one) for one in x]
    return None


def note(place, name, args, out, more={}):
    if len(notes) < MOST:
        notes.append([place, paths.setdefault(path, len(paths)), name, [told(x) for x in args],
                      {key: told(x) for key, x in more.items()}, out.at])


def told(x):
    if isinstance(x, Shape):
        return {'shape': x.at}
    if isinstance(x, Matrix):
        return {'rows': x.rows, 'said': said(x)}
    if is_point(x):
        return {'points': [point(x)]}
    if isinstance(x, (list, tuple)):
        if x and all(map(is_point, x)):
            return {'points': [point(one) for one in x]}
        return {'list': [told(one) for one in x]}
    return x if x is None or isinstance(x, (bool, int, float, str)) else str(type(x))


def told_error(wrong, place):
    text = io.StringIO()
    sys.print_exception(wrong, text)
    return dict(kind=type(wrong).__name__, text=str(wrong), trace=text.getvalue(), place=place)


def run(code):
    """everything there is to know about a script, as JSON"""
    global path
    try:
        code = compile(code, 'model.py', 'exec')
    except SyntaxError as wrong:
        return json.dumps(dict(error=told_error(wrong, None), kept=True))  # the shapes of the run before are still there
    js.saber.forget()
    path = ()
    for one in notes, params, paths, running, shown['params'], shown['dims']:
        one.clear()
    shown.update(shape=None, title='')
    error = None
    space = dict(__name__='__main__', _saber_op=op, _saber_call=call, _saber_update=update, _saber_list=lambda *all: list(all),
                 _saber_tuple=lambda *all: all, _saber_set=lambda *all: set(all), _saber_dict=lambda *all: OrderedDict(all))
    try:
        exec(code, space)
    except SystemExit:
        pass
    except BaseException as wrong:
        error = told_error(wrong, running[-1] if running else None)
    return json.dumps(dict(notes=notes, error=error, dims=shown['dims'], shape=shown['shape'].at if shown['shape'] else None,
                           params=[[place, [plain(x) for x in args], {key: plain(x) for key, x in more.items()}]
                                   for place, *args, more in params]))
