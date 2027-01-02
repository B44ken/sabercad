// boxes along the axes, how fine circles are, what the user is told, and which things hang together
use crate::*;

#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Box3 { pub low: V3, pub high: V3 }
const FAR: f64 = f64::INFINITY;
pub const EMPTY: Box3 = Box3 { low: v3(FAR, FAR, FAR), high: v3(-FAR, -FAR, -FAR) };
impl Box3 {
    #[inline] pub fn with(self, p: V3) -> Box3 { Box3 { low: self.low.low(p), high: self.high.high(p) } }
    #[inline] pub fn around(self, b: &Box3) -> Box3 { Box3 { low: self.low.low(b.low), high: self.high.high(b.high) } }
    #[inline] pub fn meets(&self, b: &Box3) -> bool {
        let gap = (self.low - b.high).high(b.low - self.high); // one question instead of six
        more(more(gap.x, gap.y), gap.z) <= 0.0
    }
    #[inline] pub fn contains(&self, p: V3) -> bool { self.with(p) == *self }
    pub fn size(&self) -> f64 { (self.high - self.low).length() }
    pub fn wider(&self, by: f64) -> Box3 { let more = v3(by, by, by); Box3 { low: self.low - more, high: self.high + more } }
}
pub fn box_around<'a>(corners: impl IntoIterator<Item = &'a V3>) -> Box3 { corners.into_iter().fold(EMPTY, |all, &p| all.with(p)) }

pub const FEWEST: f64 = 16.0; // sides a circle has at least. so what bends less from one face to the next can be round: ROUND
// against rounding errors
pub const SAME: f64 = 1e-6; // mm: places that are no further apart are the same
pub const THIN: f64 = 1e-5; // mm: what is no thicker is nothing. the file for the printer cannot tell it either
pub const SHARE: f64 = 1e-9; // of a whole, so also the sine of an angle: less is nothing but rounding
pub const TINY: f64 = 1e-300; // not 0, only so that nothing divides by 0
pub const NONE: usize = usize::MAX; // no corner, side or face

/// how many sides a circle gets that may be this much off. a multiple of four, so that its width is exact
pub fn sides(radius: f64, off: f64) -> usize { 4 * ((TAU / one_piece(radius, off)).max(FEWEST) / 4.0).ceil() as usize }
/// how far one straight piece of a circle may turn, to be this much off in its middle
pub fn one_piece(radius: f64, off: f64) -> f64 { 2.0 * (1.0 - off / radius.max(off)).acos() }
/// how much larger a circle that is drawn for `larger` can get before it needs more. off: at its final size
pub fn fine_up_to(radius: f64, off: f64, larger: f64) -> f64 { off / radius / (1.0 - (PI / sides(radius, off / larger) as f64).cos()) * (1.0 - SHARE) }

/// what the user is told when something cannot be made
pub struct Bad(pub String);
pub type Or<T> = Result<T, Bad>;
pub fn bad<T>(text: impl Into<String>) -> Or<T> { Err(Bad(text.into())) }
/// a number for a message, with four digits
pub fn short_text(x: f64) -> String {
    let digits = (3.0 - x.abs().max(TINY).log10().floor()).clamp(0.0, 12.0) as usize;
    let out = format!("{x:.digits$}");
    if digits > 0 { out.trim_end_matches('0').trim_end_matches('.').into() } else { out }
}

/// for each of so many things the name of its group, one of the things in it. pairs: those that hang together
pub fn groups(count: usize, pairs: impl IntoIterator<Item = (usize, usize)>) -> Vec<usize> { groups_around(&[], count, pairs) }
/// stays: those that keep their own name, so no group gets two of them
pub fn groups_around(stays: &[bool], count: usize, pairs: impl IntoIterator<Item = (usize, usize)>) -> Vec<usize> {
    let mut name: Vec<usize> = (0..count).collect();
    for pair in pairs {
        let (a, b) = (first_name(&mut name, pair.0), first_name(&mut name, pair.1));
        if stays.is_empty() || !stays[a] { name[a] = b } else if !stays[b] { name[b] = a }
    }
    for i in 0..count { name[i] = first_name(&mut name, i) }
    name
}
#[inline] fn first_name(name: &mut [usize], of: usize) -> usize {
    let mut at = of;
    while name[at] != at { name[at] = name[name[at]]; at = name[at] }
    at
}
