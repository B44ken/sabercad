// the outline of a text
use crate::*;

/// letters from the bytes of a TrueType font, with capitals as high as size
pub fn letters_of(font: &[u8], text: &str, size: f64) -> Or<Vec<Vec<Vec<Pull>>>> {
    let font = Font(font);
    let hhea = font.table(b"hhea");
    let line_height = font.short(hhea + 4) - font.short(hhea + 6) + font.short(hhea + 8);
    let height = font.glyph(font.glyph_of('H')).iter().flatten().fold(0.0, |most, p| more(most, p.at.y));
    let (mut out, mut down) = (vec![], 0.0);
    for line in text.split('\n') {
        let glyphs = line.chars().map(|letter| match font.glyph_of(letter) { 0 => bad(format!("the font has no '{letter}'")), glyph => Ok(glyph) }).collect::<Or<Vec<usize>>>()?;
        let mut places = vec![0.0];
        for (i, &glyph) in glyphs.iter().enumerate() { places.push(places[i] + font.width(glyph) + glyphs.get(i + 1).map_or(0.0, |&next| font.kerning(glyph, next))) }
        for (i, &glyph) in glyphs.iter().enumerate() {
            let corner = v2(places[i] - places[glyphs.len()] / 2.0, down);
            out.push(font.glyph(glyph).iter().map(|ring| ring.iter().map(|p| Pull { at: (p.at + corner) * (size / height), on: p.on }).collect()).collect());
        }
        down -= line_height;
    }
    Ok(out)
}
/// in the middle, with curves this fine
pub fn text_outline(letters: &[Vec<Vec<Pull>>], off: f64) -> Outline {
    let outlines: Vec<Outline> = letters.iter().filter(|letter| !letter.is_empty()).map(|letter| outline_of(letter.iter().map(|ring| {
        let mut ring = smooth(ring, off);
        ring.reverse(); // TrueType goes clockwise
        ring
    }).collect())).collect();
    let outline = joined(&outlines);
    let Box3 { low, high } = outline.corners().fold(EMPTY, |all, p| all.with(v3(p.x, p.y, 0.0)));
    outline.moved(v2(-(low.x + high.x) / 2.0, -(low.y + high.y) / 2.0))
}
fn smooth(pulls: &[Pull], off: f64) -> Vec<V2> {
    // between two points that pull there is one on the outline, half way
    let mut ring = vec![];
    for (one, next) in around(pulls) { ring.push(one); if !one.on && !next.on { ring.push(Pull { at: (one.at + next.at) * 0.5, on: true }) } }
    let mut out = vec![];
    for i in 0..ring.len() {
        let p = ring[i].at;
        if ring[i].on { out.push(p); continue }
        let (a, b) = (ring[(i + ring.len() - 1) % ring.len()].at, ring[(i + 1) % ring.len()].at);
        let steps = ((a - p * 2.0 + b).length() / 4.0 / off).sqrt().ceil().max(1.0);
        out.extend((1..steps as usize).map(|k| { let t = k as f64 / steps; a * ((1.0 - t) * (1.0 - t)) + p * (2.0 * t * (1.0 - t)) + b * (t * t) }));
    }
    out
}
