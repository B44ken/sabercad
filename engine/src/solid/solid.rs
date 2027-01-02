// solids: closed meshes, with all corners on the grid
use crate::*;
use std::sync::Arc;

/// twins: for each side of a triangle the same one of the triangle beside it. a corner where parts only touch is there once for each of them
#[derive(Clone)]
pub struct Solid { pub mesh: Mesh, pub twins: Vec<usize>, pub around: Box3 }
impl Default for Solid { fn default() -> Self { Solid { mesh: Mesh::default(), twins: vec![], around: EMPTY } } }

/// triangles with known twins and new ones, which are beside each other and beside those without a twin
pub fn closed(corners: Vec<V3>, still: Vec<Triangle>, mut twins: Vec<usize>, new: &[Triangle]) -> Solid {
    let first = twins.len();
    let mut m = Mesh { corners, triangles: still };
    m.triangles.extend_from_slice(new);
    if first == 0 { twins = m.twins() } else {
        twins.resize(3 * m.triangles.len(), NONE);
        let open: Vec<usize> = (0..twins.len()).filter(|&side| twins[side] == NONE).collect();
        let found = twins_of(&open.iter().map(|&side| (m.start(side), m.end(side))).collect::<Vec<_>>(), m.corners.len(), |a, b| m.angle(open[a], open[b]));
        for (&side, found) in open.iter().zip(found) { if found != NONE { twins[side] = open[found] } }
    }
    m.part(&twins, first);
    let mut number = vec![NONE; m.corners.len()];
    let mut used = Vec::with_capacity(m.corners.len());
    for i in m.triangles.as_flattened_mut() {
        if number[*i] == NONE { number[*i] = used.len(); used.push(m.corners[*i]) }
        *i = number[*i];
    }
    Solid { around: box_around(&used), mesh: Mesh { corners: used, triangles: m.triangles }, twins }
}
impl Mesh {
    pub fn twins(&self) -> Vec<usize> {
        let sides: Vec<Side> = self.triangles.iter().flat_map(|&[a, b, c]| [(a, b), (b, c), (c, a)]).collect();
        twins_of(&sides, self.corners.len(), |a, b| self.angle(a, b))
    }
    /// closed triangles as a solid. what no triangle has is left out
    pub fn solid(&self) -> Solid { closed(self.corners.iter().map(|p| p.on_grid()).collect(), vec![], vec![], &self.triangles) }
    /// where parts only touch in a corner, each gets one of its own. first: the side to start with. gives back for each new corner the old one
    pub fn part(&mut self, twins: &[usize], first: usize) -> Vec<usize> {
        let (mut seen, mut taken, mut old) = (vec![false; twins.len()], vec![false; self.corners.len()], vec![]);
        for mut side in first..twins.len() {
            if seen[side] { continue }
            let mut corner = self.start(side);
            if taken[corner] { old.push(corner); self.corners.push(self.corners[corner]); corner = self.corners.len() - 1 } else { taken[corner] = true }
            while side != NONE && !seen[side] { // once around
                seen[side] = true;
                self.triangles[side / 3][side % 3] = corner;
                side = if twins[side] == NONE { NONE } else { next_side(twins[side]) };
            }
        }
        old
    }
    /// how far it is through the inside, from the triangle with one side to the one with another, that lies on it the other way round
    fn angle(&self, one: usize, two: usize) -> f64 { angle_between(self.way(one), self.across(self.triangles[one / 3]), self.across(self.triangles[two / 3])) }
    /// of each triangle: whether all that hangs together with it is thicker than this somewhere. a plate has its thickness times half its surface
    pub fn thicker(&self, thin: f64) -> Vec<bool> {
        let name = groups(self.corners.len(), self.triangles.iter().flat_map(|&[a, b, c]| [(a, b), (b, c)]));
        let mut much = vec![(0.0, 0.0); self.corners.len()]; // six times its volume, and twice its surface
        for &t in &self.triangles {
            let (all, part) = (&mut much[name[t[0]]], self.across(t));
            *all = (all.0 + self.corners[t[0]].dot(part), all.1 + part.length());
        }
        self.triangles.iter().map(|t| { let (volume, surface): (f64, f64) = much[name[t[0]]]; volume.abs() / 6.0 > thin * surface / 4.0 }).collect()
    }
}
/// the same for two flats beside an edge, from the ways out of them. where one goes on straight into the other: -1, and where it lies
/// on the other, with nothing between: also less than anything else, as both are about to go
pub fn angle_between(edge: V3, out: V3, other: V3) -> f64 {
    let (high, along) = (out.cross(other).dot(edge) / edge.length().max(TINY), out.dot(other));
    if high.abs() < 1e-6 * along.abs() { return if along > 0.0 { -1.0 } else { -0.5 } }
    let inside = PI - high.atan2(along);
    if inside <= 0.0 { inside + TAU } else { inside }
}

