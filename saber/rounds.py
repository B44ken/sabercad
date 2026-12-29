"""fillets and chamfers. across an edge the two faces next to it are lines or arcs that meet in a corner, and the fillet is a circle
that touches both. that section goes along the edge, and is taken away, or added in an inside corner. sketches have these too,
their corners are the edges that go down"""
from math import asin, atan2, ceil, cos, hypot, pi, sin, sqrt

import numpy as np
from manifold3d import Manifold, OpType, triangulate

from .curves import steps
from .flat import grid
from .kernel import Part, Seam, number, solid_of
from .space import GeomType, Unsupported, Vector

BEYOND = 0.01  # how far cutters reach out of the material
STRAIGHT = 1e-6  # how much less than 1 the dot product of two directions is that count as the same


def edges_changed(body, edges, how, size):
    """the manifold of `body` with a fillet or chamfer along its edges"""
    if size <= 0:
        raise ValueError('a fillet or chamfer needs a size above 0')
    # like OCC, which skips seams, and edges where there is nothing to round
    edges = {id(edge): edge for edge in edges if not isinstance(edge, Seam)}.values()
    edges = [own for own in (edge if edge.owner is body else _found(body, edge) for edge in edges) if not _smooth(own)]
    if not edges:
        raise ValueError('no edges to fillet or chamfer')
    corners = Corners(edges)
    if how == 'fillet':
        first = corners.first()
        if first:  # where three edges meet, one goes first, and the others then go around it: that makes the ball in the corner
            rest = [edge for edge in corners.chosen.values() if edge not in first]
            done = Part(solid=edges_changed(body, first, how, size))
            return edges_changed(done, _again(done, rest), how, size)
    sweeps = [Sweep(corners, chain, face, how, size) for chain, face in corners.chains()]
    solids = {True: [], False: []}
    for sweep in sweeps:
        solids[sweep.convex].append(sweep.solid())
    for key in {key for sweep in sweeps for key in sweep.around}:
        one, two = (sweep for sweep in sweeps if key in sweep.around)
        solids[one.convex].append(one.around[key] ^ two.around[key])
    for key in corners.full():
        convex, solid = _corner_cut(corners, key, size)
        solids[convex].append(solid)
    solid = body.in_place()
    for convex, op in ((False, OpType.Add), (True, OpType.Subtract)):
        if solids[convex]:
            solid = Manifold.batch_boolean([solid, *solids[convex]], op)
    _check(solid, corners, sweeps)
    return solid


def corners_changed(sketch, corners, how, size):
    """the same for corners of a sketch"""
    wanted = {corner._key() for corner in corners}
    edges = [edge for edge in sketch._edges_down() if any(end._key() in wanted for end in edge.ends())]
    if len(edges) != len(wanted):
        raise Unsupported('a fillet or chamfer of a corner that is no longer there')
    return edges_changed(sketch, edges, how, size).transform(sketch.place.inverse().matrix())


def _found(body, edge):
    """the edge of `body` in the same place"""
    middle, length = edge.center(), edge.length
    for own in body.edges():
        if not isinstance(own, Seam) and (own.spot(0.5) - middle).length < 1e-4 and abs(own.length - length) < 1e-3 + 1e-3 * length:
            return own
    raise Unsupported('a fillet or chamfer of an edge that is no longer there')


def _again(body, edges):
    """what is left of the edges after others were rounded"""
    found = []
    for own in body.edges():
        if not isinstance(own, Seam) and (own.is_line or own.geom_type == GeomType.CIRCLE):
            middle = own.spot(0.5)
            if any(edge.geom_type == own.geom_type and _lies_on(middle, edge) for edge in edges):
                found.append(own)
    return found


def _lies_on(point, edge):
    a, b = edge.ends()
    if edge.is_line:
        return abs((point - a).length + (b - point).length - (b - a).length) < 1e-7
    middle, x, y, start, end = edge.data
    away = point - middle
    turn = (atan2(away.dot(y), away.dot(x)) - start) % (2 * pi)
    return abs(away.length - x.length) < 1e-5 and abs(away.dot(x.cross(y))) < 1e-5 * x.length ** 2 and turn < end - start


