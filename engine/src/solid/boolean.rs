// a + b, a - b and a & b of two solids. every triangle that meets one of the other solid is cut, and of the pieces those stay that
// lie at the right depth in the other solid: outside for +, inside for &. nothing is decided by rounding or in two ways, so what
// comes out is closed because what goes in is
use crate::*;

#[derive(Clone, Copy, PartialEq)]
pub enum How { Add, Cut, Common }

/// where an edge goes through a triangle of the other solid. edge: that of its two sides with the lower number. along: how far on
/// that side, from 0 to 1. deeper: 1 if the side leads into the other solid there, else -1. at: the corner there
#[derive(Clone, Copy)]
pub struct Hit { pub edge: usize, pub along: f64, pub deeper: i64, pub at: usize }
/// the line from corner to corner in which a triangle meets one of the other solid, with the inside of that on the left
#[derive(Clone, Copy)]
pub struct Seam { pub triangle: usize, pub from: usize, pub to: usize }
/// one of the two solids. spots: its corners. touched: triangles with a seam
struct Half<'a> { solid: &'a Solid, boxes: Vec<Box3>, spots: Vec<Spot>, touched: Vec<bool>, hits: Vec<Hit>, seams: Vec<Seam> }
/// the corners of the result
#[derive(Default)]
struct Made { all: Vec<V3>, names: Map<[u64; 3], usize> }

impl Made {
    fn name(&mut self, p: V3) -> usize { let all = &mut self.all; *self.names.entry(p.bits(), || { all.push(p); all.len() - 1 }) }
}

pub fn boolean_of_two(a: &Solid, b: &Solid, how: How) -> Solid {
    // one of them grows or shrinks by a hair, so that faces that lie on each other become one with +, and leave no skin with - and &
    let (mut one, mut two) = (half(a, if how == How::Add { 1.0 } else { -1.0 }, 1), half(b, 0.0, 7));
    let mut made = Made::default();
    for both in meeting(&one.boxes, &two.boxes, |i, k| pierce(&one, &two, i, k)) { both.note(&mut one, &mut two, &mut made) }
    let mut out = Faces::default();
    one.kept(&two, how, true, &mut made, &mut out);
    two.kept(&one, how, false, &mut made, &mut out);
    out.corners = made.all;
    out.solid()
}
impl Mesh {
    /// each corner goes where all triangles around it move out by 1, or as nearly as can be, with some disorder: so no two do quite the same
    pub fn spots(&self, grows: f64, mut seed: u64) -> Vec<Spot> {
        let mut sum = vec![(ZERO, IDENTITY.scaled(1e-4)); if grows == 0.0 { 0 } else { self.corners.len() }];
        if grows != 0.0 { for &t in &self.triangles {
            let across = self.across(t);
            let out = across * (1.0 / across.length().max(TINY));
            for i in t { sum[i] = (sum[i].0 + out, sum[i].1.plus(&Matrix::outer(out, out))) }
        } }
        let mut random = || { seed = seed * 48271 % 2147483647; (seed % 65521) as f64 };
        self.corners.iter().enumerate().map(|(i, &at)| {
            let more = v3(random(), random(), random());
            let way = match sum.get(i) { Some((way, lean)) if *way != ZERO => way.at(&lean.inverse()) * (1048576.0 * grows), _ => ZERO };
            Spot { at, way: (way + more).rounded() * (1.0 / GRID) }
        }).collect()
    }
}
fn half(solid: &Solid, grows: f64, seed: u64) -> Half<'_> {
    Half { solid, boxes: solid.mesh.boxes(), spots: solid.mesh.spots(grows, seed), touched: vec![false; solid.mesh.triangles.len()], hits: vec![], seams: vec![] }
}

/// whether a plane, or a line, has all three on one side
#[inline] fn alike(x: [f64; 3]) -> bool { (x[0] >= 0.0) == (x[1] >= 0.0) && (x[1] >= 0.0) == (x[2] >= 0.0) }
#[inline] fn after(i: usize) -> usize { if i == 2 { 0 } else { i + 1 } }

