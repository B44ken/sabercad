from saber import *

width = param('width', 70, 50, 120)
depth = param('depth', 40, 30, 60)
butt = param('butt size', 12, 8, 17)
groove = param('face depth', 2, 0.8, 2.0, 0.2)

k = width / 70
h = 42 * k          # body height
leg = 11 * k        # leg height below body
d = depth
r_leg = 9 * k
front = -d / 2

with BuildPart() as p:
    with Locations((0, 0, leg + h / 2)):
        Box(width, d, h)
    fillet(p.edges(), 4 * k)
    # stubby legs, rounded like the drawing, with flat soles to stand on
    for x in (-18 * k, 18 * k):
        with BuildSketch(Plane.XZ) as s:
            with Locations((x, r_leg * 0.85)):
                Circle(r_leg)
            with Locations((x, (leg + 3) / 2 + r_leg * 0.4)):
                Rectangle(2 * r_leg, leg + 3 - r_leg * 0.8)
            with Locations((x, -20)):
                Rectangle(40 * k, 40, mode=Mode.SUBTRACT)
        extrude(amount=d * 0.3, both=True)
    # butt: two cheeks on the back
    b = min(butt * k, h / 2 - 1)
    for x in (-b * 0.82, b * 0.82):
        with Locations((x, d / 2 - b * 0.3, leg + b + 1)):
            Sphere(b, rotation=(90, 0, 0))

    # face, cut into the front
    face = Plane.XZ.offset(d / 2)
    z0 = leg + h / 2
    t = 3 * k
    with BuildSketch(face):
        for x in (-16 * k, 16 * k):
            with Locations((x, z0 + 3 * k)):
                Ellipse(3.6 * k, 4.8 * k)
        # w mouth
        for x in (-3.2 * k, 3.2 * k):
            c = (x, z0 - 4 * k)
            SlotArc(Edge.make_circle(3.2 * k, Plane((c[0], c[1], 0)), 180, 360), t)
        # square brackets
        for side in (-1, 1):
            x = side * 27 * k
            with Locations((x, z0)):
                Rectangle(t, 28 * k)
            for dz in (-12.5 * k, 12.5 * k):
                with Locations((x - side * 2.5 * k, z0 + dz)):
                    Rectangle(5 * k + t, t)
    extrude(amount=-groove, mode=Mode.SUBTRACT)

dim('width', 'x')
dim('depth with butt', 'y')
dim('height', 'z')
show(p, 'box buddy')
