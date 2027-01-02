// all shapes that Python holds, and how each is made from others: every one is a node, and Python knows its number
use crate::*;
use std::sync::Arc;

/// how a shape is made. a and b: the numbers of others
pub enum Make {
    Given,
    Disc { radius: f64 },
    Sphere { radius: f64 },
    Thread { radius: f64, pitch: f64, length: f64 },
    Cone { r1: f64, r2: f64, h: f64 },
    Arched(Arch),
    Spline { points: Vec<V3>, closed: bool },
    Path { strokes: Vec<Stroke>, closed: bool },
    Text { letters: Vec<Vec<Vec<Pull>>> },
    Add { a: usize, b: usize },
    Cut { a: usize, b: usize, how: How },
    Times { a: usize, b: usize },
    Placed { a: usize, by: Placing },
    Hull(Vec<usize>),
    Revolve { a: usize, angle: f64 },
    Twist { a: usize, angle: f64 },
    Shrink { a: usize, by: f64 },
    Soften { a: usize, deep: f64, by: f64 },
}
use Make::*;

/// a shape as drawn for something that makes it this much larger later. fine: how much that can be before its circles need more sides
pub struct Drawn { pub larger: f64, pub fine: f64, pub shape: Arc<Shape> }

pub struct Node {
    pub make: Make,
    pub kind: Kind,
    pub round: bool, // whether it has to be drawn again when it gets larger
    pub depth: usize, // how many steps of + - & and moves lead here
    pub off: f64, // mm that a curve may be off at its final size
    pub held: usize, // how often Python holds it
    pub parents: usize, // how many others are made from it
    pub drawn: Vec<Drawn>,
    pub key: Vec<u64>, // under which it is known, if it is
}

/// off: mm that a curve may be off in what is made from now on. Python says it before the first shape. nodes: the first is
/// the empty shape. free: places of nodes that are gone. answer: what the last call has to say. known: simple shapes by
/// what makes them, so that 400 equal holes are one
#[derive(Default)]
pub struct Graph { pub off: f64, pub nodes: Vec<Node>, pub free: Vec<usize>, pub answer: Vec<u8>, pub known: Map<Vec<u64>, usize> }

impl Make {
    pub fn args(&self) -> Vec<usize> {
        match self {
            &Add { a, b } | &Times { a, b } | &Cut { a, b, .. } => vec![a, b],
            &Placed { a, .. } | &Revolve { a, .. } | &Twist { a, .. } | &Shrink { a, .. } | &Soften { a, .. } => vec![a],
            Hull(all) => all.clone(),
            _ => vec![],
        }
    }
    fn is_round(&self) -> bool { !matches!(self, Given | Add { .. } | Cut { .. } | Times { .. } | Placed { .. } | Hull(_)) }
}
impl Graph {
    pub fn kind(&self, id: usize) -> &Kind { &self.nodes[id].kind }
    /// what a shape will have of each dimension, if that is clear without working it out
    fn known_kind(&self, make: &Make) -> Option<Kind> {
        let solid = || Some(Kind { solid: true, ..Kind::default() });
        match *make {
            Add { a, b } => self.go_together(a, b).then(|| self.kind(a).clone()),
            Cut { a, .. } => Some(self.kind(a).clone()),
            Sphere { .. } | Cone { .. } | Thread { .. } | Twist { .. } => solid(),
            Disc { .. } | Text { .. } => Some(Kind { planes: vec![GROUND], ..Kind::default() }),
            Arched(_) | Spline { .. } => Some(Kind { curves: true, ..Kind::default() }),
            Times { a, b } if self.is_solid_times(a, b) || self.is_pulled_up(a, b) || self.is_pulled_up(b, a) => solid(),
            Placed { a, by } => {
                let mut kind = self.kind(a).clone();
                for plane in &mut kind.planes { *plane = plane.turned(&by.turn).0.moved(by.move_by) }
                Some(kind)
            }
            _ => None,
        }
    }
    /// a solid times anything is one
    fn is_solid_times(&self, a: usize, b: usize) -> bool { let (one, two) = (self.kind(a), self.kind(b)); one.count() == 1 && two.count() == 1 && (one.solid || two.solid) }
    /// a flat times one straight line that leads out of its plane
    fn is_pulled_up(&self, flat: usize, line: usize) -> bool {
        let (one, two) = (self.kind(flat), &self.nodes[line]);
        if one.count() != 1 || one.planes.len() != 1 || two.kind.count() != 1 || !two.kind.curves || two.drawn.is_empty() { return false }
        matches!(&two.drawn[0].shape.curves[..], [curve] if curve.len() == 2 && one.planes[0].is_left_by(curve[1] - curve[0]))
    }
    /// two solids and nothing else, or two flats in the same plane
    pub fn go_together(&self, a: usize, b: usize) -> bool {
        let (one, two) = (self.kind(a), self.kind(b));
        one.count() == 1 && two.count() == 1 && (one.solid && two.solid || matches!((&one.planes[..], &two.planes[..]), ([p], [q]) if p.same(q)))
    }

