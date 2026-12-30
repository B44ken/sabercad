"""flats: an outline and the plane it lies in"""
from math import acos, ceil, cos, pi, radians

import numpy as np

from . import again
from .later import LaterOutline
from .solids import ADD, CrossSection, JoinType, triangulate

GRID = 2.0 ** 27  # manifold's outlines have their corners on this grid


def sides(radius):
    """how many sides a circle gets. A multiple of four, so that its width is exact. With fewer than 16 soften would take them
    for faces with sharp edges between them, and round those"""
    off = again.ROUND / again.larger
    count = 4 * ceil(max(16, pi / acos(1 - off / max(radius, off))) / 4)
    again.fine_up_to(again.ROUND / max(radius, 1e-9) / (1 - cos(pi / count)))
    return count


def on_grid(points):
    """some operations on outlines move the corners onto the grid and some don't. All of them do with this, so that the same
    corner is the same in two solids. 2.39999999 becomes 2.4 again"""
    points = np.rint(np.asarray(points) * GRID) / GRID
    plain = points.round(4) + 0.0
    return np.where(abs(points - plain) < 2 / GRID, plain, points)


def rings(outline):
    return [on_grid(ring) for ring in outline.to_polygons()]


def union(outlines):
    return CrossSection.batch_boolean(outlines, ADD)


class Flat:
    """rows: where the outline's x, its y and the way out of the plane go, always at right angles and of length 1.
    What a matrix does beyond turning goes into the outline"""

    def __init__(self, outline, rows=np.eye(3), origin=np.zeros(3)):
        self.later = outline if isinstance(outline, LaterOutline) else LaterOutline(outline)
        self.rows, self.origin = rows, origin

    @property
    def outline(self):
        return self.later.done

    def moved(self, way):
        return Flat(self.later, self.rows, self.origin + way)

    def turned(self, matrix):
        x, y = self.rows[:2] @ matrix
        out = np.cross(x, y)
        x_way, out = x / np.linalg.norm(x), out / np.linalg.norm(out)
        rows = np.array([x_way, np.cross(out, x_way), out])
        rest = np.array([x, y]) @ rows[:2].T
        outline = self.outline
        if not np.allclose(rest, np.eye(2), atol=1e-12):
            outline = outline.transform(np.column_stack([rest.T, (0, 0)]))
        return Flat(outline, rows, self.origin @ matrix)

    def same_plane(self, other):
        return abs(self.rows[2] @ other.rows[2]) > 1 - 1e-9 and abs((other.origin - self.origin) @ self.rows[2]) < 1e-6

    def view(self, other):
        """the outline of another flat of the same plane, as seen from this one"""
        turn, move = other.rows[:2] @ self.rows[:2].T, (other.origin - self.origin) @ self.rows[:2].T
        return other.outline.transform(np.column_stack([turn.T, move]))

    def step(self, how, other):
        """with another flat of the same plane"""
        return self.with_outline(self.later.step(how, LaterOutline(self.view(other))))

    def with_outline(self, outline):
        return Flat(outline, self.rows, self.origin)

    def in_space(self, points):
        return points @ self.rows[:2] + self.origin

    def pushed(self, way):
        """the solid it leaves behind when it moves along way, which leads out of the plane"""
        height = abs(way @ self.rows[2])
        solid = self.later.columns.get(height)
        if solid is None:
            solid = self.outline.extrude(height).warp_batch(
                lambda p: np.column_stack([on_grid(p[:, :2]), np.where(p[:, 2] > height / 2, height, 0)]))
            self.later.columns[height] = solid
        return solid.transform(np.column_stack([*self.rows[:2], way / height, self.origin]))

    def pieces(self):
        """convex pieces, as corners in the plane"""
        out = []
        for part in self.outline.decompose():
            corners = rings(part)
            if part.hull().area() - part.area() < 1e-9 * max(1, part.area()):
                out += corners
            else:
                out += list(np.concatenate(corners)[triangulate(corners)])
        return out


def merged(flats):
    """one flat for each plane"""
    planes = []
    for flat in flats:
        for i, plane in enumerate(planes):
            if plane.same_plane(flat):
                planes[i] = plane.step(ADD, flat) if plane.later.depth >= flat.later.depth else flat.step(ADD, plane)
                break
        else:
            planes.append(flat)
    return planes


# ---------- round corners

def rounded(outline, size):
    """every outward corner gets the largest circle, up to size, that cuts off this corner only and not more of it than size.
    So an arm that is too narrow for it gets round ends and stays as long as it was"""
    corners = outward_corners(outline)
    if not len(corners):
        return outline
    tried = {}

    def shrunk(r):
        return outline.offset(-r, JoinType.Round, 2, sides(size))

    def cut_off(r):
        """what a disc of radius r inside the outline cannot reach: all of it, its pieces, and the corners on each"""
        if r not in tried:
            grown = lambda by: shrunk(r).offset(by, JoinType.Round, 2, sides(size))
            pieces = (outline - grown(1.001 * r)).decompose()
            on = [{i for i, corner in enumerate(corners) if distance(corner, piece) < 1e-6} for piece in pieces]
            tried[r] = outline - grown(r), pieces, on
        return tried[r]

    def fits(i, r):
        return {i} in cut_off(r)[2] and distance(corners[i], shrunk(r)) - r <= 1.000001 * size

    gone = []
    for i in range(len(corners)):
        low, high = (size, size) if fits(i, size) else (0, size)
        while high - low > 5e-4 * size:
            middle = (low + high) / 2
            low, high = (middle, high) if fits(i, middle) else (low, middle)
        if low:
            rest, pieces, on = cut_off(low)
            gone.append(rest ^ pieces[on.index({i})].offset(0.07 * low, JoinType.Miter))
    return outline - union(gone) if gone else outline


def outward_corners(outline):
    out = []
    for ring in outline.to_polygons():
        ring = np.array(ring)
        before, after = ring - np.roll(ring, 1, 0), np.roll(ring, -1, 0) - ring
        left = before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0]
        along = (before * after).sum(1)
        out.append(ring[np.arctan2(left, along) > radians(20)])
    return np.concatenate(out)


def distance(point, outline):
    best = np.inf
    for ring in outline.to_polygons():
        start = np.array(ring)
        way = np.roll(start, -1, 0) - start
        t = np.clip(((point - start) * way).sum(1) / np.maximum((way ** 2).sum(1), 1e-18), 0, 1)
        best = min(best, np.linalg.norm(start + t[:, None] * way - point, axis=1).min())
    return best
