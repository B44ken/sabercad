# saber

CAD in Python for 3d printing: `from saber import *` gives all of this, and `math`. Names are those of build123d. Use only what is listed here. Units are mm and degrees; x is right, y is back, z is up, and the front looks to -y. Style is free: builders, or algebra like `part = Box(9, 9, 2) - Cylinder(2, 9)`, or both.

The builders are `BuildPart`, `BuildSketch(plane)` and `BuildLine`. What is made inside one is added to it, and a finished inner one is handed to the outer one. The results are `.part`, `.sketch` and `.line`.

## Params and output
param(label, value, min, max, step=1): A number the customer can move. Gives the value back.
dim(label, what): Draws a dimension: 'x', 'y' or 'z' for the overall size, a straight or round edge, a round face.
dim(label, a, b): From one point, edge or face to another.
show(part, title, place=None): Last line of a model. Takes a solid, a builder or a list. place: where this part sits on the first one.

## Placing
Pos(x=0, y=0, z=0): A move. Also Pos(X=5), Pos(Z=5), Pos(10) for x = 10, and tuples: Pos((0, 0, 5)).
Rot(x=0, y=0, z=0): A turn about x, then y, then z.
Location(position, rotation=(0, 0, 0)): A move and a turn in one. Chain them with *: the right one happens inside the left one.
Plane.XY, .XZ, .YZ: Where a sketch lies. XY looks up, XZ to the front (−y), YZ to the right (+x). Also .front .back .left .right .top .bottom.
Plane(origin=(0, 0, 0), x_dir=None, z_dir=(0, 0, 1)): Any other plane. Give x_dir if it matters which way the sketch is turned.
plane.offset(amount): The same plane, further along where it looks. Plane.XZ.offset(5) is 5 mm nearer to the front, at y = −5.
Axis.X, .Y, .Z: Lines through the origin, and directions to sort and filter by.
Axis(origin, direction): Any other axis.
with Locations(*places): Everything inside is made once at each place: points, Pos, Location or Plane.
with GridLocations(x_spacing, y_spacing, x_count, y_count, align=CENTER): Rows and columns around the middle.
with PolarLocations(radius, count, start_angle=0, angular_range=360, rotate=True, endpoint=False): Around a circle, each turned to look outward.
Vector(x, y, z): A point or direction. .X .Y .Z .length, + − *, .dot .cross .normalized .rotate. A tuple does wherever a point is asked for.

## Lines
Inside BuildLine, or on their own. They become a sketch with make_face or a path for sweep. All take mode=ADD.
Line(start, end): A straight line.
Polyline(*points, close=False): Straight lines from point to point. close=True goes back to the first.
ThreePointArc(start, middle, end): The arc through three points.
Spline(*points, tangents=None, periodic=False): A smooth curve through the points. tangents: one for each end, or one per point.
Bezier(*points): Starts at the first point, ends at the last, pulled by the ones between.
line @ t, line % t, line ^ t: The point, the direction and the place at t, from 0 to 1. This is how the next line starts where the last one ends.

## Sketches
Inside BuildSketch, or on their own. All take rotation=0, mode=ADD, and align=CENTER except Polygon.
Circle(radius)
Ellipse(x_radius, y_radius)
Rectangle(width, height)
RectangleRounded(width, height, radius)
Polygon(*points, align=None): Corners in order, where you put them.
RegularPolygon(radius, side_count, major_radius=True): major_radius=False: the radius goes to the flat sides, as for a nut.
SlotOverall(width, height), SlotCenterToCenter(center_separation, height), SlotArc(arc, height): with round ends; the width of SlotOverall includes them.
make_face(lines=None): Fills a closed outline. In a builder it takes the lines drawn there.

## Making solids
All take rotation=(0, 0, 0), align=(CENTER, CENTER, CENTER), mode=ADD. So a Box sits half below z = 0; align=(CENTER, CENTER, MIN) puts it on the bed.
Box(length, width, height): Along x, y and z.
Cylinder(radius, height): Along z. Radius, not diameter.
Cone(bottom_radius, top_radius, height): Either may be 0.
Sphere(radius)
extrude(sketch=None, amount, both=False, dir=None, mode=ADD): Thickens a sketch along its normal; a negative amount goes the other way, both goes that far on each side. Without a sketch it takes the one just drawn.
revolve(sketch=None, axis=Axis.Z, revolution_arc=360): Turns a sketch around an axis in its plane. The sketch stays on one side of it.
sweep(sketch=None, path=None): Pulls a sketch along lines. Draw it across the start of the path.
Hole(radius, depth=None): Down from where it is placed; without depth through everything. Cuts by itself.
CounterBoreHole(radius, counter_bore_radius, counter_bore_depth, depth=None): Place it on the top face.
CounterSinkHole(radius, counter_sink_radius, depth=None, counter_sink_angle=82): Place it on the top face.
a + b, a - b, a & b: Join, cut, keep what both have. For solids and sketches.
Compound(children=[...]): Bodies kept apart, for prints of several pieces.

## Changing them
fillet(edges, radius): Rounds edges of a solid or corners of a sketch.
chamfer(edges, length): Bevels them.
mirror(thing=None, about=Plane.XZ): In a builder it adds the mirrored copy; on its own it gives only the copy.
add(thing): Puts something made elsewhere into the open builder.

## Choosing faces and edges
Lists of what a shape has. Every filter gives a list again, so they chain. If several are equally high you get one of them; filter further if it matters.
.faces(), .edges(), .vertices(), .wires(), .solids(): On a shape, a builder or a list. In a builder also bare: edges().
.sort_by(Axis.Z): By height of the middle, lowest first: [-1] is the top. Also a SortBy, or a function.
.group_by(Axis.Z): Lists of what is equally high, so [-1] is everything at the top.
.filter_by(Axis.Z): Edges running along it, faces looking along it. Also a GeomType, a Plane, or a function.
.filter_by_position(axis, minimum, maximum): Whose middle lies between two values.
.sort_by_distance(point): Nearest first.
face.outer_wire(), .inner_wires(): The outline, and the holes in it.
.center(), .bounding_box(): A Vector; a box with .min .max .size.
.radius, .length, .area, .volume, .geom_type: On whatever has one.

## Enums
Mode.ADD, .SUBTRACT, .INTERSECT, .REPLACE, .PRIVATE: What a builder does with the new thing. PRIVATE: nothing.
Align.MIN, .CENTER, .MAX: Which side of the shape sits at 0. One for all axes, or a tuple.
GeomType.PLANE, .CYLINDER, .CIRCLE, .LINE, …: For filter_by; also CONE, SPHERE, TORUS, ELLIPSE, BSPLINE, BEZIER.

## Good to know
A fillet or chamfer that doesn't fit: Keeps the size wherever it fits, takes the largest that fits on the rest, and prints one line: fillet: 4 corners got 1.25 mm instead of 1.3. Under a tenth of the size is an error.
Which edges are reduced: Edges that touch share one reduced size; the others keep theirs.
A fillet around a hole near the edge of its face: Reduced, so that it ends at the outer edge.
Sharp corners in a sweep: Mitred.

## A whole model
```python
from saber import *

width = param('width', 60, 40, 120)

with BuildPart() as part:
    with BuildSketch():
        RectangleRounded(width, 40, 6)
    extrude(amount=5)
    with Locations((-width / 2 + 10, 0, 5),
                   (width / 2 - 10, 0, 5)):
        CounterSinkHole(2.2, 4.4)
    top = part.faces().sort_by(Axis.Z)[-1]
    chamfer(top.outer_wire().edges(), 1)

dim('width', 'x')
show(part, 'mounting plate')
```