/// two triangles that meet. from and to: where, each a side of one that goes through the other, and how high that is at both its ends
struct Both { i: usize, k: usize, ends: [End; 2], first: usize }
/// of: whether it is a side of the first one
#[derive(Clone, Copy)]
struct End { of: bool, side: usize, start: f64, end: f64 }

/// a triangle of each: where the sides of one go through the other. that is nowhere or in two places
fn pierce(one: &Half, two: &Half, i: usize, k: usize) -> Option<Both> {
    let (s, t) = (one.solid.mesh.triangles[i], two.solid.mesh.triangles[k]);
    let (a, b) = (s.map(|v| one.solid.mesh.corners[v]), t.map(|v| two.solid.mesh.corners[v]));
    if all_beyond(a, one.solid.mesh.across(s), b) || all_beyond(b, two.solid.mesh.across(t), a) { return None }
    let (p, q) = (s.map(|v| &one.spots[v]), t.map(|v| &two.spots[v]));
    let high = [0, 1, 2].map(|x| above(p[0], p[1], p[2], q[x]));
    if alike(high) { return None }
    let far = [0, 1, 2].map(|x| above(q[0], q[1], q[2], p[x]));
    if alike(far) { return None }
    let left = [0, 1, 2].map(|x| [0, 1, 2].map(|y| above(p[x], p[after(x)], q[y], q[after(y)])));
    let (mut ends, mut first) = ([None; 2], 2);
    for x in 0..3 {
        let y = after(x);
        for (of, side, high, there) in [(true, 3 * i + x, far, left[x]), (false, 3 * k + x, high, [left[0][x], left[1][x], left[2][x]])] {
            if (high[x] >= 0.0) == (high[y] >= 0.0) || !alike(there) { continue }
            let which = (of == (high[x] >= 0.0)) as usize;
            if first == 2 { first = which }
            ends[which] = Some(End { of, side, start: high[x], end: high[y] });
        }
    }
    Some(Both { i, k, ends: [ends[0]?, ends[1]?], first })
}
impl Both {
    fn note(&self, one: &mut Half, two: &mut Half, made: &mut Made) {
        let mut at = [0; 2];
        for which in [self.first, 1 - self.first] { let End { of, side, start, end } = self.ends[which]; at[which] = if of { one.hit(side, start, end, made) } else { two.hit(side, start, end, made) } }
        let [from, to] = at;
        one.seams.push(Seam { triangle: self.i, from, to });
        two.seams.push(Seam { triangle: self.k, from: to, to: from });
        one.touched[self.i] = true;
        two.touched[self.k] = true;
    }
}
/// sorts by a number less than `count`. gives back where those of each number begin, and at the end how many there are
pub fn sort_by_number<T: Copy>(all: &mut Vec<T>, count: usize, number: impl Fn(&T) -> usize) -> Vec<u32> {
    let mut out = vec![0; count + 1];
    for one in &*all { out[number(one) + 1] += 1 }
    for i in 0..count { out[i + 1] += out[i] }
    let (mut place, old) = (out.clone(), all.clone());
    for one in old { let at = &mut place[number(&one)]; all[*at as usize] = one; *at += 1 }
    out
}
/// by edge, and then from its start to its end
pub fn sort_hits(hits: &mut Vec<Hit>, sides: usize) -> Vec<u32> {
    let out = sort_by_number(hits, sides, |one| one.edge);
    for some in hits.chunk_by_mut(|a, b| a.edge == b.edge) { some.sort_by(|a, b| a.along.total_cmp(&b.along)) }
    out
}

