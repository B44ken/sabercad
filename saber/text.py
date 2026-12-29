"""Text: the outlines of a TrueType font, laid out as build123d (OCCT's text formatter over FreeType) does it:
em = font_size, advances with the kern table, every line aligned on its own, lines one hhea line height apart"""
import os
from functools import lru_cache
from math import acos, ceil, pi

import numpy as np
from manifold3d import CrossSection, FillRule

from .flat import LINE, Loop, Sketch
from .space import Align, Location, Unsupported

FOLDERS = ['/System/Library/Fonts/Supplemental', '/System/Library/Fonts', '/Library/Fonts',
           os.path.expanduser('~/Library/Fonts')]
NOT_ON_A_MAC = 'dejavu', 'liberation', 'roboto', 'ubuntu', 'opensans', 'sans', 'nonexistent'  # build123d takes Arial then
ENDINGS = {'REGULAR': '', 'BOLD': ' Bold', 'ITALIC': ' Italic', 'BOLDITALIC': ' Bold Italic'}


@lru_cache
def _font(path):
    from fontTools.ttLib import TTFont
    try:
        font = TTFont(path)
        if 'glyf' not in font:
            raise Unsupported('a font without TrueType outlines')
        kern = {}
        for table in font['kern'].kernTables if 'kern' in font else []:
            if not hasattr(table, 'kernTable'):
                raise Unsupported('a font with this kind of kerning')
            kern.update(table.kernTable)
        return font, font.getBestCmap(), font.getGlyphSet(), kern
    except OSError:
        raise Unsupported(f'the font file {path}')


def _file(name, path, style):
    if path is not None:
        return os.fspath(path)
    plain = name.replace(' ', '').lower()
    if plain.startswith(NOT_ON_A_MAC) and not any(file.replace(' ', '').lower().startswith(plain)
                                                  for folder in FOLDERS if os.path.isdir(folder) for file in os.listdir(folder)):
        name = 'Arial'
    # build123d slants or thickens what has no file of its own, and finds other fonts in ways that are not copied here
    path = os.path.join(FOLDERS[0], f'{name}{ENDINGS[style]}.ttf')
    if not os.path.isfile(path) or _font(path)[0]['name'].getDebugName(1) != name:
        raise Unsupported(f'the font {name} {style.lower()}')
    return path


def _curve(a, b, c):
    """a quadratic Bezier as points, with the ones furthest along x and y among them"""
    u, v = b - a, c - b
    size = np.hypot(*u) * np.hypot(*v)
    turn = acos(min(1.0, max(-1.0, float(u @ v) / size))) if size > 0 else 0.0
    count = max(2, ceil(turn / (2 * pi / 64)))
    with np.errstate(divide='ignore', invalid='ignore'):
        far = (a - b) / (a - 2 * b + c)
    t = np.sort(np.concatenate([np.linspace(0, 1, count + 1), far[(far > 1e-3) & (far < 1 - 1e-3)]]))[:, None]
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t ** 2 * c


def _outline(glyphs, name):
    """the outlines of one glyph in font units, as lists of (source, points)"""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    outlines, parts, at, start = [], [], None, None
    for what, points in pen.value:
        points = [None if point is None else np.array(point, float) for point in points]
        if what == 'moveTo':
            at = start = points[0]
        elif what == 'lineTo':
            if np.any(points[0] != at):
                parts.append((LINE, [at, points[0]]))
            at = points[0]
        elif what == 'qCurveTo' and points[-1] is not None:
            controls, end = points[:-1], points[-1]
            for i, control in enumerate(controls):
                to = end if i == len(controls) - 1 else (control + controls[i + 1]) / 2
                parts.append((None, _curve(at, control, to)))
                at = to
        elif what in ('closePath', 'endPath'):
            if parts:
                if np.any(at != start):
                    parts.append((LINE, [at, start]))
                outlines.append(parts)
            parts = []
        else:
            raise Unsupported('a font with outlines like this')
    return outlines


def _glyphs(txt, size, path, horizontal, vertical):
    """the outlines of every glyph that has any, where the formatter puts them"""
    font, cmap, glyphs, kern = _font(path)
    scale, hhea = size / font['head'].unitsPerEm, font['hhea']
    lines = txt.split('\n')
    height = hhea.ascent - hhea.descent + hhea.lineGap
    first = {'TOPFIRSTLINE': 0.0, 'TOP': -hhea.ascent, 'BOTTOM': (len(lines) - 1) * height,
             'CENTER': len(lines) * height / 2 - hhea.ascent}[vertical]
    out = []
    for row, line in enumerate(lines):
        if any(ord(char) not in cmap or not char.isprintable() for char in line):
            raise Unsupported('a character that the font does not have')
        names = [cmap[ord(char)] for char in line]
        at, places = 0, []
        for name, following in zip(names, [*names[1:], None]):
            places.append(at)
            at += glyphs[name].width + kern.get((name, following), 0)
        left = {'LEFT': 0.0, 'CENTER': -at / 2, 'RIGHT': -at}[horizontal]
        for name, x in zip(names, places):
            move = np.array((left + x, first - row * height))
            outlines = _outline(glyphs, name)
            if outlines:
                out.append([[(source, (np.array(points) + move) * scale) for source, points in parts] for parts in outlines])
    return out


def _loops(outlines, move):
    """as Loops, counterclockwise around the outside. no two curves are the same"""
    loops = [Loop.join([(source or ('curve', object()), points + move) for source, points in parts]) for parts in outlines]
    if sum(loop.area() for loop in loops) < 0:  # TrueType goes clockwise
        loops = [loop.reversed() for loop in loops]
    return loops


def _overlap(loops):
    area = sum(loop.area() for loop in loops)
    return abs(CrossSection([loop.points for loop in loops], FillRule.NonZero).area() - area) > 1e-6 * area


def text(txt, font_size, font='Arial', font_path=None, font_style=None, text_align=None, align=None, path=None,
         position_on_path=0.0, single_line_width=None, rotation=0.0):
    if path is not None:
        raise Unsupported('text along a path')
    horizontal, vertical = (way.name for way in text_align) if text_align else ('CENTER', 'CENTER')
    if horizontal not in ('LEFT', 'CENTER', 'RIGHT') or vertical in ('LEFT', 'RIGHT') or font_size <= 0:
        raise Unsupported('a TextAlign or font size like this')
    style = font_style.name if font_style else 'REGULAR'
    glyphs = _glyphs(str(txt), float(font_size), _file(font, font_path, style), horizontal, vertical)
    if not glyphs:
        raise Unsupported('text with nothing to draw')
    points = np.concatenate([points for glyph in glyphs for parts in glyph for _, points in parts])
    low, high = points.min(0), points.max(0)
    aligns = align if isinstance(align, tuple) else (align, align)
    move = np.array([{Align.MIN: -a, Align.CENTER: -(a + b) / 2, Align.MAX: -b}.get(how, 0.0)
                     for a, b, how in zip(low, high, aligns)])
    glyphs = [_loops(glyph, move) for glyph in glyphs]
    if any(map(_overlap, glyphs)):
        raise Unsupported('a letter that crosses itself')
    loops = [loop for glyph in glyphs for loop in glyph]
    if _overlap(loops):  # letters that run into each other are joined, one at a time
        sketch = Sketch.of(glyphs[0]) + [Sketch.of(glyph) for glyph in glyphs[1:]]
    else:
        sketch = Sketch.of(loops)
    return sketch.moved(Location((0, 0, 0), rotation)) if rotation else sketch
