"""plates with a peg, turned every way, and the cup of the spec softened"""
from saber import *

turns = [Turn(x=90), Facing((0, -1, 0)), Turn(20, 30, 40), Facing((1, 2, 3)), Turn(z=45), Turn(1, 2, 3)]
parts = [(Square(4) * Line(z=1.3)) @ turn + (Square(2) * Line(z=1) * (0, 0, 1.3)) @ turn for turn in turns]
cup = Disc(46) * Line(z=4) + (Disc(46) - Disc(40)) * Line(z=30)
parts = [part * (12 * i, -60, 8) for i, part in enumerate(parts)]
export(*parts, soften(cup, 1) * (0, 20, 0))