/// all of these together. those that are not near each other go side by side without any work, and most of many are not
pub fn union_of(mut all: Vec<Arc<Solid>>) -> Arc<Solid> {
    all.sort_by_key(|one| std::cmp::Reverse(one.mesh.triangles.len()));
    let mut layers: Vec<Vec<Arc<Solid>>> = vec![];
    for one in all {
        match layers.iter_mut().find(|layer| !layer.iter().any(|other| other.around.meets(&one.around))) { Some(layer) => layer.push(one), None => layers.push(vec![one]) }
    }
    let mut left = side_by_side(layers.len(), 1, |i| beside_each_other(&layers[i]));
    while left.len() > 1 { // the two smallest go together, and the next two with them if those are smaller than what comes out
        let size = |one: &Arc<Solid>| one.mesh.triangles.len();
        left.sort_by_key(|one| std::cmp::Reverse(size(one)));
        let (all, most) = (left.len(), size(&left[left.len() - 1]) + size(&left[left.len() - 2]));
        let pairs = (1..all / 2).take_while(|i| size(&left[all - 2 * i - 2]) < most).count() + 1;
        let some = left.split_off(all - 2 * pairs);
        left.extend(side_by_side(pairs, 1, |i| Arc::new(some[2 * i + 1].plus(&some[2 * i]))));
    }
    left.pop().unwrap_or_default()
}
/// the first one with, or without, the others
pub fn combined(mut all: Vec<Arc<Solid>>, how: How) -> Arc<Solid> {
    if how == How::Add { return union_of(all) }
    let rest = all.split_off(1);
    let first = all.pop().unwrap();
    if rest.is_empty() { return first }
    if how == How::Cut { return Arc::new(first.minus(&union_of(rest))) }
    rest.iter().fold(first, |out, one| Arc::new(out.common(one)))
}
/// some of these, that don't meet, as one
fn beside_each_other(all: &[Arc<Solid>]) -> Arc<Solid> {
    if let [one] = all { return one.clone() }
    let (corners, triangles) = all.iter().fold((0, 0), |sum, one| (sum.0 + one.mesh.corners.len(), sum.1 + one.mesh.triangles.len()));
    let mut out = Solid { mesh: Mesh { corners: Vec::with_capacity(corners), triangles: Vec::with_capacity(triangles) }, twins: Vec::with_capacity(3 * triangles), around: EMPTY };
    for one in all {
        let (corners, sides) = (out.mesh.corners.len(), out.twins.len());
        out.mesh.corners.extend_from_slice(&one.mesh.corners);
        out.mesh.triangles.extend(one.mesh.triangles.iter().map(|t| t.map(|i| i + corners)));
        out.twins.extend(one.twins.iter().map(|side| side + sides));
        out.around = out.around.around(&one.around);
    }
    Arc::new(out)
}

