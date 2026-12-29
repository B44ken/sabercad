"""sketches along a path"""
from math import cos, radians

import numpy as np

from .flat import LINE, Loop, wall
from .kernel import Part, Surface, number, solid_of
from .making import turned_surface
from .rounds import BEYOND, swept_mesh
from .space import GeomType, Plane, Transition, Unsupported, Vector

SHARP = cos(radians(1))  # a path that turns more than this in one place has a corner there


def swept(place, loops, path, transition=Transition.RIGHT):
    """a sketch, given as the outline and the holes of one face in the x and y of `place`, along edges end to end. it turns only as
    much as the path does. at a sharp corner both sides go on until they meet"""
    points, before, after, counts = [], [], [], []  # the path, its direction before and after each point, and points per edge
    for edge in path._edges:
        if edge.data is None:
            raise Unsupported('a sweep along an edge that is only known by its points')
        line, along = edge.at(edge.cuts())
        along = along / np.linalg.norm(along, axis=1)[:, None]
        if points:
            after[-1][-1] = along[0]
        points.append(line[len(points) > 0:])
        before.append(along[len(before) > 0:])
        after.append(before[-1].copy())
        counts.append(len(line) - 1)
    points, before, after = map(np.concatenate, (points, before, after))
    closed = np.linalg.norm(points[0] - points[-1]) < 1e-6
    if closed:
        before[0], after[-1] = before[-1], after[0]
    start = np.array([*place.z_axis.direction])
    if abs(start @ after[0]) < 1 - 1e-6:
        raise Unsupported('a sweep of a sketch that is not square to its path')
    sizes = [len(loop.points) for loop in loops]
    flat = np.concatenate([*(loop.points for loop in loops), [(0, 0), (1, 0), (0, 1)]])  # with the place itself
    ring = place.points(np.column_stack([flat, np.zeros(len(flat))])) - points[0]
    rows, rings, first = [], [], ring
    for index, (point, one, two) in enumerate(zip(points, before, after)):
        if index:
            ring = _turned(ring, after[index - 1], one)
        middle = (one + two) / np.linalg.norm(one + two)
        if one @ two < -SHARP or one @ two < SHARP and transition == Transition.ROUND:
            raise Unsupported('a sweep that turns back, or with round corners')
        side = two if index == 0 else one
        rows.append(point + ring - np.outer(ring @ middle / (side @ middle), side) if one @ two < SHARP else point + ring)
        if index:
            ring = _turned(ring, one, two)
        rings.append(ring)
    if closed and np.abs(ring - first).max() > 1e-6:
        raise Unsupported('a sweep around a closed path that is not flat')
    rows = np.array(rows)[:, :-3]
    if (np.einsum('ijk,ik->ij', np.diff(rows, axis=0), after[:-1]) <= 0).any():
        raise Unsupported('a sweep around a bend tighter than the sketch')
    starts = np.cumsum([0, *counts])
    places = [_place(points[at] + rings[at][-3:]) for at in starts[:-1]]
    solids = []
    for loop, own in zip(loops, np.split(rows[:-1] if closed else rows, np.cumsum(sizes)[:-1], axis=1)):
        # a face for every edge of the path and every run of the outline
        first = number(len(counts) * len(loop.runs), lambda i, loop=loop: _surface(
            path._edges[i // len(loop.runs)], places[i // len(loop.runs)], loop, i % len(loop.runs)))
        run = np.repeat(np.arange(len(loop.runs)), [last - begin for _, begin, last in loop.runs])
        hole, edge = loop is not loops[0], np.repeat(np.arange(len(counts)), counts)
        if hole and not closed:  # it goes on a little at both ends
            own, edge = np.concatenate([own[:1] - after[0] * BEYOND, own, own[-1:] + before[-1] * BEYOND]), np.pad(edge, 1, 'edge')
        solids.append(solid_of(*swept_mesh(own, closed, first + edge[:, None] * len(loop.runs) + run, (start @ after[0] < 0) != hole)))
    solid = solids[0]
    for hole in solids[1:]:
        solid = solid - hole
    return Part(solid=solid)


def _place(points):
    """where x and y of the sketch are, from its middle and the ends of its x and y"""
    middle, x, y = (Vector(point) for point in points)
    return Plane(middle, x - middle, (x - middle).cross(y - middle)).location


def _surface(edge, place, loop, run):
    """what one run of the outline makes along one edge of the path"""
    if edge.is_line:
        own = Surface(*wall(loop, run)).moved(place)
        return tuple(getattr(own, name) for name in ('kind', 'point', 'way', 'radius', 'goes_around'))
    if not edge.is_arc:
        return GeomType.OTHER,
    # seen as something that is turned around the middle of the arc
    axis = Plane(edge.arc_center, z_dir=edge.normal()).location
    middle = axis.inverse().point(place.position)
    out = axis.turn((middle.X, middle.Y, 0)).normalized()
    turn = np.array([[one.dot(two) for two in (place.x_axis.direction, place.y_axis.direction)] for one in (out, edge.normal())])
    into = lambda spots: np.asarray(spots) @ turn.T + (np.hypot(middle.X, middle.Y), middle.Z)
    source, first, last = loop.runs[run]
    if source is not LINE and source[0] == 'arc':
        source = 'arc', *into(source[1:3]).tolist(), source[3]
    return turned_surface(Loop(into(loop.points), [(source, first, last)]), 0, axis)


def _turned(ring, one, two):
    """points turned like the shortest way from one direction to another"""
    axis = np.cross(one, two)
    across = np.cross(axis, ring)
    return ring + across + np.cross(axis, across) / (1 + one @ two)
