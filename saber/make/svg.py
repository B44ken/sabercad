"""outlines and curves from the d of an SVG path. here it is read, with every point as it is on the sheet, and the engine draws it"""
from ..core.matrix import brief
from ..core.shape import Shape

SAME = 1e-6  # as in engine/core/fineness.blood
TAKES = dict(M=2, L=2, H=1, V=1, C=6, S=4, Q=4, T=2, A=7, Z=0)  # numbers after each command


def wrong(what, d, at):
    return ValueError(f'SVGPath: {what} at position {at}: {d[max(0, at - 12):at]!r} then {d[at:at + 12]!r}')


def commands(d):
    """(letter, its numbers, where it stands), with a letter for every repeat"""
    import re  # only here, as it takes time to load
    skip = re.compile(r'\s*,?\s*')
    number = re.compile(r'[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')
    at, letter = skip.match(d).end(), None
    while at < len(d):
        start = at
        if d[at].isalpha():
            letter, at = d[at], at + 1
            if letter.upper() not in TAKES:
                raise wrong(f'there is no command {letter!r}', d, start)
        elif letter is None or letter in 'Zz':
            raise wrong('a command is missing', d, at)
        numbers = []
        for i in range(TAKES[letter.upper()]):
            at = skip.match(d, at).end()
            flag = letter in 'Aa' and i in (3, 4)  # one digit, which need not stand apart from what follows
            found = re.compile('[01]').match(d, at) if flag else number.match(d, at)
            if not found:
                raise wrong(f'{letter} needs {"0 or 1" if flag else "a number"}', d, at)
            numbers.append(float(found[0]))
            at = found.end()
        yield letter, numbers, start
        letter = {'M': 'L', 'm': 'l'}.get(letter, letter)
        at = skip.match(d, at).end()


def pieces(d):
    """[where it starts in d, whether it ends with Z, its points], each point as x, y; and what the engine draws: 0 and a start,
    1 to 3 and as many points of a line or a bezier curve, or 4 and an arc"""
    parts, drawn = [], []
    now = start = control = 0, 0
    before = ''
    for letter, n, at in commands(d):
        kind = letter.upper()
        if not before and kind != 'M':
            raise wrong('a path starts with M', d, at)
        x, y = now if letter.islower() else (0, 0)
        if kind == 'H':
            n, kind = [n[0], now[1] - y], 'L'
        elif kind == 'V':
            n, kind = [now[0] - x, n[0]], 'L'
        points = n[5:] if kind == 'A' else n
        p = [(x + a, y + b) for a, b in zip(points[::2], points[1::2])]
        if kind == 'M' or before == 'Z' and kind != 'Z':  # after Z it goes on from where the last one started
            start = p[0] if kind == 'M' else start
            now = start
            parts.append([at, False, [now]])
            drawn += [0, *now]
        if kind == 'Z':
            parts[-1][1], now = True, start
        elif kind != 'M':
            if kind in 'ST':  # the control point before, mirrored
                near = before in {'S': 'CS', 'T': 'QT'}[kind]
                p.insert(0, tuple(2 * a - b for a, b in zip(now, control)) if near else now)
            drawn += [4, *n[:5], *p[0]] if kind == 'A' else [len(p), *(a for point in p for a in point)]
            parts[-1][2] += p
            control, now = p[-2] if len(p) > 1 else None, p[-1]
        before = letter.upper()
    return parts, drawn


def SVGPath(d):
    if not isinstance(d, str):
        raise TypeError(f'SVGPath takes the d of a path as a string, not {brief(d)}')
    parts, drawn = pieces(d)
    ends = set()
    for at, closed, points in parts:
        if len(set(points)) > 1:  # SVG draws nothing for one point
            ends.add(closed or all(abs(a - b) < SAME for a, b in zip(points[0], points[-1])))
        if len(ends) > 1:
            raise wrong('some parts are closed and some are not (Z closes one)', d, at)
    if not ends:
        raise ValueError(f'SVGPath: nothing is drawn by {d[:40]!r}')
    return Shape('svg', numbers=[ends.pop(), *drawn])
