// lines, arcs and splines
use crate::*;

/// an arc from center + x towards y, both as long as the radius. first and last: its ends, exactly
#[derive(Clone, Copy)]
pub struct Arch { center: V3, pub x: V3, y: V3, turn: f64, first: V3, last: V3 }

impl Arch {
    pub fn points(&self, off: f64) -> Vec<V3> {
        let steps = (self.turn / TAU * sides(self.x.length(), off) as f64 - SHARE).ceil().max(2.0);
        let between = (1..steps as usize).map(|i| { let (s, c) = (self.turn * i as f64 / steps).sin_cos(); self.center + self.x * c + self.y * s });
        std::iter::once(self.first).chain(between).chain([self.last]).collect()
    }
    /// the arc, if it is more than a point
    pub fn checked(self) -> Or<Arch> { if self.x.length() * self.turn <= SAME { bad("this arc is only a point") } else { Ok(self) } }
    pub fn through(a: V3, b: V3, c: V3) -> Or<Arch> {
        let (u, v) = (b - a, c - a);
        let out = u.cross(v);
        if out.length() <= SHARE * u.length() * v.length() { return bad("these three points lie on a straight line") }
        let center = a + (out.cross(u) * v.dot(v) + v.cross(out) * u.dot(u)) * (0.5 / out.dot(out));
        let x = a - center;
        let y = out.unit().cross(x);
        Ok(Arch { center, x, y, turn: (c - center).dot(y).atan2((c - center).dot(x)).rem_euclid(TAU), first: a, last: c })
    }
    /// at one height. side: 1 for counterclockwise, -1 for clockwise
    pub fn between(a: V3, b: V3, radius: f64, side: f64) -> Or<Arch> {
        if a.z != b.z { return bad("an arc between two points needs both at the same height. Through three points it can lie anywhere") }
        let way = b - a;
        let far = way.length();
        if far == 0.0 || far > 2.0 * radius * (1.0 + SHARE) { return bad(format!("start and end are {} apart, which an arc with r={} cannot join", short_text(far), short_text(radius))) }
        let left = v3(-way.y, way.x, 0.0) * (side / far);
        let x = way * -0.5 - left * (radius * radius - far * far / 4.0).max(0.0).sqrt();
        Ok(Arch { center: a - x, x, y: v3(-x.y, x.x, 0.0) * side, turn: 2.0 * (far / 2.0 / radius).min(1.0).asin(), first: a, last: b })
    }
    pub fn around(center: V3, radius: f64, start: f64, turn: f64) -> Arch {
        let ((s, c), (ends, starts)) = (start.sin_cos(), turn.sin_cos());
        let x = v3(c, s, 0.0) * radius;
        let y = v3(-x.y, x.x, 0.0);
        let first = center + x;
        Arch { center, x, y, turn, first, last: if turn >= TAU { first } else { center + x * starts + y * ends } }
    }
}

/// the points without those that follow one at the same place
pub fn line_through(points: &[V3]) -> Or<Vec<V3>> {
    let out: Vec<V3> = (0..points.len()).filter(|&i| i == 0 || (points[i] - points[i - 1]).length() > SAME).map(|i| points[i]).collect();
    if out.len() < 2 { bad("a line needs two different points") } else { Ok(out) }
}
/// the points of a spline, if one can go through them
pub fn spline_points(points: Vec<V3>, closed: bool) -> Or<Vec<V3>> {
    if around(&points).take(points.len() - !closed as usize).any(|(a, b)| (b - a).length() < SAME) { return bad("two neighboring points of this spline are the same") }
    Ok(points)
}
/// a cubic from each point to the next. slope and bend go on smoothly, and at open ends the bend is 0
pub fn spline_through(given: &[V3], closed: bool, off: f64) -> Vec<V3> {
    let mut p = given.to_vec();
    if closed { p.push(p[0]) }
    let gap: Vec<f64> = p.windows(2).map(|two| (two[1] - two[0]).length().sqrt()).collect(); // the root keeps it calm between points of uneven distance
    let slope: Vec<V3> = p.windows(2).zip(&gap).map(|(two, gap)| (two[1] - two[0]) * (1.0 / gap)).collect();
    let bend = bends(&gap, &slope, closed);
    let mut out = vec![p[0]];
    for (i, &h) in gap.iter().enumerate() {
        let most = bend[i].length().max(bend[i + 1].length()) * h * h;
        let steps = (most / 8.0 / off).sqrt().ceil().max(1.0);
        for k in 1..=steps as usize {
            let t = k as f64 / steps;
            let s = 1.0 - t;
            out.push(p[i] * s + p[i + 1] * t + (bend[i] * (s * s * s - s) + bend[i + 1] * (t * t * t - t)) * (h * h / 6.0));
        }
    }
    out
}
/// the bend at each point. each hangs together with its two neighbors only, so one way there and one back are enough. closed, the
/// first is also the last and not known before: along with the bends goes how much each of them changes with it
fn bends(gap: &[f64], slope: &[V3], closed: bool) -> Vec<V3> {
    let last = gap.len();
    let (mut out, mut change, mut own) = (vec![ZERO; last + 1], vec![0.0; last + 1], vec![1.0; last + 1]);
    if closed { change[0] = 1.0; change[last] = 1.0 }
    for i in 1..last {
        let share = gap[i - 1] / own[i - 1];
        own[i] = 2.0 * (gap[i - 1] + gap[i]) - if i > 1 { share * gap[i - 1] } else { 0.0 };
        out[i] = (slope[i] - slope[i - 1]) * 6.0 - out[i - 1] * share;
        change[i] = -share * change[i - 1];
    }
    for i in (1..last).rev() {
        out[i] = (out[i] - out[i + 1] * gap[i]) * (1.0 / own[i]);
        change[i] = (change[i] - gap[i] * change[i + 1]) / own[i];
    }
    if !closed { return out }
    let (first, end) = (gap[0], gap[last - 1]);
    let rest = (slope[0] - slope[last - 1]) * 6.0 - out[1] * first - out[last - 1] * end;
    let start = rest * (1.0 / (2.0 * (first + end) + first * change[1] + end * change[last - 1]));
    out.iter().zip(change).map(|(&out, change)| out + start * change).collect()
}
