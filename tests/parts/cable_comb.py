# A 5-slot cable comb for 6 mm cables
from saber import *

cable = param("Cable diameter", 6, 3, 12, 0.5)
slots = int(param("Slots", 5, 2, 10))
thick = param("Thickness", 8, 4, 20)

hole = cable + 0.4         # room around the cable
neck = cable - 0.6         # the cable clicks past this
tooth = 3.6
base = 3.8                 # material under each slot
pitch = hole + tooth

width = slots * pitch + tooth
height = base + hole / 2 + 5 / 6 * cable
top = height / 2
yc = -top + base + hole / 2   # center of the cable

# one slot: round seat, narrow neck, funnel at the top
slot = (Disc(d=hole) * (0, yc)
        + Rectangle(neck, top - yc + 1) * (0, (yc + top + 1) / 2)
        + Polygon((-neck / 2, top - 1.5), (neck / 2, top - 1.5),
                  (neck / 2 + 1.5, top + 0.1), (-neck / 2 - 1.5, top + 0.1)))

comb = Rectangle(width, height) - slot * Grid(slots, 1, pitch)

dim("Width", "x")
dim("Height", "y")
dim("Thickness", "z")

export(soften(comb * Line((0, 0, thick)), 0.8), title="Cable comb")
