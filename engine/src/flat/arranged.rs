// a + b, a - b and a & b of outlines, and what is inside of any tangle of rings
use crate::*;
use std::cmp::Ordering::{self, *};

/// a piece of a side, from its left end to its right one, or up. a and b: how much deeper in each of two outlines it is above it than
/// below. side: its number. fresh: not looked at yet
#[derive(Clone, Copy)]
struct Strand { from: V2, to: V2, a: i32, b: i32, side: u32, fresh: bool }
/// how deep it is below a strand, and the number of its left end
#[derive(Clone, Copy, Default)]
struct Below { a: i32, b: i32, begins: usize }

/// numbers are never NaN here, and -0 is 0
#[inline] pub fn by(a: f64, b: f64) -> Ordering { a.partial_cmp(&b).unwrap_or(Equal) }
#[inline] fn order(p: V2, q: V2) -> Ordering { by(p.x, q.x).then(by(p.y, q.y)) }

/// all places that are so deep in two tangles that they stay. a tangle: the sides of closed rings, with corners on the grid
pub fn arranged(one: impl IntoIterator<Item = (V2, V2)>, two: impl IntoIterator<Item = (V2, V2)>, stays: impl Fn(i32, i32) -> bool) -> Outline {
    let all = one.into_iter().map(|(p, q)| strand(p, q, 1, 0, 0)).chain(two.into_iter().map(|(p, q)| strand(p, q, 0, 1, 0))).collect();
    let (places, sides) = borders(&strands_apart(all), stays);
    let mut count = vec![0u32; places.len()];
    for side in &sides { count[side.0] += 1 }
    let mut out = vec![];
    for ring in rings_of(&sides, &mut vec![NONE; places.len()], |i| places[i]) {
        let mut left: Vec<V2> = vec![];
        for (i, &v) in ring.iter().enumerate() { // without corners on a straight side, but for those where rings touch
            let before = left.last().copied().unwrap_or(places[ring[ring.len() - 1]]);
            let after = ring.get(i + 1).map(|&v| places[v]).or(left.first().copied()).unwrap_or(before);
            let (p, way) = (places[v], after - before);
            if count[v] > 1 || way.cross(p - before).abs() > 1.5 / GRID * way.length() { left.push(p) }
        }
        if left.len() > 2 { out.push(left) }
    }
    Outline { rings: out }
}
fn rings_at(sides: &[Side], places: &[V2]) -> Vec<Vec<V2>> {
    rings_of(sides, &mut vec![NONE; places.len()], |i| places[i]).iter().map(|ring| ring.iter().map(|&i| places[i]).collect()).collect()
}
/// the same tangle as triangles that don't lie on each other, as corners: those that it goes around the other way are turned over. and
/// for each side the places on it, from its start to its end
pub fn untangled(sides: &[(V2, V2)]) -> (Vec<[V2; 3]>, Vec<Vec<V2>>) {
    let (pieces, _) = cut(sides.iter().enumerate().map(|(i, &(p, q))| strand(p, q, 1, 0, i as u32)).collect());
    let mut steps: Vec<Vec<(V2, V2)>> = vec![vec![]; sides.len()]; // the pieces of each side, in no order
    for one in pieces.iter().filter(|one| one.from != one.to) { steps[one.side as usize].push(if one.a > 0 { (one.from, one.to) } else { (one.to, one.from) }) }
    let on = steps.into_iter().zip(sides).map(|(mut some, side)| { // each goes on where the last one ends. how far along they are could be wrong by a step of the grid
        let mut path = vec![side.0];
        while let Some(next) = some.iter().position(|one| one.0 == path[path.len() - 1]) { path.push(some.swap_remove(next).1) }
        path
    }).collect();
    let (strands, mut out) = (strands_of(pieces), vec![]);
    for sign in [1, -1] { for depth in 1.. { // as deep as it goes, one layer after the other
        let (places, sides) = borders(&strands, |a, _| sign * a >= depth);
        if sides.is_empty() { break }
        let rings = rings_at(&sides, &places);
        let all = rings.concat();
        for t in triangulated(&rings) { out.push((if sign > 0 { t } else { flip(t) }).map(|i| all[i])) }
    } }
    (out, on)
}
/// the rings around all that some sides go around just once. each has a number: how often it counts
pub fn once_around(sides: impl IntoIterator<Item = (V2, V2, i64)>) -> Vec<Vec<V2>> {
    let all = sides.into_iter().map(|(p, q, much)| strand(p, q, much as i32, 0, 0)).collect();
    let (places, around) = borders(&strands_apart(all), |a, _| a == 1);
    rings_at(&around, &places)
}
/// a line goes over the strands from left to right and counts how deep it is. the sides around all that stays, with that on their left
fn borders(all: &[Strand], stays: impl Fn(i32, i32) -> bool) -> (Vec<V2>, Vec<Side>) {
    let mut ends: Vec<usize> = (0..all.len()).collect();
    ends.sort_by(|&i, &k| order(all[i].to, all[k].to));
    let mut below = vec![Below::default(); all.len()];
    let mut open: Vec<usize> = vec![]; // the strands that the line is on, from low to high
    let (mut places, mut sides) = (vec![], vec![]);
    let (mut next, mut ended) = (0, 0);
    while ended < ends.len() {
        let mut at = all[ends[ended]].to;
        if next < all.len() && order(all[next].from, at) == Less { at = all[next].from }
        let mut low = open.partition_point(|&i| { let Strand { from, to, .. } = all[i]; to != at && (to - from).exact_cross(at - from) > 0.0 });
        let first = low;
        while ended < ends.len() && all[ends[ended]].to == at {
            let (one, under) = (&all[open[low]], below[open[low]]);
            let above = stays(under.a + one.a, under.b + one.b);
            if above != stays(under.a, under.b) { sides.push(if above { (under.begins, places.len()) } else { (places.len(), under.begins) }) }
            (low, ended) = (low + 1, ended + 1);
        }
        let (mut a, mut b) = if first == 0 { (0, 0) } else { let i = open[first - 1]; (below[i].a + all[i].a, below[i].b + all[i].b) };
        let start = next;
        while next < all.len() && all[next].from == at {
            below[next] = Below { a, b, begins: places.len() };
            (a, b) = (a + all[next].a, b + all[next].b);
            next += 1;
        }
        open.splice(first..low, start..next);
        places.push(at);
    }
    (places, sides)
}
fn strand(p: V2, q: V2, a: i32, b: i32, side: u32) -> Strand {
    if order(p, q) == Less { Strand { from: p, to: q, a, b, side, fresh: true } } else { Strand { from: q, to: p, a: -a, b: -b, side, fresh: true } }
}
/// in the order that a line meets them, the lower first where they begin together. the same one only once, and none that changes nothing
fn strands_of(mut all: Vec<Strand>) -> Vec<Strand> {
    all.sort_by(|s, t| order(s.from, t.from).then_with(|| by((t.to - t.from).exact_cross(s.to - s.from), 0.0)).then_with(|| order(s.to, t.to)));
    all.dedup_by(|one, last| { let same = last.from == one.from && last.to == one.to; if same { last.a += one.a; last.b += one.b } same });
    all.retain(|one| (one.a != 0 || one.b != 0) && one.from != one.to);
    all
}
/// the same where none goes over another one
fn strands_apart(all: Vec<Strand>) -> Vec<Strand> { let (all, changed) = cut(strands_of(all)); if changed { strands_of(all) } else { all } }
/// each cut where another one meets it. the places are rounded to the grid, which can make new ones meet, so the pieces are looked at again.
/// gives back whether there was any such place too
fn cut(mut all: Vec<Strand>) -> (Vec<Strand>, bool) {
    for round in 0..20 {
        all.sort_by(|s, t| by(s.from.x, t.from.x));
        let mut places: Vec<(usize, V2)> = vec![]; // on which strand, and where
        for i in 0..all.len() {
            let Strand { from, to, fresh, .. } = all[i];
            let (low, high) = (less(from.y, to.y), more(from.y, to.y));
            for k in i + 1..all.len() {
                let other = &all[k];
                if other.from.x > to.x { break }
                if (fresh || other.fresh) && less(other.from.y, other.to.y) <= high && more(other.from.y, other.to.y) >= low { cross_strands(&all, i, k, &mut places) }
            }
        }
        if places.is_empty() { return (all, round > 0) }
        places.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| { let way = all[a.0].to - all[a.0].from; by(a.1.dot(way), b.1.dot(way)) }));
        for one in &mut all { one.fresh = false }
        for some in places.chunk_by(|a, b| a.0 == b.0) {
            let whole = all[some[0].0];
            let mut from = whole.from;
            for &(_, at) in some { if at != from { all.push(strand(from, at, whole.a, whole.b, whole.side)); from = at } }
            all[some[0].0] = strand(from, whole.to, whole.a, whole.b, whole.side);
        }
    }
    (all, true)
}
fn cross_strands(all: &[Strand], i: usize, k: usize, places: &mut Vec<(usize, V2)>) {
    let (one, two) = (&all[i], &all[k]);
    let (way, other) = (one.to - one.from, two.to - two.from);
    let (a, b) = (way.exact_cross(two.from - one.from), way.exact_cross(two.to - one.from));
    let (c, d) = (other.exact_cross(one.from - two.from), other.exact_cross(one.to - two.from));
    if a == 0.0 && one.goes_over(two.from) { places.push((i, two.from)) }
    if b == 0.0 && one.goes_over(two.to) { places.push((i, two.to)) }
    if c == 0.0 && two.goes_over(one.from) { places.push((k, one.from)) }
    if d == 0.0 && two.goes_over(one.to) { places.push((k, one.to)) }
    if a * b < 0.0 && c * d < 0.0 {
        let (mut at, mut least) = ((one.from + way * (c / (c - d))).on_grid(), 1.0);
        // an end that all but lies on the other one does as well: with a new place, crossings at flat angles would move along bit by bit
        let (long, wide) = (way.length() * GRID, other.length() * GRID);
        for (end, off, on) in [(one.from, c / wide, two), (one.to, d / wide, two), (two.from, a / long, one), (two.to, b / long, one)] {
            if off.abs() < least && on.goes_over(end) { at = end; least = off.abs() }
        }
        if at != one.from && at != one.to { places.push((i, at)) }
        if at != two.from && at != two.to { places.push((k, at)) }
    }
}
impl Strand { fn goes_over(&self, p: V2) -> bool { order(self.from, p) == Less && order(p, self.to) == Less } }