impl Half<'_> {
    /// a side goes through a triangle, so high above it at its start and at its end. gives the corner there. both triangles beside the
    /// edge find the same one, and one of them writes it down
    fn hit(&mut self, side: usize, start: f64, end: f64, made: &mut Made) -> usize {
        let edge = side.min(self.solid.twins[side]);
        let along = if edge == side { start / (start - end) } else { end / (end - start) };
        let mesh = &self.solid.mesh;
        let at = made.name((mesh.corners[mesh.start(edge)] + mesh.way(edge) * along).on_grid());
        if edge == side { self.hits.push(Hit { edge, along, deeper: if start >= 0.0 { 1 } else { -1 }, at }) }
        at
    }
    /// what stays of one solid, given how often each part of it is inside the other one
    fn kept(&mut self, other: &Half, how: How, first: bool, made: &mut Made, out: &mut Faces) {
        let Solid { mesh, twins, .. } = self.solid;
        let Mesh { corners, triangles } = mesh;
        let hits = sort_hits(&mut self.hits, twins.len());
        sort_by_number(&mut self.seams, triangles.len(), |one| one.triangle);
        let on_edge = |edge: usize| &self.hits[hits[edge] as usize..hits[edge + 1] as usize];
        let depth = self.depths(other, on_edge);
        let more = if how == How::Common { 1 } else { -1 }; // copies of a face for each time it lies inside
        let base = if how == How::Add || how == How::Cut && first { 1 } else { 0 };
        let mut number = vec![NONE; corners.len()];
        for (i, t) in triangles.iter().enumerate() { if self.touched[i] { for &c in t { if number[c] == NONE { number[c] = made.name(corners[c]) } } } }
        let near = self.near(&number);
        let turned = how == How::Cut && !first;
        let mut place = vec![NONE; triangles.len()]; // of those that stay as they are
        let mut count = out.still.len();
        for i in 0..triangles.len() { if !near[i] && base + more * depth[triangles[i][0]] == if turned { -1 } else { 1 } { place[i] = count; count += 1 } }
        out.still.reserve(count - out.still.len());
        out.beside.reserve(3 * count - out.beside.len());
        let mut seams = self.seams.chunk_by(|a, b| a.triangle == b.triangle);
        for (i, &t) in triangles.iter().enumerate() {
            if !self.touched[i] && base + more * depth[t[0]] == 0 { continue }
            for c in t { if number[c] == NONE { number[c] = made.all.len(); made.all.push(corners[c]) } }
            if place[i] != NONE {
                let new = t.map(|c| number[c]);
                out.still.push(if turned { flip(new) } else { new });
                for k in 0..3 { // sides 0, 1, 2 become 2, 1, 0
                    let twin = twins[3 * i + if turned { 2 - k } else { k }];
                    out.beside.push(if place[twin / 3] == NONE { NONE } else { 3 * place[twin / 3] + if turned { 2 - twin % 3 } else { twin % 3 } });
                }
                continue;
            }
            out.begin(mesh.across(t) * if turned { -1.0 } else { 1.0 }, corners[t[0]], !self.touched[i]);
            for side in 3 * i..3 * i + 3 {
                let edge = side.min(twins[side]);
                let (mut copies, mut last) = (base + more * depth[mesh.start(edge)], number[mesh.start(edge)]);
                let sign = if edge == side { 1 } else { -1 };
                for hit in on_edge(edge) { out.side(last, hit.at, sign * copies); copies += more * hit.deeper; last = hit.at }
                out.side(last, number[mesh.end(edge)], sign * copies);
            }
            if self.touched[i] { for seam in seams.next().unwrap_or_default() { out.side(seam.from, seam.to, more) } }
        }
    }
    /// the triangles around all corners that a cut one has, and whole flats of them: only there corners can be needed no more
    fn near(&self, number: &[usize]) -> Vec<bool> {
        let (m, twins) = (&self.solid.mesh, &self.solid.twins);
        let mut out: Vec<bool> = m.triangles.iter().map(|t| t.iter().any(|&v| number[v] != NONE)).collect();
        let mut todo: Vec<usize> = (0..out.len()).filter(|&i| out[i]).collect();
        while let Some(i) = todo.pop() {
            let (across, on) = (m.across(m.triangles[i]), m.corners[m.triangles[i][0]]);
            for side in 3 * i..3 * i + 3 {
                let twin = twins[side];
                if !out[twin / 3] && (m.corners[m.tip(twin)] - on).dot(across).abs() <= THIN * across.length() { out[twin / 3] = true; todo.push(twin / 3) }
            }
        }
        out
    }
    /// for each corner how often it lies inside the other solid. from corner to corner that only changes where an edge has hits. so one
    /// corner of all that hang together is enough, and where none reaches out of the box of the other, a line down from there tells
    fn depths<'b>(&'b self, other: &Half, on_edge: impl Fn(usize) -> &'b [Hit]) -> Vec<i64> {
        let (outside, all) = (self.spots.len(), &other.solid.around);
        let mut deep = Depths { up: (0..=outside).map(|i| (if i == outside || all.contains(self.spots[i].at) { i } else { outside }, 0)).collect() };
        for (edge, &twin) in self.solid.twins.iter().enumerate() {
            if edge <= twin { deep.join(self.solid.mesh.start(edge), self.solid.mesh.end(edge), on_edge(edge).iter().map(|hit| hit.deeper).sum()); }
        }
        let from: Vec<usize> = (0..outside).filter(|&i| deep.up[i].0 == i).collect();
        if !from.is_empty() {
            let sums = depths_of(&from.iter().map(|&i| self.spots[i]).collect::<Vec<_>>(), &other.solid.mesh.triangles, &other.spots, &other.boxes);
            for (i, sum) in from.into_iter().zip(sums) { deep.up[i] = (outside, sum) }
        }
        (0..outside).map(|i| deep.find(i).1).collect()
    }
}
/// how often each of some places lies inside a solid with these triangles
pub fn depths_of(places: &[Spot], triangles: &[Triangle], spots: &[Spot], boxes: &[Box3]) -> Vec<i64> {
    let low = on_grid(boxes.iter().fold(0.0, |low, one| less(low, one.low.z - 1.0)));
    let ends: Vec<Spot> = places.iter().map(|p| Spot { at: v3(p.at.x, p.at.y, low), way: p.way }).collect();
    let lines: Vec<Box3> = places.iter().zip(&ends).map(|(a, b)| EMPTY.with(a.at).with(b.at)).collect();
    let mut sums = vec![0; places.len()];
    for (i, more) in meeting(&lines, boxes, |i, k| Some((i, deeper(&places[i], &ends[i], triangles[k].map(|v| &spots[v])))).filter(|one| one.1 != 0)) { sums[i] -= more }
    sums
}
/// whether the line from a to b goes into a solid through this triangle: 1, or out of it: -1
pub fn deeper(a: &Spot, b: &Spot, t: [&Spot; 3]) -> i64 {
    let high = above(t[0], t[1], t[2], a) >= 0.0;
    if high == (above(t[0], t[1], t[2], b) >= 0.0) { return 0 }
    let left = above(a, b, t[0], t[1]) >= 0.0;
    if left != (above(a, b, t[1], t[2]) >= 0.0) || left != (above(a, b, t[2], t[0]) >= 0.0) { return 0 }
    if high { 1 } else { -1 }
}
/// corners that hang together: for each another one, and how much deeper it is itself
pub struct Depths { pub up: Vec<(usize, i64)> }
impl Depths {
    #[inline] pub fn find(&mut self, of: usize) -> (usize, i64) {
        let (mut at, mut deep) = (of, 0);
        while self.up[at].0 != at {
            let (next, more) = self.up[at];
            let (beyond, rest) = self.up[next];
            self.up[at] = (beyond, more + rest);
            deep += more + rest;
            at = beyond;
        }
        (at, deep)
    }
    /// b is this much deeper than a. false if that is known to be wrong
    pub fn join(&mut self, a: usize, b: usize, more: i64) -> bool {
        let ((one, deep), (two, deeper)) = (self.find(a), self.find(b));
        if one < two { self.up[one] = (two, deeper - more - deep) } else if two < one { self.up[two] = (one, deep + more - deeper) }
        one != two || deeper - deep == more
    }
}
