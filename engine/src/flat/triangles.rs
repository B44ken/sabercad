// cuts outlines into triangles
use crate::*;

/// triangles between the corners of all rings, counted one ring after the other. counterclockwise rings are filled, the others
/// are holes. in n log n: a line sweeps down over the corners, and every region it is in keeps those that still see new ones
pub fn triangulated(rings: &[Vec<V2>]) -> Vec<Triangle> { filled(rings).unwrap_or_else(|| clipped(rings)) }
/// none if the outline is not clean enough
pub fn filled(rings: &[Vec<V2>]) -> Option<Vec<Triangle>> {
    if let [ring] = rings {
        if ring.len() == 3 { return Some(vec![[0, 1, 2]]) }
        if let [a, b, c, d] = ring[..] { // across so that the smaller triangle is as large as it can be, or the shorter way if all is next to nothing
            let (one, two) = (c - a, d - b);
            let first = (b - a).cross(one).min(one.cross(d - a));
            let second = (c - b).cross(two).min(two.cross(a - b));
            let nothing = first.abs().max(second.abs()) < THIN * one.length().max(two.length());
            return Some(if if nothing { one.length() <= two.length() } else { first >= second } { vec![[0, 1, 2], [0, 2, 3]] } else { vec![[0, 1, 3], [1, 2, 3]] });
        }
    }
    swept(rings, THIN).or_else(|| swept(rings, 0.0))
}
/// where an outline crosses itself by a hair: one corner after the other is cut off, one that no other is in if there is one. holes
/// and other rings are tied to the first one, there and back again. so each side of a ring gets one triangle, whatever it looks like
fn clipped(rings: &[Vec<V2>]) -> Vec<Triangle> {
    let places = rings.concat();
    let (mut left, mut count) = (vec![], 0);
    for ring in rings { left.push((count..count + ring.len()).collect::<Vec<_>>()); count += ring.len() }
    let mut whole = left.pop().unwrap_or_default();
    while !left.is_empty() {
        let (mut least, mut here, mut other, mut there) = (f64::INFINITY, 0, 0, 0);
        for i in 0..whole.len() { for r in 0..left.len() { for k in 0..left[r].len() {
            let far = (places[whole[i]] - places[left[r][k]]).length();
            if far < least { (least, here, other, there) = (far, i, r, k) }
        } } }
        let ring = left.remove(other);
        let tied = (0..=ring.len()).map(|k| ring[(there + k) % ring.len()]).chain([whole[here]]).collect::<Vec<_>>();
        whole.splice(here + 1..here + 1, tied);
    }
    let mut out = vec![];
    while whole.len() > 2 {
        let (n, mut best, mut most) = (whole.len(), 0, f64::NEG_INFINITY);
        for i in 0..n {
            let [a, b, c] = [(i + n - 1) % n, i, (i + 1) % n].map(|k| places[whole[k]]);
            let size = (b - a).cross(c - a);
            if size > 0.0 && !whole.iter().any(|&k| is_inside(places[k], a, b, c)) { best = i; break }
            if size <= 0.0 && size > most { best = i; most = size }
        }
        out.push([whole[(best + n - 1) % n], whole[best], whole[(best + 1) % n]]);
        whole.remove(best);
    }
    out
}
fn is_inside(p: V2, a: V2, b: V2, c: V2) -> bool {
    p != a && p != b && p != c && (b - a).cross(p - a) >= 0.0 && (c - b).cross(p - b) >= 0.0 && (a - c).cross(p - c) >= 0.0
}

/// a corner on a fine grid, in whole numbers. before and after: in its ring. begins: how many of these two lie below
#[derive(Clone, Copy)]
struct Corner { x: f64, y: f64, before: usize, after: usize, begins: u32 }
/// from an upper corner to a lower one
#[derive(Clone, Copy)]
struct Slope { from: usize, to: usize }
/// corners from top to bottom along one side of a region. no three neighbors make a triangle inside
struct Border { all: Vec<usize>, left: bool }
/// a piece of the sweep line inside the outline. two chains: they meet at the last corner of both, where two regions became one
struct Region { left: Slope, right: Slope, chains: Vec<Border> }
/// hair: how high a triangle has to be, or it waits for a wider one
struct Sweep { corners: Vec<Corner>, hair: f64, regions: Vec<Region>, out: Vec<Triangle> }

