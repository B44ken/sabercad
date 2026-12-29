"""fillets and chamfers. across an edge the two faces next to it are lines or arcs that meet in a corner, and a fillet is a circle
that touches both. that section goes along the edge, and is taken away, or added in an inside corner. sketches have these too,
their corners are the edges that go down"""
import sys
from math import atan2, ceil, cos, pi, sin

import numpy as np
from manifold3d import Manifold, OpType, triangulate

from .curves import steps
from .flat import LINE, Loop, Sketch, grid
from .kernel import Part, number, solid_of
from .making import turned_surface
from .space import GeomType, Location, Plane, Unsupported, Vector

BEYOND = 0.01  # how far cutters reach out of the material
STRAIGHT = 1e-6  # how much less than 1 the dot product of two directions is that count as the same
SLACK = 0.01  # how far a border can be from where it should be, as round faces are flat between the corners of their triangles
SMOOTH = 0.1  # OCC goes on over an edge or a corner that turns less than this
SQUARE = 0.35  # the dot product of two walls up to which OCC cuts a corner with a triangle, about 20 degrees off square


_made = {}  # a model that builds the same part several times has the same work done once. gone when the model is done


class TooLarge(Unsupported):
    """there is no place for a fillet or chamfer of that size"""


def edges_changed(body, edges, how, size):
    """the manifold of `body` with a fillet or chamfer along its edges"""
    if size <= 0:
        raise ValueError('a fillet or chamfer needs a size above 0')
    # like OCC, which skips edges where there is nothing to round
    asked, edges = edges, [edge for edge in dict.fromkeys(edges) if not _smooth(edge)]
    others = [edge for edge in edges if edge.owner is not body]
    if others:  # like those of something that was added to it since
        edges = [*(edge for edge in edges if edge.owner is body), *_again(body, others)]
    short = [edge for edge in edges if edge.length < min(0.02, size / 10)]
    if short:
        joined = _without(body, short)
        rest = _again(joined, [edge for edge in edges if edge not in short])
        if len(rest) > len(edges) - len(short):
            raise TooLarge('a fillet or chamfer that swallows an edge')
        return edges_changed(joined, rest, how, size)
    if not edges:
        raise ValueError(f'nothing to {how}: ' + ('the faces there already go on smoothly' if asked else 'the selection is empty'))
    faces, *mesh = body._known()
    exact = lambda value: tuple(value) if isinstance(value, Vector) else value
    key = (how, size, *((own.shape, own.tobytes()) for own in (*mesh, *(edge.polyline() for edge in edges))),
           *(exact(getattr(face.surface, name)) for face in faces for name in face.surface.__slots__))
    if key not in _made:
        try:
            _made[key] = _changed(body, edges, how, size)
        except TooLarge:
            _made[key] = _fitted(body, edges, how, size)
    return _made[key]


def _fitted(body, edges, how, size):
    """where the size doesn't fit, the largest that does. all edges that meet have the same"""
    last, groups = Unsupported.last, []
    for edge in edges:
        own, keys = [edge], set(edge.keys())
        for group in [group for group in groups if group[1] & keys]:
            groups.remove(group)
            own, keys = [*group[0], *own], keys | group[1]
        groups.append((own, keys))
    groups = [group for group, _ in groups]
    sizes = [size] * len(groups)

    def built(indices, share=1.0):
        """these groups one after the other, None if they don't fit"""
        done = body
        for index in indices:
            own = groups[index] if done is body else _again(done, groups[index])
            try:
                done = Part(solid=_changed(done, own, how, sizes[index] * share))
            except Unsupported as problem:
                if done is body and not isinstance(problem, TooLarge):
                    raise
                return None
            except ValueError:  # none of them is left
                return None
        return done

    def shrink(indices):
        """makes all of these smaller, as much as needed"""
        if built(indices, 0.1) is None:
            if built(indices, 0.001) is None:
                raise last
            raise ValueError(f'{how}: {size:g} mm does not fit, not even a tenth of it. use a smaller size')
        low, high = 0.1, 1.0
        while high - low > 1e-4:
            middle = (low + high) / 2
            low, high = (low, middle) if built(indices, middle) is None else (middle, high)
        for index in indices:
            sizes[index] = low * sizes[index] - SLACK - low * sizes[index] * 1e-3  # as far as _check lets them overlap
    for index in range(len(groups)):
        if built([index]) is None:
            shrink([index])
    clusters = []
    for index in range(len(groups)):
        meeting = [own for own in clusters if any(built([other, index]) is None for other in own)]
        clusters = [own for own in clusters if own not in meeting] + [[*sum(meeting, []), index]]
    for own in clusters:
        if built(own) is None:
            shrink(own)
    done = built(range(len(groups)))
    if done is None:
        raise last
    Unsupported.last = None
    what = 'corner' if isinstance(body, Sketch) else 'edge'
    for own in sorted({round(own, 3) for own in sizes if own < size}):
        count = sum(len(group) for group, other in zip(groups, sizes) if round(other, 3) == own)
        print(f'saber: {how}: {count} {what}{"s" * (count > 1)} got {own:g} mm instead of {size:g}', file=sys.stderr, flush=True)
    return done.solid


