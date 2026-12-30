"""rounds every sharp outward edge of a finished mesh. a ball rolls along the net of these edges: each corner of the net gets its
own section and radius, as large as there is room for, and the whole net is taken away in one go"""
from copy import copy

import numpy as np
from ..core.solids import Manifold, Mesh64, OpType

SHARP = 0.45  # radians an edge has to turn to count
PIECES = 5  # flat pieces across a rounding
STEP = 0.006  # steps lower than this are no edges, shapes that were joined can have them
BACK = 0.6  # a pointed edge moves back by this share of the size at most
CROWDED = 10  # corners that stay sharp, closer together than this many sizes: then all of the chain does
SLOPE = 0.5  # how fast a radius may change along an edge
FOLD = 1e-3  # crossings of the surface with itself that are less deep than this are noise
OUT = 0.01  # how far the cutter reaches out of the part
AROUND = PIECES + 6  # points of a section: the tip, two beside it on each side, and the round ones


def dot(a, b):
    return (a * b).sum(-1, keepdims=True)


def unit(a):
    return a / np.maximum(np.sqrt(dot(a, a)), 1e-12)


def soften(solid, size):
    done = [_soften(body, size) for body in solid.decompose()]
    return Manifold.batch_boolean(done, OpType.Add) if len(done) > 1 else [*done, solid][0]


def _soften(solid, size):
    net = Net(solid.simplify(STEP), size)  # only the net, what is not rounded stays as it is
    for attempt in range(8):  # a part must not come out damaged: where something is wrong the edges get less, then nothing
        if not len(net.half):
            return solid
        done, faults = cut(solid, net.cutter(), net.expected().sum())
        if done and not len(faults):
            return done
        if not done or not net.yield_at(faults, attempt):
            break
    groups = np.array_split(np.unique(net.runs), 2)  # nobody knows where: in halves, until those that do harm are alone. they stay sharp
    for _ in range(20):
        if not groups:
            break
        runs = groups.pop(0)
        if not len(runs):
            continue
        some = net.only(runs)
        done, faults = cut(solid, some.cutter(), some.expected().sum())
        if done and not len(faults):
            solid = done
        elif len(runs) > 1:
            groups += np.array_split(runs, 2)
    return solid


