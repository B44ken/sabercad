"""soften with inside=True: inward edges are filled, and where they meet outward ones the two go around each other"""
from saber import *


def block(x, y, z, at=(0, 0, 0)):
    return RectangularPrism(x, y, z) * (0, 0, z / 2) * at


plate, wall = block(40, 40, 5), block(5, 40, 24)
parts = [
    plate + block(16, 16, 14, (0, 0, 5)),                                                # a box on a plate
    plate + Disc(8) * Line(z=18),                                                        # a peg on a plate
    wall + block(20, 4, 24, (10, 0, 0)),                                                 # a rib on a wall
    wall + block(20, 4, 14, (10, 0, 0)),                                                 # a rib lower than its wall
    block(40, 30, 14) - block(26, 16, 14, (0, 0, 4)),                                    # a pocket
    block(40, 30, 14) - block(12, 50, 14, (0, 0, 6)),                                    # a slot
    block(40, 40, 14) - block(28, 10, 14, (0, 0, 5)) - block(10, 28, 14, (0, 0, 5)),     # a pocket like a cross
    block(40, 30, 6) + block(20, 30, 14, (10, 0, 0)),                                    # a step
]
export(soften(part, 2, inside=True) * (50 * (i % 4), 50 * (i // 4), 0) for i, part in enumerate(parts))
