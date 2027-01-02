// all corners lie on a grid. so on which side of a plane or a line one lies is never a matter of rounding
use crate::*;

pub const GRID: f64 = 16777216.0; // steps in a mm, 2 ** 24. what is printed is a thousand times coarser
const HUGE: f64 = 6755399441055744.0; // 1.5 * 2 ** 52: from there on floats are whole numbers
const HIGH: f64 = 18446744073709551616.0; // 2 ** 64

/// the nearest whole number
#[inline] fn whole(x: f64) -> f64 { x + HUGE - HUGE }
/// what is within two steps of a number with up to four decimals is taken for that. so 0.1 + 0.2 lies where 0.3 does, and two faces
/// that are flush by their numbers are, whichever way each came there
#[inline] pub fn on_grid(x: f64) -> f64 {
    let plain = whole(x * 1e4) / 1e4;
    whole((if (x - plain).abs() < 2.0 / GRID { plain } else { x }) * GRID) * (1.0 / GRID) + 0.0
}
fn as_written(x: f64) -> f64 { let plain = whole(x * 1e4) / 1e4 + 0.0; if on_grid(plain) == x { plain } else { x } }
impl V3 {
    #[inline] pub fn on_grid(self) -> V3 { v3(on_grid(self.x), on_grid(self.y), on_grid(self.z)) }
    #[inline] pub fn rounded(self) -> V3 { v3(whole(self.x), whole(self.y), whole(self.z)) }
    /// 2.40000004 becomes 2.4 again: what the grid cannot tell from a number with up to four decimals
    pub fn as_written(self) -> V3 { v3(as_written(self.x), as_written(self.y), as_written(self.z)) }
}
impl V2 { #[inline] pub fn on_grid(self) -> V2 { v2(on_grid(self.x), on_grid(self.y)) } }

/// a whole number that may be too large for one. a float has its high bits, and an integer that wraps around the low ones
#[derive(Clone, Copy)]
struct Whole { near: f64, low: i64 }
impl Whole {
    fn plus(self, b: Whole) -> Whole { Whole { near: self.near + b.near, low: self.low.wrapping_add(b.low) } }
    /// the sign is always right, and nearly all digits are, while the float is less than 2 ** 62 off: for ways of up to 4 m
    fn value(self) -> f64 {
        if self.near.abs() < HIGH / 4.0 { return self.low as f64 }
        self.near + self.low.wrapping_sub((self.near - (self.near / HIGH).floor() * HIGH) as u64 as i64) as f64
    }
}
/// as a whole number. added to 1.5 * 2 ** 52 its bits are the last ones of the sum
#[inline] fn steps(x: f64) -> i64 { ((x * GRID + HUGE).to_bits() as i64).wrapping_sub(0x4338000000000000) }
/// the determinant of three ways, in steps
#[inline] fn det(a: V3, b: V3, c: V3) -> Whole {
    let ([p, q, r], [x, y, z], [u, v, w]) = ([a.x, a.y, a.z].map(steps), [b.x, b.y, b.z].map(steps), [c.x, c.y, c.z].map(steps));
    let minor = |a: i64, b: i64, c: i64, d: i64| a.wrapping_mul(b).wrapping_sub(c.wrapping_mul(d));
    let low = p.wrapping_mul(minor(y, w, z, v)).wrapping_add(q.wrapping_mul(minor(z, u, x, w))).wrapping_add(r.wrapping_mul(minor(x, v, y, u)));
    Whole { near: a.dot(b.cross(c)) * (GRID * GRID * GRID), low }
}
impl V2 {
    #[inline] pub fn exact_cross(self, b: V2) -> f64 {
        let near = self.cross(b);
        if near * near > SHARE * self.dot(self) * b.dot(b) { return near * (GRID * GRID) }
        Whole { near: near * (GRID * GRID), low: steps(self.x).wrapping_mul(steps(b.y)).wrapping_sub(steps(self.y).wrapping_mul(steps(b.x))) }.value()
    }
}

/// six times the volume between four corners: more than 0 if d lies above a, b and c, that go around counterclockwise
#[inline] pub fn volume_of(a: V3, b: V3, c: V3, d: V3) -> f64 {
    let (p, q, r) = (b - a, c - a, d - a);
    let near = p.dot(q.cross(r));
    if near * near > 1e-12 * p.dot(p) * q.dot(q) * r.dot(r) { near * (GRID * GRID * GRID) } else { det(p, q, r).value() }
}
/// a corner, and the way it would go if its solid grew by a hair
#[derive(Clone, Copy)]
pub struct Spot { pub at: V3, pub way: V3 }

/// the same if there is any volume, and if not what there would be if one solid grew by a hair: less than any other volume, but not nothing
#[inline] pub fn above(a: &Spot, b: &Spot, c: &Spot, d: &Spot) -> f64 {
    let out = volume_of(a.at, b.at, c.at, d.at);
    if out != 0.0 { out } else { hair_above(a, b, c, d) }
}
/// whether all of these places clearly lie on one side of a triangle. across: twice its area, along the way out
#[inline] pub fn all_beyond([a, b, c]: [V3; 3], across: V3, places: impl IntoIterator<Item = V3>) -> bool {
    let ((p, q), mut over, mut under) = ((b - a, c - a), true, true);
    let slack = 1e-12 * p.dot(p) * q.dot(q);
    for place in places {
        let r = place - a;
        let far = across.dot(r);
        let clear = far * far > slack * r.dot(r);
        over &= clear && far > 0.0;
        under &= clear && far < 0.0;
    }
    over || under
}
#[cold] fn hair_above(a: &Spot, b: &Spot, c: &Spot, d: &Spot) -> f64 {
    let (p, q, r) = (b.at - a.at, c.at - a.at, d.at - a.at);
    let (u, v, w) = (b.way - a.way, c.way - a.way, d.way - a.way);
    let one = det(u, q, r).plus(det(p, v, r)).plus(det(p, q, w)).value();
    if one != 0.0 { return one * 1e-90 }
    let two = det(u, v, r).plus(det(u, q, w)).plus(det(p, v, w)).value();
    if two != 0.0 { return two * 1e-180 }
    det(u, v, w).value() * 1e-270
}
