"""what `from saber import *` gives a model in place of build123d: the same names, on the small layer in this folder.
a name that is missing is a NameError, anything not certain raises Unsupported, and the model runs on build123d instead"""
import sys
from enum import Enum
from itertools import product
from math import radians, tan

import numpy as np

from . import curves, flat, kernel, lofts, making, rounds, sweeps
from .curves import new_in, Curve, Edge, ShapeList, Vertex, Wire
from .flat import CENTERED, Sketch
from .kernel import Compound, Face, Mistake, Part, Singles
from .making import Solid
from .space import (Align, Axis, BoundBox, CenterOf, GeomType, Keep, Kind, Known, Location, Mode, Plane, Pos, Rot, Rotation, Select,
                    SortBy, Transition, Unsupported, Vector)

MM, CM, M, IN, FT, THOU = 1, 10, 1000, 25.4, 304.8, 0.0254
MIDDLE = Align.CENTER, Align.CENTER, Align.CENTER

_scopes = []  # the builders and locations that are open, the innermost last
HERE = [Location()]


def _builder():
    for scope in reversed(_scopes):
        if isinstance(scope, Builder):
            return scope


def _locations():
    return HERE if not _scopes or isinstance(_scopes[-1], Builder) else _scopes[-1]


# places

class LocationList(Known, list):
    def __init__(self, own):
        super().__init__(here * location for here in _locations() for location in own)

    def __enter__(self):
        _scopes.append(self)
        return self

    def __exit__(self, *_):
        _scopes.pop()


def _flat(things):
    for thing in things:
        if isinstance(thing, (list, tuple)) and (not thing or not all(isinstance(value, (int, float, np.number)) for value in thing)) or (
                hasattr(thing, '__next__')):
            yield from _flat(thing)
        else:
            yield thing


class Locations(LocationList):
    def __init__(self, *points):
        own = []
        for point in _flat(points):
            if isinstance(point, Axis):
                raise Unsupported('Locations(axis)')
            own.append(point if isinstance(point, Location) else Location(point))
        super().__init__(own)


def _offset(size, align):
    align = align if isinstance(align, tuple) else (align, align)
    return [{Align.CENTER: -length / 2, Align.MAX: -length}.get(how, 0.0) for length, how in zip(size, align)]


class GridLocations(LocationList):
    def __init__(self, x_spacing, y_spacing, x_count, y_count, align=CENTERED):
        if x_count < 1 or y_count < 1:
            raise ValueError(f'At least 1 elements required, requested {x_count}, {y_count}')
        x, y = _offset((x_spacing * (x_count - 1), y_spacing * (y_count - 1)), align)
        super().__init__(Location((x + i * x_spacing, y + j * y_spacing)) for i, j in product(range(x_count), range(y_count)))


class PolarLocations(LocationList):
    def __init__(self, radius, count, start_angle=0.0, angular_range=360.0, rotate=True, endpoint=False):
        if count < 1:
            raise ValueError(f'At least 1 elements required, requested {count}')
        step = 0.0 if count == 1 else angular_range / (count - int(endpoint))
        angles = [start_angle + step * i for i in range(count)]
        super().__init__([Location(Vector(radius, 0).rotate(Axis.Z, angle), angle if rotate else 0.0) for angle in angles])


# builders

def _together(things):
    return things[0] + things[1:]