def _changed(body, edges, how, size):
    corners = Corners(edges)
    full = corners.full()
    apart = corners.apart(full) if how == 'chamfer' else {}
    chains = corners.chains(apart)
    if full and how == 'fillet':
        # where three edges meet, one goes first, and the others then go around it: that makes the ball in the corner
        first = corners.first(chains, full)
        rest = [edge for edge in corners.chosen if edge not in first]
        if not first or len(Corners(first).full()) >= len(full):
            raise Unsupported('the order in which to fillet edges')
        done = Part(solid=edges_changed(body, first, how, size))
        return edges_changed(done, _again(done, rest), how, size)
    sweeps = [Sweep(corners, chain, up, how, size, apart) for chain, up in chains]
    solid = body.in_place()
    down = [sweep for sweep in sweeps if any(edge in apart.values() for edge, _ in sweep.chain)]
    for sweep in down:  # these go first, the others then go around what they leave
        solid = solid - solid_of(*sweep.solid()) if sweep.convex else solid + solid_of(*sweep.solid())
    solids, inside = {True: [], False: []}, {True: [], False: []}  # what goes, and what is added
    for sweep in sweeps:
        if sweep in down:
            continue
        solids[sweep.convex].append(sweep.solid())
    for key in {key for sweep in sweeps for key in sweep.around}:
        one, two = (sweep for sweep in sweeps if key in sweep.around)
        inside[one.convex].append(solid_of(*one.around[key]) ^ solid_of(*two.around[key]))
    for key in full:
        if key not in apart:
            convex, cut = _corner_cut(corners, key, size)
            solids[convex].append(cut)
    for convex, op in ((False, OpType.Add), (True, OpType.Subtract)):
        if solids[convex]:
            solid = Manifold.batch_boolean([solid, *_joined(solids[convex]), *inside[convex]], op)
    _check(solid, corners, sweeps, full, size)
    return solid


def corners_changed(sketch, corners, how, size):
    """the same for corners of a sketch"""
    wanted = {corner._key() for corner in corners}
    edges = [edge for edge in sketch._edges_down() if any(key in wanted for key in edge.keys())]
    if len(edges) != len(wanted):
        raise Unsupported('a fillet or chamfer of a corner that is no longer there')
    return edges_changed(sketch, edges, how, size).transform(sketch.place.inverse().matrix())


