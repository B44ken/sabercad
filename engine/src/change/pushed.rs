// where each corner goes when all triangles around it move out by the radius of a ball, or in
use crate::*;

const ROUND: f64 = 0.44; // an edge that bends less can be one between two sides of a circle: these have at least 16

/// Exact: every triangle moves by just that. Inside: a corner moves in no further than it has to, so that the ball fits there. Back: all
/// goes back to where it came from
#[derive(Clone, Copy, PartialEq)]
pub enum Aim { Exact, Inside, Back }

/// around a corner are one or more groups of triangles. each group takes the corner to a place of its own. a triangle can be in two
/// of them, one for each of its sides: then its corner opens into an arc
pub struct Pushed {
    pub start: Vec<usize>, // the group of each side at its start
    pub end: Vec<usize>, // and at its end
    pub push: Vec<V3>, // of each group: from the corner to its new place, if the ball has radius 1
    pub right: bool, // whether all go where they should
    first: Vec<usize>, // of each corner a side that starts there
    pub joined: Vec<(usize, usize)>, // groups that all but meet, at the middle of something round
    open: Vec<bool>, // of each side: whether a new group begins there, on the way around its start
    split: Vec<bool>, // or in its triangle
}
/// what holds for all corners. off: how much a place may be off, for a ball of radius 1. step: an edge that opens less needs no arc
#[derive(Clone, Copy)]
struct Push { by: f64, off: f64, step: f64, aim: Aim }
fn push(by: f64, off: f64, aim: Aim) -> Push {
    let step = 2.0 * (1.0 / (1.0 + off / by.abs())).acos();
    Push { by, off: off / by.abs(), step: if aim == Aim::Exact { step } else { step.max(ROUND) }, aim }
}

impl Surface {
    /// the group on the other side of the edge, at the start of this side
    #[inline] pub fn beyond(&self, p: &Pushed, side: usize) -> usize { p.end[self.twin[side]] }

