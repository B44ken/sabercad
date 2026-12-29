"""solids made hollow, and cut in two"""
from .flat import Loop, check_moved, is_arc
from .kernel import Part, Prism
from .space import Unsupported
from .making import box, extruded


def shelled(body, amount, openings):
    """the walls of an extruded sketch, `-amount` thick, open at the bottom or the top"""
    prism = body._prism()
    if amount >= 0 or prism is None or not prism.plain or len(prism.loops) != 1:
        raise Unsupported('offset of this solid')
    loop, by = prism.loops[0], -amount
    arrive, leave = loop.along()
    if (arrive[:, 0] * leave[:, 1] - arrive[:, 1] * leave[:, 0]).min() < -1e-7:
        raise Unsupported('offset of a solid with an inside corner')
    inner = loop.inset(by)
    if any(is_arc(source) and source[3] < 1e-6 for source, _, _ in inner.runs):
        raise Unsupported('offset of a solid by the radius of its corners')
    check_moved([loop], [inner])
    known = body.faces()
    caps = [any(face is one for one in openings) for face in list.__getitem__(known, slice(0, 2))]
    if sum(caps) != len(openings):
        raise Unsupported('offset with an opening in the side')
    low, high = (prism.low if caps[0] else prism.low + by), (prism.high if caps[1] else prism.high - by)
    if high - low < 1e-6:
        raise Unsupported('offset of a solid that is too thin')
    if not openings:
        return Part(prisms=[Prism([inner], prism.place, low, high)])
    cutter = Prism([inner], prism.place, low - (1 if caps[0] else 0), high + (1 if caps[1] else 0))
    return body - Part(prisms=[cutter])


def halved(body, plane, sign):
    """what is on one side of a plane"""
    box = body.bounding_box()
    size = 2 * (box.diagonal + (box.center() - plane.origin).length) + 1
    loop = Loop.polygon([(-size, -size), (size, -size), (size, size), (-size, size)])
    half = Prism([loop], plane.location, 0.0 if sign > 0 else -size, size if sign > 0 else 0.0)
    return body & Part(prisms=[half])
