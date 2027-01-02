// what triangles, edges and corners pass when they are pushed out
use crate::*;

/// closed bodies side by side. a wall between two of them is there twice, once each way round, with exactly the same corners
pub struct Cells {
    pub corners: Vec<V3>,
    pub walls: Vec<Triangle>,
    pub first: Vec<usize>, // the first wall of each cell, and at the end how many walls there are
    pub outer: Vec<usize>, // of each cell, how many of its walls are at the outside of all. these come first
    pub solid: Vec<Triangle>, // that all this is around, and the prism of each of its triangles is the cell with the same number
    pub home: Vec<usize>, // of each corner, the one of the solid that it comes from
    pub at: Vec<Side>, // of each cell: the ends of the edge of the solid that it is at, or twice the same corner
    pub sectors: Vec<Triangle>, // where wedges end. the first one is the corner of the solid
}
pub const COLLAPSED: f64 = 1e-5; // mm: corners that come so close, of the same triangle, become one. a round edge that is pushed back does that

/// what is known about an arc: how far it bends, summed up over the edges that share it, how many these are, and the way of one, with the
/// group on its left, and where the triangles on both sides want to go. cap: of the flat that opens into it, if there is one
#[derive(Clone, Copy)]
struct Bow { bend: f64, edges: f64, along: V3, first: usize, left: V3, right: V3, cap: V3 }
fn ordered(a: usize, b: usize) -> Side { (a.min(b), a.max(b)) }
impl Bow {
    /// so far out a corner goes, at some angle from the start of its arc. all of the arc is 1 out from its edges. where one ends at a flat, or
    /// alone, it stays in that flat, or goes along the edge as evenly as it can
    fn at(&self, from: V3, to: V3, t: f64, wider: f64) -> V3 {
        let (bend, along) = (self.bend / self.edges, self.along);
        if bend.sin() < 0.1 { // next to nothing, or half a turn: there only the edge knows on which side
            return (if bend < 1.0 { on_arc(from, to, t / bend) } else { from * t.cos() + along.cross(from) * t.sin() }) * wider;
        }
        let (a, b) = (wider * (bend - t).sin() / bend.sin(), wider * t.sin() / bend.sin());
        if self.edges > 1.0 { return from * a + to * b }
        let (one, two) = (from.dot(along), to.dot(along));
        let (mut p, mut q) = (from - along * one, to - along * two);
        // where these lie further apart there is a flat part first
        if p.cross(q).length().atan2(p.dot(q)) > bend + 0.2 { p = self.left - along * self.left.dot(along); q = self.right - along * self.right.dot(along) }
        let (way, slope) = (p * a + q * b, self.cap.dot(along));
        way + along * if slope.abs() > 0.1 { (1.0 - self.cap.dot(way)) / slope } else { one + (two - one) * t / bend }
    }
}
/// makes arcs. those made already are known by their ends, either way round
struct Arcs<'a> { p: &'a Pushed, over: Vec<usize>, bows: Map<Side, Bow>, known: Map<Side, Vec<usize>>, by: f64, count: f64 }