def _without(body, short):
    """the same solid with both ends of some very short edges in one place"""
    faces = body._known()[0]
    points = np.concatenate([face._points() for face in faces])
    names = [tuple(point) for point in (points.round(6) + 0.0).tolist()]
    to = {}
    for edge in short:
        two, one = sorted(edge.keys())  # the same end on both sides of a plate
        to[one] = to.get(two, two)
    exact = dict(zip(names, points.tolist()))
    points = np.array([exact[to.get(name, name)] for name in names])
    points, triangles = np.unique(points, axis=0, return_inverse=True)
    triangles = triangles.reshape(-1, 3)
    first = number(len(faces), lambda i: tuple(getattr(faces[i].surface, name) for name in (
        'kind', 'point', 'way', 'radius', 'goes_around', 'x', 'wide', 'drawn')))
    face = np.repeat(np.arange(len(faces)), [len(face._points()) // 3 for face in faces]) + first
    a, b, c = triangles.T
    keep = (a != b) & (b != c) & (c != a)
    return Part(solid=solid_of(points, triangles[keep], face[keep]))


def _again(body, edges):
    """what is left of the edges after others were rounded"""
    found = []
    for own in body.edges():
        middle = own.spot(0.5)
        if any(edge.geom_type == own.geom_type and edge.holds(middle) for edge in edges):
            found.append(own)
    return found


def _tangent(edge, at_end=False):
    """the direction of an edge at its start or end"""
    if edge.is_line:
        return (edge.data[1] - edge.data[0]).normalized()
    if edge.geom_type != GeomType.CIRCLE:
        return Vector(ways(edge.points)[-1 if at_end else 0])
    _, x, y, start, end = edge.data
    angle = end if at_end else start
    return (y * cos(angle) - x * sin(angle)).normalized()


def _bend(edge):
    """above 0 if the material is inside of the corner, 0 if one face goes on in the other"""
    if edge.bend is None:
        point = edge.ends()[0]
        one, two = (_out(face, point, _tangent(edge)) for face in edge.on)
        edge.bend = one.cross(two).dot(_tangent(edge))
        if one.dot(two) < -0.999:
            raise Unsupported('a fillet or chamfer of a very sharp edge')
    return edge.bend


def _out(face, point, along):
    """the way out of a face at an end of an edge that goes along there"""
    out = face.out_at(point)
    if face.kind != GeomType.OTHER:
        return out
    # the triangles of a free face are a little off
    return (out - along * out.dot(along)).normalized()


def _smooth(edge):
    return abs(_bend(edge)) < sin(SMOOTH)


class Corners:
    """the chosen edges, and where they meet others"""

    def __init__(self, edges):
        self.chosen, self._at, self._stars = dict.fromkeys(edges), {}, {}
        todo = list(edges)
        for edge in todo:  # like in OCC it goes on where the next edge is in line with this one
            for at_end, key in enumerate(edge.keys()):
                along = _tangent(edge, at_end) * (1 if at_end else -1)
                for other in self.star(key, edge)[0]:
                    if other not in self.chosen and not edge.is_closed and _leaving(other, key).dot(along) > cos(SMOOTH):
                        self.chosen[other] = None
                        todo.append(other)

    def _ending(self, face, key):
        if face not in self._at:
            own = self._at[face] = {}
            for edge in face._edges:
                for end in set(edge.keys()):
                    own.setdefault(end, []).append(edge)
        return self._at[face].get(key, ())

    def star(self, key, edge=None):
        """the edges that end in a corner, without those where a face goes on smoothly, and the faces around it. `edge`: one of
        them"""
        if key not in self._stars:
            found, faces = {}, list(edge.on)
            for face in faces:
                for other in self._ending(face, key):
                    if other not in found:
                        found[other] = None
                        faces += [own for own in other.on if own not in faces]
            self._stars[key] = [other for other in found if not _smooth(other)], faces
        return self._stars[key]

    def _chosen_at(self, key):
        return [edge for edge in self.star(key)[0] if edge in self.chosen]

    def full(self):
        """the corners where three chosen edges meet"""
        return [key for key in self._stars if len(self._chosen_at(key)) > 2]

    def apart(self, full):
        """the corners where two chamfers go around the end of a third one that stands on their face, and stay apart from each
        other, as {corner: that third edge}. it is of the other kind, or between walls with a wide angle"""
        found = {}
        for key in full:
            edges, faces = self.star(key)
            for edge in edges if len(edges) == 3 else ():
                one, two = (_bend(other) > 0 for other in edges if other is not edge)
                face, = (face for face in faces if face not in edge.on)
                if one == two and face.is_planar and edge.is_line and face.surface.way.cross(_tangent(edge)).length < 1e-6:
                    outs = [wall.out_at(Vector(*key)) for wall in edge.on]
                    if (_bend(edge) > 0) != one or outs[0].dot(outs[1]) > SQUARE:
                        found[key] = edge
        return found

    def first(self, chains, full):
        """edges, so that there is one at the corners where three meet. where that isn't possible in one go, not at all of them"""
        choice, order, first, done = {}, {}, [], set()
        for key in full:
            edges = self._chosen_at(key)
            if len(self.star(key)[0]) > 3:
                raise Unsupported('a fillet of more than three edges that meet in a corner')
            # the one inside corner of three, or the one outside corner
            outside = [edge for edge in edges if _bend(edge) > 0]
            odd = [edge for edge in edges if (edge in outside) == (len(outside) == 1)] if len(outside) in (1, 2) else edges
            choice[key] = odd
            for edge in odd:
                one, two = (other for other in edges if other is not edge)
                # the others can go around it in a flat face, best if it is square to that and has many edges to round
                around = [sum(other in self.chosen for other in face._edges) for face in one.on if face in two.on
                          and face.is_planar and face.surface.way.cross(_tangent(edge)).length < 1e-6]
                way = _tangent(edge)._key()
                order[edge] = len(odd) > 1, -max(around, default=0), max(way, tuple(-by + 0.0 for by in way))
        ways = list(order.values())
        needed = {way for free, _, way in ways if not free}  # best all in the same direction
        for chain, _ in sorted(chains, key=lambda chain: min((free, way not in needed, slanted, -ways.count((free, slanted, way)), way)
                                                             for free, slanted, way in (order.get(edge, (2, 2, ())) for edge, _ in chain[0]))):
            ends = [(key, edge) for edge, _ in chain for key in set(edge.keys()) if key in choice]
            if ends and all(key not in done and edge in choice[key] for key, edge in ends):
                first += [edge for edge, _ in chain]
                done |= {key for key, _ in ends}
        return first

    def chains(self, apart):
        """the chosen edges as (runs of (edge, is it backwards), the way out of the flat face on their left)"""
        left, out, faces = dict(self.chosen), [], {}
        for edge in left:
            for face in edge.on:
                if face.is_planar:
                    faces.setdefault(face, []).append(edge)
        between = [face for key, odd in apart.items() for face in self.star(key)[1] if face not in odd.on]

        def order(item):
            ends = [key for edge in item[1] for key in edge.keys()]
            return -between.count(item[0]), len(set(ends)) - len(ends), -len(ends)  # first where they follow each other
        for face, edges in sorted(faces.items(), key=order):
            for edge in edges:
                if edge not in left:
                    continue
                del left[edge]
                chain = [(edge, edge.on[0] is not face)]
                for ahead in (True, False):
                    while True:
                        last, turned = chain[-1 if ahead else 0]
                        key = last.keys()[ahead != turned]
                        following = [other for other in self._ending(face, key) if other in left and other is not apart.get(key)]
                        if len(following) != 1 or last is apart.get(key) or len(self._chosen_at(key)) != 2 and key not in apart or not _alike(last, following[0], face):
                            break
                        del left[following[0]]
                        chain.insert(len(chain) if ahead else 0, (following[0], following[0].on[0] is not face))
                out.append((chain, face.surface.way))
        return out + [([(edge, False)], None) for edge in left]


def _leaving(edge, key):
    return _tangent(edge) if edge.keys()[0] == key else -_tangent(edge, True)


def _alike(one, two, face):
    """do the walls below two edges of a flat face go down at the same angle"""
    angles = []
    for edge in (one, two):
        wall = edge.on[edge.on[0] is face]
        if edge.is_line and not wall.is_planar:
            return False
        angles.append((_bend(edge), _out(wall, edge.ends()[0], _tangent(edge)).dot(face.surface.way)))
    return max(abs(a - b) for a, b in zip(*angles)) < 1e-4


class Curve:
    """a line or circle in a plane. `at`: the direction square to a line, or the middle of a circle. `far`: how far from 0, 0 the
    line is, None for a circle. `turn`: 1 if the circle gets smaller when it moves to its left, else -1"""

    def __init__(self, at, far=None, radius=None, turn=1):
        self.at, self.far, self.radius, self.turn = np.asarray(at, float), far, radius, turn

    def moved(self, by):
        """to its left. `by` can be many, for many curves"""
        if self.radius is None:
            return Curve(self.at, self.far + by)
        radius = self.radius - by * self.turn
        if np.min(radius) < -1e-3:  # as far as an edge can be off, that is on the flat of a round face
            raise TooLarge('a fillet or chamfer that is larger than the curve next to it')
        return Curve(self.at, None, np.where(radius < 1e-3, 0.0, radius), self.turn)

    def left(self, point):
        if self.radius is None:
            return self.at
        return (self.at - point) / np.linalg.norm(self.at - point, axis=-1, keepdims=True) * self.turn

    def through(self, point):
        """a corner can be a hair off its arc, where that was cut on the flat of a triangle"""
        return Curve(self.at, point @ self.at) if self.radius is None else Curve(
            self.at, None, np.linalg.norm(point - self.at), self.turn)

    def along(self, point, by):
        """the place on it that is `by` from a point, in a straight line"""
        if self.radius is None:
            return point + np.array([self.at[1], -self.at[0]]) * by
        turn, away = 2 * np.arcsin(by / 2 / self.radius) * self.turn, point - self.at
        return self.at + away * cos(turn) + np.array([-away[1], away[0]]) * sin(turn)

    def nearest(self, point):
        if self.radius is None:
            return point + self.at * (self.far - point @ self.at)
        return self.at + (point - self.at) * (self.radius / np.linalg.norm(point - self.at))


def ways(points):
    """the direction of a curve at each of the points on it, that of the circle through the one before and the one after"""
    points = np.asarray(points)
    if len(points) < 3:
        return np.repeat((points[1:] - points[:1]) / np.linalg.norm(points[1] - points[0]), 2, 0)
    closed = np.abs(points[0] - points[-1]).max() < 1e-9
    before = np.concatenate([points[-2:-1] if closed else points[2:3], points[:-1]]) - points
    after = np.concatenate([points[1:], points[1:2] if closed else points[-3:-2]]) - points
    way = after / (after ** 2).sum(1)[:, None] - before / (before ** 2).sum(1)[:, None]
    return way / np.linalg.norm(way, axis=1)[:, None]


class Free:
    """a free curve in a plane, by points on it. close to one of its ends it is taken for a circle"""
    radius = np.inf

    def __init__(self, points):
        self.points, self.ways = points, ways(points)
        self.lefts = np.stack([-self.ways[:, 1], self.ways[:, 0]], 1)

    def _nearest(self, point):
        return np.linalg.norm(self.points - point, axis=1).argmin()

    def left(self, point):
        return self.lefts[self._nearest(point)]

    def through(self, point):
        at = self._nearest(point)
        left, chord = self.lefts[at], self.points[at - 1 if at else 1] - self.points[at]
        bend = 2 * (chord @ left) / (chord @ chord)
        return Curve(left, point @ left) if abs(bend) < 1e-6 else Curve(point + left / bend, None, 1 / abs(bend), 1 if bend > 0 else -1)

    def along(self, point, by):
        return self.through(point).along(point, by)

    def rows(self, x, low, high, size):
        """the points moved to the left by each of `x`. those that are now behind an end stay there"""
        inside = self.points[1:-1, None] + x[:, None] * self.lefts[1:-1, None]
        way = self.ways[1:-1, None]
        far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(self.points, axis=0), axis=1))])
        for end, sign, away in ((low, 1, far), (high, -1, far[-1] - far)):
            behind = (((inside - end) * way).sum(2) * sign < 0) & (away[1:-1, None] < 4 * size)
            inside = np.where(behind[..., None], end, inside)
        moved = np.diff(np.concatenate([low[None], inside, high[None]]), axis=0)
        if ((moved * (self.ways[:-1] + self.ways[1:])[:, None]).sum(2) < -1e-7).any():
            raise TooLarge('a fillet or chamfer that is larger than the curve next to it')
        return inside


