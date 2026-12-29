from saber import *

width = param('width', 220, 155, 220)
height = param('height', 240, 195, 240)
thick = param('thickness', 8, 7, 12)

recess = 0.6
strip_w, strip_l = 19, 92
spots = [(x, y) for x in (-66, -20, 20, 66) for y in (-48, 48)]
holes = [(sx * s / 2, sy * s / 2) for s in (75, 100) for sx in (-1, 1) for sy in (-1, 1)]

# printed monitor side down, wall side up
with BuildPart() as p:
    with BuildSketch():
        RectangleRounded(width, height, 10)
    extrude(amount=thick)
    chamfer(p.faces().sort_by(Axis.Z)[0].outer_wire().edges(), 0.5)
    chamfer(p.faces().sort_by(Axis.Z)[-1].outer_wire().edges(), 1)
    with BuildSketch(Plane.XY.offset(thick)):
        with Locations(*spots):
            RectangleRounded(strip_w + 1, strip_l + 1, 2)
    extrude(amount=-recess, mode=Mode.SUBTRACT)
    with Locations(*[Pos(x, y, thick) for x, y in holes]):
        CounterBoreHole(2.25, 3.8, 4.2, thick)

dim('width', 'x')
dim('height', 'y')
dim('thickness', 'z')
dim('vesa 100', (-50, -50, thick), (50, -50, thick))
dim('vesa 75', (-37.5, 37.5, thick), (37.5, 37.5, thick))

show(p, 'vesa wall plate')
