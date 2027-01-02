// a solid times a ball, and a solid without all that is close to its outside
use crate::*;
use std::sync::Arc;

const MISTAKES: usize = 20; // places that come out wrong, but could be right if only they were taken apart

/// its surface with as few and as wide triangles as `off` allows
fn plain(solid: &Solid, off: f64) -> Surface { surface_of(solid.clone().fairer(off / 4.0).simplified(off / 4.0).fairer(THIN), off) }

/// by > 0: every point that is not further than that from the solid. by < 0: every point that is deeper inside than that
/// every triangle is pushed out, or in, and what it passes is a prism. an edge that opens a gap gets a wedge with a round back,
/// and a corner a piece of a ball. all these are cells that share their walls, so side by side they are one closed solid
pub fn grown(solid: &Solid, by: f64, coarse: f64) -> Arc<Solid> {
    let off = coarse.min(by.abs()); // more would simplify the shape away
    let s = plain(solid, off);
    let (mut p, count) = (s.pushed(by, off, Aim::Exact), sides(by.abs(), off));
    if let Some((_, all, _)) = s.passed(&mut p, by, off, count, Aim::Exact) { return Arc::new(all.mesh.neat()) }
    let mut cells = s.cells(&p, by, count, COLLAPSED);
    cells.balls(&s, by, off);
    cells.one_by_one(by < 0.0)
}
/// a ball that is stretched is round in a space of its own
pub fn times_ball(solid: &Arc<Solid>, ball: &Ball, off: f64) -> Arc<Solid> {
    let radius = ball.matrix.stretch();
    let shape = ball.matrix.scaled(1.0 / radius);
    grown(&solid.placed(&Placing { turn: shape.inverse(), move_by: ZERO }), radius, off).placed(&Placing { turn: shape, move_by: ball.center })
}
/// shrunk by one radius, and then times a ball that is no larger than that. with one just as large only the places that no ball inside of
/// the solid gets to are gone. on the way back all goes exactly to where it came from, or as far as the ball gets it, and only where it doesn't
/// all go together something new comes out
pub fn opened(solid: &Solid, by: f64, out: f64, coarse: f64) -> Arc<Solid> {
    let off = coarse.min(out);
    let count = sides(out, off);
    let slack = 5.0 * by * (1.0 - (PI / count as f64).cos()); // a round part of straight pieces is no closer to a ball than that
    let s = plain(solid, off);
    // a few large triangles, and corners that go in no further than they have to. mostly the ball fits at all of them
    let mut p = s.pushed(-by, off, Aim::Inside);
    let mut cells = s.cells(&p, -by, count, 0.0);
    cells.balls(&s, -by, off);
    let mut there = cells.skin(&[]);
    if !p.right || !s.unjoined(&p, -1.0).is_empty() || !there.mesh.misplaced(&s, by - slack, f64::INFINITY).is_empty() {
        let mut least = NONE;
        for aim in [Aim::Inside, Aim::Exact] {
            if least == 0 { break }
            if aim == Aim::Exact { p = s.pushed(-by, off, aim) }
            if let Some((which, all, wrong)) = s.passed(&mut p, -by, off, count, aim) && wrong < least { (cells, there, least) = (which, all, wrong) }
        }
        if least == NONE { return grown(&grown(solid, -by, coarse), out, coarse) }
    }
    if there.mesh.triangles.is_empty() { return Arc::default() }
    let back = there.way_back(&cells, &s, by, out, off);
    let q = back.pushed(out, off, Aim::Back);
    let mut round = back.cells(&q, out, count, slack);
    round.balls(&back, out, off);
    Arc::new(round.together(&back.unjoined(&q, 1.0), off))
}
impl Surface {
    /// what is around the solid and all that it passes. where a corner of that is closer than it should be, or further away, all that comes
    /// from the same corner of the solid is taken apart, and it starts again. gives back how many of these are left too
    fn passed(&self, p: &mut Pushed, by: f64, off: f64, count: usize, aim: Aim) -> Option<(Cells, Skin, usize)> {
        let (mut best, mut least) = (None, NONE);
        for _ in 0..6 {
            let mut cells = self.cells(p, by, count, if aim == Aim::Inside { 0.0 } else { COLLAPSED });
            cells.balls(self, by, off);
            let Some(all) = cells.skin(&self.unjoined(p, by.signum())).outermost(by < 0.0, off) else { break };
            let (mut again, mut near) = (Set::default(), vec![false; all.mesh.corners.len()]);
            for v in all.mesh.misplaced(self, 0.9 * by.abs(), 1.1 * by.abs()) { near[v] = true }
            for (t, &cell) in all.mesh.triangles.iter().zip(&all.cell) { for &v in t { if near[v] {
                let (one, two) = cells.at[cell];
                if all.home[v] != NONE { again.insert(all.home[v], ()); } else { again.insert(one, ()); again.insert(two, ()); }
            } } }
            if again.len() >= least { break }
            least = again.len();
            best = Some((cells, all, least));
            if least == 0 || least > MISTAKES || !p.loosen(self, &again, by, off, aim) { break }
        }
        best
    }
}
impl Mesh {
    /// the corners that are closer to a solid than `low`, or further away than `high`
    fn misplaced(&self, s: &Surface, low: f64, high: f64) -> Vec<usize> {
        let mut used = vec![false; self.corners.len()];
        for &i in self.triangles.as_flattened() { used[i] = true }
        let which: Vec<usize> = (0..used.len()).filter(|&i| used[i]).collect();
        let reach = if high.is_finite() { high } else { low };
        let around: Vec<Box3> = which.iter().map(|&i| EMPTY.with(self.corners[i]).wider(reach)).collect();
        let (mut close, mut right) = (vec![false; which.len()], vec![!high.is_finite(); which.len()]);
        for (i, far) in meeting(&around, &s.mesh.boxes(), |i, k| Some((i, self.corners[which[i]].to_triangle(s.mesh.triangles[k].map(|v| s.mesh.corners[v]), reach)?))) { close[i] |= far < low; right[i] |= far <= high }
        which.into_iter().zip(close.iter().zip(right)).filter(|(_, (close, right))| **close || !right).map(|one| one.0).collect()
    }
}
impl V3 {
    /// how far a point is from a triangle, or none if that is more than this
    fn to_triangle(self, [a, b, c]: [V3; 3], most: f64) -> Option<f64> {
        let (up, mut inside, mut out) = ((b - a).cross(c - a), true, 1e300);
        let high = (self - a).dot(up);
        if high * high > 1.001 * most * most * up.dot(up) { return None }
        for (x, y) in [(a, b), (b, c), (c, a)] {
            let (way, to) = (y - x, self - x);
            if up.cross(way).dot(to) >= 0.0 { continue } // only sides that it is beyond can be nearest
            inside = false;
            let from = to - way * (to.dot(way) / way.dot(way)).clamp(0.0, 1.0);
            out = less(out, from.dot(from));
        }
        Some(if inside { high.abs() / up.length().max(TINY) } else { out.sqrt() }).filter(|&far| far <= most)
    }
}