def _tangent(edge, at_end=False):
    """the direction of an edge at its start or end"""
    if edge.is_line:
        return (edge.data[1] - edge.data[0]).normalized()
    if edge.geom_type != GeomType.CIRCLE:
        raise Unsupported('a fillet or chamfer of a free curve')
    _, x, y, start, end = edge.data
    angle = end if at_end else start
    return (y * cos(angle) - x * sin(angle)).normalized()


def _bend(edge):
    """above 0 if the material is inside of the corner, 0 if one face goes on in the other"""
    if edge.bend is None:
        point = edge.ends()[0]
        one, two = (face.out_at(point) for face in edge.on)
        edge.bend = one.cross(two).dot(_tangent(edge))
        if one.dot(two) < -0.999:
            raise Unsupported('a fillet or chamfer of a very sharp edge')
    return edge.bend


def _smooth(edge):
    return abs(_bend(edge)) < 1e-3


class Corners:
    """the chosen edges, and where they meet others"""

    def __init__(self, edges):
        self.chosen, self._at, self._stars = {id(edge): edge for edge in edges}, {}, {}
        todo = list(edges)
        while todo:  # like in OCC it goes on where the next edge is in line with this one
            edge = todo.pop()
            for at_end, end in enumerate(edge.ends()):
                for other in self.star(end._key(), edge):
                    if id(other) not in self.chosen and not edge.is_closed and self._leaving(other, end).dot(
                            _tangent(edge, at_end) * (1 if at_end else -1)) > 1 - STRAIGHT:
                        self.chosen[id(other)] = other
                        todo.append(other)

    def _leaving(self, edge, corner):
        return _tangent(edge) if edge.ends()[0]._key() == corner._key() else -_tangent(edge, True)

    def _ending(self, face, key):
        if id(face) not in self._at:
            own = self._at[id(face)] = {}
            for edge in face._edges:
                for end in {end._key() for end in edge.ends()}:
                    own.setdefault(end, []).append(edge)
        return self._at[id(face)].get(key, ())

    def star(self, key, edge):
        """all edges that end in a corner, but those where a face goes on smoothly. `edge` is one of them"""
        if key not in self._stars:
            found, faces = {}, {}
            todo = list(edge.on)
            while todo:
                face = todo.pop()
                if id(face) not in faces:
                    faces[id(face)] = face
                    for other in self._ending(face, key):
                        found[id(other)] = other
                        todo += other.on
            self._stars[key] = [other for other in found.values() if not _smooth(other)], list(faces.values())
        return self._stars[key][0]

    def _chosen_at(self, key):
        return [edge for edge in self._stars[key][0] if id(edge) in self.chosen]

    def full(self):
        """the corners where three chosen edges meet"""
        return [key for key in self._stars if len(self._chosen_at(key)) > 2]

    def first(self):
        """edges, so that there is one at every corner where three meet"""
        choice, ways, first, done = {}, {}, [], set()
        for key in self.full():
            edges = self._chosen_at(key)
            if len(edges) > 3 or len(self._stars[key][0]) > 3:
                raise Unsupported('a fillet of more than three edges that meet in a corner')
            outside = [edge for edge in edges if _bend(edge) > 0]
            # the one inside corner of three, or the one outside corner
            choice[key] = [edge for edge in edges if (_bend(edge) > 0) == (len(outside) == 1)] if len(outside) in (1, 2) else edges
        for key, edges in choice.items():
            for edge in edges:
                one, two = (other for other in self._chosen_at(key) if other is not edge)
                # the others can go around it in a flat face, best if it is square to that
                square = any(face in two.on and face.is_planar and face.surface.way.cross(_tangent(edge)).length < 1e-6 for face in one.on)
                ways.setdefault((len(edges) > 1, not square, self._way(edge)), {})[id(edge)] = edge
        needed = {way for free, _, way in ways if not free}
        for _, edges in sorted(ways.items(), key=lambda item: (item[0][0], item[0][2] not in needed, item[0][1], -len(item[1]))):
            for edge in edges.values():
                run = self._run(edge)
                ends = [(key, own) for own in run for key in {end._key() for end in own.ends()} if key in choice]
                if all(key not in done and own in choice[key] for key, own in ends):
                    first += run
                    done |= {key for key, _ in ends}
        if set(choice) - done:
            raise Unsupported('the order in which to fillet edges')
        return first

    def _run(self, edge):
        """an edge and those that go on from it in line"""
        run = [edge]
        for own in run:
            for end in own.ends():
                run += [other for other in self._chosen_at(end._key()) if other not in run and not own.is_closed
                        and self._leaving(own, end).dot(self._leaving(other, end)) < STRAIGHT - 1]
        return run

    @staticmethod
    def _way(edge):
        """the same for edges that are parallel"""
        way = _tangent(edge)._key()
        return max(way, tuple(-by + 0.0 for by in way))

    def chains(self):
        """the chosen edges as (runs of (edge, is it backwards), the flat face they go around with the face on the left)"""
        left, out, faces = dict(self.chosen), [], {}
        for edge in left.values():
            for face in edge.on:
                if face.is_planar:
                    faces.setdefault(id(face), (face, []))[1].append(edge)
        for face, edges in sorted(faces.values(), key=lambda item: -len(item[1])):
            for edge in edges:
                if id(edge) not in left:
                    continue
                chain = [(left.pop(id(edge)), edge.on[0] is not face)]
                for ahead in (True, False):
                    while True:
                        last, turned = chain[-1 if ahead else 0]
                        key = last.ends()[ahead != turned]._key()
                        following = [other for other in self._ending(face, key) if id(other) in left]
                        if len(following) != 1 or len(self._chosen_at(key)) != 2 or not _alike(last, following[0], face):
                            break
                        other = left.pop(id(following[0]))
                        chain.insert(len(chain) if ahead else 0, (other, other.on[0] is not face))
                out.append((chain, face))
        return out + [([(edge, False)], None) for edge in left.values()]