impl Solid {
    pub fn plus(&self, b: &Solid) -> Solid { boolean_of_two(self, b, How::Add) }
    pub fn minus(&self, b: &Solid) -> Solid { boolean_of_two(self, b, How::Cut) }
    pub fn common(&self, b: &Solid) -> Solid { boolean_of_two(self, b, How::Common) }
    /// each surface that hangs together alone: the bodies, and the hollows in them as bodies turned inside out
    fn shells(self: &Arc<Self>) -> Vec<Arc<Solid>> {
        let Mesh { corners, triangles } = &self.mesh;
        let name = groups(corners.len(), triangles.iter().flat_map(|&[a, b, c]| [(a, b), (b, c)]));
        let (mut place, mut meshes) = (vec![NONE; corners.len()], Vec::<Mesh>::new());
        let number: Vec<usize> = corners.iter().enumerate().map(|(i, &p)| {
            if place[name[i]] == NONE { place[name[i]] = meshes.len(); meshes.push(Mesh::default()) }
            let all = &mut meshes[place[name[i]]].corners;
            all.push(p);
            all.len() - 1
        }).collect();
        if meshes.len() == 1 { return vec![self.clone()] }
        for t in triangles { meshes[place[name[t[0]]]].triangles.push(t.map(|i| number[i])) }
        meshes.iter().map(|mesh| Arc::new(mesh.solid())).collect()
    }
    /// bodies that hang together, each with the hollows in it
    pub fn pieces(self: &Arc<Self>) -> Vec<Arc<Solid>> {
        let shells = self.shells();
        let volumes: Vec<f64> = shells.iter().map(|shell| shell.volume()).collect();
        let (mut bodies, hollows): (Vec<usize>, Vec<usize>) = (0..shells.len()).partition(|&i| volumes[i] >= 0.0);
        if hollows.is_empty() || bodies.is_empty() { return shells }
        bodies.sort_by(|&one, &two| by(volumes[one], volumes[two]));
        let mut parts: Vec<Vec<Arc<Solid>>> = bodies.iter().map(|&i| vec![shells[i].clone()]).collect();
        for i in hollows {
            let m = &shells[i].mesh;
            let [a, b, c] = m.triangles[0].map(|v| m.corners[v]);
            let around = parts.iter().position(|part| part[0].holds((a + b + c) * (1.0 / 3.0))).unwrap_or(parts.len() - 1);
            parts[around].push(shells[i].clone());
        }
        parts.iter().map(|part| beside_each_other(part)).collect()
    }
    /// whether a place, which is not on the surface, is inside: then the triangles fill all that can be seen from there
    fn holds(&self, p: V3) -> bool {
        self.around.contains(p) && self.mesh.triangles.iter().map(|t| {
            let [x, y, z] = t.map(|i| self.mesh.corners[i] - p);
            let (l, m, n) = (x.length(), y.length(), z.length());
            x.dot(y.cross(z)).atan2(l * m * n + x.dot(y) * n + y.dot(z) * l + z.dot(x) * m)
        }).sum::<f64>() > PI
    }
    /// without the bodies and hollows that are thinner than this everywhere
    pub fn without_crumbs(self, thin: f64) -> Solid {
        let stay = self.mesh.thicker(thin);
        if !stay.contains(&false) { return self }
        Mesh { triangles: self.mesh.triangles.iter().zip(stay).filter(|one| one.1).map(|one| *one.0).collect(), corners: self.mesh.corners }.solid()
    }
    /// with every corner moved to where `to` says
    pub fn warped(&self, to: impl Fn(V3) -> V3) -> Solid {
        let corners: Vec<V3> = self.mesh.corners.iter().map(|&p| to(p).on_grid()).collect();
        Solid { around: box_around(&corners), mesh: Mesh { corners, triangles: self.mesh.triangles.clone() }, twins: self.twins.clone() }
    }
    pub fn placed(self: &Arc<Self>, by: &Placing) -> Arc<Solid> {
        if *by == STAY { return self.clone() }
        let mut out = self.warped(|p| p.placed(by));
        if by.turn.det() < 0.0 {
            for t in &mut out.mesh.triangles { *t = flip(*t) }
            // side 0, 1, 2 of a triangle are now 2, 1, 0
            let other = |side: usize| 3 * (side / 3) + 2 - side % 3;
            for (i, &twin) in self.twins.iter().enumerate() { out.twins[other(i)] = other(twin) }
        }
        Arc::new(out)
    }
    pub fn volume(&self) -> f64 {
        let Mesh { corners, triangles } = &self.mesh;
        triangles.iter().map(|&t| (corners[t[0]] - corners[0]).dot(self.mesh.across(t)) / 6.0).sum()
    }
    fn surface(&self) -> f64 { self.mesh.triangles.iter().map(|&t| self.mesh.across(t).length() / 2.0).sum() }
    pub fn is_convex(&self) -> bool { hull_of(self.mesh.corners.iter().copied()).volume() - self.volume() < SAME * self.surface() }

    /// what of it lies at this height
    pub fn sliced(&self, height: f64) -> Outline {
        let (mut sides, m) = (vec![], &self.mesh);
        for t in &m.triangles {
            let (mut down, mut up) = (None, None);
            for (i, k) in around(t) {
                if (m.corners[i].z >= height) == (m.corners[k].z >= height) { continue }
                let (p, q) = (m.corners[i.min(k)], m.corners[i.max(k)]);
                let at = p + (q - p) * ((height - p.z) / (q.z - p.z));
                *if m.corners[i].z >= height { &mut down } else { &mut up } = Some(v2(at.x, at.y).on_grid());
            }
            if let (Some(down), Some(up)) = (down, up) { sides.push((down, up)) }
        }
        arranged(sides, [], |a, _| a > 0)
    }

