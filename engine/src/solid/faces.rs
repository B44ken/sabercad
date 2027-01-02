// a solid from its faces: what lies in one plane becomes one flat again, without corners that nothing needs, and is cut into
// triangles once
use crate::*;

/// a triangle, or what is left of one. first: of its sides. out: the way out of it, of length 1, and far: how far along that it
/// lies. size: twice the area of the triangle. whole: whether it is still one. base: the longest side of one so thin that it can look anywhere
#[derive(Clone, Copy)]
struct Face { first: usize, out: V3, far: f64, size: f64, whole: bool, base: usize }
/// faces side by side: each side is there in both directions, as two numbers of corners. still: triangles that are fine as they are,
/// and beside: the twins of their sides, or none where a face begins
#[derive(Default)]
pub struct Faces { pub corners: Vec<V3>, faces: Vec<Face>, sides: Vec<Side>, owner: Vec<usize>, pub still: Vec<Triangle>, pub beside: Vec<usize> }

impl Mesh {
    /// the same solid with as few triangles as its flats need
    pub fn neat(self) -> Solid {
        let mut f = Faces { corners: self.corners.iter().map(|p| p.on_grid()).collect(), ..Faces::default() };
        f.fill(&self.triangles);
        f.solid()
    }
}
impl Faces {
    /// the sides that follow belong to this face. across: twice its area, along the way out
    pub fn begin(&mut self, across: V3, on: V3, whole: bool) {
        let size = across.length();
        let out = across * (1.0 / size.max(TINY));
        self.faces.push(Face { first: self.sides.len(), out, far: out.dot(on), size, whole, base: NONE });
    }
    /// so many times, or that often the other way round
    #[inline] pub fn side(&mut self, from: usize, to: usize, copies: i64) {
        if from == to { return }
        for _ in 0..copies.abs() { self.sides.push(if copies > 0 { (from, to) } else { (to, from) }); self.owner.push(self.faces.len() - 1) }
    }
    fn fill(&mut self, triangles: &[Triangle]) {
        self.faces.clear();
        self.sides.clear();
        self.owner.clear();
        for &[a, b, c] in triangles {
            let (p, q, r) = (self.corners[a], self.corners[b], self.corners[c]);
            self.begin((q - p).cross(r - p), p, true);
            self.side(a, b, 1);
            self.side(b, c, 1);
            self.side(c, a, 1);
        }
    }
    pub fn solid(mut self) -> Solid {
        let mut triangles = self.tidied();
        // a corner that lies on the side across becomes one of the triangle beyond, and that can go on a few times
        let least = THIN * box_around(&self.corners).size();
        for _ in 0..4 {
            if !triangles.iter().any(|&[a, b, c]| self.is_thin([(a, b), (b, c), (c, a)], self.way((a, b)).cross(self.way((a, c))).length(), least).is_some()) { break }
            self.fill(&triangles);
            triangles = self.tidied();
        }
        closed(self.corners, self.still, self.beside, &triangles)
    }
    #[inline] fn sides_of(&self, i: usize) -> std::ops::Range<usize> { self.faces[i].first..self.faces.get(i + 1).map_or(self.sides.len(), |next| next.first) }
    #[inline] fn way(&self, side: Side) -> V3 { self.corners[side.1] - self.corners[side.0] }
    /// the longest side of a triangle with no width. size: twice its area, which has to be less than least
    #[inline] fn is_thin(&self, sides: [Side; 3], size: f64, least: f64) -> Option<usize> {
        if size >= least { return None }
        let (mut best, mut long) = (0, 0.0);
        for (k, side) in sides.into_iter().enumerate() { let far = self.way(side).length(); if far > long { best = k; long = far } }
        (size < THIN * long).then_some(best)
    }
    fn find_thin(&mut self) {
        let least = THIN * box_around(&self.corners).size();
        for i in 0..self.faces.len() {
            let Face { first, size, whole, .. } = self.faces[i];
            if whole && let &[a, b, c] = &self.sides[self.sides_of(i)] && let Some(k) = self.is_thin([a, b, c], size, least) { self.faces[i].base = first + k }
        }
    }
    fn tidied(&mut self) -> Vec<Triangle> {
        self.join_close();
        self.find_thin();
        let out_of = |side: usize| self.faces[self.owner[side]].out;
        let twins = twins_of(&self.sides, self.corners.len(), |a, b| angle_between(self.way(self.sides[a]), out_of(a), out_of(b)));
        let flat = self.flats(&twins); // of each face: the first one of its flat
        let border: Vec<bool> = (0..self.sides.len()).map(|i| twins[i] == NONE || flat[self.owner[i]] != flat[self.owner[twins[i]]]).collect();
        let mut needed = self.needed(&border);
        for (side, &twin) in self.sides.iter().zip(&twins) { if twin == NONE { needed[side.0] = true; needed[side.1] = true } } // beside what stays
        // flats that are as they were keep their triangles
        let mut changed: Vec<bool> = (0..self.faces.len()).map(|i| !self.faces[i].whole || self.faces[i].base != NONE || self.sides_of(i).len() != 3).collect();
        for (side, &owner) in self.sides.iter().zip(&self.owner) { if !needed[side.0] { changed[owner] = true } }
        for i in 0..flat.len() { if changed[i] { changed[flat[i]] = true } }
        let mut triangles = Vec::with_capacity(self.faces.len());
        let mut around: Vec<(usize, usize)> = vec![]; // the flats that change, and their sides
        for i in 0..self.faces.len() {
            if changed[flat[i]] { around.extend(self.sides_of(i).filter(|&side| border[side]).map(|side| (flat[i], side))); continue }
            let first = self.faces[i].first;
            let ((a, b), (c, d)) = (self.sides[first], self.sides[first + 1]);
            triangles.push([a, b, if b == c { d } else { c }]);
        }
        around.sort_unstable();
        let flats: Vec<&[(usize, usize)]> = around.chunk_by(|a, b| a.0 == b.0).collect();
        let parts = in_parts(flats.len(), 2000, |part| {
            let (mut first, mut triangles, mut tangled) = (vec![NONE; self.corners.len()], vec![], vec![]);
            for some in &flats[part] {
                let plane = self.faces[some[0].0];
                let sides: Vec<Side> = some.iter().map(|one| self.sides[one.1]).collect();
                let whole = rings_of(&sides, &mut first, |i| self.corners[i].seen_along(plane.out));
                let mut rings: Vec<Vec<usize>> = whole.into_iter().map(|ring| self.without_spikes(ring.into_iter().filter(|&i| needed[i]).collect(), &mut triangles)).collect();
                rings.retain(|ring| ring.len() > 2);
                match filled(&rings.iter().map(|ring| ring.iter().map(|&i| self.corners[i].seen_along(plane.out)).collect()).collect::<Vec<_>>()) {
                    Some(inside) => { let all = rings.concat(); triangles.extend(inside.into_iter().map(|t| t.map(|i| all[i]))) }
                    None => tangled.push((rings, plane)),
                }
            }
            (triangles, tangled)
        });
        for (some, _) in &parts { triangles.extend_from_slice(some) }
        for (rings, plane) in parts.iter().flat_map(|one| &one.1) { self.untangle(rings, *plane, &mut triangles) }
        triangles.retain(|t| t[0] != t[1] && t[1] != t[2] && t[2] != t[0]);
        triangles
    }

    /// where rings of a flat cross each other: what they go around twice, once each way, is a gap or a skin without thickness and goes. sides
    /// get new corners for that. to the triangles beyond them they are still whole, and what lies between is for the next round again
    fn untangle(&mut self, rings: &[Vec<usize>], plane: Face, triangles: &mut Vec<Triangle>) {
        let mut known = Map::default();
        let (mut ends, mut sides) = (vec![], vec![]);
        for (from, to) in rings.iter().flat_map(|ring| around(ring)) {
            let (a, b) = (self.corners[from].seen_along(plane.out), self.corners[to].seen_along(plane.out));
            known.insert(a.bits(), from);
            ends.push((from, to));
            sides.push((a, b));
        }
        let (inside, paths) = untangled(&sides);
        for t in inside { triangles.push(t.map(|p| self.corner_at(p, plane, &mut known))) }
        for (path, (a, mut last)) in paths.iter().zip(ends) { // from the start to the end and back over the places between. where corners share a place, these are others
            for &p in path.iter().rev() {
                let next = self.corner_at(p, plane, &mut known);
                if a != last && last != next && next != a { triangles.push([a, last, next]) }
                last = next;
            }
        }
    }
    fn corner_at(&mut self, p: V2, plane: Face, known: &mut Map<[u64; 2], usize>) -> usize {
        *known.entry(p.bits(), || { self.corners.push(p.back_on(plane.out, plane.far).on_grid()); self.corners.len() - 1 })
    }
    /// where a ring goes back the way it came, the corner there goes. what lay between is a triangle without width, for the next round
    fn without_spikes(&self, mut ring: Vec<usize>, triangles: &mut Vec<Triangle>) -> Vec<usize> {
        let (mut i, mut left) = (0, ring.len()); // how many corners are not looked at since the last change
        while left > 0 && ring.len() > 2 {
            i %= ring.len();
            let (a, b, c) = (ring[(i + ring.len() - 1) % ring.len()], ring[i], ring[(i + 1) % ring.len()]);
            let (one, two) = (self.way((a, b)), self.way((b, c)));
            left -= 1;
            if one.dot(two) < 0.0 && one.cross(two).length() < THIN * one.length().max(two.length()) {
                if a != c { triangles.push([a, b, c]) }
                ring.remove(i);
                i += ring.len() - 1;
                left = (left + 2).min(ring.len());
            } else { i += 1 }
        }
        ring
    }
    /// corners at the two ends of a side that is next to nothing become one
    fn join_close(&mut self) {
        let close: Vec<Side> = self.sides.iter().copied().filter(|&side| { let way = self.way(side); way.dot(way) < THIN * THIN }).collect();
        if close.is_empty() { return }
        let mut stays = vec![false; self.corners.len()];
        for &i in self.still.as_flattened() { stays[i] = true }
        let name = groups_around(&stays, self.corners.len(), close);
        let old = Faces { faces: std::mem::take(&mut self.faces), sides: std::mem::take(&mut self.sides), ..Faces::default() };
        self.owner.clear();
        for i in 0..old.faces.len() {
            self.faces.push(Face { first: self.sides.len(), ..old.faces[i] });
            for side in &old.sides[old.sides_of(i)] { self.side(name[side.0], name[side.1], 1) }
        }
    }

    /// for each face the first one of those that lie in one plane with it and hang together, also if they look the other way. the largest are first, as their planes are known best
    fn flats(&self, twins: &[usize]) -> Vec<usize> {
        let mut out = vec![NONE; self.faces.len()];
        let (mut left, mut least) = (self.faces.len(), self.faces.iter().fold(0.0, |most: f64, face| most.max(face.size)));
        let mut todo = vec![];
        while left > 0 {
            least = if least > TINY { least / 64.0 } else { 0.0 };
            for i in 0..self.faces.len() {
                if out[i] != NONE || self.faces[i].size < least { continue }
                out[i] = i;
                left -= 1;
                todo.push(i);
                while let Some(at) = todo.pop() {
                    for side in self.sides_of(at) {
                        if twins[side] == NONE { continue }
                        let next = self.owner[twins[side]];
                        if out[next] != NONE { continue }
                        let base = self.faces[next].base;
                        if if base != NONE { base == twins[side] } else { self.lies_in(next, &self.faces[i]) } { out[next] = i; left -= 1; todo.push(next) }
                    }
                }
            }
        }
        out
    }
    fn lies_in(&self, i: usize, plane: &Face) -> bool {
        let (face, sides) = (&self.faces[i], &self.sides[self.sides_of(i)]);
        if face.out.dot(plane.out).abs() < 0.999 {
            let long = sides.iter().fold(0.0, |most: f64, &side| most.max(self.way(side).length()));
            if face.size > 100.0 * THIN * long { return false } // a thinner one can look anywhere
        }
        sides.iter().all(|side| (self.corners[side.0].dot(plane.out) - plane.far).abs() <= THIN)
    }
    /// the corners where flats end, but not those in the middle of a straight edge between two of them
    fn needed(&self, border: &[bool]) -> Vec<bool> {
        let mut ends = vec![(0u32, [0; 2]); self.corners.len()];
        for (&(from, to), _) in self.sides.iter().zip(border).filter(|one| *one.1) {
            let (count, some) = &mut ends[from];
            if *count < 2 { some[*count as usize] = to }
            *count += 1;
        }
        ends.iter().enumerate().map(|(i, &(count, [a, b]))| count > 2 || count == 2 && !self.is_between(i, a, b)).collect()
    }
    fn is_between(&self, i: usize, a: usize, b: usize) -> bool {
        let (one, two) = (self.way((i, a)), self.way((i, b)));
        one.dot(two) < 0.0 && one.cross(two).length() < 4.0 / GRID * (two - one).length()
    }
}
impl V3 {
    /// as seen from where a way comes from, but slanted: so all numbers stay the same
    #[inline] pub fn seen_along(self, out: V3) -> V2 {
        let most = out.largest();
        if out.z.abs() == most { if out.z > 0.0 { v2(self.x, self.y) } else { v2(self.y, self.x) } }
        else if out.x.abs() == most { if out.x > 0.0 { v2(self.y, self.z) } else { v2(self.z, self.y) } }
        else if out.y > 0.0 { v2(self.z, self.x) } else { v2(self.x, self.z) }
    }
}
impl V2 {
    /// the place in a plane that is seen there. out: the way out of the plane, and far: how far along that it lies
    pub fn back_on(self, out: V3, far: f64) -> V3 {
        let most = out.largest();
        let up = if out.z.abs() == most { out.z } else if out.x.abs() == most { out.x } else { out.y };
        let q = if up > 0.0 { self } else { v2(self.y, self.x) };
        if out.z.abs() == most { v3(q.x, q.y, (far - q.x * out.x - q.y * out.y) / out.z) }
        else if out.x.abs() == most { v3((far - q.x * out.y - q.y * out.z) / out.x, q.x, q.y) }
        else { v3(q.y, (far - q.y * out.x - q.x * out.z) / out.y, q.x) }
    }
}