impl Surface {
    pub fn cells(&self, p: &Pushed, by: f64, count: usize, fold: f64) -> Cells {
        let (s, base, sign) = (self, self.mesh.corners.len(), by.signum());
        let mut out = Cells::around(&s.mesh);
        out.corners.resize(base + p.push.len(), ZERO);
        out.home.resize(base + p.push.len(), 0);
        let mut bows: Map<Side, Bow> = Map::default();
        for side in 0..p.start.len() {
            for (v, group) in [(s.start(side), p.start[side]), (s.end(side), p.end[side])] {
                out.corners[base + group] = (s.mesh.corners[v] + p.push[group] * by).on_grid();
                out.home[base + group] = v;
            }
            let (one, two, bend) = (p.start[side], s.beyond(p, side), s.bend[side] * sign);
            if one == two || bend <= 0.0 { continue }
            let bow = bows.entry(ordered(one, two), || Bow { bend: 0.0, edges: 0.0, along: ZERO, first: NONE, left: ZERO, right: ZERO, cap: ZERO });
            *bow = Bow { bend: bow.bend + bend, edges: bow.edges + 1.0, along: s.along[side], first: one, left: s.goal[side], right: s.goal[next_side(s.twin[side])], cap: ZERO };
        }
        let mut same = p.joined.clone();
        for side in 0..p.start.len() {
            let (one, two) = (p.end[before(side)], p.start[side]);
            if one != two && let Some(bow) = bows.get_mut(&ordered(one, two)) { bow.cap = s.normals[side / 3] }
            let way = out.corners[base + p.end[side]] - out.corners[base + p.start[side]];
            if way.length() < if way.dot(s.along[side]) < 0.0 { fold } else { fold.min(COLLAPSED) } { same.push((p.start[side], p.end[side])) }
        }
        let over = groups(p.push.len(), same).iter().map(|name| base + name).collect();
        let mut arcs = Arcs { p, over, bows, known: Map::default(), by, count: count as f64 };
        for (i, &t) in s.mesh.triangles.iter().enumerate() {
            let sides = [3 * i, 3 * i + 1, 3 * i + 2];
            if sides.iter().all(|&side| p.start[side] == p.end[before(side)]) { out.prism(t, sides.map(|side| arcs.over[p.start[side]])); continue }
            let mut ring = vec![]; // a corner of the triangle, and one above it
            for side in sides { let v = s.start(side); ring.extend(out.arc(&mut arcs, v, p.end[before(side)], p.start[side]).into_iter().map(|at| (v, at))) }
            out.opened(t, s.normals[i], &ring);
        }
        // wedges, one for each edge that opens a gap at one of its ends at least. those in a row share their arcs
        for side in 0..p.start.len() {
            let (v, u, back) = (s.start(side), s.end(side), s.twin[side]);
            if v > u || (s.bend[side] * sign).max(s.bend[back] * sign) <= 0.0 { continue }
            let near = out.arc(&mut arcs, v, p.start[side], s.beyond(p, side));
            let far = out.arc(&mut arcs, u, p.end[side], p.start[back]);
            if near.len() > 1 || far.len() > 1 { out.wedge(v, u, &near, &far) }
        }
        out
    }
}
fn at_step(i: usize, pieces: usize, corners: usize) -> usize { (i * (corners - 1) * 2 + pieces) / (2 * pieces) }

