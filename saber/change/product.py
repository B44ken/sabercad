"""A * B: every point of A plus every point of B"""
import numpy as np

from ..core.again import remember
from ..core.flat import Flat, union
from ..core.matrix import frame
from ..core.shape import Shape, mesh
from ..core.solids import ADD, CrossSection, Manifold
from ..make.tube import tube


@remember
def product(a, b):
    points = [p + q for p in a.points for q in b.points]
    curves, flats, solids, thin = [], [], [], []
    for one, two in (a, b), (b, a):
        for p in one.points:
            curves += [curve + p for curve in two.curves]
            flats += [flat.moved(p) for flat in two.flats]
            solids += [solid.moved(way=p) for solid in two.parts[3]]
        for flat in two.flats:
            for line in lines(one):
                way = line[1] - line[0]
                if abs(way @ flat.rows[2]) > 1e-9 * np.linalg.norm(way):
                    solids.append(flat.moved(line[0]).pushed(way))
                else:
                    flats.append(slid(flat, way).moved(line[0]))
        if two.later:
            for curve in one.curves:
                round_ = two.ball and tube(curve, two.ball)
                solids += [round_] if round_ else times_pieces(two.solid, segments(curve))
            for flat in one.flats:
                for part in flat.outline.decompose():
                    solids += times_pieces(two.solid, map(flat.in_space, flat.with_outline(part).pieces()))
    for one in lines(a):
        for two in lines(b):
            flat = parallelogram(one, two)
            if flat:
                flats.append(flat)
            else:  # two parallel lines make a longer one
                corners = (one[:, None] + two[None]).reshape(-1, 3)
                along = corners @ (one[1] - one[0])
                thin.append(corners[[along.argmin(), along.argmax()]])
    for one in a.flats:
        for two in b.flats:
            if abs(one.rows[2] @ two.rows[2]) > 1 - 1e-9:
                turn = two.rows[:2] @ one.rows[:2].T
                outline = union([CrossSection.hull_points(sums(p, q @ turn)) for p in one.pieces() for q in two.pieces()])
                flats.append(Flat(outline, one.rows, one.origin + two.origin))
            else:
                solids += [Manifold.hull_points(sums(one.in_space(p), two.in_space(q)))
                           for p in one.pieces() for q in two.pieces()]
    if a.later and b.later:
        solids.append(a.solid.minkowski_sum(b.solid))
    out = Shape(points, curves, flats, solids)
    for one, two in (a, b), (b, a):
        if two.ball and one.name == 'points' and len(one.points) == 1:
            out.ball = two.ball[0], two.ball[1] + one.points[0]
    out.curves += [line for line in thin if not any(lies_in(line, flat) for flat in out.flats)]
    return out


def sums(a, b):
    return (a[:, None] + b[None]).reshape(-1, a.shape[1])


def lines(shape):
    """the straight lines of its curves"""
    return [line for curve in shape.curves for line in segments(curve)]


def segments(curve):
    return [curve[i:i + 2] for i in range(len(curve) - 1)]


def slid(flat, way):
    """a flat and all it passes on its way, which stays in the plane"""
    way = way @ flat.rows[:2].T
    return flat.with_outline(union([CrossSection.hull_points(np.concatenate([p, p + way])) for p in flat.pieces()]))


def parallelogram(one, two):
    a, b = one[1] - one[0], two[1] - two[0]
    out = np.cross(a, b)
    if np.linalg.norm(out) < 1e-9 * np.linalg.norm(a) * np.linalg.norm(b):
        return None
    rows = frame(out)
    corners = np.array([0 * a, a, a + b, b]) @ rows[:2].T
    return Flat(CrossSection.hull_points(corners), rows, one[0] + two[0])


def times_pieces(solid, pieces):
    """a solid times a connected set that is given as convex pieces"""
    pieces, out = list(pieces), []
    for body in solid.decompose():
        corners, triangles = mesh(body)
        if body.hull().volume() - body.volume() < 1e-6 * body.volume():
            hulls = [Manifold.hull_points(sums(corners, piece)) for piece in pieces]
            # neighbors overlap, so this needs no careful join, and it is one body: anything else is a crumb without volume
            out.append(max(Manifold.batch_boolean(hulls, ADD).decompose(), key=Manifold.volume))
        else:  # its surface reaches everything new
            out += [body.translate(piece[0]) for piece in pieces]
            out += [Manifold.hull_points(sums(corners[triangle], piece)) for piece in pieces for triangle in triangles]
    return out


def lies_in(line, flat):
    if abs((line - flat.origin) @ flat.rows[2]).max() > 1e-6:
        return False
    a, b = (line - flat.origin) @ flat.rows[:2].T
    beside = 1e-4 * np.array((a[1] - b[1], b[0] - a[0])) / np.linalg.norm(b - a)
    strip = CrossSection.hull_points(np.array([a + beside, a - beside, b + beside, b - beside]))
    return (strip ^ flat.outline).area() > 0.49 * strip.area()