/// what a * b has more than the number it was rounded to (Dekker)
fn rounded_away(a: f64, b: f64, product: f64) -> f64 {
    let (high, other) = (upper_half(a), upper_half(b));
    let (low, rest) = (a - high, b - other);
    high * other - product + high * rest + low * other + low * rest
}
// 2 ** 27 + 1 splits a number into halves
fn upper_half(x: f64) -> f64 { let big = x * 134217729.0; big - (big - x) }

/// none if the outline is not clean enough, or if no triangle can be lower than this and there is no other way
pub fn swept(rings: &[Vec<V2>], thin: f64) -> Option<Vec<Triangle>> {
    let largest = rings.iter().flatten().fold(SAME, |most, p| most.max(p.x.abs()).max(p.y.abs()));
    let mut grid = 1.0;
    while grid * largest < 5e14 { grid *= 2.0 } // below 2 ** 49: so fine, and differences are still exact
    let all = rings.iter().map(Vec::len).sum();
    let mut s = Sweep { corners: Vec::with_capacity(all), hair: thin * grid, regions: vec![], out: Vec::with_capacity(all) };
    let (mut area, mut count) = (0.0, 0);
    for ring in rings {
        let first = s.corners.len();
        for (i, p) in ring.iter().enumerate() {
            let (before, after) = (first + (i + ring.len() - 1) % ring.len(), first + (i + 1) % ring.len());
            s.corners.push(Corner { x: (p.x * grid).round_ties_even(), y: (p.y * grid).round_ties_even(), before, after, begins: 0 });
        }
        let size: f64 = (first + 1..s.corners.len() - 1).map(|i| s.turn(first, i, i + 1)).sum();
        area += size;
        count += ring.len() as i64 - if size > 0.0 { 2 } else { -2 };
    }
    for i in 0..all { let Corner { before, after, .. } = s.corners[i]; s.corners[i].begins = s.is_below(before, i) as u32 + s.is_below(after, i) as u32 }
    let mut order: Vec<usize> = (0..all).collect();
    order.sort_unstable_by(|&a, &b| {
        let (p, q) = (&s.corners[a], &s.corners[b]);
        q.y.total_cmp(&p.y).then(p.x.total_cmp(&q.x)).then(p.begins.cmp(&q.begins)).then(a.cmp(&b)) // where corners touch, what ends there goes first
    });
    for at in order { s.pass(at)? }
    let mut filled = 0.0;
    for &[a, b, c] in &s.out {
        let size = s.turn(a, b, c);
        if size < 0.0 && size < -SAME * grid * s.longest([a, b, c]) { return None }
        filled += size;
    }
    (s.out.len() as i64 == count && (filled - area).abs() <= SHARE * area).then_some(s.out)
}