class Builder(Singles):
    parent = None
    _kind = ''

    def __init__(self, *placements, mode=Mode.ADD):
        self.mode = mode
        self._placements = [Plane(place).location if not isinstance(place, Location) else place
                            for place in _flat(placements)] or HERE
        self._frame = sys._getframe(1)
        self._obj, self._where, self._placed = self._nothing(), HERE, None
        self.pending_faces, self.pending_edges = [], []

    def __enter__(self):
        outer = _builder()
        if outer is not None and outer._frame is sys._getframe(1):
            self.parent = outer
        if outer is None or self.parent is not None:
            self._where = _locations()
        elif not isinstance(_scopes[-1], Builder):
            raise Unsupported('a builder in a function, inside of locations')
        _scopes.append(self)
        return self

    def __exit__(self, kind, *_):
        _scopes.pop()
        if kind is None and self.parent is not None and self.mode != Mode.PRIVATE:
            if not self._obj._some():
                raise Unsupported('a builder that made nothing')
            self.parent._accept(self._out(), self.mode)

    def _out(self):
        """what was made, put where it belongs"""
        if self._placed is None or self._placed[0] is not self._obj:
            places = [where * place for where in self._where for place in self._placements]
            obj = self._obj
            if len(places) > 1 or places[0] != HERE[0]:
                obj = _together([obj.moved(place) for place in places])
            if isinstance(obj, kernel.Body):
                obj._spot = places[0] if len(places) == 1 else HERE[0]
            self._placed = self._obj, obj
        return self._placed[1]

    def _accept(self, thing, mode):
        if isinstance(thing, (Edge, Wire)):
            if self._kind == 'line':
                return self._combine(thing, mode)
            self.pending_edges += thing.edges()
        elif isinstance(thing, Sketch):
            if self._kind == 'part':
                self.pending_faces.append(thing)
            elif self._kind == 'sketch':
                self._combine(_laid_flat(thing), mode)
            else:
                raise RuntimeError('a line can not take a sketch')
        elif self._kind == 'part':
            self._combine(thing, mode)
        else:
            raise RuntimeError(f'a {self._kind} can not take a solid')

    def _combine(self, thing, mode):
        if mode == Mode.PRIVATE:
            return
        self._before = self._obj, thing
        if mode == Mode.REPLACE:
            self._obj = thing
        elif mode == Mode.ADD:
            self._obj = self._obj + thing if self._obj._some() else thing
        elif not self._obj._some():
            raise RuntimeError('Nothing to subtract from' if mode == Mode.SUBTRACT else 'Nothing to intersect with')
        elif mode == Mode.SUBTRACT:
            self._obj = self._obj - thing
        else:
            self._obj = self._obj & thing

    def _pick(what):
        def picked(self, select=Select.ALL):
            found = getattr(self._obj, what)()
            if select == Select.ALL:
                return found
            if what in ('wires', 'solids'):
                raise Unsupported(f'{what}(Select.{select.name})')
            # the last ones are what the shape didn't have before, the new ones are also not on what was added or taken away
            return new_in(found, *(getattr(body, what)() for body in self._before[:1 if select == Select.LAST else 2]))
        return picked

    vertices, edges, wires, faces, solids = map(_pick, ('vertices', 'edges', 'wires', 'faces', 'solids'))


class BuildPart(Builder):
    _kind = 'part'
    _nothing = Part

    part = property(lambda self: self._out())


class BuildSketch(Builder):
    _kind = 'sketch'
    _nothing = Sketch

    sketch = property(lambda self: self._out())


class BuildLine(Builder):
    _kind = 'line'
    _nothing = Curve

    line = property(lambda self: self._out())

    def _combine(self, thing, mode):
        if mode == Mode.PRIVATE:
            return
        if mode not in (Mode.ADD, Mode.REPLACE):
            raise Unsupported('taking lines out of lines')
        self._obj = Curve([self._obj, thing] if mode == Mode.ADD else [thing])


def _laid_flat(sketch):
    """a sketch as another one takes it: into its x and y, looking up"""
    z, at = sketch.normal(), sketch.place.at
    if abs(z.Z) > 1 - 1e-9:
        if abs(at[2]) > 1e-6:
            sketch = sketch.moved(Location((0, 0, -at[2])))
        return sketch if z.Z > 0 else -sketch
    sketch = sketch.moved(Plane((0, 0, 0), None if abs(z.X) > 1 - 1e-9 else (1, 0, 0), z).location.inverse())
    return sketch.moved(Location((0, 0, -sketch.place.at[2])))


def _publish(thing, mode):
    """give an object to the builder that is open, once for each location. returns it as it was placed"""
    builder = _builder()
    if builder is None:
        return thing
    wanted = {'part': Compound, 'sketch': Sketch, 'line': (Edge, Wire)}[builder._kind]
    if not isinstance(thing, wanted):
        raise RuntimeError(f'a {builder._kind} can not take this object')
    if builder._kind != 'line':
        places = _locations()
        if len(places) > 1 or places[0] != HERE[0]:
            thing = _together([thing.moved(place) for place in places])
    elif not isinstance(_scopes[-1], Builder):
        raise Unsupported('lines inside of locations')
    builder._accept(thing, mode)
    return thing


# objects