def _alike(one, two, face):
    """do the walls below two edges of a flat face go down at the same angle"""
    angles = []
    for edge in (one, two):
        wall = edge.on[edge.on[0] is face]
        if edge.is_line and not wall.is_planar:
            return False
        angles.append((_bend(edge), wall.out_at(edge.ends()[0]).dot(face.surface.way)))
    return max(abs(a - b) for a, b in zip(*angles)) < 1e-6


def _meet(one, two, near):
    """where two curves in a plane cross, the place closest to `near`. a line is (x and y of its normal, distance from 0, None),
    a circle (x and y of the middle, None, radius)"""
    if one[2] is None and two[2] is None:  # two circles cross on a line
        x, y = two[0] - one[0], two[1] - one[1]
        apart = hypot(x, y)
        if apart < 1e-9:
            raise Unsupported('a fillet or chamfer between circles around the same middle')
        along = (apart * apart + one[3] ** 2 - two[3] ** 2) / 2 / apart
        two = x / apart, y / apart, along + (one[0] * x + one[1] * y) / apart, None
    elif one[2] is None:
        one, two = two, one
    if one[2] is None:
        one, two = two, one
    x, y, distance, _ = one
    if two[2] is None:
        along = distance - x * two[0] - y * two[1]
        half = two[3] ** 2 - along ** 2
        if half < -1e-9 or two[3] < -1e-9:
            raise Unsupported('a fillet or chamfer that is too large for the curve next to it')
        half = sqrt(max(0.0, half))
        spots = [(two[0] + x * along - y * by, two[1] + y * along + x * by) for by in (half, -half)]
        return min(spots, key=lambda spot: hypot(spot[0] - near[0], spot[1] - near[1]))
    across = x * two[1] - y * two[0]
    if abs(across) < 1e-9:
        raise Unsupported('a fillet or chamfer between parallel lines')
    return (distance * two[1] - two[2] * y) / across, (x * two[2] - two[0] * distance) / across