    /// with no edge longer than this. each that is gets halved, over and over
    pub fn refined(&self, longest: f64) -> Solid {
        let mut out = self.clone();
        loop {
            let (m, count) = (&out.mesh, out.mesh.corners.len());
            let (mut middle, mut corners) = (vec![NONE; out.twins.len()], m.corners.clone());
            for side in 0..middle.len() {
                if side < out.twins[side] && m.way(side).length() > longest {
                    middle[side] = corners.len();
                    middle[out.twins[side]] = corners.len();
                    corners.push((m.corners[m.start(side)] + m.corners[m.end(side)]) * 0.5);
                }
            }
            if corners.len() == count { return out }
            let mut triangles = vec![];
            for (i, t) in m.triangles.iter().enumerate() {
                let mut ring: Vec<usize> = (0..3).flat_map(|k| [t[k], middle[3 * i + k]]).filter(|&v| v != NONE).collect();
                while ring.len() > 3 { // the shortest way across cuts off an old corner, until only a triangle is left
                    let (n, mut best, mut least) = (ring.len(), 0, f64::INFINITY);
                    for k in 0..n {
                        let far = (corners[ring[(k + 2) % n]] - corners[ring[k]]).length();
                        if far < least && ring[(k + 1) % n] < count { best = k; least = far }
                    }
                    triangles.push([ring[best], ring[(best + 1) % n], ring[(best + 2) % n]]);
                    ring.remove((best + 1) % n);
                }
                triangles.push([ring[0], ring[1], ring[2]]);
            }
            out = Mesh { corners, triangles }.solid();
        }
    }
}
/// and how much volume the others have
pub fn largest_piece(a: &Arc<Solid>) -> Arc<Solid> {
    a.pieces().into_iter().map(|piece| (piece.volume(), piece)).fold((0.0, Arc::default()), |best, one| if one.0 > best.0 { one } else { best }).1
}

#[cfg(test)]
mod tests {
    use crate::*;
    use std::sync::Arc;
    fn cube(size: f64) -> Solid { hull_of((0..8).map(|i| v3((i & 1) as f64, (i >> 1 & 1) as f64, (i >> 2) as f64) * size)) }
    fn some_solid(seed: &mut u64, turned: bool) -> Arc<Solid> {
        let (kind, size) = (next(seed, 5) as usize, 2.0 + next(seed, 6));
        let out = match kind {
            0 => cube(size),
            1 => sphere(size / 2.0, 16),
            2 => revolved(&circle(1.0, 16).moved(v2(size, 0.0)), 24, if size > 4.0 { 360.0 } else { 200.0 }),
            3 => hull_of((0..12).map(|_| v3(next(seed, 9), next(seed, 9), next(seed, 9))).collect::<Vec<_>>()),
            _ => revolved(&rectangle(2.0, 3.0).moved(v2(1.0, 0.0)), 16, 360.0),
        };
        let move_by = v3(next(seed, 9), next(seed, 9), next(seed, 9));
        let turn = frame(v3(next(seed, 5) - 2.0, next(seed, 5) - 2.0, 1.0));
        Arc::new(out).placed(&Placing { turn: if turned { turn } else { IDENTITY }, move_by })
    }
    fn closed_well(a: &Solid) -> bool { a.twins.iter().enumerate().all(|(i, &twin)| twin != NONE && a.twins[twin] == i && a.mesh.start(i) == a.mesh.end(twin)) }
    /// how many tunnels, less one for each body but the first
    fn genus(a: &Solid) -> i64 { 1 - (a.mesh.corners.len() as i64 - a.mesh.triangles.len() as i64 / 2) / 2 }

    #[test]
    fn random_solids_with_corners_edges_and_faces_that_touch() {
        let mut seed = 1;
        for round in 0..1000 {
            let (mut a, mut b, c) = (some_solid(&mut seed, round % 2 == 1), some_solid(&mut seed, round % 4 > 1), some_solid(&mut seed, round % 6 > 2));
            if round % 5 == 0 { a = Arc::new(a.plus(&c)) }
            if round % 7 == 0 { b = Arc::new(b.minus(&c)) }
            let (all, cut, both) = (a.plus(&b), a.minus(&b), a.common(&b));
            assert!(closed_well(&all) && closed_well(&cut) && closed_well(&both));
            assert!((a.volume() + b.volume() - all.volume() - both.volume()).abs() < 1e-4);
            assert!((a.volume() - cut.volume() - both.volume()).abs() < 1e-4);
            assert!((all.sliced(4.03).area() - joined(&[a.sliced(4.03), b.sliced(4.03)]).area()).abs() < 1e-4);
            assert!(hull_of(all.mesh.corners.iter().copied()).volume() > all.volume() - 1e-6);
        }
    }
    #[test]
    fn finer_and_simpler_again() {
        let fine = cube(9.0).refined(1.0);
        assert!(closed_well(&fine) && fine.mesh.triangles.len() > 1000 && (fine.volume() - 729.0).abs() < 1e-4);
        let back = fine.simplified(1e-6);
        assert!(closed_well(&back) && back.mesh.triangles.len() == 12 && (back.volume() - 729.0).abs() < 1e-4);
        let (ball, ring) = (sphere(10.0, 256), revolved(&circle(2.0, 32).moved(v2(10.0, 0.0)), 64, 360.0));
        let count = ball.mesh.triangles.len();
        let less = ball.simplified(0.02);
        assert!(closed_well(&less) && less.mesh.triangles.len() < count / 3 && genus(&less) == 0 && genus(&ring) == 1);
        for p in &less.mesh.corners { assert!((p.length() - 10.0).abs() < 0.02) }
    }
}