def _solid(make):
    """a solid that is given to the builder that is open"""
    def made(*sizes, rotation=(0, 0, 0), align=MIDDLE, mode=Mode.ADD, **more):
        solid = make(*sizes, **more)
        if align is not None:
            solid = solid.moved(Location(solid.bounding_box().to_align_offset(align)))
        solid = solid.moved(rotation if isinstance(rotation, Location) else Rotation(*rotation))
        solid._spot = HERE[0]
        return _publish(solid, mode)
    return made


Box, Cylinder, Cone, Sphere = map(_solid, (making.box, making.cylinder, making.cone, making.sphere))


def _through():
    builder = _builder()
    if builder is None or not builder._obj:
        raise ValueError('No depth provided')
    box = builder._obj.bounding_box()
    return box.diagonal + max((box.center() - place.position).length for place in _locations())


def Hole(radius, depth=None, *, mode=Mode.SUBTRACT):
    depth = _through() if depth is None else depth
    return _publish(making.cylinder(radius, 2 * depth).moved(Location((0, 0, -depth))), mode)


def _stepped(radius, wide, step, below, depth, mode):
    """a hole that is `wide` down to `step`, and has its radius from `below` on"""
    depth = _through() if depth is None else depth
    if not 0 < radius < wide or not 0 < below < depth:
        raise Unsupported('a counter bore or sink that is smaller or deeper than its hole')
    outline = [(0, -depth), (radius, -depth), (radius, -below), (wide, -step), (wide, depth), (0, depth)]
    return _publish(making.revolved([flat.Loop.polygon(outline)], Location((0, 0, 0), 180)), mode)


def CounterBoreHole(radius, counter_bore_radius, counter_bore_depth, depth=None, *, mode=Mode.SUBTRACT):
    return _stepped(radius, counter_bore_radius, counter_bore_depth, counter_bore_depth, depth, mode)


def CounterSinkHole(radius, counter_sink_radius, depth=None, counter_sink_angle=82, *, mode=Mode.SUBTRACT):
    return _stepped(radius, counter_sink_radius, 0, (counter_sink_radius - radius) / tan(radians(counter_sink_angle / 2)), depth, mode)


def _object(make):
    """an object of a sketch or a line, given to the builder that is open"""
    def made(*args, mode=Mode.ADD, **kwargs):
        return _publish(make(*args, **kwargs), mode)
    return made


Circle, Ellipse, Rectangle, RectangleRounded, Polygon, RegularPolygon, SlotOverall, SlotCenterToCenter, SlotArc = map(_object, (
    flat.circle, flat.ellipse, flat.rectangle, flat.rectangle_rounded, flat.polygon, flat.regular_polygon, flat.slot_overall,
    flat.slot_center_to_center, flat.slot_arc))


FontStyle = Enum('FontStyle', 'REGULAR BOLD ITALIC BOLDITALIC')
TextAlign = Enum('TextAlign', 'BOTTOM CENTER LEFT RIGHT TOP TOPFIRSTLINE')


def Text(*args, mode=Mode.ADD, **kwargs):
    from .text import text
    return _publish(text(*args, **kwargs), mode)


def Helix(*args, mode=Mode.ADD, **kwargs):
    from .threads import Helix
    return _publish(Helix(*args, **kwargs), mode)


(Line, Polyline, Spline, Bezier, ThreePointArc, CenterArc, EllipticalCenterArc, JernArc, TangentArc, SagittaArc, RadiusArc, PolarLine,
 FilletPolyline) = map(_object, (
    curves.line, curves.polyline, curves.spline, curves.bezier, curves.three_point_arc, curves.center_arc, curves.elliptical_center_arc,
    curves.jern_arc, curves.tangent_arc, curves.sagitta_arc, curves.radius_arc, curves.polar_line, curves.fillet_polyline))


# operations

def _things(things):
    return [thing for thing in _flat([things]) if thing is not None]


def _sketches(things, name):
    builder = _builder()
    if things is not None:
        return flat.sketches(_things(things))
    if builder is None or not builder.pending_faces:
        raise ValueError(f'nothing to {name}, there is no sketch')
    faces, builder.pending_faces = builder.pending_faces, []
    return faces


def _give(thing, mode):
    """the outcome of an operation goes to the builder as it is, whatever the locations"""
    builder = _builder()
    if builder is not None:
        builder._accept(thing, mode)
    return thing


