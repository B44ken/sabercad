# A key ring name tag that says ANNA in raised letters
from saber import *

height = param("Letter height", 12, 8, 20)
thick = param("Plate thickness", 3, 2, 5, 0.5)
raised = param("Letter raise", 1.5, 0.6, 3, 0.1)
hole = param("Ring hole diameter", 5, 3, 7, 0.5)

word = Text("ANNA", height, bold=True)
width = word.max[0] - word.min[0] + 10   # 5 mm margin at each end
depth = height + 9                       # 4.5 mm margin above and below

# Plate with a round tab on the left for the key ring
left = (-width / 2, 0)
outline = soften(Rectangle(width, depth), 5) + Disc(r=hole / 2 + 4.5) * left
plate = soften(outline * Line((0, 0, thick)), 0.8)

# Hole goes right through; its centre sits just outside the plate's end
hole_at = (-width / 2 - 1.5, 0, -1)
plate = plate - Disc(d=hole) * Line((0, 0, thick + 2)) * hole_at

# Letters are added after softening, so they stay crisp
letters = word * Line((0, 0, raised)) * (0, 0, thick)
tag = plate + letters

dim("Length", "x")
dim("Width", "y")
dim("Height", "z")

submit(tag, title="ANNA key ring tag")