def _meet(one, two, near):
    """where two curves cross, the places closest to `near`"""
    if one.radius is not None and two.radius is not None:  # two circles cross on a line
        way = two.at - one.at
        apart = np.linalg.norm(way)
        if apart < 1e-9:
            raise Unsupported('a fillet or chamfer between circles around the same middle')
        way = way / apart
        one = Curve(way, one.at @ way + (apart ** 2 + one.radius ** 2 - two.radius ** 2) / 2 / apart)
    elif one.radius is not None:
        one, two = two, one
    along = np.array([-one.at[1], one.at[0]])
    if two.radius is None:
        across = along @ two.at
        if abs(across) < 1e-6:
            raise Unsupported('a fillet or chamfer between parallel lines')
        by = (two.far - one.at @ two.at * one.far) / across
    else:
        half = two.radius ** 2 - (one.far - one.at @ two.at) ** 2
        if np.min(half) < -1e-6:
            raise TooLarge('a fillet or chamfer that is too large for the curve next to it')
        middle = two.at @ along
        by = middle + np.sqrt(np.maximum(half, 0)) * np.where(near @ along < middle, -1, 1)
    return one.at * np.asarray(one.far)[..., None] + along * np.asarray(by)[..., None]


def _section(sides, convex, how, size, pieces):
    """the corners of what is taken away or added: first those of the new surface, from the first to the second side. how many of the corners that are, and the middle of the fillet. a side is (curve, the way along the face).
    `pieces`: how many a chamfer is cut into"""
    sign, middle, (one, two) = 1 if convex else -1, None, (curve for curve, _ in sides)
    if how == 'chamfer':  # as far from the edge as `size` in a straight line
        first, last = (_meet(curve, Curve((0, 0), None, size), into) for curve, into in sides)
        slope = np.linspace(first, last, pieces + 1)
    else:
        middle = _meet(one.moved(-size * sign), two.moved(-size * sign), np.zeros(2))
        first, last = (curve.nearest(middle) - middle for curve in (one, two))
        start = atan2(first[1], first[0])
        turn = (atan2(last[1], last[0]) - start + pi) % (2 * pi) - pi
        angle = start + np.linspace(0, turn, max(4, ceil(steps(size, turn) / 2)) + 1)
        slope = middle + size * np.stack([np.cos(angle), np.sin(angle)], 1)
    if any(spot @ into <= 1e-9 for spot, (_, into) in zip(slope[[0, -1]], sides)):
        raise TooLarge('a fillet or chamfer that is too large for the curve next to it')
    chord = slope[-1] - slope[0]
    if how == 'chamfer' and (sign * chord @ one.left(slope[0]) > -1e-9 or sign * chord @ two.left(slope[-1]) < 1e-9):
        raise Unsupported('a chamfer between round faces that is on both sides of them')
    by = sign * (BEYOND + 4e-4 * max(curve.radius or 0 for curve in (one, two)))
    out = one.left(np.zeros(2)) + two.left(np.zeros(2))
    outside = [[curve.moved(by).nearest(spot * share) for share in ((1, 0.75, 0.5, 0.25) if curve.radius or pieces > 1 else (1,))]
               for curve, spot in ((one, slope[0]), (two, slope[-1]))]
    around = [*outside[1], 2 * by * out / np.linalg.norm(out), *outside[0][::-1]]
    return np.concatenate([slope, around]), len(slope), middle


