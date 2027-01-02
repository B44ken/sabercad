// points, 3x3 matrices, and where they put things
use crate::*;
use std::ops::{Add, Mul, Neg, Sub};

/// a point is a row, and the matrix stands on its right
#[derive(Clone, Copy, PartialEq, Default, Debug)]
#[repr(C)]
pub struct V3 { pub x: f64, pub y: f64, pub z: f64 }
#[derive(Clone, Copy, PartialEq, Default, Debug)]
#[repr(C)]
pub struct V2 { pub x: f64, pub y: f64 }
/// where x, y and z go
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Matrix { pub x: V3, pub y: V3, pub z: V3 }
/// a point times the matrix, then moved
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Placing { pub turn: Matrix, pub move_by: V3 }

#[inline] pub const fn v3(x: f64, y: f64, z: f64) -> V3 { V3 { x, y, z } }
#[inline] pub const fn v2(x: f64, y: f64) -> V2 { V2 { x, y } }
pub const ZERO: V3 = v3(0.0, 0.0, 0.0);
pub const IDENTITY: Matrix = Matrix { x: v3(1.0, 0.0, 0.0), y: v3(0.0, 1.0, 0.0), z: v3(0.0, 0.0, 1.0) };
pub const STAY: Placing = Placing { turn: IDENTITY, move_by: ZERO };