def extrude(to_extrude=None, amount=None, dir=None, *, both=False, taper=0.0, clean=True, mode=Mode.ADD):
    if amount is None:
        raise Unsupported('extrude without an amount')
    return _give(_together([making.extruded(sketch, amount, both, dir, taper) for sketch in _sketches(to_extrude, 'extrude')]), mode)


def revolve(profiles=None, axis=Axis.Z, revolution_arc=360.0, clean=True, mode=Mode.ADD):
    if revolution_arc < 0:
        raise Unsupported('revolving backwards')
    angle = revolution_arc % 360 or 360
    return _give(_together([making.revolve(sketch, axis, angle) for sketch in _sketches(profiles, 'revolve')]), mode)


def sweep(sections=None, path=None, *, transition=Transition.RIGHT, is_frenet=False, clean=True, mode=Mode.ADD):
    builder = _builder()
    if path is None:
        if builder is None or not builder.pending_edges:
            raise ValueError('path must be provided')
        path, builder.pending_edges = Curve(builder.pending_edges), []
    path = Wire(Curve(_things(path)))
    if is_frenet:
        if len(path._edges) != 1 or not hasattr(path._edges[0], 'screw'):
            raise Unsupported('a frenet sweep along anything but a helix')
        from .threads import swept
        return _give(_together([part for sketch in _sketches(sections, 'sweep') for part in swept(sketch, path._edges[0])]), mode)
    parts = [sweeps.swept(sketch.place, flat.outlines(face, sketch.place), path,
                           Transition.RIGHT if transition == Transition.TRANSFORMED else transition)
             for sketch in _sketches(sections, 'sweep') for face in sketch.faces()]
    return _give(_together(parts), mode)


def loft(sections=None, ruled=False, clean=True, mode=Mode.ADD):
    return _give(lofts.lofted(_sketches(sections, 'loft'), ruled), mode)


def make_face(edges=None, mode=Mode.ADD):
    builder = _builder()
    if edges is None:
        if builder is None or not builder.pending_edges:
            raise ValueError('No objects to create a face')
        edges, builder.pending_edges = builder.pending_edges, []
    face = flat.face_from(_things(edges))
    if builder is None:
        return face
    if builder._kind != 'sketch':
        raise RuntimeError('make_face only works in a sketch')
    if abs(face.place.position.Z) > 1e-6:
        raise Unsupported('a face off the ground in a sketch')
    return _give(face, mode)


def trace(lines=None, line_width=1, mode=Mode.ADD):
    builder = _builder()
    lines = _things(lines)
    if not lines and builder is not None:
        lines, builder.pending_edges = builder.pending_edges, []
    if not lines:
        raise ValueError('No objects to trace')
    return _give(flat.wide(curves.chain(Curve(lines).edges()), line_width / 2, Location(), sharp=True), mode)


def offset(objects=None, amount=0, openings=None, kind=Kind.ARC, mode=Mode.REPLACE):
    builder = _builder()
    things = _things(objects) if objects is not None else [builder._obj] if builder is not None and builder._obj._some() else []
    if not things or not amount:
        raise ValueError('objects and an amount must be provided')
    if all(isinstance(thing, (Edge, Wire)) for thing in things):
        runs = curves.chain(Curve(things).edges())
        if len(runs) > 1 or amount < 0:
            raise Unsupported('an offset of lines like this')
        made = flat.wide(runs, amount, Location(), kind != Kind.ARC, round_ends=True)
        edges = made.faces().face().wires().wire().edges()  # there is only one if it has no hole
        if not all(edge.is_line or edge.is_arc for edge in edges):
            raise Unsupported('an offset of a free curve')
        made = Curve([Edge(edge.geom_type, edge.data) for edge in edges])
    elif all(isinstance(thing, Compound) for thing in things):
        from .hollow import hollowed
        if amount > 0:
            raise Unsupported('faces of a solid moved out')
        made = Compound([hollowed(solid, -amount, _things(openings or []), kind) for thing in things for solid in thing.solids()])
        made = Part(solid=made.fused())
    else:
        made = _together([flat.grown(sketch, amount, kind != Kind.ARC) for sketch in flat.sketches(things)])
    return _give(made, mode)


