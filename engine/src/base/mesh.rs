// triangles that share their corners, and how sides of them fit together
use crate::*;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

/// the numbers of its three corners, counterclockwise from outside
pub type Triangle = [usize; 3];
#[derive(Clone, Default)]
pub struct Mesh { pub corners: Vec<V3>, pub triangles: Vec<Triangle> }

impl Mesh {
    /// twice the area of a triangle, along the way out
    #[inline] pub fn across(&self, [a, b, c]: Triangle) -> V3 { (self.corners[b] - self.corners[a]).cross(self.corners[c] - self.corners[a]) }
    /// the corner where a side begins. side 3 * i + k goes from corner k of triangle i to the next one
    #[inline] pub fn start(&self, side: usize) -> usize { self.triangles.as_flattened()[side] }
    #[inline] pub fn end(&self, side: usize) -> usize { self.start(next_side(side)) }
    /// the corner of its triangle that a side doesn't touch
    #[inline] pub fn tip(&self, side: usize) -> usize { self.start(before(side)) }
    #[inline] pub fn way(&self, side: usize) -> V3 { self.corners[self.end(side)] - self.corners[self.start(side)] }
    pub fn boxes(&self) -> Vec<Box3> { self.triangles.iter().map(|t| box_around(t.map(|i| self.corners[i]).iter())).collect() }
}
#[inline] pub fn next_side(side: usize) -> usize { if side % 3 == 2 { side - 2 } else { side + 1 } }
#[inline] pub fn before(side: usize) -> usize { if side % 3 == 0 { side + 2 } else { side - 1 } }
#[inline] pub fn flip([a, b, c]: Triangle) -> Triangle { [a, c, b] }
pub type Side = (usize, usize);

/// sides as rings, if as many end at each corner as begin there. rings that touch in a corner don't cross there: each goes as far to
/// the left as it can. at: where a corner lies. first: NONE for each corner, before and after
pub fn rings_of(sides: &[Side], first: &mut [usize], at: impl Fn(usize) -> V2) -> Vec<Vec<usize>> {
    let mut later = vec![NONE; sides.len()]; // another side that begins at the same corner
    for (i, side) in sides.iter().enumerate() { later[i] = first[side.0]; first[side.0] = i }
    let mut done = vec![false; sides.len()];
    let mut out = vec![];
    for start in 0..sides.len() {
        if done[start] { continue }
        let (mut ring, mut side) = (vec![], start);
        while side != NONE {
            done[side] = true;
            let (from, here) = sides[side];
            ring.push(from);
            let mut one = first[here];
            side = if one == NONE || done[one] && one != start { NONE } else { one };
            if one != NONE && later[one] != NONE {
                let (back, mut least) = (at(from) - at(here), f64::INFINITY);
                side = NONE;
                while one != NONE {
                    if !done[one] || one == start {
                        let way = at(sides[one].1) - at(here);
                        let mut turn = way.cross(back).atan2(way.dot(back));
                        if turn <= 0.0 { turn += TAU }
                        if turn < least { least = turn; side = one }
                    }
                    one = later[one];
                }
            }
            if side == start { break }
        }
        out.push(ring);
    }
    for side in sides { first[side.0] = NONE }
    out
}
/// for each side the same one the other way round. where more than two lie on one edge: first those with an angle less than 0, then
/// those with the least between them
pub fn twins_of(sides: &[Side], corners: usize, angle: impl Fn(usize, usize) -> f64 + Sync) -> Vec<usize> {
    // each edge is looked for at that of its corners that has fewer
    let mut count = vec![0u32; corners];
    for side in sides { count[side.0] += 1 }
    let home = |&(a, b): &Side| if count[a] < count[b] || count[a] == count[b] && a < b { a } else { b };
    let mut start = vec![0u32; corners + 1];
    for side in sides { start[home(side) + 1] += 1 }
    for i in 0..corners { start[i + 1] += start[i] }
    let (mut place, mut there) = (start.clone(), vec![[0u32; 3]; sides.len()]);
    for (i, side) in sides.iter().enumerate() { let at = &mut place[home(side)]; there[*at as usize] = [side.0 as u32, side.1 as u32, i as u32]; *at += 1 }
    let out: Vec<AtomicUsize> = (0..sides.len()).map(|_| AtomicUsize::new(NONE)).collect(); // each is written by one thread only
    let twin = |side: u32| out[side as usize].load(Relaxed);
    in_parts(corners, 20000, |part| for corner in part {
        let here = &there[start[corner] as usize..start[corner + 1] as usize];
        for round in 0..3 {
            let mut done = true;
            for &[a, b, one] in here {
                if twin(one) != NONE { continue }
                let (mut best, mut least, mut others) = (NONE, f64::INFINITY, 0);
                for &[c, d, two] in here {
                    if c != b || d != a || twin(two) != NONE { continue }
                    others += 1;
                    let between = if round == 0 { 0.0 } else { angle(one as usize, two as usize) };
                    if between < least { least = between; best = two as usize }
                }
                if round == 0 && others > 1 || round == 1 && least >= 0.0 { done = false; continue }
                if best != NONE { out[one as usize].store(best, Relaxed); out[best].store(one as usize, Relaxed) }
            }
            if done { break }
        }
    });
    out.into_iter().map(AtomicUsize::into_inner).collect()
}
