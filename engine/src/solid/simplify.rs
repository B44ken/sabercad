// fewer triangles for nearly the same solid
use crate::*;

impl Solid {
    /// the same with fewer corners, and nowhere further off than this. one corner after the other moves onto a neighbor and takes its
    /// triangles along. in rounds: in each a corner goes only if nothing around it has changed yet
    pub fn simplified(mut self, off: f64) -> Solid {
        let (m, twins) = (&mut self.mesh, &mut self.twins);
        let count = m.corners.len();
        let mut spent = vec![0.0; count]; // how far off each may be already
        let mut look = vec![true; count];
        let mut start = vec![NONE; count]; // a side from each
        for side in 0..twins.len() { start[m.start(side)] = side }
        let (mut fan, mut changes) = (vec![], false);
        loop {
            let (mut still, mut next, mut gone) = (vec![false; count], vec![false; count], false);
            for v in 0..count {
                if start[v] == NONE || !look[v] { continue }
                fan.clear(); // the sides from here, once around
                let (mut side, mut free) = (start[v], !still[v]);
                loop {
                    fan.push(side);
                    free = free && !still[m.end(side)];
                    side = twins[before(side)];
                    if side == start[v] || !free { break }
                }
                if !free { next[v] = true; continue }
                let (mut best, mut least) = (NONE, off - spent[v]);
                for &one in &fan {
                    let far = m.moved_off(&fan, v, m.end(one), least);
                    if far < least { least = far; best = one }
                }
                if best == NONE { continue }
                let to = m.end(best);
                if !m.stays_closed(twins, &fan, start[to]) { continue }
                spent[to] = f64::max(spent[to], spent[v] + least);
                gone = true;
                start[v] = NONE;
                for &one in &fan {
                    let u = m.end(one);
                    still[u] = true;
                    next[u] = true;
                    m.triangles[one / 3][one % 3] = to;
                }
                for side in [best, twins[best]] { // on both sides of the way there a triangle is gone, and what was beside it meets
                    let (one, two) = (twins[next_side(side)], twins[before(side)]);
                    twins[one] = two;
                    twins[two] = one;
                    start[m.start(one)] = one;
                    start[m.start(two)] = two;
                }
            }
            if !gone { break }
            changes = true;
            look = next;
        }
        if !changes { return self }
        self.mesh.triangles.retain(|t| t[0] != t[1] && t[1] != t[2] && t[2] != t[0]);
        self.mesh.neat()
    }
}
impl Mesh {
    /// how far the surface moves if corner v goes to u, or `most` if that is too far or turns a triangle over
    fn moved_off(&self, fan: &[usize], v: usize, u: usize, most: f64) -> f64 {
        let (from, to, mut out) = (self.corners[v], self.corners[u], 0.0);
        for &side in fan {
            let (b, c) = (self.end(side), self.tip(side));
            if b == u || c == u { continue }
            let (p, q) = (self.corners[b], self.corners[c]);
            let (old, new) = ((p - from).cross(q - from), (p - to).cross(q - to));
            let (long, size, was) = ((q - p).length(), new.length(), old.length());
            // a sliver would look anywhere
            if size <= SAME * long || old.dot(new) < 0.5 * was * size && was > SAME * long { return most }
            out = f64::max(out, (from - to).dot(new).abs() / size).max((to - from).dot(old).abs() / was.max(SAME * long));
            if out >= most { return most }
        }
        out
    }
    /// whether the two corners have no other neighbors in common than those of the two triangles beside them
    fn stays_closed(&self, twins: &[usize], fan: &[usize], start: usize) -> bool {
        let (mut side, mut common) = (start, 0);
        loop {
            let u = self.end(side);
            common += fan.iter().filter(|&&one| self.end(one) == u).count();
            side = twins[before(side)];
            if side == start { break }
        }
        common == 2 && fan.len() > 3
    }
}