def _path(edge, turned, back):
    """an edge in the x and y that `back` leads to"""
    if edge.is_line:
        way = back.turn(_tangent(edge) * (-1 if turned else 1))
        at = np.array([-way.Y, way.X])
        return Curve(at, at @ [*back.point(edge.data[0])][:2])
    if not edge.is_arc:
        return Free(back.points(edge.points)[::-1 if turned else 1, :2])
    counterclockwise = (back.turn(edge.normal()).Z > 0) != turned
    return Curve([*back.point(edge.arc_center)][:2], None, edge.radius, 1 if counterclockwise else -1)


class Sweep:
    """the section along edges that follow each other around a flat face, or along a single edge"""

    def __init__(self, corners, chain, up, how, size, apart):
        self.corners, self.chain, self.size, self.apart = corners, chain, size, apart
        edge, turned = chain[0]
        start, along = edge.ends()[turned], _tangent(edge, turned) * (-1 if turned else 1)
        faces = edge.on[::-1] if turned else edge.on  # the one on the left first
        self.convex = _bend(edge) > 0
        up = up or (faces[0].out_at(start) if edge.is_line else edge.normal())
        self.place = Plane(start, along, up).location
        self.back = self.place.inverse()
        # across the edge, x goes to the left and y up
        flat = lambda vector: np.array([vector.dot(up.cross(along)), vector.dot(up)])
        sides, profiles = [], []
        for face, sign in zip(faces, (1, -1)):
            own, out = face.surface, _out(face, start, along)
            if face.kind == GeomType.OTHER and np.ptp([face.out_at(Vector(point)).dot(up) for point in edge.polyline()]) > 0.03:
                raise Unsupported('a fillet or chamfer next to a face that turns')
            curve = Curve(flat(out), 0.0)
            if face.kind in (GeomType.SPHERE, GeomType.TORUS) or edge.is_line and face.kind == GeomType.CYLINDER:
                # an edge can be on the flat of a triangle, a hair inside of a cylinder
                middle = own.point - start if face.kind == GeomType.CYLINDER else out * -own.radius * face._side
                curve = Curve(flat(middle), None, own.radius, -face._side)
            if edge.is_line and not (face.is_planar or face.kind in (GeomType.CYLINDER, GeomType.OTHER)):
                raise Unsupported('a fillet or chamfer of this kind of edge')
            into = flat(out.cross(along) * sign)
            if face.kind == GeomType.OTHER and (edge.is_arc or edge.is_line):
                curve, profile = self._across(face, edge, start, flat(out), flat, size)
                profiles.append((len(sides), *profile))
            sides.append((curve, into))
        self.exact = [curve.radius is None for curve, _ in sides]
        self.closed = chain[-1][0].keys()[not chain[-1][1]] == edge.keys()[turned]
        self.paths = [_path(edge, turned, self.back) for edge, turned in chain]
        self._route()
        # where a chamfer that goes around meets a flat one or an end, the line between them is a curve
        arcs = np.array([path.radius is not None for path in self.paths])
        bent = (self.size_at < 2 - STRAIGHT) & (arcs | np.roll(arcs, 1))
        curved = bent.any() if self.closed else bent[1:].any() or arcs[0] or arcs[-1] or any(
            face.kind == GeomType.CYLINDER for edge, _ in chain for key in edge.keys() for face in corners.star(key, edge)[1] if face not in edge.on)
        self.section, self.slope, self.middle = _section(sides, self.convex, how, size, 4 if curved else 1)
        for side, far, spots in profiles:  # is the free face there where the circle is that was taken for it
            end = self.section[side and self.slope - 1]
            if np.hypot(*(np.interp(np.linalg.norm(end), far, spots[:, axis]) - end[axis] for axis in (0, 1))) > 0.02:
                raise Unsupported('a fillet or chamfer next to a face that bends too much')
        self.witness, self.around, self.patches = [], {}, []
        self.rows = self._rows()

    @staticmethod
    def _across(face, edge, start, out, flat, size):
        """a free face that was extruded along the edge or turned with it, across the edge. as far as `size` it is taken for a circle. also
        its points and how far they are"""
        way = _tangent(edge) if edge.is_line else edge.normal()
        if face.surface.way is None or face.surface.way.cross(way).length > 1e-6:
            raise Unsupported('a fillet or chamfer next to a face that turns')
        x, y = (np.array([flat(axis)[side] for axis in (Vector(1, 0, 0), Vector(0, 1, 0), Vector(0, 0, 1))]) for side in (0, 1))
        if edge.is_line:
            away = face._points() - [*start]
        else:
            away = face._points() - [*edge.arc_center]
            high = away @ [*way]
            wide = np.sqrt(np.maximum((away ** 2).sum(1) - high ** 2, 0)) - edge.radius
            away = np.outer(wide, [*(start - edge.arc_center).normalized()]) + np.outer(high, [*way])
        spots = np.unique(np.stack([away @ x, away @ y], 1).round(5), axis=0)
        far = np.linalg.norm(spots, axis=1)
        spots, far = spots[np.argsort(far)], np.sort(far)
        profile, half = (far, spots), max(1, np.abs(far - size / 2).argmin())
        spots = spots[[0, half, max(half + 1, np.abs(far - size).argmin())] if len(spots) > half + 1 else [0, half]]
        curve = Free(spots - spots[0]).through(np.zeros(2))
        if curve.left(np.zeros(2)) @ out > 0:
            return curve, profile
        return (Curve(-curve.at, 0.0) if curve.radius is None else Curve(curve.at, None, curve.radius, -curve.turn)), profile

    def _route(self):
        """where the chain goes: the points of each edge, and the way to its left before and after each corner"""
        points = [edge.polyline()[::-1 if turned else 1] for edge, turned in self.chain]
        after = np.cumsum([len(own) for own in points])
        self.spots = np.split(self.back.points(np.concatenate(points))[:, :2], after[:-1])
        before = np.array([path.left(spots[-1]) for path, spots in zip(self.paths, self.spots)])
        self.before, self.after = np.roll(before, 1, 0), np.array([path.left(spots[0]) for path, spots in zip(self.paths, self.spots)])
        self.size_at = 1 + (self.before * self.after).sum(1)  # 2 where it goes straight on

    def _rows(self):
        """the section at every point of the edges"""
        x, y = self.section.T
        if len(self.paths) > 1 and any(type(path) is Curve and path.radius and path.radius < (x * path.turn).max() - 1e-3 for path in self.paths):
            raise Unsupported('a fillet or chamfer where the arc of a corner disappears')  # it fits, the sides then meet in a line
        spots, one, two, size = self.spots, self.before, self.after, self.size_at
        starts, stops = np.array([own[0] for own in spots]), np.array([own[-1] for own in spots])
        sharp = size < 0.02
        inward = np.where(sharp[:, None], two, (one + two) / np.where(sharp, 1, size)[:, None])
        # where it goes around the end of a chamfer of the other kind it stops as far away as that one is wide, and starts again
        split = [edge.keys()[turned] in self.apart and (index > 0 or self.closed) for index, (edge, turned) in enumerate(self.chain)]
        corners = starts[:, None] + x[:, None] * inward[:, None]  # going inwards along a straight line
        for index, path in enumerate(self.paths):
            before = self.paths[index - 1]
            if index == 0 and not self.closed:
                corners[0] = self._end(0, starts[0])
            elif split[index]:
                continue
            elif sharp[index]:
                raise Unsupported('a fillet or chamfer around a very sharp corner')
            elif size[index] < 2 - STRAIGHT and not (path.radius is None and before.radius is None):
                spot = starts[index]  # next to an arc that is not a straight line
                corners[index] = _meet(before.through(spot).moved(x), path.through(spot).moved(x), corners[index])
        highs = np.concatenate([corners[1:], corners[:1] if self.closed else self._end(-1, stops[-1])[None]])
        for index in np.flatnonzero(split):
            if min(self.chain[at][0].length for at in (index - 1, index)) < self.size:
                raise TooLarge('a fillet or chamfer that swallows an edge')
            for path, spot, by, to in ((self.paths[index - 1], stops[index - 1], -self.size, highs[index - 1]),
                                       (self.paths[index], starts[index], self.size, corners[index])):
                spot = path.along(spot, by)
                to[:] = spot + x[:, None] * path.left(spot)
        rows, self.parts = [], []  # a part: the surface it has, and how many rows
        for index, (path, own, low, high) in enumerate(zip(self.paths, spots, corners, highs)):
            before = len(rows)
            rows.append(low[None])
            if path.radius is None:
                short = (high - low) @ np.array([path.at[1], -path.at[0]]) < 1e-7
            elif isinstance(path, Free):
                short = np.zeros(1, bool)
                rows.append(path.rows(x, low, high, self.size))
            else:
                # points of the arc that are now behind a corner stay in the corner
                size, middle = path.moved(x).radius, path.at
                angle = lambda spot: np.arctan2(spot[..., 1] - middle[1], spot[..., 0] - middle[0]) * path.turn
                turn = np.unwrap(angle(own))[:, None]
                first, last = (at + (angle(spot) - at + pi) % (2 * pi) - pi for at, spot in ((turn[0], low), (turn[-1], high)))
                short = (last - first < 1e-7) & (size > 0)
                turn, inside = turn[1:-1, :, None], own[1:-1, None] + x[:, None] * path.left(own[1:-1])[:, None]
                inside[:, size == 0] = middle
                rows.append(np.where(turn < first[:, None], low, np.where(turn > last[:, None], high, inside)))
            if short.any():
                raise TooLarge('a fillet or chamfer that swallows an edge')
            self.parts.append((index, sum(map(len, rows[before:]))))
            if split[(index + 1) % len(split)]:
                after = corners[(index + 1) % len(split)]
                self.patches.append([self.place.point((*row[at], y[at])) for row in (high, after) for at in (0, self.slope - 1)])
                self.parts.append((len(self.chain) + len(self.patches), 1))
                rows.append(high[None])
        rows = np.concatenate(rows if self.closed else [*rows, highs[-1:]])
        rows = np.concatenate([rows, np.broadcast_to(y[:, None], (*rows.shape[:2], 1))], 2)
        return self.place.points(rows.reshape(-1, 3)).reshape(rows.shape)

    def _end(self, at, spot):
        """how it stops: against a face, or in the air, or at a chamfer that it meets there"""
        edge, turned = self.chain[at]
        point, key, chosen = edge.ends()[turned != bool(at)], edge.keys()[turned != bool(at)], self.corners.chosen
        others = [other for other in self.corners.star(key, edge)[0] if other is not edge]
        if len(others) != 2:
            raise Unsupported('a fillet or chamfer of an edge that ends where many others meet')
        same = [other for other in others if (_bend(other) > 0) == self.convex]
        picked = [other for other in others if other in chosen]
        if len(same) == 1 and picked and not (picked == same and edge.is_line):
            raise Unsupported('a fillet or chamfer of an edge that ends where another one goes around the corner')
        if picked and not same and key not in self.apart:
            raise Unsupported('a fillet that meets another one in an inside corner')
        walls = [face for face in self.corners.star(key)[1] if face not in edge.on]
        flat = len(walls) == 1 and walls[0].is_planar
        out, path = self.back.turn(walls[0].out_at(point)), self.paths[at].through(spot)
        around = len(walls) == 1 and walls[0].kind == GeomType.CYLINDER and path.radius is None
        if not (flat or around) and len(same) < 2:
            raise Unsupported('a fillet or chamfer that ends at a round face')
        x, y = self.section.T
        left = path.left(spot)
        along = np.array([left[1], -left[0]]) * (1 if at else -1)
        slant, size = np.array([out.X, out.Y]) @ along, np.hypot(out.X, out.Y)
        if abs(slant) < 0.05:
            raise Unsupported('a fillet or chamfer of an edge with a very slanted end')

        def up_to(more):
            """where the section is in the plane of the wall, or as far as `more` outside of it"""
            wall = Curve(np.array([out.X, out.Y]) / size, (more - out.Z * y) / size + spot @ [out.X, out.Y] / size)
            return _meet(path.moved(x), wall, spot + np.outer(x, left))
        exact = self._up_to_round(walls[0].surface, spot + np.outer(x, left), along) if around else up_to(0.0)
        if flat and not picked:  # where the new surface comes out must be on the outline of what is left
            self.witness += [[*self.place.point((*exact[own], y[own]))] for own, sure in zip((0, self.slope - 1), self.exact) if sure]
        if picked and len(same) == 1:  # the material goes on behind this corner, up to where the next one is as deep
            # it begins a little inside of the sweep: two that only touch can leave a gap without a width
            ends = [exact - along * BEYOND, exact + along * 10 * self.size][::1 if at else -1]
            rows = self.place.points(np.concatenate([np.column_stack([end, y]) for end in ends])).reshape(2, -1, 3)
            self.around[key] = swept_mesh(rows, False, np.full((1, len(x)), number(1, lambda _: self._surface(0))), self.convex)
        if len(same) < 2:
            return exact
        return exact + along * self.size if around else up_to((BEYOND if flat else self.size) * (1 if slant > 0 else -1))

    def _up_to_round(self, wall, spots, along):
        """where the section comes to a cylinder when it goes straight on from some spots"""
        way = np.array([*wall.way])
        across = np.eye(3) - np.outer(way, way)
        away = (self.place.points(np.column_stack([spots, self.section[:, 1]])) - [*wall.point]) @ across
        going = across @ [*self.place.turn((*along, 0))]
        half, square = away @ going, going @ going
        root = half ** 2 - square * ((away ** 2).sum(1) - wall.radius ** 2)
        if square < 1e-3 or root.min() < 0:
            raise Unsupported('a fillet or chamfer that ends beside a round face')
        root = np.sqrt(root) * np.where(half > 0, 1, -1)
        return spots + ((root - half) / square)[:, None] * along

    def solid(self):
        around = len(self.section)
        start = number(len(self.chain) + 1 + len(self.patches), self._surface)
        part = np.repeat(*np.transpose(self.parts))
        # what steps out from the ends of the new surface belongs to it, that shows a hair where round faces are flat
        new = (np.arange(around) < self.slope) | (np.arange(around) == around - 1)
        return swept_mesh(self.rows, self.closed, np.where(new, start + part[:, None], start + len(self.chain)), self.convex)

    def _surface(self, i):
        """what the new surface is next to each edge, then the sides that end up in the air, then the patches"""
        if i > len(self.chain):
            a, b, c, d = self.patches[i - len(self.chain) - 1]
            out = (b - a).cross(c - a).normalized()
            if abs((d - a).dot(out)) < 1e-6:
                return GeomType.PLANE, a, out
        if i >= len(self.chain):
            return GeomType.OTHER, Vector(), Vector(0, 0, 1), object()
        path, (a, b) = self.paths[i], self.section[[0, self.slope - 1]]
        if isinstance(path, Free):
            return GeomType.OTHER, Vector(), Vector(0, 0, 1), object()
        if path.radius is not None:
            source, spots = LINE, np.array([a, b])
            if self.middle is not None:
                source, spots = ('arc', *self.middle.tolist(), self.size), np.array([a, b])
            reach = lambda x: float(path.moved(x).radius)
            spots[:, 0] = [reach(x) for x in spots[:, 0]]
            if self.middle is not None:
                source = 'arc', reach(self.middle[0]), float(self.middle[1]), self.size
            return turned_surface(Loop(spots, [(source, 0, 1)]), 0, self.place * Location((*path.at, 0)))
        spot = lambda own: self.place.point((*(path.at * (path.far + own[0])), own[1]))
        along = self.place.turn((path.at[1], -path.at[0], 0))
        if self.middle is not None:
            return GeomType.CYLINDER, spot(self.middle), along, self.size
        return GeomType.PLANE, spot(a), along.cross(spot(b) - spot(a)).normalized()