def cut(solid, cutter, expected):
    """what is left without the dust between faces that touch, None if that can't be right, and where its new surface crosses itself"""
    cutter = cutter.as_original()
    done, *dust = sorted((solid - cutter).decompose(), key=lambda body: -body.volume())
    gone = solid.volume() - done.volume()
    if sum(body.volume() for body in dust) > 1e-3 + 0.01 * expected or not -1e-6 <= gone <= 1.2 * expected + 1e-3:
        return None, ()
    mesh = done.to_mesh64()
    points, triangles = np.array(mesh.vert_properties[:, :3]), np.array(mesh.tri_verts, 'i8')
    new = [triangles[a // 3:b // 3] for a, b, name in zip(mesh.run_index[:-1], mesh.run_index[1:], mesh.run_original_id) if name == cutter.original_id()]
    faults = crossings(points, np.concatenate(new)) if new else ()
    return (done if len(faults) or done.genus() == solid.genus() else None), faults


def crossings(points, triangles):
    """where a surface goes through itself, deeper than FOLD"""
    corners = points[triangles]
    low, high = corners.min(1), corners.max(1)
    cell, count = np.median(high - low, 0).max() + 1e-3, np.array([np.inf])
    while count.sum() > 3 * len(low):  # long ones lie in many cells
        first = np.floor((low - low.min(0)) / cell).astype('i8')
        many = np.floor((high - low.min(0)) / cell).astype('i8') - first + 1
        count = many.prod(1)
        cell *= 1.5
    which = np.repeat(np.arange(len(low)), count)
    nth = np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count)
    wide, deep = many[which, 0], many[which, 1]
    x, y, z = (first[which] + np.stack([nth % wide, nth // wide % deep, nth // (wide * deep)], 1)).T
    name = x + (x.max() + 1) * (y + (y.max() + 1) * z)
    # all that share a cell side by side, from left to right, so that the search ends where the next one begins too far right
    order = np.lexsort((low[which, 0], name))
    name, which = name[order], which[order]
    (left, *start), (right, *stop) = (low[which] + FOLD / 2).T.astype('f4'), (high[which] - FOLD / 2).T.astype('f4')
    pairs, step, one = [np.zeros((0, 2), 'i8')], 1, np.arange(len(name))
    while len(one):
        one = one[:np.searchsorted(one, len(name) - step)]
        two = one + step
        go = (name[one] == name[two]) & (left[two] < right[one])
        one, two = one[go], two[go]
        near = (start[0][one] < stop[0][two]) & (start[0][two] < stop[0][one])
        near &= (start[1][one] < stop[1][two]) & (start[1][two] < stop[1][one])
        pairs.append(np.stack([which[one[near]], which[two[near]]], 1))
        step += 1
    pairs = np.concatenate(pairs)
    a, b = triangles[pairs[:, 0]], triangles[pairs[:, 1]]
    joined = np.zeros(len(pairs), bool)
    for k in range(9):
        joined |= a[:, k // 3] == b[:, k % 3]
    pairs = pairs[~joined]
    normals = unit(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    found = [np.zeros((0, 3))]
    for a, b in (pairs.T, pairs.T[::-1]):  # the sides of one through the other
        above = ((corners[a] - corners[b][:, :1]) * normals[b][:, None]).sum(2)
        for k in range(3):
            one, two = above[:, k], above[:, k - 2]
            through = np.flatnonzero((one * two < 0) & (np.minimum(abs(one), abs(two)) > FOLD))
            start, end = corners[a[through], k], corners[a[through], k - 2]
            spots = start + (end - start) * (one[through] / (one[through] - two[through]))[:, None]
            sides = np.roll(corners[b[through]], -1, 1) - corners[b[through]]
            inward = np.cross(normals[b[through]][:, None], sides)
            found.append(spots[(((spots[:, None] - corners[b[through]]) * unit(inward)).sum(2) > 0).all(1)])
    return np.concatenate(found)


class Net:
    def __init__(self, solid, size):
        mesh = solid.to_mesh64()
        self.size, self.points, self.triangles = size, np.array(mesh.vert_properties[:, :3]), np.array(mesh.tri_verts, 'i8')
        corners = self.points[self.triangles]
        self.normals = unit(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
        # sides of triangles: 3 * triangle + 0, 1 or 2
        sides = np.stack([self.triangles, np.roll(self.triangles, -1, 1)], 2).reshape(-1, 2)
        code, back = sides @ [len(self.points), 1], sides @ [1, len(self.points)]
        order = np.argsort(code)
        self.back = order[np.searchsorted(code[order], back)]
        self.way = unit(self.points[sides[:, 1]] - self.points[sides[:, 0]])
        self.start = self.points[sides[:, 0]]
        face = np.arange(len(sides)) // 3
        self.inward = np.cross(self.normals[face], self.way)
        one, two = self.normals[face], self.normals[self.back // 3]
        self.turn = np.arctan2(np.linalg.norm(np.cross(one, two), axis=1), (one * two).sum(1))
        self.sharp = self.turn > SHARP
        self.convex = self.sharp & ((np.cross(one, two) * self.way).sum(1) > 0)
        bed = self.points[:, 2].min() + 1e-6
        self.split(sides, bed)
        self.room()

    def split(self, sides, bed):
        """the sharp outward edges, long ones in pieces, so that what is tight in one place stays there"""
        half = np.flatnonzero(self.convex & (sides[:, 0] < sides[:, 1]))
        a, b = self.points[sides[half]].transpose(1, 0, 2)
        length = np.linalg.norm(b - a, axis=1)
        step = 2 * self.size
        pieces = np.where(length > 3 * step, 2 + np.ceil((length - 2 * step) / (4 * step)), 1).astype(int)
        which = np.repeat(np.arange(len(half)), pieces)
        nth = np.arange(len(which)) - np.repeat(np.cumsum(pieces) - pieces, pieces)
        count, full = pieces[which], length[which]
        at = lambda k: np.where(k == 0, 0, np.where(k == count, full, step + (k - 1) * (full - 2 * step) / np.maximum(count - 2, 1)))
        self.low, self.high = at(nth), at(nth + 1)
        extra = len(self.points) + np.cumsum(nth > 0) - 1
        first = np.where(nth == 0, sides[half][which, 0], extra)
        last = np.where(nth == count - 1, sides[half][which, 1], extra + 1)
        self.half, self.ends = half[which], np.stack([first, last], 1)
        inner = nth > 0
        self.points = np.concatenate([self.points, a[which][inner] + self.way[self.half][inner] * self.low[inner][:, None]])
        self.bed = (self.points[self.ends][:, :, 2] < bed).all(1)
        self.runs = self.patches(len(self.points), *self.ends.T)[self.ends[:, 0]]
        self.hollow = sides[np.flatnonzero(self.sharp & ~self.convex)]

    @staticmethod
    def patches(count, one, two):
        """a name for each of some things, the same for all that hang together"""
        name = np.arange(count)
        while True:
            new, low = name.copy(), np.minimum(name[one], name[two])
            np.minimum.at(new, name[one], low)
            np.minimum.at(new, name[two], low)
            new = new[new]
            if (new == name).all():
                return name
            name = new

    def walk(self, spots, sides, far):
        """straight on over the faces from places on some sides, up to a sharp edge or as `far` as asked. how far it came, the
        side it stopped at or -1, and the triangle"""
        spots, ways, face = spots.copy(), self.inward[sides].copy(), sides // 3
        gone, hit, on = np.zeros(len(sides)), np.full(len(sides), -1), np.arange(len(sides))
        came = sides % 3
        for _ in range(40):
            if not len(on):
                break
            own = face[on, None] * 3 + np.arange(3)
            out = -self.inward[own]
            speed = (out * ways[on, None]).sum(2)
            speed[np.arange(len(on)), came[on]] = 0
            apart = ((self.start[own] - spots[on, None]) * out).sum(2)
            to = np.where(speed > 1e-9, np.maximum(apart, 0) / np.maximum(speed, 1e-9), np.inf)
            k = to.argmin(1)
            to, side = to[np.arange(len(on)), k], own[np.arange(len(on)), k]
            stop = gone[on] + to >= far[on]
            to = np.where(stop, far[on] - gone[on], to)
            gone[on] += to
            spots[on] += ways[on] * to[:, None]
            edge = ~stop & self.sharp[side]
            hit[on[edge]] = side[edge]
            go = ~stop & ~edge
            on, side = on[go], self.back[side[go]]
            face[on], came[on] = side // 3, side % 3
            normal = self.normals[face[on]]
            ways[on] = unit(ways[on] - normal * dot(ways[on], normal))
        return gone, hit, face, spots, ways

    def room(self):
        """the largest radius at each corner, so that what is taken from a face leaves some of it"""
        count, turn = len(self.half), self.turn[self.half]
        reach = np.tan(np.minimum(turn, 3.1) / 2)  # how wide it gets for a radius of 1
        tip = 1 / np.cos(np.minimum(turn, 3.1) / 2) - 1  # how far a pointed edge moves back for a radius of 1
        limit = self.size * np.minimum(1, BACK / tip)
        short = self.high - self.low < self.size / 2
        for share in (0.5, 0.1, 0.9):
            some = np.arange(count) if share == 0.5 else np.flatnonzero(~short)
            for side in (self.half, self.back[self.half]):
                spots = self.start[self.half[some]] + self.way[self.half[some]] * (self.low + share * (self.high - self.low))[some, None]
                far, hit, _, _, ways = self.walk(spots, side[some], 2.2 * limit[some] * reach[some])
                facing = -(ways * self.inward[hit]).sum(1)
                there = (hit >= 0) & (facing > 0.3)
                setback = 0.95 * far * np.where(self.convex[hit], facing / np.maximum(1 + facing, 1e-9), 1)
                limit[some[there]] = np.minimum(limit[some[there]], setback[there] / reach[some[there]])
        self.radii = np.full(len(self.points), self.size, float)
        for side in (0, 1):
            np.minimum.at(self.radii, self.ends[:, side], limit)

    def expected(self):
        """about how much goes at each edge"""
        size, half = self.radii[self.ends].max(1), np.minimum(self.turn[self.half], 2.8) / 2
        area = np.where(self.bed, np.sin(half) ** 2 * np.tan(half), np.tan(half) - half)
        return size ** 2 * area * (self.high - self.low)

    def sections(self):
        """for both ends of every edge the points around a cut square to it: the tip, then from its left face to the right one, as
        it looks from that end. each reaches a little out"""
        ends = np.concatenate([self.ends[:, 0], self.ends[:, 1]])
        left = np.concatenate([self.half, self.back[self.half]])
        right_ = self.back[left]
        way, spot, bed = self.way[left], self.points[ends], np.tile(self.bed, 2)
        radius = np.maximum(self.radii[ends], 1e-4)[:, None]
        flat = [self.normals[side // 3] for side in (left, right_)]
        touch, deep = [own.copy() for own in flat], [np.zeros((len(ends), 1)) for _ in flat]
        middle, cos_ = self.ball(touch, deep, radius)
        todo = np.arange(len(ends))
        for _ in range(4):  # where the ball touches, a curved face can have another direction
            moved = np.zeros(len(todo), bool)
            for k, side in enumerate((left, right_)):
                inward = self.inward[side[todo]]
                setback = np.maximum(((middle[todo] + radius[todo] * touch[k][todo]) * inward).sum(1), 0)
                _, _, face, there, _ = self.walk(spot[todo] + way[todo] * 1e-3, side[todo], setback)
                normal = unit(self.normals[face] - way[todo] * dot(self.normals[face], way[todo]))
                moved |= dot(normal, touch[k][todo])[:, 0] < 1 - 1e-5
                touch[k][todo], deep[k][todo] = normal, dot(normal, there - spot[todo])
            todo = todo[moved]
            if not len(todo):
                break
            middle[todo], cos_[todo] = self.ball([own[todo] for own in touch], [own[todo] for own in deep], radius[todo])
        one, two = touch
        turn = np.arccos(np.clip(cos_, -1, 1))[:, None]
        t = np.linspace(0, 1, PIECES + 1)[:, None]
        round_ = (np.sin((1 - t) * turn) * one[:, None] + np.sin(t * turn) * two[:, None]) / np.maximum(np.sin(turn), 1e-3)
        arc = middle[:, None] + radius[:, None] * np.where(bed[:, None, None], one[:, None] * (1 - t) + two[:, None] * t, round_)
        rings = np.empty((len(ends), AROUND, 3))
        rings[:, 3:-2] = arc
        for k, near, beside, contact in ((0, 1, 2, arc[:, 0]), (1, -1, -2, arc[:, -1])):
            bulge = np.linalg.norm(contact, axis=1)[:, None] * np.sqrt(np.maximum(1 - dot(flat[k], touch[k]) ** 2, 0)) / 3
            rings[:, near] = contact / 2 + unit(flat[k] + touch[k]) * (OUT + bulge)
            rings[:, beside] = contact + OUT * touch[k]
        rings[:, 0] = (flat[0] + flat[1]) / np.maximum(1 + dot(*flat), 0.05) * OUT
        return ends, way, spot, rings, radius[:, 0]

    @staticmethod
    def ball(normals, deep, radius):
        """the middle of a ball in the corner between two planes, and the cosine of their angle"""
        one, two = normals
        cos_ = dot(one, two)
        a, b = deep[0] - radius, deep[1] - radius
        return ((a - cos_ * b) * one + (b - cos_ * a) * two) / np.maximum(1 - cos_ ** 2, 1e-3), cos_

    def cutter(self):
        """what goes. where a pointed corner reaches further than its edge is long the radius gets smaller"""
        for _ in range(10):
            points, triangles, one, two = self.build()
            if self.crowded() or self.fade():
                if not len(self.half):
                    return Manifold()
                continue
            folded = (((two - one) * self.way[self.half][:, None]).sum(2) < -1e-3).any(1)
            if not folded.any():
                break
            self.radii[np.unique(self.ends[folded])] *= 0.7
        used, triangles = np.unique(triangles, return_inverse=True)
        return Manifold(Mesh64(points[used], triangles.reshape(-1, 3).astype('u8')))

    def crowded(self):
        """leaves chains sharp that would only be round here and there between corners that can't be. whether there were some"""
        runs, chain = np.unique(self.runs, return_inverse=True)
        long = np.bincount(chain, self.high - self.low)
        radii = self.radii.copy()
        radii[self.faded] = 0
        one, two = radii[self.ends].T
        first, where = np.unique(self.ends.reshape(-1), return_index=True)
        many = np.bincount(np.repeat(chain, 2)[where], np.isin(first, self.faded), len(runs))
        many += np.bincount(chain, abs(one - two) > 0.4 * self.size, len(runs)) / 2
        drop = long < CROWDED * self.size * many
        if drop.any():
            self.keep(~drop[chain])
        return drop.any()

    def fade(self):
        """a rounding gets smaller little by little towards a place where it has to be small. whether that changes something"""
        before = self.radii.copy()
        self.radii[self.faded] = 0
        (one, two), slope = self.ends.T, (self.high - self.low) * SLOPE
        while True:
            last = self.radii.copy()
            np.minimum.at(self.radii, one, last[two] + slope)
            np.minimum.at(self.radii, two, last[one] + slope)
            if (self.radii == last).all():
                return (np.delete(before - self.radii, self.faded) > 0.05 * self.size).any()

    def yield_at(self, faults, attempt):
        """a small radius near these places, later none, further and further around. whether that changes something"""
        used = np.unique(self.ends)
        near = np.zeros(len(used), bool)
        for some in np.array_split(faults, len(faults) // 500 + 1):
            apart = np.linalg.norm(self.points[used][:, None] - some, axis=2)
            near[apart.argmin(0)] = True
            near |= (apart < self.size * (1 + attempt / 2)).any(1)
        self.radii[used[near]] *= 0 if attempt else 0.3
        self.keep((self.radii[self.ends] > 0).any(1))
        return bool(near.any())

    def keep(self, some):
        self.half, self.ends, self.low, self.high, self.bed, self.runs = (
            own[some] for own in (self.half, self.ends, self.low, self.high, self.bed, self.runs))

    def only(self, runs):
        """the net with just some of its runs of edges"""
        net = copy(self)
        net.radii = self.radii.copy()
        net.keep(np.isin(self.runs, runs))
        return net

    def build(self):
        ends, way, spot, rings, radius = self.sections()
        count = len(self.half)
        flip = np.array([0, *range(AROUND - 1, 0, -1)])
        order = np.argsort(ends, kind='stable')
        corners, begin, many = np.unique(ends[order], return_index=True, return_counts=True)
        hollow = np.zeros(len(self.points), bool)
        hollow[self.hollow.reshape(-1)] = True
        # two edges: the ring lies in the plane between them
        pair = begin[many == 2]
        a, b = order[pair], order[pair + 1]
        out = way[a] - way[b]
        good = np.linalg.norm(out, axis=1) > 0.2
        wild = np.abs(rings).max((1, 2)) > 4 * self.size
        good &= ~(wild[a] | wild[b])
        pair_left = [*a[~good], *b[~good]]
        a, b, out = a[good], b[good], unit(out[good])
        slide = lambda ring, way: ring - dot(ring, out[:, None]) / dot(way, out)[:, None] * way[:, None]
        rings[a] = (slide(rings[a], way[a]) + slide(rings[b][:, flip], way[b])) / 2
        rings[b] = rings[a][:, flip]
        points = [(rings + spot[:, None]).reshape(-1, 3)]
        names = np.arange(len(ends) * AROUND).reshape(-1, AROUND)
        names[b] = names[a][:, flip]
        self.extra, self.count, self.caps = [], names.size, []
        faded = list(pair_left)
        capped = []
        normals = self.walls(set(corners[hollow[corners] & (many == 1)].tolist()))
        for at, number in zip(begin[many != 2].tolist(), many[many != 2].tolist()):
            own = order[at:at + number]
            vertex = ends[own[0]]
            if number == 1 and vertex in normals and not wild[own[0]]:
                out, w = normals[vertex], way[own[0]]
                if abs(out @ w) > 0.3:  # it runs into a wall
                    points[0][names[own[0]]] -= np.outer((points[0][names[own[0]]] - spot[own[0]]) @ out / (w @ out), w)
                    capped.append(own[0])
                    continue
            if number == 3 and not hollow[vertex] and self.corner(own, spot[own[0]], radius[own[0]], names):
                continue
            faded.extend(own)
        self.faded = np.unique(ends[faded]) if faded else np.zeros(0, 'i8')
        if faded:
            points[0][names[faded]] = spot[faded][:, None] + (points[0][names[faded]] - spot[faded][:, None]) * 1e-3
        caps = names[[*faded, *capped]].reshape(-1, AROUND)
        fans = np.stack([np.repeat(caps[:, :1], AROUND - 2, 1), caps[:, 1:-1], caps[:, 2:]], 2).reshape(-1, 3)
        one, two = names[:count], names[count:][:, flip]
        one2, two2 = np.roll(one, -1, 1), np.roll(two, -1, 1)
        tubes = np.concatenate([np.stack([one, two, two2], 2).reshape(-1, 3), np.stack([one, two2, one2], 2).reshape(-1, 3)])
        points = np.concatenate([points[0], *(np.reshape(own, (-1, 3)) for own in self.extra)])
        triangles = np.concatenate([tubes, fans, np.array(self.caps, 'i8').reshape(-1, 3)])
        return points, triangles, points[one], points[two]

    def walls(self, vertices):
        """the way out of the faces that an edge runs into at these corners"""
        if not vertices:
            return {}
        found = {}
        own = {vertex: set() for vertex in vertices}
        for end, half in zip(self.ends.reshape(-1).tolist(), np.repeat(self.half, 2).tolist()):
            if end in own:
                own[end] |= {half // 3, int(self.back[half]) // 3}
        for vertex in vertices:
            faces = np.flatnonzero((self.triangles == vertex).any(1))
            beside = self.normals[list(own[vertex])]
            walls = [self.normals[face] for face in faces if (beside @ self.normals[face]).max() < np.cos(SHARP)]
            if walls:
                found[vertex] = unit(np.sum(np.unique(np.round(walls, 6), axis=0), 0))
        return found

    def add(self, points):
        points = np.reshape(points, (-1, 3))
        self.extra.append(points)
        self.count += len(points)
        return list(range(self.count - len(points), self.count))

    def corner(self, own, spot, radius, names):
        """where three edges meet: the ball stands still, with a piece of it between them"""
        left = np.where(own < len(self.half), self.half[own % len(self.half)], self.back[self.half[own % len(self.half)]])
        one, two, bed = self.normals[left // 3], self.normals[self.back[left] // 3], self.bed[own % len(self.half)]
        order = [0]
        for _ in range(2):  # the right side of one is the left one of the next
            order.append(max((k for k in range(3) if k not in order), key=lambda k: two[order[-1]] @ one[k]))
        own, bed = own[order], bed[order]
        before = two[np.roll(order, 1)]
        normals = unit(before + one[order])  # left of each
        if (before * one[order]).sum(1).min() < 0.98 or abs(np.linalg.det(normals)) < 0.1:  # a face that bends is none
            return False
        out = np.linalg.solve(normals, np.ones(3))
        middle = spot - radius * out
        touch = middle + radius * normals
        tip, on = self.add(spot + OUT * out)[0], self.add(touch)
        beside, halfway = self.add(touch + OUT * normals), self.add((spot + touch) / 2 + OUT * normals)
        arcs, place = {}, dict(zip(on, touch))
        t = np.linspace(0, 1, PIECES + 1)[1:-1, None]
        for k in range(3):
            a, b = normals[k], normals[(k + 1) % 3]
            turn = np.arccos(np.clip(a @ b, -1, 1))
            spots = middle + radius * (a * (1 - t) + b * t if bed[k] else (np.sin((1 - t) * turn) * a + np.sin(t * turn) * b) / np.sin(turn))
            arcs[k] = [on[k], *self.add(spots), on[(k + 1) % 3]]
            place.update(zip(arcs[k][1:-1], spots))
            names[own[k]] = [tip, halfway[k], beside[k], *arcs[k], beside[(k + 1) % 3], halfway[(k + 1) % 3]]
        # rows of points from one of the three to the arc across. on the bed that is the round one
        first = next((k for k in range(3) if bed[k] and bed[k - 1]), 0)
        down, up, last = arcs[first], arcs[(first + 2) % 3][::-1], arcs[(first + 1) % 3]
        rows = [[on[first]]]
        for i in range(1, PIECES):
            a, b = place[down[i]] - middle, place[up[i]] - middle
            t = np.linspace(0, 1, i + 1)[1:-1, None]
            rows.append([down[i], *self.add(middle + unit(a * (1 - t) + b * t) * np.linalg.norm(a)), up[i]])
        rows.append(last)
        for above, below in zip(rows, rows[1:]):
            self.caps += [(above[i], below[i], below[i + 1]) for i in range(len(above))]
            self.caps += [(above[i], below[i + 1], above[i + 1]) for i in range(len(above) - 1)]
        return True
