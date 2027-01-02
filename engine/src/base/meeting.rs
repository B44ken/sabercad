// which of many boxes meet
use crate::*;

const FEW: usize = 2000; // pairs that are looked at one by one
const MANY: usize = 4000; // boxes that are worth a thread

/// what `each` finds in the pairs of a box from one list and a box from the other that meet, each pair once. of two equal lists the second one goes in order
pub fn meeting<T: Send>(one: &[Box3], two: &[Box3], each: impl Fn(usize, usize) -> Option<T> + Sync) -> Vec<T> {
    let (a, b) = (around_all(one), around_all(two));
    let some: Vec<usize> = (0..one.len()).filter(|&i| one[i].meets(&b)).collect();
    let others: Vec<usize> = (0..two.len()).filter(|&k| two[k].meets(&a)).collect();
    if some.len() * others.len() <= FEW || some.len().min(others.len()) < 4 {
        return some.iter().flat_map(|&i| others.iter().map(move |&k| (i, k))).filter(|&(i, k)| one[i].meets(&two[k])).filter_map(|(i, k)| each(i, k)).collect();
    }
    let swap = some.len() < others.len();
    let (boxes, these, tree) = if swap { (one, some, Tree::of(two, &others)) } else { (two, others, Tree::of(one, &some)) };
    in_parts(these.len(), MANY, |part| {
        let (mut out, mut todo) = (vec![], vec![]);
        for &i in &these[part] { tree.search(&boxes[i], &mut todo, |k| out.extend(if swap { each(i, k) } else { each(k, i) })) }
        out
    }).into_iter().flatten().collect()
}
/// the same for every pair of one list, the first in order being the first one
pub fn meeting_others<T: Send>(boxes: &[Box3], each: impl Fn(usize, usize) -> Option<T> + Sync) -> Vec<T> {
    if boxes.len() < 2 { return vec![] }
    let tree = Tree::of(boxes, &(0..boxes.len()).collect::<Vec<_>>());
    let mut todo = vec![(tree.levels.len() - 1, 0, 0)]; // the last one is next
    if boxes.len() > 2 * MANY && threads() > 1 { while todo[0].0 > 1 && todo.len() < 64 * threads() { todo = todo.iter().flat_map(|&pair| { let mut out = vec![]; tree.below(pair, &mut out); out }).collect() } }
    todo.reverse();
    in_parts(todo.len(), 16, |part| {
        let mut out = vec![];
        for &pair in &todo[part] {
            let mut todo = vec![pair];
            while let Some((level, one, two)) = todo.pop() {
                if level > 0 { tree.below((level, one, two), &mut todo); continue }
                let (i, k) = (tree.names[one] as usize, tree.names[two] as usize);
                if i != k && tree.boxes[one].meets(&tree.boxes[two]) { out.extend(each(i.min(k), i.max(k))) }
            }
        }
        out
    }).into_iter().flatten().collect()
}
fn around_all(boxes: &[Box3]) -> Box3 { boxes.iter().fold(EMPTY, |all, one| all.around(one)) }

/// four boxes, a bit larger than they are: low and then -high, for x, y and z. so both sides of a question look the same
#[derive(Clone, Copy)]
struct Four([[f32; 4]; 6]);
#[inline] fn a_bit_less(x: f64) -> f32 { let out = x as f32; out - out.abs() * f32::EPSILON - f32::MIN_POSITIVE }
impl Four {
    const EMPTY: Four = Four([[f32::INFINITY; 4]; 6]);
    fn of(all: &[Box3]) -> Four {
        let mut out = Four::EMPTY;
        for (i, Box3 { low, high }) in all.iter().enumerate() { for (k, x) in [low.x, low.y, low.z, -high.x, -high.y, -high.z].into_iter().enumerate() { out.0[k][i] = a_bit_less(x) } }
        out
    }
    /// which of them a box meets that is asked about as `asking` says
    #[inline] fn meet(&self, ask: &[f32; 6]) -> [bool; 4] {
        let mut out = [true; 4];
        for (row, x) in self.0.iter().zip(ask) { for i in 0..4 { out[i] &= row[i] <= *x } }
        out
    }
    #[inline] fn asking(&self, i: usize) -> [f32; 6] { let [a, b, c, d, e, f] = &self.0; [-d[i], -e[i], -f[i], -a[i], -b[i], -c[i]] }
}

/// boxes in an order where neighbors are close, then a box around each four of these, and so on up to a single one. fours: the
/// boxes of a level but the last one, from where `levels` says
struct Tree { boxes: Vec<Box3>, fours: Vec<Four>, levels: Vec<usize>, names: Vec<u32> }
impl Tree {
    fn of(boxes: &[Box3], which: &[usize]) -> Tree {
        let around = which.iter().fold(EMPTY, |all, &i| all.with(boxes[i].low + boxes[i].high));
        let fine = 1023.0 / (around.high - around.low).largest().max(TINY);
        let mut order: Vec<u64> = which.iter().map(|&i| (near_code((boxes[i].low + boxes[i].high - around.low) * fine) as u64) << 32 | i as u64).collect();
        order.sort_unstable();
        let boxes: Vec<Box3> = order.iter().map(|&one| boxes[one as u32 as usize]).collect();
        let mut out = Tree { fours: Vec::with_capacity(boxes.len() / 3 + 8), levels: vec![0], names: order.iter().map(|&one| one as u32).collect(), boxes };
        let mut above: Vec<Box3> = vec![];
        loop {
            let level = if above.is_empty() { &out.boxes } else { &above };
            if level.len() == 1 { return out }
            out.fours.extend(level.chunks(4).map(Four::of));
            out.levels.push(out.fours.len());
            above = level.chunks(4).map(around_all).collect();
        }
    }
    /// the pairs of boxes, a level further down, in two boxes that meet
    #[inline] fn below(&self, (level, one, two): (usize, usize, usize), out: &mut Vec<(usize, usize, usize)>) {
        let from = self.levels[level - 1];
        let (a, b) = (&self.fours[from + one], &self.fours[from + two]);
        for i in 0..4 {
            let hits = b.meet(&a.asking(i));
            for k in if one == two { i } else { 0 }..4 { if hits[k] { out.push((level - 1, 4 * one + i, 4 * two + k)) } }
        }
    }
    /// the boxes that meet this one
    fn search(&self, one: &Box3, todo: &mut Vec<(usize, usize)>, mut each: impl FnMut(usize)) {
        let ask = Four::of(&[*one]).asking(0);
        todo.push((self.levels.len() - 1, 0));
        while let Some((level, at)) = todo.pop() {
            if level == 0 { each(self.names[at] as usize); continue } // the only one
            let hits = self.fours[self.levels[level - 1] + at].meet(&ask);
            if level > 1 { for i in 0..4 { if hits[i] { todo.push((level - 1, 4 * at + i)) } } continue }
            for i in (0..4).rev() { if hits[i] && self.boxes[4 * at + i].meets(one) { each(self.names[4 * at + i] as usize) } }
        }
    }
}
/// a number whose bits are those of x, y and z in turn
fn near_code(p: V3) -> u32 { spread(p.x as u32) | spread(p.y as u32) << 1 | spread(p.z as u32) << 2 }
fn spread(n: u32) -> u32 {
    let a = (n | n << 16) & 0x30000ff;
    let b = (a | a << 8) & 0x300f00f;
    let c = (b | b << 4) & 0x30c30c3;
    (c | c << 2) & 0x9249249
}
