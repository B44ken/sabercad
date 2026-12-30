"""letters, from a TrueType font of the computer"""
import os
from functools import lru_cache
from math import ceil, sqrt
from struct import iter_unpack, unpack_from

import numpy as np

from ..core.again import off
from ..core.flat import union
from ..core.solids import CrossSection, FillRule

MAC, LINUX = '/System/Library/Fonts/Supplemental/Arial', '/usr/share/fonts/truetype/'
FONTS = [(MAC + '.ttf', MAC + ' Bold.ttf'), ('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/arialbd.ttf')] + [
    (LINUX + name + end, LINUX + name + '-Bold.ttf') for name, end in (
        ('liberation/LiberationSans', '-Regular.ttf'), ('liberation2/LiberationSans', '-Regular.ttf'), ('dejavu/DejaVuSans', '.ttf'))]


def outline_of(text, size, bold):
    """in the middle, with capitals as high as size"""
    font = font_of(bold)
    scale = size / max(ring[:, 1].max() for ring in font.rings(font.glyphs[ord('H')], 1e9))
    letters, down = [], 0
    for line in text.split('\n'):
        missing = [letter for letter in line if ord(letter) not in font.glyphs]
        if missing:
            raise ValueError(f'the font has no {missing[0]!r}')
        names = [font.glyphs[ord(letter)] for letter in line]
        places = np.cumsum([0] + [font.widths[a] + font.kerning.get((a, b), 0) for a, b in zip(names, names[1:] + [None])])
        for name, x in zip(names, places):
            corner = np.array((x - places[-1] / 2, down))
            rings = [(ring + corner)[::-1] * scale for ring in font.rings(name, scale)]  # TrueType goes clockwise
            if rings:
                letters.append(CrossSection(rings, FillRule.NonZero))
        down -= font.line_height
    outline = union(letters)
    left, low, right, high = outline.bounds()
    return outline.translate((-(left + right) / 2, -(low + high) / 2))


@lru_cache
def font_of(bold):
    for files in FONTS:
        if os.path.exists(files[bold]):
            return Font(files[bold])
    raise ValueError('Text found no font on this computer')


class Font:
    def __init__(self, file):
        with open(file, 'rb') as opened:
            self.data = data = opened.read()
        count, = unpack_from('>H', data, 4)
        self.tables = {name: at for name, _, at, _ in iter_unpack('>4sIII', data[12:12 + 16 * count])}
        head, hhea = self.tables[b'head'], self.tables[b'hhea']
        self.glyphs = self.letters()
        up, down, gap = unpack_from('>3h', data, hhea + 4)
        self.line_height = up - down + gap
        long, = unpack_from('>h', data, head + 50)
        glyphs, = unpack_from('>H', data, self.tables[b'maxp'] + 4)
        starts = np.frombuffer(data, '>u4' if long else '>u2', glyphs + 1, self.tables[b'loca'])
        self.starts = starts.astype(int) * (1 if long else 2)
        widths, = unpack_from('>H', data, hhea + 34)
        self.widths = np.frombuffer(data, '>u2', 2 * widths, self.tables[b'hmtx'])[::2].astype(int)
        self.widths = np.append(self.widths, np.full(glyphs - widths, self.widths[-1]))
        self.kerning = {}
        if b'kern' in self.tables:
            at = self.tables[b'kern'] + 4
            pairs, = unpack_from('>H', data, at + 6)
            self.kerning = {(a, b): by for a, b, by in iter_unpack('>HHh', data[at + 14:at + 14 + 6 * pairs])}

    def letters(self):
        """which glyph each letter is, from the table that every font has: format 4, runs of letters"""
        data, cmap = self.data, self.tables[b'cmap']
        count, = unpack_from('>H', data, cmap + 2)
        at = next(cmap + at for system, kind, at in iter_unpack('>HHI', data[cmap + 4:cmap + 4 + 8 * count]) if (system, kind) == (3, 1))
        runs = unpack_from('>H', data, at + 6)[0] // 2
        last, first, shift, jump = (np.frombuffer(data, '>u2', runs, at + 14 + 2 * runs * i + 2 * (i > 0)).astype(int) for i in range(4))
        out = {}
        for i in range(runs):
            for letter in range(first[i], min(last[i], 0xfffe) + 1):
                glyph = letter
                if jump[i]:
                    glyph, = unpack_from('>H', data, at + 16 + 6 * runs + 2 * i + jump[i] + 2 * (letter - first[i]))
                if glyph or not jump[i]:
                    out[letter] = (glyph + shift[i]) % 65536
        return out

    def rings(self, glyph, scale):
        """its outlines in the font's own units, with curves fine enough for this scale"""
        data, at = self.data, self.tables[b'glyf'] + self.starts[glyph]
        if self.starts[glyph] == self.starts[glyph + 1]:
            return []
        count, = unpack_from('>h', data, at)
        at += 10
        if count < 0:
            return self.composed(at, scale)
        ends = unpack_from(f'>{count}H', data, at)
        at += 2 * count
        at += 2 + unpack_from('>H', data, at)[0]
        flags = []
        while len(flags) <= ends[-1]:
            flag, more = data[at], 1
            at += 1
            if flag & 8:
                more += data[at]
                at += 1
            flags += [flag] * more
        sides = []
        for short, same in (2, 16), (4, 32):
            steps = []
            for flag in flags:
                if flag & short:
                    steps.append(data[at] if flag & same else -data[at])
                    at += 1
                elif flag & same:
                    steps.append(0)
                else:
                    steps.append(unpack_from('>h', data, at)[0])
                    at += 2
            sides.append(np.cumsum(steps))
        points, on = np.column_stack(sides).astype(float), np.array(flags) & 1
        return [smooth(p, o, scale) for p, o in zip(np.split(points, np.add(ends[:-1], 1)), np.split(on, np.add(ends[:-1], 1)))]

    def composed(self, at, scale):
        """a letter made of others, such as é. They can be moved, and stretched or turned over"""
        out, more = [], True
        while more:
            flags, glyph = unpack_from('>2H', self.data, at)
            move = unpack_from('>2h' if flags & 1 else '>2b', self.data, at + 4)
            at += 8 if flags & 1 else 6
            count = 1 if flags & 8 else 2 if flags & 64 else 4 if flags & 128 else 0
            size = [part / 2 ** 14 for part in unpack_from(f'>{count}h', self.data, at)]
            at += 2 * count
            way = np.reshape(size, (2, 2)) if count == 4 else np.diag((size * 2)[:2] if count else (1, 1))
            out += [ring @ way + move for ring in self.rings(glyph, scale)]
            more = flags & 32
        return out


def smooth(points, on, scale):
    """a ring of points, some on the outline and some only pulling it, as points on the outline"""
    after, on_after = np.roll(points, -1, 0), np.roll(on, -1)
    ring = []
    for p, q, a, b in zip(points, after, on, on_after):
        ring.append((p, a))
        if not a and not b:
            ring.append(((p + q) / 2, 1))
    first = next(i for i, (_, on) in enumerate(ring) if on)
    ring = ring[first:] + ring[:first + 1]
    out = []
    for i, (p, on) in enumerate(ring[:-1]):
        if on:
            out.append(p[None])
        else:
            a, b = ring[i - 1][0], ring[i + 1][0]
            far = np.linalg.norm(a - 2 * p + b) * scale / 4
            t = np.linspace(0, 1, max(3, ceil(sqrt(far / off()))) + 1)[1:-1, None]
            out.append((1 - t) ** 2 * a + 2 * t * (1 - t) * p + t ** 2 * b)
    return np.concatenate(out)
