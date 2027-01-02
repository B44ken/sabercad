// better triangles for the same flats
use crate::*;

impl Solid {
    /// flats keep their borders, but get triangles that are as wide as can be. so when the border moves a little, none of them turns over.
    /// and where it takes no more than `off`, folds and dents go flat
    pub fn fairer(mut self, off: f64) -> Solid {
        let (m, twins) = (&mut self.mesh, &mut self.twins);
        let mut todo: Vec<usize> = (0..twins.len()).filter(|&side| side < twins[side]).collect();
        while let Some(side) = todo.pop() {
            let back = twins[side];
            let [p, q, x, y] = [m.start(side), m.start(back), m.tip(side), m.tip(back)];
            let (up, down) = (m.across(m.triangles[side / 3]), m.across(m.triangles[back / 3]));
            let high = up.dot(m.corners[y] - m.corners[p]).abs();
            if x == y || high > off * up.length().max(down.length()) { continue }
            if up.dot(down) > 0.0 && high <= THIN * up.length() {
                // those whose ends see the edge at less than half a turn together keep it
                let [a, b, c, d] = [p, q, x, y].map(|v| m.corners[v]);
                let (one, two, three, four) = (a - c, b - c, b - d, a - d);
                if up.length() * three.dot(four) + down.length() * one.dot(two) >= -SHARE * one.length() * two.length() * three.length() * four.length() { continue }
            } else {
                let size = m.across([p, y, x]).length() + m.across([y, q, x]).length();
                if size >= (1.0 - SAME) * (up.length() + down.length()) || m.neighbors(twins, before(side), y) { continue }
            }
            todo.extend(m.swap(twins, side));
        }
        self
    }
}
impl Mesh {
    /// whether there is an edge from where a side starts to a corner
    fn neighbors(&self, twins: &[usize], first: usize, v: usize) -> bool {
        let mut side = first;
        loop {
            if self.end(side) == v { return true }
            side = twins[before(side)];
            if side == first { return false }
        }
    }
    /// the edge between two triangles goes to their other corners instead. gives back the sides around both, as the triangles beside them see them
    fn swap(&mut self, twins: &mut [usize], side: usize) -> [usize; 4] {
        let back = twins[side];
        let (i, k) = (side / 3, back / 3);
        let [p, q, x, y] = [self.start(side), self.start(back), self.tip(side), self.tip(back)];
        let [far, near, here, beyond] = [next_side(side), before(side), next_side(back), before(back)].map(|one| twins[one]);
        self.triangles[i] = [p, y, x];
        self.triangles[k] = [y, q, x];
        for (one, two) in [(3 * i, here), (3 * i + 1, 3 * k + 2), (3 * i + 2, near), (3 * k, beyond), (3 * k + 1, far)] { twins[one] = two; if two != NONE { twins[two] = one } }
        [here, near, beyond, far]
    }
    /// a triangle that is a line, as one of its corners lies on the side beyond, goes into the one that it shares this side with. name: of
    /// each triangle
    pub fn without_lines(&mut self, twins: &mut [usize], name: &mut [usize]) {
        let (mut todo, mut left): (Vec<usize>, usize) = ((0..self.triangles.len()).collect(), self.triangles.len());
        while left > 0 && let Some(i) = todo.pop() {
            let Some(side) = self.as_line(i) else { continue };
            if self.tip(side) == self.tip(twins[side]) { continue }
            name[i] = name[twins[side] / 3];
            for next in self.swap(twins, side) { todo.push(twins[next] / 3) }
            left -= 1; // two lines beside each other could go on for ever
        }
    }
    /// the side that the other corner of a triangle lies on
    fn as_line(&self, i: usize) -> Option<usize> {
        (3 * i..3 * i + 3).find(|&side| {
            let (way, to) = (self.way(side), self.corners[self.tip(side)] - self.corners[self.start(side)]);
            let (thin, on) = (THIN * way.length(), to.dot(way));
            way.cross(to).length() <= thin && on > thin && on < way.dot(way) - thin
        })
    }
    /// edges between triangles that are a piece of a ball go so that there are no dents, or with out < 0 nothing but dents. sides at the
    /// border have no twin
    pub fn rounder(&mut self, out: f64) {
        let mut twins = self.twins();
        let mut todo: Vec<usize> = (0..twins.len()).filter(|&side| twins[side] != NONE && side < twins[side]).collect();
        while let Some(side) = todo.pop() {
            let back = twins[side];
            if back == NONE { continue }
            let (a, x, y) = (self.corners[self.start(side)], self.tip(side), self.tip(back));
            let across = self.across(self.triangles[side / 3]) * out;
            if across.dot(self.corners[y] - a) <= THIN * across.length() || self.corners[x] == self.corners[y] { continue }
            todo.extend(self.swap(&mut twins, side).into_iter().filter(|&one| one != NONE));
        }
    }
}