def add(objects, rotation=None, clean=True, mode=Mode.ADD):
    builder = _builder()
    if builder is None:
        raise RuntimeError('Add must have an active builder context')
    for thing in _things(objects):
        if isinstance(thing, Builder):
            thing = thing._out() if builder._kind == 'part' else thing._obj
        if isinstance(thing, Face):
            thing, = flat.sketches([thing])
        if rotation:
            turn = Rotation(*rotation) if builder._kind == 'part' else Location((0, 0, 0), rotation)
            thing = thing.moved(turn)
        for place in _locations():
            builder._accept(thing if place == HERE[0] else thing.moved(place), mode)


def _changed(objects, how, size):
    objects, builder = _things(objects), _builder()
    if not objects:
        raise Mistake(f'{how}: the selection is empty, there are no edges or corners in it. The filter before it found nothing')
    target = builder._obj if builder is not None else objects[0].owner if objects else None
    if target is None or not target._some():
        raise ValueError('nothing to fillet or chamfer')
    if isinstance(target, Sketch):
        if not all(isinstance(corner, Vertex) for corner in objects):
            raise ValueError('a sketch takes corners')
        changed = Sketch(rounds.corners_changed(target, objects, how, size), target.place, target.up)
    elif isinstance(target, Compound):
        if not all(isinstance(edge, Edge) for edge in objects):
            raise ValueError('a solid takes edges')
        changed = Part(solid=rounds.edges_changed(target if target.parts is None else Part(solid=target.fused()), objects, how, size))
    else:
        raise Unsupported('a fillet or chamfer of lines')
    if builder is not None:
        builder._before, builder._obj = (builder._obj, builder._nothing()), changed
    return changed


def fillet(objects, radius):
    return _changed(objects, 'fillet', radius)


def chamfer(objects, length, length2=None):
    if length2 is not None and length2 != length:
        raise Unsupported('a chamfer with two lengths')
    return _changed(objects, 'chamfer', length)


def mirror(objects=None, about=Plane.XZ, mode=Mode.ADD):
    builder = _builder()
    if objects is None and (builder is None or not builder._obj._some()):
        raise ValueError('objects must be provided')
    things = [flat.sketches([thing])[0] if isinstance(thing, Face) else thing for thing in _things(objects if objects is not None else builder._obj)]
    if things and all(isinstance(thing, (Edge, Wire)) for thing in things):
        return _give(Curve([edge.moved(kernel.reflection(about)) for thing in things for edge in thing.edges()]), mode)
    if not all(isinstance(thing, Compound) for thing in things) and not all(isinstance(thing, Sketch) for thing in things):
        raise Unsupported('mirror of different things at once')
    return _give(_together([thing.mirror(about) for thing in things]), mode)


def _context_pick(what):
    def picked(select=Select.ALL):
        builder = _builder()
        if builder is None:
            raise RuntimeError(f'{what}() needs an open builder')
        return getattr(builder, what)(select)
    return picked


vertices, edges, wires, faces, solids = map(_context_pick, ('vertices', 'edges', 'wires', 'faces', 'solids'))


def export_stl(to_export, file_path, tolerance=0.001, angular_tolerance=0.1, ascii_format=False):
    if Unsupported.last:  # a bare except in the model kept it from getting out
        raise Unsupported.last
    if ascii_format or not isinstance(to_export, Compound):
        raise Unsupported('export_stl like this')
    kernel.write_stl(file_path, *to_export.triangles()[:2])
    return True


__all__ = """
    Align Axis Bezier BoundBox Box BuildLine BuildPart BuildSketch CM CenterArc CenterOf Circle Compound
    Cone CounterBoreHole CounterSinkHole Curve Cylinder Edge Ellipse EllipticalCenterArc FT Face FilletPolyline FontStyle
    GeomType GridLocations Helix Hole IN JernArc Keep Kind Line Location Locations M MM Mode Part Plane PolarLine
    PolarLocations Polygon Polyline Pos RadiusArc Rectangle RectangleRounded RegularPolygon Rot Rotation SagittaArc Select
    ShapeList Sketch SlotArc SlotCenterToCenter SlotOverall Solid SortBy Sphere Spline THOU TangentArc Text TextAlign
    ThreePointArc Transition Vector Vertex Wire add chamfer edges export_stl extrude faces fillet loft make_face mirror
    offset revolve solids sweep trace vertices wires
""".split()