    pub fn pushed(&self, by: f64, off: f64, aim: Aim) -> Pushed {
        let (sides, sign, how) = (self.twin.len(), by.signum(), push(by, off, aim));
        let mut first = vec![NONE; self.mesh.corners.len()];
        for side in (0..sides).rev() { first[self.start(side)] = side }
        let mut p = Pushed {
            start: vec![0; sides], end: vec![0; sides], push: vec![], right: true, joined: vec![], open: self.bend.iter().map(|bend| bend * sign >= how.step).collect(), split: vec![false; sides], first,
        };
        let mut short = vec![false; self.mesh.corners.len()];
        let mut ring = vec![];
        if aim != Aim::Back { // where it is so round that all comes together sooner, it goes no further: from there on others are closer
            let out: Vec<V3> = p.first.iter().map(|&at| if at == NONE { ZERO } else { self.around(at, &mut ring); self.sum(&ring, &self.angles(&ring)).unit() }).collect();
            for v in 0..short.len() {
                if p.first[v] == NONE { continue }
                self.around(p.first[v], &mut ring);
                let Some(far) = self.comes_together(&ring, &out, by) else { continue };
                short[v] = true;
                for &side in &ring { p.start[side] = p.push.len(); p.end[before(side)] = p.push.len() }
                p.push.push(out[v] * (far / by.abs()));
            }
            for side in 0..sides { if short[self.start(side)] && short[self.end(side)] {
                let (way, more) = (self.way(side), (p.push[p.end[side]] - p.push[p.start[side]]) * by);
                if (way + more).dot(way) < 0.3 * way.dot(way) { p.joined.push((p.start[side], p.end[side])) }
            } }
        }
        for v in 0..short.len() { if p.first[v] != NONE && !short[v] { p.settle(self, p.first[v], how) } }
        if aim != Aim::Exact { return p }
        // where triangles turn over all around them has to go further apart. on the way in a fold mostly lies inside of others
        let mut todo: Vec<usize> = (0..self.mesh.triangles.len()).collect();
        while !todo.is_empty() {
            let mut again = Set::default();
            for &i in &todo { if self.turns_over(&p, i, by, if by > 0.0 { 0.5 * off } else { 5.0 * off }) {
                let corners = self.mesh.triangles[i].map(|v| p.first[v]);
                let sharp = corners.map(|at| { self.around(at, &mut ring); ring.iter().any(|&side| p.can_open(self, side, how.step)) });
                for k in 0..3 { if sharp[k] == sharp.contains(&true) && !short[self.start(corners[k])] { again.insert(corners[k], ()); } }
            } }
            todo.clear();
            for &at in again.keys() {
                self.around(at, &mut ring);
                if p.take_apart(self, &ring, how) { p.settle(self, at, how); todo.extend(ring.iter().map(|side| side / 3)) }
            }
        }
        p
    }
    /// all sides that start where this one does, one after the other
    fn around(&self, side: usize, out: &mut Vec<usize>) {
        out.clear();
        let mut at = side;
        loop { out.push(at); at = self.twin[before(at)]; if at == side { break } }
    }
    /// how far from a corner on a round part its neighbors on two sides across from each other come to where it goes, if the ball is larger
    fn comes_together(&self, ring: &[usize], out: &[V3], by: f64) -> Option<f64> {
        if ring.iter().any(|&side| self.bend[side].abs() >= ROUND) { return None }
        let mut near: Vec<(V3, f64)> = vec![]; // which way those are, and how far
        for &side in ring {
            let way = self.way(side);
            let closer = (out[self.start(side)] - out[self.end(side)]).dot(way) * by;
            if way.dot(way) < closer && way.length() > THIN { near.push((way.unit(), way.dot(way) / closer * by.abs())) }
        }
        let mut least = by.abs();
        for &(one, far) in &near { for &(two, more) in &near { if one.dot(two) < -0.5 { least = least.min(far.max(more)) } } }
        (least < by.abs()).then_some(least)
    }
    /// the triangle at the start of an edge that opens, that the middle of its arc goes into. a side of it starts there too
    fn facing(&self, ring: &[usize], side: usize, sign: f64) -> Option<usize> {
        let along = self.along[side];
        let way = (self.normals[side / 3] + self.normals[self.twin[side] / 3]) * sign;
        let first = ring.iter().position(|&at| at == side)?;
        (1..ring.len()).map(|i| ring[(first + i) % ring.len()]).find(|&at| {
            let (up, from, to) = (self.normals[at / 3], self.way(at), -self.way(before(at)));
            if up.dot(along).abs() <= 0.1 { return false }
            let flat = way - along * (way.dot(up) / along.dot(up));
            from.cross(flat).dot(up) >= 0.0 && flat.cross(to).dot(up) >= 0.0 && from.cross(to).dot(up) > 0.0
        })
    }
    /// of triangles, given as sides, at their starts. one of none still counts a little
    fn angles(&self, some: &[usize]) -> Vec<f64> {
        some.iter().map(|&side| { let (one, two) = (self.way(side), self.way(before(side))); one.cross(two).length().atan2(-one.dot(two)) + 1e-6 }).collect()
    }
    /// where these go, each as much as its angle
    fn sum(&self, some: &[usize], angles: &[f64]) -> V3 { some.iter().zip(angles).fold(ZERO, |sum, (&side, &angle)| sum + self.goal[side] * angle) }
    /// where a group goes. some: its triangles, as sides that start here. bends: between them. whole: whether these are all around
    fn push_of(&self, some: &[usize], bends: &[f64], whole: bool, how: Push) -> V3 {
        let angles = self.angles(some);
        let sum = self.sum(some, &angles);
        let middle = sum * (1.0 / sum.length().max(SHARE));
        if how.aim == Aim::Exact || how.aim == Aim::Inside && !bends.iter().any(|bend| bend.abs() >= how.step) { return self.solved(some, &angles, middle, 0.01) }
        if how.aim == Aim::Inside {
            // 1 or more along each normal, but no further than that takes (Hildreth)
            let (mut out, mut much) = (ZERO, vec![0.0; some.len()]);
            for _ in 0..40 {
                let mut most: f64 = 0.0;
                for (side, much) in some.iter().zip(&mut much) {
                    let n = self.normals[side / 3];
                    let more = (1.0 - n.dot(out)).max(-*much);
                    *much += more;
                    out = out + n * more;
                    most = most.max(more.abs());
                }
                if most < 1e-4 { break }
            }
            return out;
        }
        // back to the corner it came from if all goes there, or if that is about where it goes. else to the middle between all that differ
        let corner = self.start(some[0]);
        let home = self.home[corner].map(|place| (place - self.mesh.corners[corner]) * (1.0 / how.by));
        if let Some(home) = home && whole { return home }
        for &side in some { if let Root::Edge(_) = self.root[side / 3] && self.is_right(some, bends, self.goal[side], how) { return self.goal[side] } }
        let mut goals: Vec<V3> = vec![];
        for &side in some { if !goals.iter().any(|&goal| (goal - self.goal[side]).length() < 1e-5) { goals.push(self.goal[side]) } }
        let mut middle = goals.iter().fold(ZERO, |sum, &goal| sum + goal).unit();
        middle = middle * goals.iter().fold(0.0, |far, goal| far + goal.dot(*goal) / goal.dot(middle).max(0.1) / goals.len() as f64);
        if let [a, b] = goals[..] { // where both planes meet
            let (one, two, both) = (a.dot(a), b.dot(b), a.dot(b));
            let part = 1.0 / (one * two - both * both).max(TINY);
            let place = a * (two * (one - both) * part) + b * (one * (two - both) * part);
            if (place - middle).length() < 0.1 { middle = place }
        }
        let out = self.solved(some, &angles, middle, 0.1);
        home.filter(|&home| (home - out).length() < how.off).unwrap_or(out)
    }
    /// 1 along each normal, or as nearly as it can: least squares. soft: keeps it from going far sideways for next to nothing
    fn solved(&self, some: &[usize], angles: &[f64], first: V3, soft: f64) -> V3 {
        let (mut out, mut lean) = (first, IDENTITY.scaled(soft));
        for (side, &much) in some.iter().zip(angles) {
            let root = &self.root[side / 3];
            lean = lean.plus(&Matrix { x: root.away(v3(much, 0.0, 0.0)), y: root.away(v3(0.0, much, 0.0)), z: root.away(v3(0.0, 0.0, much)) });
        }
        lean = lean.inverse();
        for _ in 0..8 {
            let miss = some.iter().zip(angles).fold(ZERO, |miss, (&side, &much)| miss + self.root[side / 3].away(self.goal[side] - out) * much);
            out = out + miss.at(&lean);
        }
        out
    }
    /// whether a group goes where it should, but for as much as it may be off
    fn is_right(&self, some: &[usize], bends: &[f64], push: V3, how: Push) -> bool {
        if how.aim == Aim::Inside && !bends.iter().any(|bend| bend.abs() >= how.step) { return true }
        if some.iter().any(|&side| self.root[side / 3].away(push - self.goal[side]).length() > 2.0 * how.off) { return false }
        let hollow = bends.iter().any(|bend| bend * how.by < 0.0); // with an edge that closes
        how.aim != Aim::Exact || push.length() - 1.0 <= if hollow { 3.0 } else { 1.5 * how.off } // where walls all but touch they meet far away
    }
    /// the same for both groups beside an edge that is open
    fn arc_is_right(&self, p: &Pushed, side: usize, how: Push) -> bool {
        let (one, two, along, bend) = (p.push[p.start[side]], p.push[self.beyond(p, side)], self.along[side], self.bend[side] * how.by.signum());
        // over an edge that closes the walls on both sides have to go through each other, or a gap is left
        if bend <= 0.0 { return how.by.signum() * one.cross(two).dot(along) <= SHARE }
        // the middle of an arc is as far from its edge as both its ends
        let middle = (one + two) * (0.5 / (bend / 2.0).cos().max(0.1));
        (middle.cross(along).length() - 1.0).abs() <= 2.0 * how.off
    }
    /// one that comes together to a line is all right, and so is a fold no larger than this
    fn turns_over(&self, p: &Pushed, i: usize, by: f64, fold: f64) -> bool {
        [false, true].iter().any(|&ends| {
            let [a, b, c] = [0, 1, 2].map(|k| self.mesh.corners[self.mesh.triangles[i][k]] + p.push[if ends { p.end[before(3 * i + k)] } else { p.start[3 * i + k] }] * by);
            let (one, two) = (b - a, c - a);
            one.cross(two).dot(self.normals[i]) < -fold * one.length().max(two.length())
        })
    }
    /// the triangles beside edges that close, but aren't joined: they go through each other
    pub fn unjoined(&self, p: &Pushed, sign: f64) -> Vec<usize> {
        (0..self.twin.len()).filter(|&side| self.bend[side] * sign < 0.0 && (p.start[side] != self.beyond(p, side) || p.end[side] != p.start[self.twin[side]])).map(|side| side / 3).collect()
    }
}
impl Pushed {
    /// takes what is around these corners further apart. false if there is nothing left to do
    pub fn loosen(&mut self, s: &Surface, some: &Set<usize>, by: f64, off: f64, aim: Aim) -> bool {
        let (how, mut more, mut ring) = (push(by, off, aim), false, vec![]);
        for &v in some.keys() {
            s.around(self.first[v], &mut ring);
            if self.take_apart(s, &ring, how) { self.settle(s, self.first[v], how); more = true }
        }
        more
    }
    #[inline] fn can_open(&self, s: &Surface, side: usize, least: f64) -> bool { !self.open[side] && s.bend[side].abs() >= least }
    /// the sharpest edges first, and if there are none all others. false if nothing is left
    fn take_apart(&mut self, s: &Surface, ring: &[usize], how: Push) -> bool {
        let those = |which: &dyn Fn(usize) -> bool| ring.iter().copied().filter(|&side| which(side)).collect::<Vec<_>>();
        let mut some = those(&|side| self.can_open(s, side, how.step));
        if some.is_empty() { some = those(&|side| self.can_open(s, side, SHARE)) }
        if how.aim == Aim::Back { // only edges that stick out
            let most = ring.iter().filter(|&&side| !self.open[side]).fold(SHARE, |most, &side| most.max(s.bend[side]));
            some = those(&|side| !self.open[side] && s.bend[side] >= 0.99 * most);
        }
        for &side in &some { self.open[side] = true }
        !some.is_empty()
    }

