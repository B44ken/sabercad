from saber import *

egg = revolve(SVGPath(d='M0 -26 C15 -26 27 -14 27 2 C27 30 10 64 0 64 Z'))
belly = revolve(SVGPath(d='M0 -20 C20 -20 33 -10 33 2 C33 20 10 43 0 43 Z'))

lobe = egg @ Turn(y=20) * (21, 0, 19)
half = hull(lobe, belly) @ Scale(1, 0.8, 1)

export((half + half @ Mirror(x=True)) @ Scale(.14), file="heart.stl")