def swept_mesh(rows, closed, faces, clockwise):
    """the mesh of the same ring of points at many places, as points, triangles and the surface of each. `faces`: the surface for each side of the ring, from row to row.
    `clockwise`: is the ring, seen against the way it goes"""
    around = rows.shape[1]
    index = np.arange(len(rows) * around).reshape(-1, around)
    if closed:
        index = np.concatenate([index, index[:1]])
    triangles, faces = [grid(np.concatenate([index, index[:, :1]], 1))], [np.repeat(faces.reshape(-1), 2)]
    if not closed:
        ends = number(2, lambda end: (GeomType.PLANE, Vector(rows[-end][0]), Vector(
            np.cross(rows[-end], np.roll(rows[-end], -1, 0)).sum(0)).normalized()))
        frame = np.linalg.svd(rows[0] - rows[0].mean(0))[2][:2]  # any x and y in the plane of the end
        frame = frame if np.linalg.det([*frame, np.cross(rows[0], np.roll(rows[0], -1, 0)).sum(0)]) > 0 else frame[::-1]
        flat = np.asarray(triangulate([rows[0] @ frame.T]), 'i8')
        triangles += [flat[:, ::-1], index[-1][flat]]
        faces.append(np.repeat([ends, ends + 1], len(flat)))
    triangles, faces, points = np.concatenate(triangles), np.concatenate(faces), rows.reshape(-1, 3)
    if (np.abs(np.diff(rows, axis=0)).max(2) < 1e-9).any():  # what went into one point is one point
        _, first, same = np.unique(np.round(points, 9) + 0.0, axis=0, return_index=True, return_inverse=True)
        points, triangles = points[first], same.reshape(-1)[triangles]
        a, b, c = triangles.T
        keep = (a != b) & (b != c) & (c != a)
        triangles, faces = triangles[keep], faces[keep]
    return points, triangles[:, ::-1 if clockwise else 1], faces


