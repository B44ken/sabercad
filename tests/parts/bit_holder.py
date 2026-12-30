# A hex-bit holder for 12 quarter-inch bits
from saber import *

fit = param("Socket width across flats", 6.6, 6.4, 7.0, 0.05)   # bit is 6.35
depth = param("Socket depth", 10, 7, 15)
pitch = param("Bit spacing", 13, 11, 20)

floor = 4
height = floor + depth
width = 5 * pitch + 15
length = pitch + 17

# body: rounded corners, softened edges, beveled on the bed
outline = soften(Rectangle(width, length), 5)
body = soften(outline * Line((0, 0, height)), 1.2)

# one socket with a small lead-in chamfer at the top
hexagon = RegularPolygon(6, flats=fit)
mouth = RegularPolygon(6, flats=fit + 1.2)
socket = hexagon * Line((0, 0, depth + 1)) * (0, 0, floor)
lead_in = hull(hexagon * (0, 0, height - 0.6), mouth * (0, 0, height))

holes = (socket + lead_in) * Grid(6, 2, pitch, pitch + 1)

dim("Width", "x")
dim("Length", "y")
dim("Height", "z")

submit(body - holes, title="12-bit holder")
