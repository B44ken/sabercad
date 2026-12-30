# A garden hose adapter: a barbed end for 19 mm hose on one side, a hexagonal grip in the middle and a tapered nozzle on the other side
from saber import *

outlet = param("Nozzle opening", 7, 4, 12, 0.5)
length = param("Nozzle length", 45, 25, 70, 5)
grip = param("Grip across flats", 30, 26, 36, 1)

# barbed end, for hose with a 19 mm inside diameter
low, crest = 9.1, 10.25     # radius at the bottom and top of each barb
pitch, barbs = 6, 4
bore = 6.5                  # 13 mm water channel, 2.6 mm minimum wall

z_grip = barbs * pitch + 3  # a short plain neck above the barbs
grip_height = 16
z_nozzle = z_grip + grip_height
top = z_nozzle + length

# barbs: a gentle ramp to push the hose on, a flat step to hold it
teeth = []
for i in range(barbs):
    start = 8.2 if i == 0 else low  # smaller first edge, to start the hose
    teeth += [(start, i * pitch), (crest, (i + 1) * pitch)]
barbed = revolve(Polygon([(0, 0)] + teeth +
                         [(low, barbs * pitch), (low, z_grip + 1), (0, z_grip + 1)]))

# hex grip: 45° cone underneath so it prints without support, small bevel on top
corner = grip / 3**0.5 + 0.1
hexagon = RegularPolygon(6, flats=grip) * Line((0, 0, grip_height)) * (0, 0, z_grip)
trim = revolve(Polygon(
    (0, z_grip), (low, z_grip), (corner, z_grip + corner - low),
    (corner, z_nozzle - (corner - grip / 2)), (grip / 2, z_nozzle), (0, z_nozzle)))

# tapered nozzle
tip = outlet / 2 + 2.5
nozzle = revolve(Polygon((0, z_nozzle - 1), (11, z_nozzle - 1), (11, z_nozzle),
                         (tip, top), (0, top)))

# water channel: straight through barb and grip, narrowing in the nozzle
channel = revolve(Polygon((0, -1), (bore, -1), (bore, z_nozzle),
                          (outlet / 2, top), (outlet / 2, top + 1), (0, top + 1)))

adapter = barbed + (hexagon & trim) + nozzle - channel

dim("Overall length", "z")
dim("Barb diameter", (-crest, 0, pitch), (crest, 0, pitch))
dim("Opening", (-outlet / 2, 0, top), (outlet / 2, 0, top))

submit(adapter, title="Hose adapter, 19 mm barb to nozzle")
