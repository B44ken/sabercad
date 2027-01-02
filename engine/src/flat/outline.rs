// outlines: rings in the plane, with all corners on the grid
use crate::*;

/// counterclockwise rings are filled, clockwise ones are holes. no ring crosses itself or another one
#[derive(Clone, Default)]
pub struct Outline { pub rings: Vec<Vec<V2>> }

pub fn circle(radius: f64, sides: usize) -> Outline {
    Outline { rings: vec![(0..sides).map(|i| { let (s, c) = (TAU * i as f64 / sides as f64).sin_cos(); v2(c * radius, s * radius).on_grid() }).collect()] }
}
pub fn rectangle(x: f64, y: f64) -> Outline { Outline { rings: vec![[(-x, -y), (x, -y), (x, y), (-x, y)].map(|(x, y)| v2(x / 2.0, y / 2.0).on_grid()).into()] } }
/// what a tangle of rings goes around, whichever way
pub fn outline_of(rings: Vec<Vec<V2>>) -> Outline {
    let rings: Vec<Vec<V2>> = rings.iter().map(|ring| ring.iter().map(|p| p.on_grid()).collect()).collect();
    arranged(sides_of(&rings), [], |a, _| a != 0)
}
pub fn around<T: Copy>(ring: &[T]) -> impl Iterator<Item = (T, T)> + '_ { (0..ring.len()).map(|i| (ring[i], ring[(i + 1) % ring.len()])) }
fn sides_of(rings: &[Vec<V2>]) -> impl Iterator<Item = (V2, V2)> + '_ { rings.iter().flat_map(|ring| around(ring)) }
/// all of these together
pub fn joined(outlines: &[Outline]) -> Outline { arranged(outlines.iter().flat_map(|one| sides_of(&one.rings)), [], |a, _| a > 0) }

pub fn hull_outline(corners: impl IntoIterator<Item = V2>) -> Outline {
    let mut all: Vec<V2> = corners.into_iter().map(|p| p.on_grid()).collect();
    all.sort_by(|a, b| by(a.x, b.x).then(by(a.y, b.y)));
    let mut ring: Vec<V2> = vec![];
    for _ in 0..2 { // the lower side from left to right, then the upper one back
        let least = ring.len() + 1;
        for &p in &all {
            while ring.len() > least && (ring[ring.len() - 1] - ring[ring.len() - 2]).exact_cross(p - ring[ring.len() - 1]) <= 0.0 { ring.pop(); }
            if ring.len() < least || ring[ring.len() - 1] != p { ring.push(p) }
        }
        ring.pop();
        all.reverse();
    }
    Outline { rings: if ring.len() > 2 { vec![ring] } else { vec![] } }
}