class Side:
    """one of the two faces next to an edge, as a line or arc through 0, 0 in the plane across the edge"""

    def __init__(self, face, out, into, middle):
        """`out`: the way out of the material. `into`: along the face, away from the edge. `middle`: of an arc"""
        self.face, self.out, self.into, self.middle = face, out, into, middle
        self.radius = middle and face.surface.radius
        self.bulge = middle and (1 if middle[0] * out[0] + middle[1] * out[1] < 0 else -1)

    def moved(self, by):
        """the curve moved along `out`"""
        if self.middle is None:
            return *self.out, by, None
        return *self.middle, None, self.radius + by * self.bulge

    def nearest(self, x, y):
        if self.middle is None:
            by = x * self.out[0] + y * self.out[1]
            return x - by * self.out[0], y - by * self.out[1]
        a, b = x - self.middle[0], y - self.middle[1]
        by = self.radius / hypot(a, b)
        return self.middle[0] + a * by, self.middle[1] + b * by

    def after(self, size):
        """the point of the curve as far from the edge as `size`, in a straight line"""
        if self.middle is None:
            return self.into[0] * size, self.into[1] * size
        if size >= self.radius:
            raise Unsupported('a chamfer that is too large for the curve next to it')
        angle = 2 * asin(size / 2 / self.radius)
        ahead, down = self.radius * sin(angle), self.radius * (1 - cos(angle)) * -self.bulge
        return self.into[0] * ahead + self.out[0] * down, self.into[1] * ahead + self.out[1] * down

    def beyond(self, point, by):
        """from below or above a point of the curve back to the edge, that far outside"""
        shares = (1.0,) if self.middle is None else (1.0, 0.75, 0.5, 0.25)
        spots = [self.nearest(point[0] * share, point[1] * share) for share in shares]
        return [(x + a * by, y + b * by) for (x, y), (a, b) in ((spot, self._out(*spot)) for spot in spots)]

    def _out(self, x, y):
        if self.middle is None:
            return self.out
        return tuple((at - mid) / self.radius * self.bulge for at, mid in zip((x, y), self.middle))


def _section(sides, convex, how, size):
    """what is taken away or added, as corners with the material on the left: first the new surface, from the first to the second
    side. how many of the corners that are, and the middle of the fillet"""
    sign = 1 if convex else -1
    middle = None
    if how == 'chamfer':
        slope = [side.after(size) for side in sides]
    else:
        middle = _meet(*(side.moved(-size * sign) for side in sides), (0.0, 0.0))
        first, last = (side.nearest(*middle) for side in sides)
        start = atan2(first[1] - middle[1], first[0] - middle[0])
        turn = (atan2(last[1] - middle[1], last[0] - middle[0]) - start + pi) % (2 * pi) - pi
        count = max(4, ceil(steps(size, turn) / 2))
        angles = [start + turn * i / count for i in range(1, count)]
        slope = [first, *((middle[0] + size * cos(angle), middle[1] + size * sin(angle)) for angle in angles), last]
    for side, point in zip(sides, (slope[0], slope[-1])):
        if point[0] * side.into[0] + point[1] * side.into[1] <= 1e-9:
            raise Unsupported('a fillet or chamfer that is too large for the curve next to it')
    by = sign * (BEYOND + 4e-4 * max(side.radius or 0 for side in sides))
    out = [a + b for a, b in zip(sides[0].out, sides[1].out)]
    corner = [2 * by * value / hypot(*out) for value in out]
    around = [*sides[1].beyond(slope[-1], by), corner, *reversed(sides[0].beyond(slope[0], by))]
    return np.array([*slope, *around]), len(slope), middle