def _joined(meshes):
    """solids from (points, triangles, faces), those that are apart in one, which is a lot faster"""
    groups = []
    for mesh in meshes:
        low, high = mesh[0].min(0) - 1e-3, mesh[0].max(0) + 1e-3
        for group in groups:
            if all((high < own_low).any() or (low > own_high).any() for own_low, own_high, _ in group):
                group.append((low, high, mesh))
                break
        else:
            groups.append([(low, high, mesh)])
    solids = []
    for group in groups:
        points, triangles, faces = zip(*(mesh for *_, mesh in group))
        before = np.cumsum([0, *map(len, points[:-1])])
        solids.append(solid_of(np.concatenate(points), np.concatenate([a + b for a, b in zip(triangles, before)]), np.concatenate(faces)))
    return solids


def _corner_cut(corners, key, size):
    """where three chamfers meet there is one more flat face, through the three points where they cross on the old faces"""
    corner, (edges, faces) = Vector(*key), corners.star(key)
    convex = {_bend(edge) > 0 for edge in edges}
    outs = [face.out_at(corner) for face in faces]
    # OCC makes other patches for sharp corners
    if len(edges) > 3 or len(convex) > 1 or any(abs(one.dot(two)) > SQUARE for one, two in zip(outs, outs[1:] + outs[:1])):
        raise Unsupported('a chamfer of all edges that meet in a corner')
    spots = []
    for face in faces:
        beside = [edge for edge in edges if face in edge.on]
        if face.kind == GeomType.CYLINDER and sorted(edge.is_line for edge in beside) == [False, True]:
            arc, line = sorted(beside, key=lambda edge: edge.is_line)
            flat, = (own for own in arc.on if own is not face)
            place, start = Plane(corner, z_dir=flat.out_at(corner)).location, arc.keys()[0] == key
            if flat.is_planar and flat.surface.way.cross(_tangent(line)).length < 1e-6:
                spot = _path(arc, False, place.inverse()).along(np.zeros(2), size if start else -size)
                spots.append(place.point((*spot, 0)) + _leaving(line, key) * size)
                continue
        if not face.is_planar or len(beside) != 2:
            raise Unsupported('a chamfer of all edges that meet in a corner')
        place = Plane(corner, z_dir=face.out_at(corner)).location
        one, two = (_path(edge, edge.on[0] is not face, place.inverse()) for edge in beside)
        near = (one.left(np.zeros(2)) + two.left(np.zeros(2))) * size
        spots.append(place.point((*_meet(one.moved(size), two.moved(size), near), 0)))
    center = sum(spots, Vector()) / 3
    points = np.array([[*(corner + (corner - center) * 0.05)], *([*(center + (spot - center) * 1.5)] for spot in spots)])
    sides = np.array([[1, 2, 3], [0, 2, 1], [0, 3, 2], [0, 1, 3]])
    if np.linalg.det(points[1:] - points[0]) < 0:
        sides = sides[:, ::-1]
    face = number(1, lambda _: (GeomType.PLANE, center, (spots[1] - spots[0]).cross(spots[2] - spots[0]).normalized()))
    return convex.pop(), (points, sides, np.full(4, face))


