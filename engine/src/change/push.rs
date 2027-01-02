// solid * straight line: the solid itself, plus what the faces that look along the line pass through on the way
use crate::*;
use std::sync::Arc;

/// every point of the solid plus every point from none to `way`. the faces that look along the way are sorted into groups of
/// which no two pass through the same space. each group, the same moved by `way` and walls along its edge are then one closed
/// solid, however many pieces the group is in, and all that is left is to join those to the solid
pub fn pushed_along(solid: &Arc<Solid>, way: V3) -> Arc<Solid> {
    let Mesh { corners, triangles } = &solid.mesh;
    let front: Vec<Triangle> = triangles.iter().copied().filter(|&t| { let across = solid.mesh.across(t); across.dot(way) > SHARE * across.length() * way.length() }).collect();
    if front.is_empty() { return solid.clone() }
    let sweeps = apart_along(corners, &front, way).iter().map(|group| prisms(corners, group, way).solid().into()).collect();
    Arc::new(solid.plus(&union_of(sweeps)).without_crumbs(SAME))
}

/// a triangle as seen along the way, and from how far to how far along it goes
struct Seen { at: [V2; 3], low: V2, high: V2, near: f64, far: f64 }

/// the front triangles in groups, within which what they pass through does not overlap
fn apart_along(corners: &[V3], front: &[Triangle], way: V3) -> Vec<Vec<Triangle>> {
    let (axes, long) = (frame(way), way.length());
    let mut extent = 0.0;
    let seen: Vec<Seen> = front.iter().map(|t| {
        let all = t.map(|i| { let p = corners[i]; v3(axes.x.dot(p), axes.y.dot(p), axes.z.dot(p)) });
        let Box3 { low, high } = box_around(&all);
        extent += (high.x - low.x).max(high.y - low.y);
        Seen { at: all.map(|p| v2(p.x, p.y)), low: v2(low.x, low.y), high: v2(high.x, high.y), near: low.z, far: high.z }
    }).collect();
    let all = seen.iter().fold(EMPTY, |all, one| all.with(v3(one.low.x, one.low.y, 0.0)).with(v3(one.high.x, one.high.y, 0.0)));
    let span = (all.high - all.low).largest();
    let off = SHARE * span;
    // a grid to find what can overlap: cells about twice as wide as a triangle, but not too many of them
    let cell = (2.0 * extent / front.len() as f64).max(span / 256.0).max(TINY);
    let (column, line) = (|x: f64| ((x - all.low.x) / cell) as usize, |y: f64| ((y - all.low.y) / cell) as usize);
    let across = column(all.high.x) + 1;
    let mut grid: Vec<Vec<usize>> = vec![vec![]; across * (line(all.high.y) + 1)];
    let mut group = vec![0; front.len()];
    let (mut out, mut taken): (Vec<Vec<Triangle>>, Vec<bool>) = (vec![], vec![]);
    for i in neighbors_first(front) {
        let one = &seen[i];
        let cells: Vec<usize> = (line(one.low.y)..=line(one.high.y)).flat_map(|y| (column(one.low.x)..=column(one.high.x)).map(move |x| y * across + x)).collect();
        taken.fill(false);
        for &at in &cells { for &k in &grid[at] {
            if taken[group[k]] { continue }
            let two = &seen[k];
            // neighbors never cover each other, as both face the same way
            if one.near <= two.far + long + off && two.near <= one.far + long + off && !are_neighbors(front[i], front[k]) && meet(one, two, off) { taken[group[k]] = true }
        } }
        let free = taken.iter().position(|&taken| !taken).unwrap_or_else(|| { out.push(vec![]); taken.push(false); out.len() - 1 });
        group[i] = free;
        out[free].push(front[i]);
        for at in cells { grid[at].push(i) }
    }
    out
}
fn all_sides(triangles: &[Triangle]) -> Map<Side, usize> { triangles.iter().flat_map(|t| around(t)).enumerate().map(|(i, side)| (side, i)).collect() }
/// the numbers of the triangles, each soon after one that it shares an edge with, so that a group gets few edges
fn neighbors_first(triangles: &[Triangle]) -> Vec<usize> {
    let beside = all_sides(triangles);
    let (mut out, mut found, mut next) = (Vec::with_capacity(triangles.len()), vec![false; triangles.len()], 0);
    for first in 0..triangles.len() {
        if found[first] { continue }
        found[first] = true;
        out.push(first);
        while next < out.len() {
            for (a, b) in around(&triangles[out[next]]) {
                if let Some(i) = beside.get(&(b, a)).map(|side| side / 3) && !found[i] { found[i] = true; out.push(i) }
            }
            next += 1;
        }
    }
    out
}
fn are_neighbors(one: Triangle, two: Triangle) -> bool { one.iter().filter(|a| two.contains(a)).count() == 2 }
/// whether two counterclockwise triangles cover common ground, or have part of an edge in common: there their walls would lie on
/// each other, which is only right between neighbors
fn meet(one: &Seen, two: &Seen, off: f64) -> bool {
    if one.low.x > two.high.x + off || two.low.x > one.high.x + off || one.low.y > two.high.y + off || two.low.y > one.high.y + off { return false }
    // not if all of one lies beyond an edge of the other
    let mut apart = false;
    for (one, two) in [(one, two), (two, one)] { for (from, to) in around(&one.at) {
        let long = (to - from).length();
        if long <= off { continue }
        let way = (to - from) * (1.0 / long);
        let far = two.at.map(|p| (way.cross(p - from), way.dot(p - from)));
        if far.iter().any(|one| one.0 > off) { continue }
        apart = true;
        // two corners of the other on this line, and these reach along the edge
        for ((u, p), (v, q)) in around(&far) { if u >= -off && v >= -off && p.max(q).min(long) - p.min(q).max(0.0) > off { return true } }
    } }
    !apart
}

/// what triangles pass through on their way: themselves turned over, themselves moved, and walls along their edge
fn prisms(corners: &[V3], triangles: &[Triangle], way: V3) -> Mesh {
    // where triangles only meet in a corner, each side needs one of its own
    let (beside, sides, count) = (all_sides(triangles), triangles.as_flattened(), 3 * triangles.len());
    let other: Vec<Option<usize>> = (0..count).map(|i| beside.get(&(sides[next_side(i)], sides[i])).copied()).collect();
    let name = groups(count, other.iter().enumerate().filter_map(|(i, other)| other.map(|side| (i, next_side(side)))));
    let (mut number, mut own) = (vec![0; count], vec![]); // own: which corner of the solid each new one is
    for i in 0..count { if name[i] == i { number[i] = own.len(); own.push(sides[i]) } }
    let q = own.len();
    let made = own.iter().map(|&i| corners[i]).chain(own.iter().map(|&i| corners[i] + way)).collect();
    let mut out = Vec::with_capacity(2 * triangles.len());
    for i in 0..triangles.len() { let t = [3 * i, 3 * i + 1, 3 * i + 2].map(|side| number[name[side]]); out.push(flip(t)); out.push(t.map(|v| v + q)) }
    for i in (0..count).filter(|&i| other[i].is_none()) {
        let (a, b) = (number[name[i]], number[name[next_side(i)]]);
        // the diagonal of a wall depends only on the edge, so that the walls of two groups are the same triangles
        out.extend(if own[a] < own[b] { [[a, b, b + q], [a, b + q, a + q]] } else { [[a, b, a + q], [b, b + q, a + q]] });
    }
    Mesh { corners: made, triangles: out }
}
