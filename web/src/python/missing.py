"""what CPython has and MicroPython doesn't, as far as saber and its scripts need it. it runs first"""
import builtins
import math
import os.path
import sys

from collections import OrderedDict

import js

# run/translate.ts writes these where MicroPython can't read [*a, b], or would forget the order of a dict
builtins._saber_list = lambda *all: list(all)
builtins._saber_tuple = lambda *all: all
builtins._saber_set = lambda *all: set(all)
builtins._saber_dict = lambda *all: OrderedDict(all)

_hasattr = builtins.hasattr
_NUMBERS = int, float, bool
_LISTS = [list, tuple, dict, set, frozenset, range, map, zip, filter, enumerate, reversed, bytes, str,
          type(x for x in ()), type({}.items()), type(iter([])), type(iter({})), type(iter(range(1)))]


def hasattr(x, name):
    if name == '__float__' and x in _NUMBERS or name == '__iter__' and x in _LISTS:
        return True
    return _hasattr(x, name)


builtins.hasattr = hasattr


class Module:
    def __init__(self, name, **has):
        self.__name__ = name
        for key, value in has.items():
            setattr(self, key, value)
        sys.modules[name] = self


def hypot(*sides):
    return math.sqrt(sum(x * x for x in sides))


def dist(a, b):
    return hypot(*(x - y for x, y in zip(a, b)))


def prod(numbers, start=1):
    for x in numbers:
        start *= x
    return start


def comb(n, k):
    return prod(range(n - k + 1, n + 1)) // prod(range(1, k + 1)) if 0 <= k <= n else 0


def splitext(path):
    dot = path.rfind('.')
    return (path[:dot], path[dot:]) if dot > path.rfind('/') + 1 else (path, '')


_more = dict(hypot=hypot, dist=dist, prod=prod, comb=comb, tau=2 * math.pi, inf=float('inf'), nan=float('nan'))
Module('math', **dict({name: getattr(math, name) for name in dir(math) if name[0] != '_'}, **_more))
sys.path.insert(0, '/lib')  # before the random of MicroPython
sys.modules.pop('random', None)
Module('types', ModuleType=(type(sys), Module))
os.path.splitext = splitext
os.devnull = '/dev/null'
Module('typing', **{name: object for name in (
    'Any', 'Callable', 'Iterable', 'Iterator', 'List', 'Literal', 'NamedTuple', 'Optional', 'Sequence', 'Tuple', 'Union')})


class Match:
    def __init__(self, found):
        self.at, *self.texts = found

    def __getitem__(self, i):
        return self.texts[i]

    def group(self, i=0):
        return self.texts[i]

    def groups(self):
        return tuple(self.texts[1:])

    def start(self):
        return self.at

    def end(self):
        return self.at + len(self.texts[0])


class Pattern:
    """a regular expression, as the browser understands it"""

    def __init__(self, pattern):
        self.pattern = pattern

    def look(self, text, at, right_there):
        found = js.saber.look(self.pattern, text, at, right_there)
        return Match(list(found)) if found else None

    def match(self, text, at=0):
        return self.look(text, at, True)

    def fullmatch(self, text):
        found = self.match(text)
        return found if found and found.end() == len(text) else None

    def search(self, text, at=0):
        return self.look(text, at, False)

    def finditer(self, text):
        at = 0
        while at <= len(text):
            found = self.search(text, at)
            if not found:
                return
            yield found
            at = max(found.end(), found.start() + 1)

    def findall(self, text):
        return [one[0] if len(one.texts) < 2 else one[1] if len(one.texts) == 2 else one.groups() for one in self.finditer(text)]

    def split(self, text):
        out, at = [], 0
        for one in self.finditer(text):
            out.append(text[at:one.start()])
            at = one.end()
        return out + [text[at:]]

    def sub(self, new, text):
        out, at = '', 0
        for one in self.finditer(text):
            out += text[at:one.start()] + (new(one) if callable(new) else new)
            at = one.end()
        return out + text[at:]


Module('re', compile=Pattern, **{name: lambda pattern, *more, name=name: getattr(Pattern(pattern), name)(*more)
                                 for name in ('match', 'fullmatch', 'search', 'finditer', 'findall', 'split', 'sub')})


class Repr:
    """short texts for error messages"""
    maxlist = maxtuple = maxother = maxstring = 60

    def repr(self, x):
        if isinstance(x, (list, tuple)):
            most, (left, right) = self.maxlist, '[]' if isinstance(x, list) else '()'
            parts = [self.repr(one) for one in x[:most]] + ['...'] * (len(x) > most)
            return left + ', '.join(parts) + (',' if right == ')' and len(x) == 1 else '') + right
        text = repr(x)
        return text if len(text) <= self.maxother else text[:28] + '...' + text[-29:]


Module('reprlib', Repr=Repr)