def _check(solid, corners, sweeps, full, size):
    """a fillet or chamfer is right if its border is on what is left of the faces, and if it swallowed no other edge"""
    spots = [np.array(sweep.witness).reshape(-1, 3) for sweep in sweeps]
    for sweep in sweeps:
        rows = sweep.rows if sweep.closed else sweep.rows[1:-1]
        borders = [rows[:, at] for sure, at in zip(sweep.exact, (0, sweep.slope - 1)) if sure]
        spots += borders
        if not sweep.convex:  # what was added has its border in any case, also above the end of a wall
            triangles = np.concatenate([face._points() for edge, _ in sweep.chain for face in edge.on]).reshape(-1, 3, 3)
            if not _covered(np.concatenate([np.reshape(sweep.witness, (-1, 3)), *borders]), triangles):
                raise TooLarge('a fillet or chamfer that is too large here')
    for key in full:  # near these the border is cut off by the other two
        spots = [own[np.linalg.norm(own - key, axis=1) > 3 * size] for own in spots]
    met = {key for edge in corners.chosen for key in edge.keys()}
    for edge in {edge: None for face in {face for edge in corners.chosen for face in edge.on} for edge in face._edges
                 if edge not in corners.chosen}:
        points = edge.polyline()
        ends = [key in met for key in edge.keys()]
        spots.append(points[[0, -1]][~np.array(ends)] if any(ends) else points)
    points, spots = solid.to_mesh64().vert_properties[:, :3], np.concatenate(spots)
    names = lambda own: map(tuple, (own.round(5) + 0.0).tolist())
    left = set(names(points))
    for spot in spots[[name not in left for name in names(spots)]]:
        if np.abs(points - spot).max(1).min() > SLACK + size * 1e-3:
            raise TooLarge('a fillet or chamfer that is too large here')


def _covered(spots, triangles):
    """is every spot in one of the triangles"""
    a, b, c = np.moveaxis(triangles, 1, 0)
    normal = np.cross(b - a, c - a)
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
    inside = np.abs(((spots[:, None] - a) * normal).sum(2)) < 1e-2
    for one, two in ((a, b), (b, c), (c, a)):
        way = np.cross(normal, two - one)
        way /= np.maximum(np.linalg.norm(way, axis=1), 1e-12)[:, None]
        inside &= ((spots[:, None] - one) * way).sum(2) > -1e-3
    return inside.any(1).all()
