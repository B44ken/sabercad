// what is inside of a closed mesh that goes through itself in a few places
use crate::*;
use std::cmp::Ordering::*;

const WIDTH: f64 = 5e-3; // mm: gaps from rounding are not wider. lines that cross at flat angles meet somewhere along this much

/// corners: those of the mesh, and then all where edges go through triangles. hits: where they do, and lines: in which a triangle meets
/// another one, on its left it is once more inside. names: of the new corners, by edge and triangle
struct Tangle<'a> { m: Mesh, twins: &'a [usize], spots: Vec<Spot>, hits: Vec<Hit>, lines: Vec<Seam>, names: Map<Side, usize> }
/// what goes around: the mesh, of which triangle each of its triangles is a part, and which corner each corner was
pub struct Around { pub mesh: Mesh, pub from: Vec<usize>, pub old: Vec<usize> }

impl Mesh {
    /// all places that the mesh goes around once or more, as a mesh that goes through itself nowhere. or none, where rounding makes that a
    /// matter of opinion. every triangle is cut along the lines in which others meet it, and what is not outside goes. grows: 1 if what
    /// touches is to become one, else -1
    pub fn outermost(&self, twins: &[usize], grows: f64, seed: u64) -> Option<Around> {
        let (boxes, own) = (self.boxes(), self.corners.len());
        let mut t = Tangle { m: self.clone(), twins, spots: self.spots(grows, seed), hits: vec![], lines: vec![], names: Map::default() };
        let across: Vec<V3> = self.triangles.iter().map(|&one| self.across(one)).collect();
        for both in meeting_others(&boxes, |i, k| t.meet(&across, i, k)) { t.note(both)? }
        let sides = twins.len();
        let hits = sort_hits(&mut t.hits, sides);
        let lines = sort_by_number(&mut t.lines, sides / 3, |one| one.triangle);
        let on_edge = |side: usize| {
            let edge = side.min(twins[side]);
            (&t.hits[hits[edge] as usize..hits[edge + 1] as usize], edge == side)
        };
        let in_triangle = |i: usize| &t.lines[lines[i] as usize..lines[i + 1] as usize];
        let m = &t.m;
        let thin: Vec<bool> = (0..sides / 3).map(|i| across[i].length() < THIN * m.way(3 * i).length().max(m.way(3 * i + 1).length()).max(m.way(3 * i + 2).length())).collect();
        let cut: Vec<bool> = (0..sides).map(|side| !in_triangle(side / 3).is_empty() || !on_edge(side).0.is_empty()).collect();
        let is_cut = |i: usize| cut[3 * i] || cut[3 * i + 1] || cut[3 * i + 2];

        // how often each side is inside of all, where it starts. that only changes along lines
        let mut deep = Depths { up: (0..sides).map(|side| (side, 0)).collect() };
        let along: Vec<i64> = (0..sides).map(|side| { let (some, same) = on_edge(side); some.iter().map(|one| one.deeper).sum::<i64>() * if same { 1 } else { -1 } }).collect();
        let crowded = t.crowded();
        for some in crowded.values() { if !t.fit_around(some, &along, &mut deep) { return None } }
        for side in 0..sides {
            let (back, end, mut more) = (twins[side], m.end(side), along[side]);
            if side < back && !(crowded.len() > 0 && crowded.contains(&t.edge_of(side))) && !deep.join(side, back, more) { return None }
            if side % 3 == 2 { continue }
            for line in in_triangle(side / 3) { if line.from == end { more -= 1 } else if line.to == end { more += 1 } }
            if !deep.join(side, next_side(side), more) { return None }
        }
        // of all that hang together one place beside a triangle tells how often that is. the middle of a large one that is not cut is best, and
        // else it is close to where a side starts. but none where another one lies on it, and where that is so everywhere there is nothing
        let rank = |i: usize| -> [Option<(f64, usize)>; 3] {
            if thin[i] { return [None; 3] }
            if !is_cut(i) { return [Some((-across[i].length(), 3 * i)), None, None] }
            [0, 1, 2].map(|k| (m.triangles[i][k] < own).then(|| (1.0 / m.way(3 * i + k).length().max(TINY), 3 * i + k)))
        };
        let root: Vec<(usize, i64)> = (0..sides).map(|side| deep.find(side)).collect();
        let mut base = vec![None; sides]; // of each root: how often the place is inside that it counts from
        for few in [8, 400] { // mostly the first ones do
            let mut best: Map<usize, Vec<(f64, usize)>> = Map::default();
            for one in (0..sides / 3).flat_map(rank).flatten() {
                let at = root[one.1].0;
                if base[at].is_some() { continue }
                let some = best.entry(at, Vec::new);
                if some.len() == few && some[few - 1] <= one { continue }
                some.insert(some.partition_point(|other| *other < one), one);
                some.truncate(few);
            }
            let some: Vec<(f64, usize)> = best.values().flatten().copied().collect();
            if some.is_empty() { break }
            let places: Vec<Spot> = some.iter().flat_map(|&(size, side)| {
                let (up, way, (hit, same)) = (across[side / 3].unit(), m.way(side), on_edge(side));
                let near = way * if hit.is_empty() { 0.5 } else if same { hit[0].along / 2.0 } else { (1.0 - hit[hit.len() - 1].along) / 2.0 };
                let [a, b, c] = m.triangles[side / 3].map(|v| m.corners[v]);
                let place = if size < 0.0 { (a + b + c) * (1.0 / 3.0) } else { m.corners[m.start(side)] + near + up.cross(near) * 0.01 };
                [2.0 * THIN, -2.0 * THIN].map(|far| Spot { at: (place + up * far).on_grid(), way: ZERO })
            }).collect();
            for (depth, (_, side)) in depths_of(&places, &m.triangles, &t.spots, &boxes).chunks(2).zip(some) {
                let (root, more) = root[side];
                if depth[1] == depth[0] + 1 && base[root].is_none() { base[root] = Some(depth[0] - more) }
            }
        }
        let depth_at = |side: usize| { let (root, more) = root[side]; base[root].map(|base| base + more) };

        if t.hits.is_empty() && crowded.is_empty() { // nothing goes through anything
            let stay: Vec<usize> = (0..sides / 3).filter(|&i| depth_at(3 * i) == Some(0)).collect();
            return Some(Around { mesh: Mesh { triangles: stay.iter().map(|&i| m.triangles[i]).collect(), corners: t.m.corners }, from: stay, old: (0..own).collect() });
        }

        // corners in the same place are one, and new ones that are next to another one too
        let (mut made, mut old, mut names) = (vec![], vec![], Map::default());
        let mut name: Vec<usize> = m.corners.iter().enumerate().map(|(v, &p)| *names.entry(p.bits(), || { made.push(p); old.push(if v < own { v } else { NONE }); made.len() - 1 })).collect();
        let first = close_ones(&made, &old);
        for one in &mut name { *one = first[*one] }
        // a corner that is new here is counted on from all others, and each part counts for itself
        let count = made.len();
        let parts = in_parts(sides / 3, 2000, |part| {
            let (mut out, mut from, mut new): (Vec<Triangle>, Vec<usize>, Vec<V3>) = (vec![], vec![], vec![]);
            for i in part {
                let Some(depth) = depth_at(3 * i) else { continue };
                if !is_cut(i) { if depth == 0 { out.push(m.triangles[i].map(|v| name[v])); from.push(i) } continue }
                if thin[i] { continue } // its plane could be any. it leaves a slit, if anything
                // around each part of it goes one more than how often it is inside
                let (up, lines) = (across[i].unit(), in_triangle(i));
                let mut all: Vec<(usize, usize, i64)> = Vec::with_capacity(16);
                all.extend(lines.iter().map(|line| (name[line.from], name[line.to], 1)));
                for side in 3 * i..3 * i + 3 {
                    let (mut last, mut copies, (some, same)) = (name[m.start(side)], depth_at(side).unwrap_or(0) + 1, on_edge(side));
                    let mut pass = |hit: &Hit, sign: i64| { all.push((last, name[hit.at], copies)); last = name[hit.at]; copies += sign * hit.deeper };
                    if same { some.iter().for_each(|hit| pass(hit, 1)) } else { some.iter().rev().for_each(|hit| pass(hit, -1)) }
                    all.push((last, name[m.end(side)], copies));
                }
                if lines.len() < 3 && all[lines.len()..].iter().all(|one| one.2 != 1) { continue } // two lines enclose nothing, so each part has a piece of a side
                let rings = once_around(all.iter().filter(|one| one.0 != one.1).map(|&(from, to, copies)| (made[from].seen_along(up), made[to].seen_along(up), copies)));
                let corners: Vec<usize> = rings.iter().flatten().map(|&p| all.iter().rev().flat_map(|one| [one.1, one.0]).find(|&v| made[v].seen_along(up) == p).unwrap_or_else(|| {
                    let place = p.back_on(up, up.dot(m.corners[m.triangles[i][0]])).on_grid();
                    new.push(place);
                    count + new.len() - 1
                })).collect();
                out.extend(triangulated(&rings).into_iter().map(|t| t.map(|v| corners[v])));
                from.resize(out.len(), i);
            }
            (out, from, new)
        });
        let (mut from, mut out): (Vec<usize>, Vec<Triangle>) = (vec![], vec![]);
        for (some, of, new) in parts {
            let more = made.len() - count;
            out.extend(some.into_iter().map(|t| t.map(|v| if v < count { v } else { v + more })));
            from.extend(of);
            made.extend(new);
        }
        old.resize(made.len(), NONE);
        // where three triangles meet each of them has found the same corner, but for rounding
        let same = close_ones(&made, &old);
        let mut all = Around { mesh: Mesh { corners: made, triangles: vec![] }, from: vec![], old };
        for (one, from) in out.iter().zip(from) {
            let one = one.map(|v| same[v]);
            if one[0] != one[1] && one[1] != one[2] && one[2] != one[0] { all.mesh.triangles.push(one); all.from.push(from) }
        }
        all.close_gaps().then_some(all)
    }
}
/// of each corner, another one that it is next to. old ones are always themselves
fn close_ones(places: &[V3], old: &[usize]) -> Vec<usize> {
    let cell = |x: f64| (x / (16.0 * THIN)).floor() as i64;
    let mut cells: Map<[i64; 3], Vec<u32>> = Map::default();
    let fresh: Vec<usize> = (0..places.len()).filter(|&i| old[i] == NONE).collect();
    for &i in &fresh { let p = places[i]; cells.entry([p.x, p.y, p.z].map(cell), Vec::new).push(i as u32) }
    let close = in_parts(places.len(), 20000, |part| {
        let mut out = vec![];
        for k in part {
            let p = places[k];
            let [xs, ys, zs] = [p.x, p.y, p.z].map(|x| cell(x - THIN)..=cell(x + THIN));
            for x in xs { for y in ys.clone() { for z in zs.clone() { for &i in cells.get(&[x, y, z]).into_iter().flatten() {
                let i = i as usize;
                if (i < k || old[k] != NONE) && { let way = places[i] - p; way.largest() <= THIN } { out.push((i.min(k), i.max(k))) }
            } } } }
        }
        out
    });
    groups_around(&old.iter().map(|&v| v != NONE).collect::<Vec<_>>(), places.len(), close.into_iter().flatten())
}
/// two triangles that meet, and where from and to. first: which of these was found first
struct Meet { i: usize, k: usize, ends: [End; 2], first: usize }
#[derive(Clone, Copy)]
enum End { Corner(usize), Side { edge: usize, of: usize, deeper: i64 } }
impl Tangle<'_> {
    /// finds the line in which two triangles meet. it goes from where a side of one goes through the other to the next such place, or to a
    /// corner that both have
    fn meet(&self, across: &[V3], i: usize, k: usize) -> Option<Meet> {
        let (p, q) = (self.m.triangles[i], self.m.triangles[k]);
        let mut both = p.into_iter().filter(|v| q.contains(v));
        let (shared, more) = (both.next().unwrap_or(NONE), both.next());
        if more.is_some() { return None }
        let corners = |t: Triangle| t.map(|v| self.m.corners[v]);
        for (one, two, k) in [(p, q, k), (q, p, i)] { if all_beyond(corners(two), across[k], one.into_iter().filter(|&v| v != shared).map(|v| self.m.corners[v])) { return None } } // mostly one is on one side of the other
        let (mut ends, mut first) = ([End::Corner(shared); 2], 2);
        for (one, two) in [(i, k), (k, i)] { for side in 3 * one..3 * one + 3 {
            if self.m.start(side) == shared || self.m.end(side) == shared { continue }
            let edge = side.min(self.twins[side]);
            let wall = self.m.triangles[two].map(|v| &self.spots[v]);
            let deeper = deeper(&self.spots[self.m.start(edge)], &self.spots[self.m.end(edge)], wall);
            if deeper == 0 { continue }
            let which = ((deeper > 0) == (edge == side)) == (one == i);
            if first == 2 { first = which as usize }
            ends[which as usize] = End::Side { edge, of: two, deeper };
        } }
        (first < 2).then_some(Meet { i, k, ends, first })
    }
    /// none if there is only one end
    fn note(&mut self, Meet { i, k, ends, first }: Meet) -> Option<()> {
        let mut at = [NONE; 2];
        for which in [first, 1 - first] { at[which] = match ends[which] { End::Corner(shared) => shared, End::Side { edge, of, deeper } => self.pass(edge, of, deeper) } }
        let [from, to] = at;
        if from == NONE || to == NONE { return None }
        self.lines.push(Seam { triangle: i, from, to });
        self.lines.push(Seam { triangle: k, from: to, to: from });
        Some(())
    }
    /// the corner where an edge goes through a triangle
    fn pass(&mut self, edge: usize, k: usize, deeper: i64) -> usize {
        let (corners, hits) = (&mut self.m.corners, &mut self.hits);
        *self.names.entry((edge, k), || {
            let ([a, b], wall) = ([edge, next_side(edge)].map(|side| &self.spots[self.m.triangles.as_flattened()[side]]), self.m.triangles[k].map(|v| &self.spots[v]));
            let (start, end) = (above(wall[0], wall[1], wall[2], a), above(wall[0], wall[1], wall[2], b));
            let along = start / (start - end);
            corners.push((a.at + (b.at - a.at) * along).on_grid());
            hits.push(Hit { edge, along, deeper, at: corners.len() - 1 });
            corners.len() - 1
        })
    }
    #[inline] fn edge_of(&self, side: usize) -> Side { let (a, b) = (self.m.start(side), self.m.end(side)); (a.min(b), a.max(b)) }
    /// edges with more than two triangles, and all their sides
    fn crowded(&self) -> Map<Side, Vec<usize>> {
        let (mut seen, mut out) = (Set::default(), Map::default());
        for side in 0..self.twins.len() { if self.m.start(side) < self.m.end(side) && !seen.insert(self.edge_of(side), ()) { out.insert(self.edge_of(side), vec![]); } }
        if out.len() > 0 { for side in 0..self.twins.len() { if let Some(mut some) = out.remove(&self.edge_of(side)) { some.push(side); out.insert(self.edge_of(side), some); } } }
        out
    }
    /// once around such an edge: between one triangle and the next it is as often inside
    fn fit_around(&self, some: &[usize], along: &[i64], deep: &mut Depths) -> bool {
        let (p, q) = self.edge_of(some[0]);
        let tip: Vec<&Spot> = some.iter().map(|&side| &self.spots[self.m.tip(side)]).collect();
        let turn = |i: usize, k: usize| above(&self.spots[p], &self.spots[q], tip[i], tip[k]);
        let half: Vec<bool> = (0..some.len()).map(|i| turn(0, i) < 0.0).collect(); // more than half a turn from the first
        let mut order: Vec<usize> = (0..some.len()).collect();
        order.sort_by(|&i, &k| {
            // of the same triangle twice the first one lies in front
            let behind = if some[i] < some[k] { self.m.start(some[i]) != p } else { self.m.start(some[k]) == p };
            half[i].cmp(&half[k]).then_with(|| if i == k { Equal } else { let turn = turn(i, k); if turn > 0.0 || turn == 0.0 && behind { Less } else { Greater } })
        });
        around(&order).all(|(one, two)| {
            let (one, two) = (some[one], some[two]);
            let (on, back) = (self.m.start(one) == p, self.m.start(two) == p); // whether they go from p to q
            deep.join(one, two, if on { 0 } else { 1 + along[one] } - if back { 1 } else { along[two] })
        })
    }
}
impl Around {
    /// rounding can leave gaps where faces lie in the same plane, and slits, where one triangle has a corner on its side and the next one has
    /// not. they are filled. false if one is neither flat nor thin
    fn close_gaps(&mut self) -> bool {
        let Around { mesh: m, from, .. } = self;
        let twins = m.twins();
        let mut next: Map<usize, Vec<(usize, usize)>> = Map::default(); // from each corner, where sides that are missing go, and beside which triangle
        let open: Vec<usize> = (0..twins.len()).filter(|&side| twins[side] == NONE).collect();
        for &side in &open { next.entry(m.end(side), Vec::new).push((m.start(side), side / 3)) }
        if open.is_empty() { return true }
        for start in open.iter().map(|&side| m.end(side)).collect::<Vec<_>>() {
            let mut path = vec![start];
            while let Some((to, beside)) = next.entry(path[path.len() - 1], Vec::new).pop() {
                let Some(first) = path.iter().position(|&v| v == to) else { path.push(to); continue };
                // once around: what is left of the path goes on from there
                let mut ring = path.split_off(first);
                path.push(to);
                if !m.is_flat(&ring) { return false }
                while ring.len() > 2 { // the smallest first: that closes a slit from its ends, and spans nothing across a bend
                    let ear = |i: usize| [ring[(i + ring.len() - 1) % ring.len()], ring[i], ring[(i + 1) % ring.len()]];
                    let (mut best, mut least) = (0, 1e300);
                    for i in 0..ring.len() { let size = m.across(ear(i)).length(); if size < least { best = i; least = size } }
                    let ear = ear(best);
                    m.triangles.push(ear);
                    from.push(from[beside]);
                    ring.remove(best);
                }
            }
        }
        !m.twins().contains(&NONE)
    }
}
impl Mesh {
    fn is_flat(&self, ring: &[usize]) -> bool {
        let from = self.corners[ring[0]];
        let across = (1..ring.len() - 1).fold(ZERO, |sum, i| sum + self.across([ring[0], ring[i], ring[i + 1]]));
        let long = ring.iter().fold(0.0, |most: f64, &v| most.max((self.corners[v] - from).length()));
        let up = across * (1.0 / across.length().max(TINY));
        across.length() < WIDTH * long || ring.iter().all(|&v| (self.corners[v] - from).dot(up).abs() < WIDTH)
    }
}
