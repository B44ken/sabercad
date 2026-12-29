"""what `from saber import *` gives a model in place of build123d: the same names, on the small layer in this folder.
anything that is missing or not certain raises Unsupported, and the model runs on build123d instead"""
import sys
from itertools import product
from math import cos, pi, radians, sin, sqrt, tan

import numpy as np

from . import curves, flat, hollow, kernel, making, rounds, sweeps
from .curves import Curve, Edge, ShapeList, Vertex, Wire
from .flat import CENTERED, Face, Sketch
from .kernel import BodyFace, Compound, Part
from .making import Solid
from .space import (Align, Axis, BoundBox, CenterOf, GeomType, Keep, Kind, Known, Location, Mode, Plane, Pos, Rot, Rotation, Select,
                    SortBy, Unsupported, Vector)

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

    locations = local_locations = property(lambda self: self)

    def __mul__(self, other):
        if isinstance(other, LocationList):
            raise Unsupported('locations * locations')
        return [location * other for location in self]

    def __rmul__(self, other):
        return [Location(other) * location for location in self]


def _flat(things):
    for thing in things:
        if isinstance(thing, (list, tuple)) and not all(isinstance(value, (int, float, np.number)) for value in thing) or (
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
            if isinstance(point, (Face, Sketch, BodyFace)):
                point = Plane(point)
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


class HexLocations(LocationList):
    def __init__(self, radius, x_count, y_count, major_radius=False, align=CENTERED):
        wide = 2 * radius if major_radius else 4 * radius / sqrt(3)
        dx, dy = 3 * wide / 4, wide * sqrt(3) / 2
        if dx <= 0 or x_count < 1 or y_count < 1:
            raise ValueError('Spacing and count must be > 0 ')
        points = [(dx * x, dy * y + (dy if x % 2 else dy / 2)) for odd in (0, 1) for x in range(odd, x_count, 2) for y in range(y_count)]
        low, high = np.min(points, 0), np.max(points, 0)
        move = _offset(high - low, align) - low
        super().__init__(Location(point + move) for point in np.array(points))


# builders

def _some(thing):
    return thing._some() if isinstance(thing, Compound) else bool(thing)


class Builder(Known):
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
            if not _some(self._obj):
                raise Unsupported('a builder that made nothing')
            self.parent._accept(self._out(), self.mode)

    def _out(self):
        """what was made, put where it belongs"""
        if self._placed is None or self._placed[0] is not self._obj:
            places = [where * place for where in self._where for place in self._placements]
            obj = self._obj
            if len(places) > 1 or places[0] != HERE[0]:
                obj = self._together([obj.moved(place) for place in places])
            self._placed = self._obj, obj
        return self._placed[1]

    def _accept(self, thing, mode):
        if isinstance(thing, (Edge, Wire)):
            if self._kind == 'line':
                return self._combine(thing, mode)
            self.pending_edges += thing.edges()
        elif isinstance(thing, Sketch):
            if self._kind == 'part':
                self.pending_faces += thing._faces
            elif self._kind == 'sketch':
                self._combine(Sketch([_laid_flat(face) for face in thing._faces]), mode)
            else:
                raise RuntimeError('a line can not take a sketch')
        elif self._kind == 'part':
            self._combine(thing, mode)
        else:
            raise RuntimeError(f'a {self._kind} can not take a solid')

    def _combine(self, thing, mode):
        if mode == Mode.PRIVATE:
            return
        if mode == Mode.REPLACE:
            self._obj = thing
        elif mode == Mode.ADD:
            self._obj = self._obj + thing if _some(self._obj) else thing
        elif not _some(self._obj):
            raise RuntimeError('Nothing to subtract from' if mode == Mode.SUBTRACT else 'Nothing to intersect with')
        elif mode == Mode.SUBTRACT:
            self._obj = self._obj - thing
        else:
            self._obj = self._obj & thing

    def _pick(what):
        def picked(self, select=Select.ALL):
            if select != Select.ALL:
                raise Unsupported(f'{what}(Select.{select.name})')
            return getattr(self._obj, what)()
        return picked

    vertices, edges, wires, faces, solids = map(_pick, ('vertices', 'edges', 'wires', 'faces', 'solids'))
    vertex = lambda self: self.vertices().vertex()
    edge = lambda self: self.edges().edge()
    wire = lambda self: self.wires().wire()
    face = lambda self: self.faces().face()
    solid = lambda self: self.solids().solid()


class BuildPart(Builder):
    _kind = 'part'
    _nothing = Part

    @staticmethod
    def _together(parts):
        return parts[0] if len(parts) == 1 else parts[0] + parts[1:]

    part = property(lambda self: self._out())
    part_local = property(lambda self: self._obj)


class BuildSketch(Builder):
    _kind = 'sketch'
    _nothing = Sketch

    @staticmethod
    def _together(sketches):
        return Sketch(sketches)

    sketch = property(lambda self: self._out())
    sketch_local = property(lambda self: self._obj)


class BuildLine(Builder):
    _kind = 'line'
    _nothing = Curve

    @staticmethod
    def _together(curves):
        return Curve(curves)

    line = property(lambda self: self._out())
    line_local = property(lambda self: self._obj)

    def _combine(self, thing, mode):
        if mode == Mode.PRIVATE:
            return
        if mode != Mode.ADD:
            raise Unsupported('taking lines out of lines')
        self._obj = Curve([self._obj, thing])


def _laid_flat(face):
    """a face as a sketch takes it: into the x and y of the sketch, looking up"""
    if not face.up:
        raise Unsupported('a face that is not flat on the ground in a sketch')
    z = face.place.z_axis.direction
    if abs(z.Z) > 1 - 1e-9:
        if abs(face.place.position.Z) > 1e-6:
            face = face.moved(Location((0, 0, -face.place.position.Z)))
        return face if z.Z > 0 else -face
    x = None if abs(z.X) > 1 - 1e-9 else (1, 0, 0)
    place = Plane((0, 0, 0), x, z).location.inverse() * face.place
    return Face(face.loops, Location.of(place.rows, (*place.at[:2], 0.0)))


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
            thing = builder._together([thing.moved(place) for place in places])
    elif not isinstance(_scopes[-1], Builder):
        raise Unsupported('lines inside of locations')
    builder._accept(thing, mode)
    return thing


# objects

def _solid_object(made, rotation, align, mode):
    if align is not None:
        move = made.bounding_box().to_align_offset(align) if made._prism() is None else _recipe_box(made).to_align_offset(align)
        if move.length > 1e-12:
            made = made.moved(Location(move))
    turn = rotation if isinstance(rotation, Location) else Rotation(*rotation)
    if turn != HERE[0]:
        made = made.moved(turn)
    return _publish(made, mode)


def _recipe_box(made):
    """without making the triangles"""
    prism = made._prism()
    points = np.concatenate([loop.points for loop in prism.loops])
    ends = np.concatenate([np.column_stack([points, np.full(len(points), z)]) for z in (prism.low, prism.high)])
    ends = ends @ np.array(prism.place.rows).T + prism.place.at
    return BoundBox(ends.min(0), ends.max(0))


def Box(length, width, height, rotation=(0, 0, 0), align=MIDDLE, mode=Mode.ADD):
    return _solid_object(making.box(length, width, height), rotation, align, mode)


def Cylinder(radius, height, arc_size=360, rotation=(0, 0, 0), align=MIDDLE, mode=Mode.ADD):
    return _solid_object(making.cylinder(radius, height, arc_size), rotation, align, mode)


def Cone(bottom_radius, top_radius, height, arc_size=360, rotation=(0, 0, 0), align=MIDDLE, mode=Mode.ADD):
    return _solid_object(making.cone(bottom_radius, top_radius, height, arc_size), rotation, align, mode)


def Sphere(radius, arc_size1=-90, arc_size2=90, arc_size3=360, rotation=(0, 0, 0), align=MIDDLE, mode=Mode.ADD):
    if (arc_size1, arc_size2, arc_size3) != (-90, 90, 360):
        raise Unsupported('a piece of a ball')
    return _solid_object(making.sphere(radius), rotation, align, mode)


def Torus(major_radius, minor_radius, minor_start_angle=0, minor_end_angle=360, major_angle=360, rotation=(0, 0, 0),
          align=MIDDLE, mode=Mode.ADD):
    if (minor_start_angle, minor_end_angle, major_angle) != (0, 360, 360):
        raise Unsupported('a piece of a torus')
    return _solid_object(making.torus(major_radius, minor_radius), rotation, align, mode)


def _through():
    builder = _builder()
    if builder is None or not builder._obj:
        raise ValueError('No depth provided')
    box = builder._obj.bounding_box()
    return box.diagonal + max((box.center() - place.position).length for place in _locations())


def _no_point(point_angle):
    if point_angle is not None:
        raise Unsupported('a hole with a pointed end')


def _drill(radius, low, high):
    # build123d's starts on the other side, which is where the center of its face comes from
    return making.cylinder(radius, high - low).moved(Location((0, 0, low), 180))


def Hole(radius, depth=None, point_angle=None, mode=Mode.SUBTRACT):
    _no_point(point_angle)
    depth = _through() if depth is None else depth
    return _publish(_drill(radius, -depth, depth), mode)


def CounterBoreHole(radius, counter_bore_radius, counter_bore_depth, depth=None, point_angle=None, mode=Mode.SUBTRACT):
    _no_point(point_angle)
    depth = _through() if depth is None else depth
    if not 0 < radius < counter_bore_radius or not 0 < counter_bore_depth < depth:
        raise Unsupported('a counter bore that is smaller or deeper than its hole')
    wide = making.cylinder(counter_bore_radius, counter_bore_depth + depth).moved(Location((0, 0, -counter_bore_depth)))
    return _publish(_drill(radius, -depth, 0) + wide, mode)


def CounterSinkHole(radius, counter_sink_radius, depth=None, counter_sink_angle=82, point_angle=None, mode=Mode.SUBTRACT):
    _no_point(point_angle)
    depth = _through() if depth is None else depth
    slope = tan(radians(counter_sink_angle / 2))
    reach = (counter_sink_radius - radius) / slope
    if not 0 < radius < counter_sink_radius or reach >= depth:
        raise Unsupported('a counter sink that is smaller or deeper than its hole')
    outline = [(0, -depth), (radius, -depth), (radius, -reach), (counter_sink_radius, 0), (counter_sink_radius, depth), (0, depth)]
    return _publish(making.revolved([[flat.Loop.polygon(outline)]], Location((0, 0, 0), 180)), mode)


def _object(make):
    """an object of a sketch or a line, given to the builder that is open"""
    def made(*args, mode=Mode.ADD, **kwargs):
        if args and isinstance(args[-1], Mode):
            *args, mode = args
        return _publish(make(*args, **kwargs), mode)
    return made


Circle, Ellipse, Rectangle, RectangleRounded, Polygon, RegularPolygon, Trapezoid = map(_object, (
    flat.circle, flat.ellipse, flat.rectangle, flat.rectangle_rounded, flat.polygon, flat.regular_polygon, flat.trapezoid))
SlotOverall, SlotCenterToCenter, SlotCenterPoint = map(_object, (
    flat.slot_overall, flat.slot_center_to_center, flat.slot_center_point))


@_object
def SlotCurve(curve, height, rotation=0):
    return flat.slot_curve(curve, height, rotation)


@_object
def SlotArc(arc, height, rotation=0):
    return flat.slot_curve(arc, height, rotation)


Line, Polyline, Spline, Bezier, CenterArc, ThreePointArc, SagittaArc, RadiusArc, TangentArc, JernArc, PolarLine = map(_object, (
    curves.line, curves.polyline, curves.spline, curves.bezier, curves.center_arc, curves.three_point_arc, curves.sagitta_arc,
    curves.radius_arc, curves.tangent_arc, curves.jern_arc, curves.polar_line))


# operations

def _things(things):
    return [thing for thing in _flat([things]) if thing is not None]


def _faces(things, name):
    builder = _builder()
    if things is not None:
        return [face for thing in _things(things) for face in thing.faces()]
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


def extrude(to_extrude=None, amount=None, dir=None, until=None, target=None, both=False, taper=0.0, clean=True, mode=Mode.ADD):
    if until is not None or target is not None:
        raise Unsupported('extrude(until)')
    if amount is None:
        raise ValueError('Either amount or until must be provided')
    return _give(making.extruded(_faces(to_extrude, 'extrude'), amount, both, taper, dir), mode)


def revolve(profiles=None, axis=Axis.Z, revolution_arc=360.0, clean=True, mode=Mode.ADD):
    if revolution_arc < 0:
        raise Unsupported('revolving backwards')
    return _give(making.revolve_faces(_faces(profiles, 'revolve'), axis, revolution_arc % 360 or 360), mode)


def loft(sections=None, ruled=False, clean=True, mode=Mode.ADD):
    faces = _faces(sections, 'loft')
    if any(not isinstance(face, Face) for face in faces):
        raise Unsupported('a loft from the face of a solid')
    return _give(sweeps.lofted(faces, ruled), mode)


def sweep(sections=None, path=None, *, clean=True, mode=Mode.ADD):
    builder = _builder()
    if path is None:
        if builder is None or not builder.pending_edges:
            raise ValueError('path must be provided')
        path, builder.pending_edges = Curve(builder.pending_edges), []
    if isinstance(path, Edge):
        path = Wire([path])
    elif isinstance(path, Curve) or not isinstance(path, Wire):
        path = Wire(Curve(path if isinstance(path, (list, tuple)) else [path])._edges)
    faces = _faces(sections, 'sweep')
    return _give(BuildPart._together([sweeps.swept(face, path) for face in faces]), mode)


def make_face(edges=None, mode=Mode.ADD):
    builder = _builder()
    if edges is None:
        if builder is None or not builder.pending_edges:
            raise ValueError('No objects to create a face')
        edges, builder.pending_edges = builder.pending_edges, []
    face = flat.face_from(_things(edges))
    if builder is None:
        return Sketch([face])
    if builder._kind != 'sketch':
        raise RuntimeError('make_face only works in a sketch')
    if abs(face.place.position.Z) > 1e-6:
        raise Unsupported('a face off the ground in a sketch')
    return _give(Sketch([face]), mode)


def insert(objects, rotation=None, clean=True, mode=Mode.ADD):
    builder = _builder()
    if builder is None:
        raise RuntimeError('Add must have an active builder context')
    for thing in _things(objects):
        if isinstance(thing, Builder):
            thing = thing._out() if builder._kind == 'part' else thing._obj
        if isinstance(thing, Face):
            thing = Sketch([thing])
        if isinstance(thing, BodyFace):
            thing = Sketch([thing.flat()])
        if rotation:
            turn = Rotation(*rotation) if builder._kind == 'part' else Location((0, 0, 0), rotation)
            thing = thing.moved(turn)
        for place in _locations():
            builder._accept(thing if place == HERE[0] else thing.moved(place), mode)


add = insert


def _target(objects):
    objects = _things(objects)
    builder = _builder()
    if builder is not None:
        return builder, builder._obj, objects
    if not objects:
        raise ValueError('nothing to fillet or chamfer')
    return None, objects[0].owner, objects


def _changed(objects, end):
    builder, target, objects = _target(objects)
    if target is None or not _some(target):
        raise ValueError('nothing to fillet or chamfer')
    if isinstance(target, Compound):
        if not all(isinstance(edge, Edge) for edge in objects):
            raise ValueError('a solid takes edges')
        changed = rounds.edges_changed(target, objects, end)
    elif isinstance(target, (Sketch, Face)):
        if not all(isinstance(corner, Vertex) for corner in objects):
            raise ValueError('a sketch takes corners')
        target = Sketch([target]) if isinstance(target, Face) else target
        changed = flat.corner_change(target, objects, end[1], None if end[0] == 'fillet' else end[1:])
    else:
        raise Unsupported('a fillet or chamfer of lines')
    if builder is not None:
        builder._obj = changed
    return changed


def fillet(objects, radius):
    return _changed(objects, ('fillet', radius))


def chamfer(objects, length, length2=None, angle=None, reference=None):
    if (length2 is not None and length2 != length) or angle is not None or reference is not None:
        raise Unsupported('a chamfer with two lengths')
    return _changed(objects, ('chamfer', length, length))


def _own(objects):
    builder = _builder()
    if objects is not None:
        return _things(objects)
    if builder is None or not _some(builder._obj):
        raise ValueError('objects must be provided')
    return [builder._obj]


def mirror(objects=None, about=Plane.XZ, mode=Mode.ADD):
    out = []
    for thing in _own(objects):
        thing = thing._out() if isinstance(thing, Builder) else Sketch([thing]) if isinstance(thing, Face) else thing
        out.append(thing.mirror(about))
    if all(isinstance(thing, Compound) for thing in out):
        made = BuildPart._together(out)
    elif all(isinstance(thing, Sketch) for thing in out):
        made = Sketch(out)
    elif all(isinstance(thing, (Edge, Wire)) for thing in out):
        made = Curve(out)
    else:
        raise Unsupported('mirroring different things at once')
    return _give(made, mode)


def offset(objects=None, amount=0, openings=None, kind=Kind.ARC, mode=Mode.REPLACE):
    things = _own(objects)
    if amount == 0 or kind == Kind.TANGENT:
        raise Unsupported('offset like this')
    if all(isinstance(thing, (Sketch, Face)) for thing in things) and openings is None:
        faces = [face for thing in things for face in thing.faces()]
        if any(not isinstance(face, Face) for face in faces):
            raise Unsupported('offset of the face of a solid')
        made = Sketch([flat.offset_face(face, amount, kind == Kind.ARC) for face in faces])
        return _give(made, mode)
    if len(things) != 1 or not isinstance(things[0], Compound):
        raise Unsupported('offset of this')
    return _give(hollow.shelled(things[0], amount, _things(openings) if openings is not None else []), mode)


def split(objects=None, bisect_by=Plane.XZ, keep=Keep.TOP, mode=Mode.REPLACE):
    things = _own(objects)
    if keep not in (Keep.TOP, Keep.BOTTOM) or not isinstance(bisect_by, Plane) or not all(isinstance(thing, Compound) for thing in things):
        raise Unsupported('split like this')
    sign = 1 if keep == Keep.TOP else -1
    return _give(BuildPart._together([hollow.halved(thing, bisect_by, sign) for thing in things]), mode)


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


class Missing:
    """a name of build123d that is not here"""

    def __init__(self, name):
        self.__dict__['name'] = name

    def __call__(self, *_, **__):
        raise Unsupported(self.name)

    def __getattr__(self, attribute):
        raise Unsupported(f'{self.name}.{attribute}')

    def __iter__(self):
        raise Unsupported(self.name)


# names of build123d that are not here. using one runs the model on build123d
_missing = """
Airfoil AngularDirection ApproxOption Arrow ArrowHead BSpline BallJoint BaseCurveObject BaseEdgeObject BaseLineObject
BasePartObject BaseSketchObject BendPosition BlendCurve BuildSheet Color ConstrainedArcs ConstrainedLines ContinuityLevel
ConvexPolyhedron Convexity CylindricalJoint DimensionLine DotLength DoubleTangentArc Draft DraftAngleError Drafting
DrawingViewOutput EllipticalCenterArc EllipticalStartArc Export2D ExportDXF ExportSVG ExtensionLine Extrinsic FaceMap
FilletPolyline FontManager FontStyle FrameMethod G G_PER_LB GeomEncoder HeadType Helix HemType Hit HyperbolicCenterArc
IntersectingLine Intrinsic Joint JointDict KG LB LengthFrom LengthMode LineType LinearJoint MC Matrix MeshType Mesher
NumberDisplay OrientedBoundBox PageSize ParabolicCenterArc PositionMode PrecisionMode ReliefType RevoluteJoint RigidJoint
RotationLike Sagitta SheetMetalParameters SheetSurface Shell Side SkipClean Superellipse SweepFrame Tangency
TechnicalDrawing Text TextAlign Transition Triangle UNITS_PER_KILOGRAM UNITS_PER_METER UVFrame UnfoldOutput UnfoldedFace
Unit Until VectorLike Wedge available_fonts bend bend_relief bounding_box corner_fill corner_relief delta detect_primitives
draft edge edges_to_wires export_brep export_gltf export_obj export_step export_to_pcbway face flange full_round hem
import_brep import_dxf import_step import_stl import_svg import_svg_as_buildline_code jog make_brake_formed make_hull
make_solid miter new_edges pack patch_surface polar project project_to_plane project_to_shape project_workplane scale
section sheet_shells solid thicken topo_distance_to topo_explore_common_vertex topo_explore_connected_edges trace unfold
vertex wire
""".split()
globals().update({name: Missing(name) for name in _missing})

__all__ = [*_missing, *"""
Align Axis Bezier BoundBox Box BuildLine BuildPart BuildSketch CM CenterArc CenterOf Circle Compound Cone CounterBoreHole
CounterSinkHole Curve Cylinder Edge Ellipse FT Face GeomType GridLocations HexLocations Hole IN JernArc Keep Kind Line
Location Locations M MM Mode Part Plane PolarLine PolarLocations Polygon Polyline Pos RadiusArc Rectangle RectangleRounded
RegularPolygon Rot Rotation SagittaArc Select ShapeList Sketch SlotArc SlotCenterPoint SlotCenterToCenter SlotCurve
SlotOverall Solid SortBy Sphere Spline THOU TangentArc ThreePointArc Torus Trapezoid Vector Vertex Wire add chamfer edges
export_stl extrude faces fillet insert loft make_face mirror offset revolve solids split sweep vertices wires
""".split()]
