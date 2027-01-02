// many + - & and moves after each other, worked out in one go
use crate::*;
use Make::*;

/// a - b, a + b or a & b on the way to a shape, and where that is moved afterwards
struct Step { how: How, other: usize, larger: f64, way: Placing }
/// one shape with steps that can be done in one go, the last one first
struct Chain { base: usize, larger: f64, steps: Vec<Step>, way: Placing }

impl Graph {
    fn is_step(&self, id: usize) -> bool {
        let Node { kind, make, .. } = &self.nodes[id];
        let simple = kind.count() == 1 && (kind.solid || kind.planes.len() == 1);
        match make { Add { .. } | Cut { .. } => simple, Placed { by, .. } => simple && (kind.solid || by.turn == IDENTITY), _ => false }
    }
    /// back from a shape to the first one that is done, or that others go on from too, so that it is worth to be kept
    fn chain(&self, id: usize, larger: f64) -> Chain {
        let mut out = Chain { base: id, larger, steps: vec![], way: STAY };
        while self.is_step(out.base) && (out.base == id || self.nodes[out.base].parents < 2 && !self.is_drawn(out.base, out.larger)) {
            let (a, step) = match self.nodes[out.base].make {
                Add { a, b } => (a, Some((How::Add, b))),
                Cut { a, b, how } => (a, Some((how, b))),
                Placed { a, by } => { out.way = by.then(&out.way); out.larger *= by.turn.stretch(); (a, None) }
                _ => break,
            };
            if let Some((how, other)) = step { out.steps.push(Step { how, other, larger: self.fine(other, out.larger), way: out.way }) }
            out.base = a;
            out.larger = self.fine(a, out.larger);
        }
        out
    }
    /// the shapes that have to be drawn before this one, and how fine
    pub fn needed(&self, id: usize, larger: f64) -> Vec<(usize, f64)> {
        if self.is_step(id) {
            let chain = self.chain(id, larger);
            return std::iter::once((chain.base, chain.larger)).chain(chain.steps.iter().map(|step| (step.other, step.larger))).collect();
        }
        let inner = match self.nodes[id].make { Placed { by, .. } => larger * by.turn.stretch(), _ => larger };
        self.nodes[id].make.args().into_iter().map(|a| (a, self.fine(a, inner))).collect()
    }
    pub fn worked_out(&self, id: usize, larger: f64) -> Or<Shape> {
        if !self.is_step(id) {
            let args: Vec<&Shape> = self.needed(id, larger).iter().map(|one| &*self.drawn(one.0, one.1).shape).collect();
            return drawn_from(&self.nodes[id].make, &args, self.nodes[id].off / larger);
        }
        let chain = self.chain(id, larger);
        let base = &self.drawn(chain.base, chain.larger).shape;
        if chain.steps.is_empty() { return Ok(base.placed(&chain.way)) }
        Ok(if self.nodes[id].kind.solid { self.solid_chain(chain, base) } else { self.flat_chain(chain, base) })
    }
    /// moves along the way are passed on to what is added or cut. what only shifts is shifted first, so that numbers stay exact.
    /// what turns is turned last, as faces along the axes are easier
    fn solid_chain(&self, Chain { mut steps, way, .. }: Chain, base: &Shape) -> Shape {
        let turns = way.turn != IDENTITY;
        let inverse = way.turn.inverse();
        let back = Placing { turn: inverse, move_by: ZERO - way.move_by.at(&inverse) };
        let mut shape = base.placed(if turns { &STAY } else { &way });
        steps.reverse();
        for steps in steps.chunk_by(|a, b| a.how == b.how) { // those together that do the same
            let mut all = vec![shape];
            for step in steps { all.push(self.drawn(step.other, step.larger).shape.placed(&if turns { step.way.then(&back) } else { step.way })) }
            shape = solids_together(&all, steps[0].how);
        }
        if turns { shape.placed(&way) } else { shape }
    }
    fn flat_chain(&self, Chain { mut steps, way, .. }: Chain, base: &Shape) -> Shape {
        let Some(flat) = base.flats.first() else { return Shape::default() };
        let Flat { mut outline, plane } = flat.placed(&way);
        steps.reverse();
        for steps in steps.chunk_by(|a, b| a.how == b.how) {
            let mut others = vec![];
            for step in steps { for flat in &self.drawn(step.other, step.larger).shape.flats { others.push(plane.view(&flat.placed(&step.way))) } }
            outline = outline.combined(&others, steps[0].how);
        }
        Flat { outline, plane }.into()
    }
}
