from saber import *

big = param('largest cup', 50, 50, 100)
count = param('number of cups', 6, 3, 6)
wall = param('wall', 2.4, 1.2, 2.4, 0.2)
gap = param('clearance per side', 0.3, 0.3, 1.2, 0.1)

step = 2 * (wall + gap)
sizes = [big - i * step for i in range(int(count))]
spacing = 5

# rows on the bed, largest first
rows, row, used = [], [], 0
limit = max(2.6 * big, 160)
for s in sizes:
    if row and used + spacing + s > limit:
        rows.append(row)
        row, used = [], 0
    row.append(s)
    used += s + (spacing if used else 0)
rows.append(row)

cups, pos, y = [], [], 0
for row in rows:
    depth = max(row)
    x = -(sum(row) + spacing * (len(row) - 1)) / 2
    for s in row:
        pos.append((x + s / 2, y + depth / 2, s))
        x += s + spacing
    y += depth + spacing
total = y - spacing

for px, py, s in pos:
    with BuildPart() as c:
        Box(s, s, s, align=(Align.CENTER, Align.CENTER, Align.MIN))
        fillet(c.edges().filter_by(Axis.Z), 3)
        chamfer(c.faces().sort_by(Axis.Z)[0].outer_wire().edges(), 0.5)
        with BuildSketch(Plane.XY.offset(wall)):
            RectangleRounded(s - 2 * wall, s - 2 * wall, 3 - wall if 3 - wall > 0.5 else 0.6)
        extrude(amount=s, mode=Mode.SUBTRACT)
        chamfer(c.faces().sort_by(Axis.Z)[-1].edges(), 0.4)
    cups.append(Pos(px, py - total / 2, 0) * c.part)

res = Compound(children=cups)
first = cups[0].bounding_box()
dim('largest cup', (first.min.X, first.min.Y, first.max.Z - 0.4), (first.max.X, first.min.Y, first.max.Z - 0.4))
dim('height', 'z')
show(res, 'nesting cube cups')