class Sweep:
    """the section along edges that follow each other around a flat face, or along a single edge"""

    def __init__(self, corners, chain, face, how, size):
        self.corners, self.chain = corners, chain
        edge, turned = chain[0]
        start, along = edge.ends()[turned], self._way(0, 0)
        left, right = edge.on[turned], edge.on[not turned]
        self.convex = _bend(edge) > 0
        out = left.out_at(start)
        if face is None and not edge.is_line:  # x is away from the middle or towards it, and y along the axis
            out = edge.normal() * (1 if edge.normal().dot(out) > -1e-9 else -1)
        x, y = out.cross(along), out
        flat = lambda vector: (vector.dot(x), vector.dot(y))
        sides = []
        for side, sign in ((left, 1), (right, -1)):
            own, middle = side.out_at(start), None
            if side.kind == GeomType.SPHERE or side.kind == GeomType.TORUS:
                if edge.is_line:
                    raise Unsupported('a fillet or chamfer of this kind of edge')
                middle = flat(own * -side.surface.radius * side._side)
            elif edge.is_line and side.kind == GeomType.CYLINDER:  # the edge can be on the flat of a triangle, a hair inside
                middle = flat(side.surface.point - start)
            elif edge.is_line and not side.is_planar:
                raise Unsupported('a fillet or chamfer of this kind of edge')
            sides.append(Side(side, flat(own), flat(own.cross(along) * sign), middle))
        self.sides, self.size, self.up, self.x = sides, size, y, x
        self.section, self.slope, self.middle = _section(sides, self.convex, how, size)
        key = chain[0][0].ends()[turned]._key()
        self.closed = chain[-1][0].ends()[not chain[-1][1]]._key() == key
        self.rows, self.witness, self.around = self._rows(), [], {}
        self._ends()
        self._curves()

    def _way(self, index, at_end):
        """the direction in which the chain goes, at the start or end of one of its edges"""
        edge, turned = self.chain[index]
        return _tangent(edge, at_end != turned) * (-1 if turned else 1)

    def _rows(self):
        """the section at every point of the edges"""
        up = np.array([*self.up])
        points, arrive, leave, self.parts = [], [], [], []
        for index, (edge, turned) in enumerate(self.chain):
            own = edge.polyline()[::-1 if turned else 1]
            if edge.is_line:
                own, ways = own[[0, -1]], np.array([[*self._way(index, 0)]] * 2)
            else:
                away = own - np.array([*edge.arc_center])
                ways = np.cross(np.array([*edge.normal()]), away) * (-1 if turned else 1) / edge.radius
            first = sum(map(len, points))
            points.append(own[:-1])
            leave.append(ways[:-1])
            arrive.append(ways[1:])
            self.parts.append((first, first + len(own) - 1))
        ending = [] if self.closed else [own[-1:]]
        self.points = np.concatenate(points + ending)
        arrive, leave = np.concatenate(arrive), np.concatenate(leave)
        arrive = np.concatenate([arrive[-1:] if self.closed else leave[:1], arrive[:-1] if self.closed else arrive])
        leave = leave if self.closed else np.concatenate([leave, arrive[-1:]])
        size = 1 + (arrive * leave).sum(1)
        if size.min() < 0.02:
            raise Unsupported('a fillet or chamfer around a very sharp corner')
        self.bent = size < 2 - STRAIGHT
        inward = np.cross(up, arrive + leave) / size[:, None]
        return self.points[:, None] + self.section[:, :1] * inward[:, None] + self.section[:, 1:] * up

    def _curve(self, index, at_end):
        """an edge of the chain moved inwards by x, seen from one of its ends, as something for _meet, and its directions there"""
        edge, _ = self.chain[index]
        along = self._way(index, at_end)
        inward = self.up.cross(along)
        if edge.is_line:
            return along, inward, None, 0
        away = edge.arc_center - Vector(self.points[self.parts[index][at_end] % len(self.points)])
        return along, inward, away, 1 if away.dot(inward) > 0 else -1

    @staticmethod
    def _inset(curve, x, frame):
        _, inward, away, inside = curve
        if away is None:
            return inward.dot(frame[0]), inward.dot(frame[1]), x, None
        return away.dot(frame[0]), away.dot(frame[1]), None, Sweep._reach(curve, x)

    @staticmethod
    def _reach(curve, x):
        """the radius of an arc of the chain after moving it inwards by x"""
        reach = curve[2].length - x * curve[3]
        if reach < -1e-3:  # as far as an edge can be off, see Sweep
            raise Unsupported('a fillet or chamfer larger than an arc')
        return 0.0 if reach < 1e-3 else reach

    def _curves(self):
        """where an arc meets something at an angle, the corner does not go in along a straight line. and between its ends an arc
        is cut into as many pieces as before"""
        count = len(self.points)
        around = set()  # the corners of the section that are on the axis of an arc
        for index, (first, last) in enumerate(self.parts):
            curve = self._curve(index, 0)
            if curve[2] is None:
                continue
            for at, (x, y) in enumerate(self.section.tolist()):
                if self._reach(curve, x) == 0:
                    self.rows[np.arange(first, last + 1) % count, at] = [*(self.chain[index][0].arc_center + self.up * y)]
                    around.add((index, at))
        for index, (first, _) in enumerate(self.parts):
            before = index - 1 if index or self.closed else None
            if before is None or not self.bent[first] or self.chain[index][0].is_line and self.chain[before][0].is_line:
                continue
            one, two = self._curve(before, 1), self._curve(index, 0)
            frame = one[0], one[1]
            corner, up = Vector(self.points[first]), self.up
            for at, (x, y) in enumerate(self.section.tolist()):
                a, b = _meet(self._inset(one, x, frame), self._inset(two, x, frame), (0.0, x))
                self.rows[first, at] = [*(corner + frame[0] * a + frame[1] * b + up * y)]
        for index, (first, last) in enumerate(self.parts):
            edge, turned = self.chain[index]
            if edge.is_line:
                a, b = self.rows[first], self.rows[last % count]
                if ((b - a) @ np.array([*self._way(index, 0)]) < 1e-7).any():
                    raise Unsupported('a fillet or chamfer that swallows an edge')
                continue
            if self.closed and len(self.chain) == 1:
                continue
            # points of the arc that are now behind the corner stay in the corner
            middle, axis = np.array([*edge.arc_center]), np.array([*edge.normal()]) * (-1 if turned else 1)
            start = (self.points[first] - middle) / edge.radius
            across = np.cross(axis, start)
            size = edge.data[4] - edge.data[3]
            low, high = (at + (np.arctan2(end @ across, end @ start) - at + pi) % (2 * pi) - pi
                         for at, end in ((0, self.rows[first] - middle), (size, self.rows[last % count] - middle)))
            if any(wide < 1e-7 and (index, at) not in around for at, wide in enumerate((high - low).tolist())):
                raise Unsupported('a fillet or chamfer that swallows an edge')
            turn = size * np.linspace(0, 1, last - first + 1)[1:-1, None]
            self.rows[first + 1:last] = np.where((turn < low)[..., None], self.rows[first], np.where(
                (turn > high)[..., None], self.rows[last % count], self.rows[first + 1:last]))

    def _ends(self):
        """how it stops: against a face, or in the air, or at a chamfer that it meets there"""
        if self.closed:
            return
        for at_end in (0, 1):
            index, row = -at_end, -at_end
            edge, turned = self.chain[index]
            key = Vector(self.points[row])._key()
            star = self.corners.star(key, edge)
            others = [other for other in star if other is not edge]
            if len(others) != 2:
                raise Unsupported('a fillet or chamfer of an edge that ends where many others meet')
            signs = [(_bend(other) > 0) == self.convex for other in others]
            free, chosen = signs[0], sum(id(other) in self.corners.chosen for other in others)
            turns = signs[0] != signs[1]
            if turns and not (chosen == 1 and id(others[signs.index(True)]) in self.corners.chosen and edge.is_line):
                raise Unsupported('a fillet or chamfer of an edge that ends where another one goes around the corner')
            if chosen and not free and not turns:
                raise Unsupported('a fillet that meets another one in an inside corner')
            along = self._way(index, at_end) * (1 if at_end else -1)
            beside = {id(face) for face in edge.on}
            walls = [face for face in self.corners._stars[key][1] if id(face) not in beside]
            point = Vector(self.points[row])
            walls = [face for face in walls if face.is_planar] if all(face.is_planar for face in walls) else walls
            out = walls[0].out_at(point)
            slant = out.dot(along)
            if abs(slant) < 0.05:
                raise Unsupported('a fillet or chamfer of an edge with a very slanted end')
            flat = len(walls) == 1 and walls[0].is_planar
            if flat and not chosen:
                # where the new surface comes out must be on the outline of what is left
                spots = self._up_to(index, at_end, point, out, 0.0)
                self.witness += [spot for spot, side in ((spots[0], 0), (spots[self.slope - 1], 1)) if not self.sides[side].middle]
            if turns:
                # the material goes on behind this corner, up to where the next one is as deep
                if not flat:
                    raise Unsupported('a fillet or chamfer that goes around a corner next to a round face')
                self.rows[row] = self._up_to(index, at_end, point, out, 0.0)
                self.around[key] = self._block([self.rows[row], self.rows[row] + np.array([*along]) * 10 * self.size][::1 if at_end else -1])
            elif free:
                more = BEYOND if flat else self.size
                self.rows[row] = self._up_to(index, at_end, point, out, more if slant > 0 else -more)
            elif flat:
                self.rows[row] = self._up_to(index, at_end, point, out, 0.0)
            else:
                raise Unsupported('a fillet or chamfer that ends at a round face')

    def _up_to(self, index, at_end, point, out, more):
        """the section moved along the edge until it is in the plane through `point`, or as far as `more` outside of it"""
        along, inward, away, inside = self._curve(index, at_end)
        if away is None:
            rows = self.rows[-at_end]
            by = more - (rows - np.array([*point])) @ np.array([*out])
            return rows + (by / out.dot(along))[:, None] * np.array([*along])
        curve, rows, frame = (along, inward, away, inside), [], (along, inward)
        flat = out.dot(along), out.dot(inward)
        size = hypot(*flat)
        for x, y in self.section.tolist():
            plane = flat[0] / size, flat[1] / size, (more - y * out.dot(self.up)) / size, None
            a, b = _meet(self._inset(curve, x, frame), plane, (0.0, x))
            rows.append([*(point + along * a + inward * b + self.up * y)])
        return np.array(rows)

    def _block(self, ends):
        flat = np.asarray(triangulate([self.section]), 'i8')
        around, start = len(self.section), number(1, lambda _: self._surface(0))
        index = np.arange(2 * around).reshape(2, -1)
        triangles = np.concatenate([grid(np.concatenate([index, index[:, :1]], 1)), flat[:, ::-1], flat + around])
        return solid_of(np.concatenate(ends), triangles, np.full(len(triangles), start))

    def solid(self):
        around, runs = len(self.section), len(self.rows)
        index = np.arange(runs * around).reshape(runs, around)
        index = np.concatenate([index, index[:self.closed]])
        triangles = [grid(np.concatenate([index, index[:, :1]], 1))]
        start = number(len(self.chain) + 3, self._surface)
        part = np.repeat(np.arange(len(self.parts)), [last - first for first, last in self.parts])
        # what steps out from the ends of the new surface belongs to it, that shows a hair where round faces are flat
        new = (np.arange(around) < self.slope) | (np.arange(around) == around - 1)
        own = np.where(new, start + part[:, None], start + len(self.chain))
        faces = [np.repeat(own.reshape(-1), 2)]
        if not self.closed:
            flat = np.asarray(triangulate([self.section]), 'i8')
            for at_end in (0, 1):
                triangles.append(index[-at_end][flat if at_end else flat[:, ::-1]])
                faces.append(np.full(len(flat), start + len(self.chain) + 1 + at_end))
        triangles, faces, points = np.concatenate(triangles), np.concatenate(faces), self.rows.reshape(-1, 3)
        _, first, same = np.unique(np.round(points, 9) + 0.0, axis=0, return_index=True, return_inverse=True)
        triangles = same.reshape(-1)[triangles]
        a, b, c = triangles.T
        keep = (a != b) & (b != c) & (c != a)
        made = solid_of(points[first], triangles[keep], faces[keep])
        if made.volume() < 0:
            made = solid_of(points[first], triangles[keep][:, ::-1], faces[keep])
        return made

    def _surface(self, i):
        """what the new surface is next to each edge, then the sides that end up in the air, and the ends"""
        if i == len(self.chain):
            return GeomType.OTHER, Vector(), self.up, object()
        if i > len(self.chain):
            points = self.rows[-(i - len(self.chain) - 1)]
            out = Vector(np.cross(points, np.roll(points, -1, 0)).sum(0)).normalized()
            return GeomType.PLANE, Vector(points[0]), out
        edge, _ = self.chain[i]
        along, inward, away, inside = self._curve(i, 0)
        corner = Vector(self.points[self.parts[i][0]])
        spot = lambda x, y: corner + inward * x + self.up * y
        a, b = self.section[[0, self.slope - 1]].tolist()
        if away is None:
            if self.middle:
                return GeomType.CYLINDER, spot(*self.middle), along, self.size
            return GeomType.PLANE, spot(*a), along.cross(spot(*b) - spot(*a)).normalized()
        axis = corner + away
        reach = lambda x: self._reach((along, inward, away, inside), x)
        if self.middle:
            x, y = self.middle
            if reach(x) == 0:
                return GeomType.SPHERE, axis + self.up * y, None, self.size, False
            return GeomType.TORUS, axis + self.up * y, self.up, self.size, True, None, reach(x)
        if abs(a[1] - b[1]) < 1e-9:
            return GeomType.PLANE, spot(*a), self.up
        opens = (reach(b[0]) - reach(a[0])) / (b[1] - a[1])
        if abs(opens) < 1e-9:
            return GeomType.CYLINDER, axis, self.up, reach(a[0])
        return GeomType.CONE, axis + self.up * (a[1] - reach(a[0]) / opens), self.up, opens