impl Outline {
    pub fn minus(&self, b: &Outline) -> Outline { self.combined(std::slice::from_ref(b), How::Cut) }
    pub fn common(&self, b: &Outline) -> Outline { arranged(sides_of(&self.rings), sides_of(&b.rings), |a, b| a > 0 && b > 0) }
    pub fn combined(&self, others: &[Outline], how: How) -> Outline {
        if others.is_empty() { return self.clone() }
        let rest = others.iter().flat_map(|one| sides_of(&one.rings));
        match how {
            How::Common => others.iter().fold(self.clone(), |out, one| out.common(one)),
            How::Add => arranged(sides_of(&self.rings), rest, |a, b| a + b > 0),
            How::Cut => arranged(sides_of(&self.rings), rest, |a, b| a > 0 && b <= 0),
        }
    }
    pub fn corners(&self) -> impl Iterator<Item = V2> + '_ { self.rings.iter().flatten().copied() }
    pub fn moved(&self, by: V2) -> Outline { self.placed(v2(1.0, 0.0), v2(0.0, 1.0), by) }
    /// x and y: where these go
    pub fn placed(&self, x: V2, y: V2, by: V2) -> Outline {
        let mut rings: Vec<Vec<V2>> = self.rings.iter().map(|ring| ring.iter().map(|p| (x * p.x + y * p.y + by).on_grid()).collect()).collect();
        if x.cross(y) < 0.0 { for ring in &mut rings { ring.reverse() } }
        Outline { rings }
    }
    /// with a border of this width around it, or without one. every side moves, and around a corner that opens there is an arc. sides: of a circle
    pub fn grown(&self, by: f64, sides: usize) -> Outline {
        let mut rings = vec![];
        for ring in &self.rings {
            let ways: Vec<V2> = around(ring).map(|(p, q)| { let way = q - p; way * (1.0 / way.length().max(TINY)) }).collect();
            let mut out = vec![];
            for (i, &p) in ring.iter().enumerate() {
                let (before, after) = (ways[(i + ring.len() - 1) % ring.len()], ways[i]);
                let (from, to) = (v2(before.y, -before.x) * by, v2(after.y, -after.x) * by);
                let turn = before.cross(after).atan2(before.dot(after)) * by.signum();
                out.push(p + from);
                if turn < 0.0 { out.push(p) } else {
                    let steps = (turn / TAU * sides as f64 - SHARE).ceil();
                    for k in 1..steps.max(1.0) as usize {
                        let (s, c) = (turn * by.signum() * k as f64 / steps).sin_cos();
                        out.push(p + v2(from.x * c - from.y * s, from.x * s + from.y * c));
                    }
                }
                out.push(p + to);
            }
            rings.push(out.iter().map(|p| p.on_grid()).collect::<Vec<_>>());
        }
        arranged(sides_of(&rings), [], |a, _| a > 0)
    }
    pub fn area(&self) -> f64 { self.rings.iter().map(|ring| area_of(ring)).sum() }
    /// how long all its sides are
    pub fn around(&self) -> f64 { sides_of(&self.rings).map(|(p, q)| (q - p).length()).sum() }
    pub fn is_convex(&self) -> bool { hull_outline(self.corners()).area() - self.area() < SAME * self.around() }
    /// each filled ring with its holes
    pub fn pieces(&self) -> Vec<Outline> {
        let mut out: Vec<Outline> = self.rings.iter().filter(|ring| area_of(ring) > 0.0).map(|ring| Outline { rings: vec![ring.clone()] }).collect();
        for hole in self.rings.iter().filter(|ring| area_of(ring) <= 0.0) {
            let (place, mut best, mut least) = ((hole[0] + hole[1]) * 0.5, 0, f64::INFINITY);
            for (i, one) in out.iter().enumerate() {
                let size = area_of(&one.rings[0]);
                if size < least && goes_around(&one.rings[0], place) { best = i; least = size }
            }
            out[best].rings.push(hole.clone());
        }
        out
    }
}
fn area_of(ring: &[V2]) -> f64 { ring.windows(2).skip(1).map(|two| (two[0] - ring[0]).cross(two[1] - ring[0]) / 2.0).sum() }
fn goes_around(ring: &[V2], p: V2) -> bool { around(ring).filter(|&(a, b)| (a.y > p.y) != (b.y > p.y) && ((b - a).cross(p - a) > 0.0) == (b.y > a.y)).count() % 2 == 1 }

#[cfg(test)]
fn some_outline(seed: &mut u64) -> Outline {
    joined(&(0..12).map(|_| {
        let (at, size, kind) = (v2(next(seed, 41) - 20.0, next(seed, 41) - 20.0), 1.0 + next(seed, 6), next(seed, 3));
        (if kind == 0.0 { rectangle(size, size + 2.0) } else if kind == 1.0 { circle(size, 4) } else { circle(size, 24) }).moved(at)
    }).collect::<Vec<_>>())
}
#[test]
fn random_outlines_alone_and_turned_and_grown_that_touch_and_lie_on_one_line() {
    let mut seed = 1;
    for round in 0..1000 {
        let (mut a, b) = (some_outline(&mut seed), some_outline(&mut seed));
        if round % 3 == 0 { a = a.placed(v2(0.8, 0.6), v2(-0.6, 0.8), v2(0.1, 0.2)) }
        if round % 3 == 1 { a = a.grown(-0.5, 24).grown(0.6, 16) }
        let (cut, both) = (a.minus(&b), a.common(&b).area());
        assert!((a.area() + b.area() - joined(&[a.clone(), b.clone()]).area() - both).abs() < 1e-4);
        assert!((a.area() - cut.area() - both).abs() < 1e-4);
        let all = cut.rings.concat();
        let sum: f64 = triangulated(&cut.rings).iter().map(|t| (all[t[1]] - all[t[0]]).cross(all[t[2]] - all[t[0]]) / 2.0).sum();
        assert!((sum - cut.area()).abs() < 1e-4);
    }
}
// the crossings of these sides were rounded to a place a step further on, where the next ones crossed, and so on without an end
#[test]
fn sides_that_cross_at_flat_angles() {
    let ring = [(82682968.0, 97637010.0), (134814117.0, 87901822.0), (105395555.0, 93395567.0), (110473432.0, 91615394.0)].map(|(x, y)| v2(x / GRID, y / GRID));
    let sides: Vec<_> = around(&ring).collect();
    let (inside, paths) = untangled(&sides);
    let sum: f64 = inside.iter().map(|t| (t[1] - t[0]).cross(t[2] - t[0]) / 2.0).sum();
    let whole: f64 = sides.iter().map(|(a, b)| a.cross(*b) / 2.0).sum();
    assert!((sum - whole).abs() < 1e-4 && paths.len() == 4);
}