impl Cells {
    /// none yet
    pub fn around(m: &Mesh) -> Cells {
        let base = m.corners.len();
        Cells { corners: m.corners.clone(), walls: vec![], first: vec![0], outer: vec![], solid: m.triangles.clone(), home: (0..base).collect(), at: vec![], sectors: vec![] }
    }
    /// a new corner, this way from one of the solid
    pub fn corner(&mut self, from: usize, way: V3) -> usize {
        self.corners.push((self.corners[from] + way).on_grid());
        self.home.push(from);
        self.corners.len() - 1
    }
    /// a cell is there as soon as its walls are
    fn done(&mut self, outer: usize, v: usize, u: usize) { self.outer.push(outer - self.first[self.first.len() - 1]); self.first.push(self.walls.len()); self.at.push((v, u)) }
    pub fn walls_of(&self, cell: usize) -> &[Triangle] { &self.walls[self.first[cell]..self.first[cell + 1]] }
    /// between a triangle and where its corners go
    pub fn prism(&mut self, [a, b, c]: Triangle, [over_a, over_b, over_c]: Triangle) {
        self.wall(over_a, over_b, over_c);
        let outer = self.walls.len();
        self.wall(a, c, b);
        self.upright(a, b, over_b, over_a);
        self.upright(b, c, over_c, over_b);
        self.upright(c, a, over_a, over_c);
        self.done(outer, a, b);
    }
    /// the same where corners of the triangle open into arcs. ring: corners of the triangle, and for each one where it goes
    fn opened(&mut self, [a, b, c]: Triangle, up: V3, ring: &[Side]) {
        let rows = frame(up);
        let seen = ring.iter().map(|one| v2(self.corners[one.1].dot(rows.x), self.corners[one.1].dot(rows.y))).collect();
        for t in triangulated(&[seen]) { self.wall(ring[t[0]].1, ring[t[1]].1, ring[t[2]].1) }
        let outer = self.walls.len();
        self.wall(a, c, b);
        for ((a, over_a), (b, over_b)) in around(ring) {
            self.upright(a, b, over_b, over_a);
            if a == b && over_a != over_b { self.sectors.push([a, over_b, over_a]) }
        }
        self.done(outer, a, b);
    }
    /// between an edge from v to u and the ways of its ends: a cell for each step, as one for all of them could have dents
    pub fn wedge(&mut self, v: usize, u: usize, near: &[usize], far: &[usize]) {
        let pieces = near.len().max(far.len()) - 1;
        for i in 0..pieces {
            let [(n, f), (m, g)] = [i, i + 1].map(|i| (near[at_step(i, pieces, near.len())], far[at_step(i, pieces, far.len())]));
            self.wall(n, g, f);
            self.wall(n, m, g);
            let outer = self.walls.len();
            self.wall(m, n, v);
            self.wall(f, g, u);
            if u < v && m == n || v < u && f == g { // both of its long walls start with the same triangle: there is nothing between
                self.wall(u.min(v), n, f);
                self.wall(u.min(v), g, m);
            } else { self.upright(u, v, n, f); self.upright(v, u, g, m) }
            self.done(outer, v, u);
            if m != n { self.sectors.push([v, m, n]) }
            if f != g { self.sectors.push([u, f, g]) }
        }
    }
    #[inline] pub fn wall(&mut self, x: usize, y: usize, z: usize) { if x != y && y != z && z != x { self.walls.push([x, y, z]) } }
    /// from an edge of the solid to where it goes. cut in two the same way from both sides
    fn upright(&mut self, a: usize, b: usize, over_b: usize, over_a: usize) {
        if a < b { self.wall(a, b, over_b); self.wall(a, over_b, over_a) } else { self.wall(a, b, over_a); self.wall(b, over_b, over_a) }
    }
    /// the piece of another solid at a corner v of this one
    pub fn tip(&mut self, v: usize, [x, y, z]: Triangle) {
        self.wall(x, y, z);
        let outer = self.walls.len();
        for (m, n) in [(y, x), (z, y), (x, z)] { self.wall(v, m, n); if m != n && m != v && n != v { self.sectors.push([v, m, n]) } }
        self.done(outer, v, v);
    }
    /// the corners of an arc around a corner of the solid, from one group to another. pushed out they are on the circle, and pushed in its
    /// sides are: so nothing is closer than that, and pushed back out all of it comes to the corner again
    fn arc(&mut self, arcs: &mut Arcs, corner: usize, from: usize, to: usize) -> Vec<usize> {
        let (start, end) = (arcs.over[from], arcs.over[to]);
        if start == end { return vec![start] }
        if let Some(known) = arcs.known.get(&(start, end)) { return known.clone() }
        let Some(&(mut bow)) = arcs.bows.get(&ordered(from, to)) else { return vec![start, end] };
        if bow.first != from { bow = Bow { along: -bow.along, left: bow.right, right: bow.left, ..bow } }
        let bend = bow.bend / bow.edges;
        let pieces = (bend * arcs.count / TAU - SHARE).ceil().max(1.0);
        let (first, shift, wider) = if arcs.by > 0.0 { (1, 0.0, 1.0) } else { (0, 0.5, 1.0 / (bend / pieces / 2.0).cos()) };
        let mut out = vec![start];
        for i in first..pieces as usize {
            let way = bow.at(arcs.p.push[from], arcs.p.push[to], bend * (i as f64 + shift) / pieces, wider);
            out.push(self.corner(corner, way * arcs.by));
        }
        out.push(end);
        arcs.known.insert((start, end), out.clone());
        arcs.known.insert((end, start), out.iter().rev().copied().collect());
        out
    }