def _corner_cut(corners, key, size):
    """where three chamfers meet there is one more flat face, through the three points where they cross on the old faces"""
    corner, edges = Vector(*key), corners._stars[key][0]
    convex = {_bend(edge) > 0 for edge in edges}
    if len(edges) > 3 or len(convex) > 1:
        raise Unsupported('a chamfer of all edges that meet in a corner')
    spots = []
    for face in corners._stars[key][1]:
        beside = [edge for edge in edges if face in edge.on]
        out, curves, frame = face.out_at(corner), [], None
        for edge in beside:
            into = out.cross(_tangent(edge, edge.ends()[0]._key() != key)) * (1 if edge.on[0] is face else -1)
            frame = frame or (into, out.cross(into))
            if edge.is_line:
                curves.append((into.dot(frame[0]), into.dot(frame[1]), size, None))
            else:
                away = edge.arc_center - corner
                curves.append((away.dot(frame[0]), away.dot(frame[1]), None, edge.radius - size * (1 if away.dot(into) > 0 else -1)))
        straight = [edge for edge in beside if edge.is_line]
        if len(beside) != 2 or face.kind not in (GeomType.PLANE, GeomType.CYLINDER) or not face.is_planar and len(straight) != 1:
            raise Unsupported('a chamfer of all edges that meet in a corner')
        if face.is_planar:
            a, b = _meet(*curves, (size, 0.0))
            spots.append(corner + frame[0] * a + frame[1] * b)
        else:  # along the straight edge, and around the cylinder
            into = out.cross(_tangent(straight[0])) * (1 if straight[0].on[0] is face else -1)
            middle = out * -face.surface.radius * face._side
            a, b = Side(face, (0.0, 1.0), (1.0, 0.0), (middle.dot(into), middle.dot(out))).after(size)
            spots.append(corner + into * a + out * b + corners._leaving(straight[0], corner) * size)
    center = sum(spots, Vector()) / 3
    points = np.array([[*(corner + (corner - center) * 0.05)], *([*(center + (spot - center) * 1.5)] for spot in spots)])
    sides = np.array([[1, 2, 3], [0, 2, 1], [0, 3, 2], [0, 1, 3]])
    if np.linalg.det(points[1:] - points[0]) < 0:
        sides = sides[:, ::-1]
    face = number(1, lambda _: (GeomType.PLANE, center, (spots[1] - spots[0]).cross(spots[2] - spots[0]).normalized()))
    return convex.pop(), solid_of(points, sides, np.full(4, face))