impl Add for V3 { type Output = V3; #[inline] fn add(self, b: V3) -> V3 { v3(self.x + b.x, self.y + b.y, self.z + b.z) } }
impl Sub for V3 { type Output = V3; #[inline] fn sub(self, b: V3) -> V3 { v3(self.x - b.x, self.y - b.y, self.z - b.z) } }
impl Mul<f64> for V3 { type Output = V3; #[inline] fn mul(self, by: f64) -> V3 { v3(self.x * by, self.y * by, self.z * by) } }
impl Neg for V3 { type Output = V3; #[inline] fn neg(self) -> V3 { self * -1.0 } }
impl Add for V2 { type Output = V2; #[inline] fn add(self, b: V2) -> V2 { v2(self.x + b.x, self.y + b.y) } }
impl Sub for V2 { type Output = V2; #[inline] fn sub(self, b: V2) -> V2 { v2(self.x - b.x, self.y - b.y) } }
impl Mul<f64> for V2 { type Output = V2; #[inline] fn mul(self, by: f64) -> V2 { v2(self.x * by, self.y * by) } }

impl V3 {
    #[inline] pub fn dot(self, b: V3) -> f64 { self.x * b.x + self.y * b.y + self.z * b.z }
    #[inline] pub fn cross(self, b: V3) -> V3 { v3(self.y * b.z - self.z * b.y, self.z * b.x - self.x * b.z, self.x * b.y - self.y * b.x) }
    #[inline] pub fn length(self) -> f64 { self.dot(self).sqrt() }
    /// of length 1, but nothing stays nothing
    #[inline] pub fn unit(self) -> V3 { self * (1.0 / self.length().max(TINY)) }
    #[inline] pub fn at(self, m: &Matrix) -> V3 { m.x * self.x + m.y * self.y + m.z * self.z }
    #[inline] pub fn placed(self, p: &Placing) -> V3 { self.at(&p.turn) + p.move_by }
    #[inline] pub fn low(self, b: V3) -> V3 { v3(less(self.x, b.x), less(self.y, b.y), less(self.z, b.z)) }
    #[inline] pub fn high(self, b: V3) -> V3 { v3(more(self.x, b.x), more(self.y, b.y), more(self.z, b.z)) }
    #[inline] pub fn largest(self) -> f64 { more(more(self.x.abs(), self.y.abs()), self.z.abs()) }
    #[inline] pub fn bits(self) -> [u64; 3] { [self.x.to_bits(), self.y.to_bits(), self.z.to_bits()] }
}
#[inline] pub fn less(a: f64, b: f64) -> f64 { if a < b { a } else { b } } // one instruction: min also looks for NaN
#[inline] pub fn more(a: f64, b: f64) -> f64 { if a > b { a } else { b } }

impl V2 {
    #[inline] pub fn dot(self, b: V2) -> f64 { self.x * b.x + self.y * b.y }
    #[inline] pub fn cross(self, b: V2) -> f64 { self.x * b.y - self.y * b.x }
    #[inline] pub fn length(self) -> f64 { self.dot(self).sqrt() }
    #[inline] pub fn bits(self) -> [u64; 2] { [self.x.to_bits(), self.y.to_bits()] }
}
pub fn shift(by: V3) -> Placing { Placing { turn: IDENTITY, move_by: by } }

impl Matrix {
    /// first this, then b
    pub fn then(&self, b: &Matrix) -> Matrix { Matrix { x: self.x.at(b), y: self.y.at(b), z: self.z.at(b) } }
    pub fn scaled(&self, by: f64) -> Matrix { Matrix { x: self.x * by, y: self.y * by, z: self.z * by } }
    pub fn plus(&self, b: &Matrix) -> Matrix { Matrix { x: self.x + b.x, y: self.y + b.y, z: self.z + b.z } }
    /// each of a's numbers times each of b's
    #[inline] pub fn outer(a: V3, b: V3) -> Matrix { Matrix { x: a * b.x, y: a * b.y, z: a * b.z } }
    pub fn det(&self) -> f64 { self.x.dot(self.y.cross(self.z)) }
    pub fn flipped(&self) -> Matrix {
        let Matrix { x, y, z } = *self;
        Matrix { x: v3(x.x, y.x, z.x), y: v3(x.y, y.y, z.y), z: v3(x.z, y.z, z.z) }
    }
    pub fn inverse(&self) -> Matrix {
        let columns = Matrix { x: self.y.cross(self.z), y: self.z.cross(self.x), z: self.x.cross(self.y) };
        columns.scaled(1.0 / self.det()).flipped()
    }
    /// how much longer it makes what it makes longest: the root of the largest eigenvalue of m times m flipped
    pub fn stretch(&self) -> f64 { eigen(&self.then(&self.flipped())).0.x.max(0.0).sqrt() }
}
impl Placing {
    pub fn then(&self, b: &Placing) -> Placing { Placing { turn: self.turn.then(&b.turn), move_by: self.move_by.placed(b) } }
}

/// the eigenvalues of a symmetric matrix, largest first, and their directions as rows
pub fn eigen(symmetric: &Matrix) -> (V3, Matrix) {
    let (mut m, mut ways) = (*symmetric, IDENTITY);
    for _ in 0..12 { // each round squares what is left, so this is far more than enough
        for pair in 0..3 {
            // turn around one axis so that the number off the diagonal is gone
            let (off, a, b) = match pair { 0 => (m.x.y, m.x.x, m.y.y), 1 => (m.y.z, m.y.y, m.z.z), _ => (m.z.x, m.z.z, m.x.x) };
            if off.abs() < TINY { continue }
            let (s, c) = (0.5 * (2.0 * off).atan2(a - b)).sin_cos();
            let turn = match pair {
                0 => Matrix { x: v3(c, s, 0.0), y: v3(-s, c, 0.0), z: v3(0.0, 0.0, 1.0) },
                1 => Matrix { x: v3(1.0, 0.0, 0.0), y: v3(0.0, c, s), z: v3(0.0, -s, c) },
                _ => Matrix { x: v3(c, 0.0, -s), y: v3(0.0, 1.0, 0.0), z: v3(s, 0.0, c) },
            };
            m = turn.then(&m).then(&turn.flipped());
            ways = turn.then(&ways);
        }
    }
    let mut found = [(m.x.x, ways.x), (m.y.y, ways.y), (m.z.z, ways.z)];
    found.sort_by(|a, b| b.0.total_cmp(&a.0));
    let [a, b, c] = found;
    (v3(a.0, b.0, c.0), Matrix { x: a.1, y: b.1, z: c.1 })
}

/// where x, y and z go if z goes along `direction` and y as far towards up as it can
pub fn frame(direction: V3) -> Matrix {
    let z = direction.unit();
    let up = if z.x.hypot(z.y) > SHARE { v3(0.0, 0.0, 1.0) } else { v3(0.0, 1.0, 0.0) };
    let y = (up - z * up.dot(z)).unit();
    Matrix { x: y.cross(z), y, z }
}

#[test]
fn matrices() {
    let m = Matrix { x: v3(2.0, 1.0, 0.0), y: v3(1.0, 2.0, 0.0), z: v3(0.0, 0.0, 5.0) };
    let (sizes, ways) = eigen(&m);
    assert!((sizes - v3(5.0, 3.0, 1.0)).length() < 1e-12);
    assert!((ways.y.x.abs() - 0.5f64.sqrt()).abs() < 1e-12);
    let turned = Matrix { x: v3(0.0, 3.0, 0.0), y: v3(-2.0, 0.0, 0.0), z: v3(0.0, 0.0, 1.0) };
    assert!((turned.stretch() - 3.0).abs() < 1e-12);
    assert!((turned.then(&turned.inverse()).x - v3(1.0, 0.0, 0.0)).length() < 1e-12);
}