    /// where wedges end, but nothing goes on. two that lie on each other leave no gap
    pub fn gaps(&self) -> Vec<Triangle> {
        let mut count = Map::default();
        for &t in &self.sectors { *count.entry(t, || 0) += 1; *count.entry(flip(t), || 0) -= 1 }
        count.iter().filter(|one| *one.1 > 0).map(|one| *one.0).collect()
    }
    /// a piece of a ball for each corner where wedges end and leave a gap. mostly their ends go once around it, and then it is a cell with
    /// just that border. for the others it is a body of its own that covers the gap
    pub fn balls(&mut self, s: &Surface, by: f64, off: f64) {
        let mut ends: Map<usize, Vec<Side>> = Map::default();
        for [v, m, n] in self.gaps() { let mut some = ends.remove(&v).unwrap_or_default(); some.push((m, n)); ends.insert(v, some); }
        let step = one_piece(by.abs(), off);
        let mut odd: Map<usize, Vec<V3>> = Map::default(); // and the ways of all their edges
        for (&v, some) in ends.iter() { if self.round_off(v, some, by, step).is_none() { odd.insert(v, vec![]); } }
        if odd.is_empty() { return }
        for side in 0..s.twin.len() { if let Some(mut ways) = odd.remove(&s.start(side)) { ways.push(s.along[side]); odd.insert(s.start(side), ways); } }
        let count = sides(by.abs(), off / 2.0);
        let ball = sphere(1.0, count).mesh.corners;
        let slack = TAU / count as f64; // one step of the ball
        for (&v, ways) in odd.iter() { // the hull of their arcs, and of all corners of the ball that are about as near to this corner as to anything beside it
            let mut known = vec![v];
            for &(m, n) in ends.get(&v).into_iter().flatten() { known.extend([m, n]) }
            let mut some: Vec<V3> = known.iter().map(|&i| self.corners[i]).collect();
            some.extend(ball.iter().filter(|&&o| ways.iter().all(|way| way.dot(o) < slack)).map(|&o| self.corners[v] + o * by.abs()));
            let Solid { mesh: hull, .. } = hull_of(some);
            let name: Vec<usize> = hull.corners.iter().map(|&p| known.iter().copied().find(|&i| self.corners[i] == p).unwrap_or_else(|| self.corner(v, p - self.corners[v]))).collect();
            for t in hull.triangles { let [a, b, c] = (if by > 0.0 { t } else { flip(t) }).map(|i| name[i]); self.wall(a, b, c) }
            self.done(self.walls.len(), v, v);
        }
    }
    /// none if these arcs don't go around a corner once, all in one half of the ball
    fn round_off(&mut self, v: usize, arcs: &[Side], by: f64, step: f64) -> Option<()> {
        let next = |last: usize| arcs.iter().find(|arc| arc.0 == last).map(|arc| arc.1);
        let mut ring = vec![arcs[0].0];
        for _ in 1..arcs.len() { ring.push(next(ring[ring.len() - 1])?) }
        if next(ring[ring.len() - 1])? != ring[0] || arcs.len() < 3 { return None }
        let (place, few_in_all) = (self.corners[v], ring.len());
        let ways: Vec<V3> = ring.iter().map(|&at| self.corners[at] - place).collect();
        let middle = around(&ways).fold(ZERO, |sum, (one, two)| sum + one.cross(two)).unit() * by.signum();
        let (mut widest, mut far): (f64, f64) = (0.0, 0.0);
        for (one, two) in around(&ways) {
            if !(middle.dot(one) > 0.1 * by.abs() && middle.dot(one.cross(two)) * by.signum() > 0.0) { return None } // or there is no middle
            widest = widest.max(one.cross(middle).length().atan2(one.dot(middle)));
            far += one.length() / few_in_all as f64;
        }
        // rings around the middle, each with a share of the corners of the border. all: the border, and then these
        let count = (widest / step).ceil() as usize;
        let (mut all, mut piece) = (ring.clone(), Mesh::default());
        let mut before = vec![all.len()];
        all.push(self.corner(v, middle * far));
        for k in 1..=count {
            let few = if k == count { few_in_all } else { ((few_in_all * k + count - 1) / count).max(3) };
            let now: Vec<usize> = if k == count { (0..few).collect() } else { (all.len()..all.len() + few).collect() };
            if k < count { for i in 0..few { all.push(self.corner(v, on_arc(middle, ways[i * few_in_all / few].unit(), k as f64 / count as f64) * far)) } }
            let (mut i, mut j, n) = (0, 0, before.len());
            while j < few || i < n && n > 1 {
                if n == 1 || j < few && (j + 1) * n <= (i + 1) * few { piece.triangles.push([before[i % n], now[j], now[(j + 1) % few]]); j += 1 }
                else { piece.triangles.push([before[i], now[j % few], before[(i + 1) % n]]); i += 1 }
            }
            before = now;
        }
        piece.corners = all.iter().map(|&i| self.corners[i]).collect();
        if count > 1 { piece.rounder(by.signum()) }
        for t in piece.triangles { self.wall(all[t[0]], all[t[1]], all[t[2]]) }
        let outer = self.walls.len();
        for (n, m) in around(&ring) { self.wall(v, m, n); self.sectors.push([v, m, n]) }
        self.done(outer, v, v);
        Some(())
    }
}