    /// a shape that needs no others
    pub fn given(&mut self, shape: impl Into<Shape>) -> usize {
        let shape = shape.into();
        let id = self.insert(Given, shape.kind());
        self.nodes[id].drawn.push(Drawn { larger: 1.0, fine: f64::INFINITY, shape: shape.into() });
        id
    }
    /// a shape that is drawn when something needs it, unless its dimension is not clear before. what can still go wrong in
    /// drawn_from must not have a known kind, as mistakes have to show right away
    pub fn made(&mut self, make: Make) -> Or<usize> {
        if let Some(kind) = self.known_kind(&make) { return Ok(self.insert(make, kind)) }
        let id = self.insert(make, Kind::default());
        match self.shape(id) {
            Ok(shape) => { self.nodes[id].kind = shape.kind(); Ok(id) }
            Err(bad) => { self.release(id); Err(bad) }
        }
    }
    fn insert(&mut self, make: Make, kind: Kind) -> usize {
        let args = make.args();
        let round = make.is_round() || args.iter().any(|&a| self.nodes[a].round);
        let depth = match make { Add { a, .. } | Placed { a, .. } | Cut { a, .. } => self.nodes[a].depth + 1, _ => 0 };
        for a in args { self.nodes[a].parents += 1 }
        let node = Node { make, kind, round, depth, off: self.off, held: 1, parents: 0, drawn: vec![], key: vec![] };
        if let Some(id) = self.free.pop() { self.nodes[id] = node; id } else { self.nodes.push(node); self.nodes.len() - 1 }
    }

    /// from now on this is what the key stands for
    pub fn know(&mut self, id: usize, key: Vec<u64>) { self.nodes[id].key = key.clone(); self.known.insert(key, id); }
    pub fn hold(&mut self, id: usize) -> usize { self.nodes[id].held += 1; id }
    pub fn release(&mut self, id: usize) { self.nodes[id].held -= 1; if self.nodes[id].held + self.nodes[id].parents == 0 { self.sweep(vec![id]) } }
    /// how it is made and its key are forgotten. gives back those that nothing needs any more, each once, also if it was there twice as in a + a
    fn let_go(&mut self, id: usize) -> Vec<usize> {
        let mut args = std::mem::replace(&mut self.nodes[id].make, Given).args();
        let key = std::mem::take(&mut self.nodes[id].key);
        if !key.is_empty() { self.known.remove(&key); }
        args.retain(|&a| { let node = &mut self.nodes[a]; node.parents -= 1; node.held + node.parents == 0 });
        args
    }
    /// throws these away, and what only they needed
    fn sweep(&mut self, mut todo: Vec<usize>) { while let Some(id) = todo.pop() { self.nodes[id].drawn.clear(); self.free.push(id); let more = self.let_go(id); todo.extend(more) } }
    /// a shape that is never drawn again needs what it is made from no more
    pub fn forget_make(&mut self, id: usize) { let gone = self.let_go(id); self.sweep(gone) }
}