def _check(solid, corners, sweeps):
    """a fillet or chamfer is right if its border is on what is left of the faces, and if it swallowed no other edge"""
    points = solid.to_mesh64().vert_properties[:, :3]
    left = set(_names(points))

    def there(spots, off=1e-5):
        """round faces are flat between the corners of their triangles, so what is not on a corner can be a little off"""
        spots = [spot for spot, name in zip(np.asarray(spots), _names(spots)) if name not in left]
        return all(np.abs(points - spot).max(1).min() < off for spot in spots)

    full = [np.array(key) for key in corners.full()]
    for sweep in sweeps:
        off = 1e-5 + sweep.size * 1e-3
        for side, at in zip(sweep.sides, (0, sweep.slope - 1)):
            rows = sweep.rows[:, at] if sweep.closed else sweep.rows[1:-1, at]
            rows = [row for row in rows if all(np.linalg.norm(row - corner) > 3 * sweep.size for corner in full)]
            if not side.middle and rows and not there(rows):
                raise Unsupported('a fillet or chamfer that is too large for a face next to it')
        if sweep.witness and not there(sweep.witness, off):
            raise Unsupported('a fillet or chamfer that is too large for a face next to it')
    on_them = {name for sweep in sweeps for name in _names(sweep.points)}
    faces = {id(face): face for edge in corners.chosen.values() for face in edge.on}
    others = {id(edge): edge for face in faces.values() for edge in face._edges if id(edge) not in corners.chosen}
    for edge in others.values():
        spots = edge.polyline()
        ends = [name in on_them for name in _names(spots[[0, -1]])]
        spots = spots[[0, -1]][[not end for end in ends]] if any(ends) else spots
        if len(spots) and not there(spots):
            raise Unsupported('a fillet or chamfer that swallows an edge')


def _names(points):
    """points that are the same get the same name, but for a few that are off by a hair"""
    return list(map(tuple, (np.asarray(points).round(5) + 0.0).tolist()))