    /// finds the groups around the start of a side, and where they go. first all go together, but for those beside an edge that opens a gap.
    /// where a flat goes around such an edge it opens too, in one of its triangles. where that takes some to a wrong place they are taken apart
    fn settle(&mut self, s: &Surface, first: usize, how: Push) {
        let mut ring = vec![];
        s.around(first, &mut ring);
        let at = |h: usize| ring[h / 2 % ring.len()];
        let mut tried = ring.iter().any(|&side| self.split[side]);
        loop {
            // each triangle twice, once for each of its sides here. where do new groups begin?
            let halves = 2 * ring.len();
            let breaks: Vec<usize> = (0..halves).filter(|&h| if h % 2 == 0 { self.open[at(h)] } else { self.split[at(h)] }).collect();
            let mut right = true;
            for k in 0..breaks.len().max(1) {
                let (from, to) = match breaks[..] { [] => (0, halves), _ => (breaks[k], breaks.get(k + 1).copied().unwrap_or(breaks[0] + halves)) };
                let some: Vec<usize> = (from..to).map(at).collect();
                let bends: Vec<f64> = (from..=to).filter(|&h| h % 2 == 0 && !self.open[at(h)]).map(|h| s.bend[at(h)]).collect();
                let push = s.push_of(&some, &bends, breaks.is_empty(), how);
                for (i, &side) in some.iter().enumerate() { if (from + i) % 2 == 0 { self.start[side] = self.push.len() } else { self.end[before(side)] = self.push.len() } }
                self.push.push(push);
                right = right && s.is_right(&some, &bends, push, how);
            }
            let single = breaks.len() == 1; // others closed a gap that has to stay open
            if single && !tried {
                tried = true;
                if let Some(corner) = s.facing(&ring, at(breaks[0]), how.by.signum()) { self.split[corner] = true; continue }
            }
            if right && !single && (how.aim != Aim::Exact || ring.iter().all(|&side| !self.open[side] || s.arc_is_right(self, side, how))) { return }
            if !self.take_apart(s, &ring, how) { self.right = false; return }
        }
    }
}
/// from one way to another in an arc. part: how far, of 1
pub fn on_arc(one: V3, two: V3, part: f64) -> V3 {
    let bend = one.cross(two).length().atan2(one.dot(two));
    let way = one.unit() * ((1.0 - part) * bend).sin() + two.unit() * (part * bend).sin();
    way.unit() * (one.length() * (1.0 - part) + two.length() * part)
}
