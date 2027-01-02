// what is needed of a TrueType font, from the bytes of its file
use crate::*;

/// a point of a letter's outline: on it, or beside it and only pulling it
#[derive(Clone, Copy)]
pub struct Pull { pub at: V2, pub on: bool }
#[derive(Clone, Copy)]
pub struct Font<'a>(pub &'a [u8]);

impl Font<'_> {
    fn word(self, at: usize) -> usize { u16::from_be_bytes([self.0[at], self.0[at + 1]]) as usize }
    fn long(self, at: usize) -> usize { self.word(at) << 16 | self.word(at + 2) }
    fn share(self, at: usize) -> f64 { self.short(at) / 16384.0 }
    pub fn short(self, at: usize) -> f64 { self.word(at) as i16 as f64 }
    /// where a table begins, or 0
    pub fn table(self, name: &[u8]) -> usize { (0..self.word(4)).map(|i| 12 + 16 * i).find(|&at| &self.0[at..at + 4] == name).map_or(0, |at| self.long(at + 8)) }

    /// which glyph a letter is, or 0, from the table that every font has: format 4, runs of letters
    pub fn glyph_of(self, letter: char) -> usize {
        let cmap = self.table(b"cmap");
        let entries = (0..self.word(cmap + 2)).map(|i| cmap + 4 + 8 * i).filter(|&entry| self.word(entry) == 3 && self.word(entry + 2) == 1);
        let Some(at) = entries.last().map(|entry| cmap + self.long(entry + 4)) else { return 0 };
        let (size, code) = (self.word(at + 6), letter as usize); // size: of each of four lists: last, first, shift, jump
        let Some(run) = (0..size / 2).map(|i| at + 14 + 2 * i).find(|&run| self.word(run) >= code) else { return 0 };
        let first = self.word(run + size + 2);
        if first > code { return 0 }
        let (shift, jump) = (self.word(run + 2 * size + 2), self.word(run + 3 * size + 2));
        let glyph = if jump == 0 { code } else { self.word(run + 3 * size + 2 + jump + 2 * (code - first)) };
        if glyph == 0 { 0 } else { (glyph + shift) % 65536 }
    }
    pub fn width(self, glyph: usize) -> f64 {
        let count = self.word(self.table(b"hhea") + 34);
        self.word(self.table(b"hmtx") + 4 * glyph.min(count - 1)) as f64
    }
    pub fn kerning(self, a: usize, b: usize) -> f64 {
        let kern = self.table(b"kern");
        if kern == 0 { return 0.0 }
        (0..self.word(kern + 10)).map(|i| kern + 18 + 6 * i).find(|&at| self.word(at) == a && self.word(at + 2) == b).map_or(0.0, |at| self.short(at + 4))
    }

    /// its outlines in the font's own units
    pub fn glyph(self, number: usize) -> Vec<Vec<Pull>> {
        let (loca, long) = (self.table(b"loca"), self.word(self.table(b"head") + 50) == 1);
        let [start, end] = [number, number + 1].map(|i| if long { self.long(loca + 4 * i) } else { 2 * self.word(loca + 2 * i) });
        if start == end { return vec![] }
        let at = self.table(b"glyf") + start;
        let count = self.short(at);
        if count < 0.0 { self.composed(at + 10) } else { self.simple(at + 10, count as usize) }
    }
    fn simple(self, start: usize, count: usize) -> Vec<Vec<Pull>> {
        let ends: Vec<usize> = (0..count).map(|i| self.word(start + 2 * i) + 1).collect();
        let Some(&total) = ends.last() else { return vec![] };
        let mut at = start + 2 * count + 2 + self.word(start + 2 * count);
        let mut flags: Vec<u8> = vec![];
        while flags.len() < total {
            let flag = self.0[at];
            at += 1;
            flags.push(flag);
            if flag & 8 != 0 { flags.resize(flags.len() + self.0[at] as usize, flag); at += 1 }
        }
        let [xs, ys] = [(2, 16), (4, 32)].map(|(short, same)| {
            let mut place = 0.0;
            flags.iter().map(|flag| {
                if flag & short != 0 { place += self.0[at] as f64 * if flag & same != 0 { 1.0 } else { -1.0 }; at += 1 }
                else if flag & same == 0 { place += self.short(at); at += 2 }
                place
            }).collect::<Vec<f64>>()
        });
        (0..count).map(|i| (if i == 0 { 0 } else { ends[i - 1] }..ends[i]).map(|k| Pull { at: v2(xs[k], ys[k]), on: flags[k] & 1 != 0 }).collect()).collect()
    }
    /// a letter made of others, such as é. they can be moved, and stretched or turned over
    fn composed(self, mut at: usize) -> Vec<Vec<Pull>> {
        let mut out = vec![];
        loop {
            let flags = self.word(at);
            let part = self.glyph(self.word(at + 2));
            let wide = flags & 1 != 0;
            let by = if wide { v2(self.short(at + 4), self.short(at + 6)) } else { v2(self.0[at + 4] as i8 as f64, self.0[at + 5] as i8 as f64) };
            at += if wide { 8 } else { 6 };
            let share = |i: usize| self.share(at + 2 * i);
            let (x, y, used) = if flags & 8 != 0 { (v2(share(0), 0.0), v2(0.0, share(0)), 2) }
                else if flags & 64 != 0 { (v2(share(0), 0.0), v2(0.0, share(1)), 4) }
                else if flags & 128 != 0 { (v2(share(0), share(1)), v2(share(2), share(3)), 8) }
                else { (v2(1.0, 0.0), v2(0.0, 1.0), 0) };
            at += used;
            out.extend(part.iter().map(|ring| ring.iter().map(|p| Pull { at: x * p.at.x + y * p.at.y + by, on: p.on }).collect()));
            if flags & 32 == 0 { return out }
        }
    }
}