impl Sweep {
    /// more than 0 if c lies left of the way from a to b, and 0 only if it is exactly on it
    #[inline] fn turn(&self, a: usize, b: usize, c: usize) -> f64 {
        let (p, q, r) = (&self.corners[a], &self.corners[b], &self.corners[c]);
        let (one, two) = ((q.x - p.x) * (r.y - p.y), (q.y - p.y) * (r.x - p.x));
        if (one - two).abs() > 4.0 * f64::EPSILON * (one.abs() + two.abs()) { return one - two }
        one - two + (rounded_away(q.x - p.x, r.y - p.y, one) - rounded_away(q.y - p.y, r.x - p.x, two))
    }
    fn longest(&self, t: Triangle) -> f64 {
        let [a, b, c] = t.map(|i| self.corners[i]);
        (a.x - b.x).hypot(a.y - b.y).max((b.x - c.x).hypot(b.y - c.y)).max((c.x - a.x).hypot(c.y - a.y))
    }
    fn is_below(&self, a: usize, b: usize) -> bool { let (p, q) = (&self.corners[a], &self.corners[b]); p.y < q.y || p.y == q.y && p.x > q.x }
    /// more than 0 if a corner lies right of a side. if it lies on it, but does not end it, that is how it goes on from there
    fn beside(&self, side: Slope, at: usize) -> f64 {
        let there = self.turn(side.from, side.to, at);
        let Corner { before, after, begins, .. } = self.corners[at];
        if there != 0.0 || begins < 2 { return there }
        let next = self.turn(side.from, side.to, before);
        if next != 0.0 { next } else { self.turn(side.from, side.to, after) }
    }
    fn pass(&mut self, at: usize) -> Option<()> {
        let Corner { before, after, .. } = self.corners[at];
        let convex = self.turn(before, at, after);
        let mut i = self.regions.partition_point(|one| self.beside(one.right, at) > 0.0); // the regions that lie left of this corner come first
        let (down, up) = (Slope { from: at, to: after }, Slope { from: at, to: before });
        let on_right = |s: &Sweep, i| (i..s.regions.len()).find(|&i| s.regions[i].right.to == at);
        match (self.is_below(before, at), self.is_below(after, at)) {
            (true, true) => {
                if convex > 0.0 { // a new region
                    self.regions.insert(i, Region { left: down, right: up, chains: vec![Border { all: vec![at], left: true }] });
                    return Some(());
                }
                // one becomes two
                if convex == 0.0 || i == self.regions.len() || self.beside(self.regions[i].left, at) <= 0.0 { return None }
                let Region { left, right, mut chains } = self.regions.remove(i);
                if chains.len() == 1 {
                    let last = *chains[0].all.last()?;
                    chains.insert(if chains[0].left { 0 } else { 1 }, Border { all: vec![last], left: true });
                }
                self.add(&mut chains[0], at, false);
                self.add(&mut chains[1], at, true);
                let second = chains.pop()?;
                self.regions.insert(i, Region { left: down, right, chains: vec![second] });
                self.regions.insert(i, Region { left, right: up, chains });
            }
            (false, true) => { // on the left side of a region
                i = (i..self.regions.len()).find(|&i| self.regions[i].left.to == at)?;
                self.reach(i, at, true);
                self.regions[i].left = down;
            }
            (true, false) => {
                i = on_right(self, i)?;
                self.reach(i, at, false);
                self.regions[i].right = up;
            }
            (false, false) => {
                i = on_right(self, i)?;
                if convex > 0.0 { // the end of a region
                    if self.regions[i].left.to != at { return None }
                    for chain in self.regions.remove(i).chains { self.fan(&chain, at) }
                    return Some(());
                }
                // two become one
                if self.regions.get(i + 1)?.left.to != at { return None }
                self.reach(i, at, false);
                self.reach(i + 1, at, true);
                let Region { right, chains, .. } = self.regions.remove(i + 1);
                self.regions[i].right = right;
                self.regions[i].chains.extend(chains);
            }
        }
        Some(())
    }
    /// the next corner on one side of a region. where two chains met one of them is done
    fn reach(&mut self, i: usize, at: usize, left: bool) {
        if self.regions[i].chains.len() == 2 { let done = self.regions[i].chains.remove(if left { 0 } else { 1 }); self.fan(&done, at) }
        let mut chain = self.regions[i].chains.remove(0);
        self.add(&mut chain, at, left);
        self.regions[i].chains.push(chain);
    }
    fn add(&mut self, chain: &mut Border, at: usize, left: bool) {
        if chain.all.len() > 1 && chain.left != left { self.fan(chain, at); chain.all.drain(..chain.all.len() - 1); }
        chain.left = left;
        while let [.., above, last] = chain.all[..] {
            let (a, b) = if left { (above, last) } else { (last, above) };
            let (high, one, two) = (self.turn(a, b, at), &self.corners[above], &self.corners[at]);
            if high <= 0.0 || high * high < self.hair * self.hair * ((one.x - two.x) * (one.x - two.x) + (one.y - two.y) * (one.y - two.y)) { break }
            self.out.push([a, b, at]);
            chain.all.pop();
        }
        chain.all.push(at);
    }
    /// a corner across sees all of the chain
    fn fan(&mut self, chain: &Border, at: usize) { for two in chain.all.windows(2) { self.out.push(if chain.left { [two[0], two[1], at] } else { [two[1], two[0], at] }) } }
}

#[cfg(test)]
pub fn next(seed: &mut u64, below: u64) -> f64 { *seed = *seed * 48271 % 2147483647; (*seed / 7 % below) as f64 }

#[test]
fn random_outlines_with_corners_that_touch_and_lie_on_one_line() {
    let mut seed = 1;
    for round in 0..3000 {
        let mut outline = rectangle(40.0, 40.0);
        for _ in 0..1 + round % 24 {
            let at = v2(next(&mut seed, 41) - 20.0, next(&mut seed, 41) - 20.0);
            let (size, kind) = (1.0 + next(&mut seed, 6), next(&mut seed, 3));
            let one = if kind == 0.0 { rectangle(size, size + 2.0) } else if kind == 1.0 { circle(size, 4) } else { circle(size, 24) };
            outline = outline.minus(&one.moved(at));
        }
        if round % 3 == 0 { outline = outline.placed(v2(0.8, 0.6), v2(-0.6, 0.8), v2(0.1, 0.2)) }
        if round % 3 == 1 { outline = outline.grown(-0.5, 24) }
        assert!(swept(&outline.rings, 0.0).is_some());
    }
}
