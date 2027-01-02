// the C functions that Python calls, see saber/core/engine.py
use crate::*;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::slice::from_raw_parts;

/// every call gives a number: 0 or more if it went well, and less if not, then the message is the answer and this is how many
/// bytes it has, with a minus. after a mistake in here nothing can be trusted any more, and all calls give this. no message is this short
const BROKEN: i64 = -1;
/// a graph holds all shapes, and a shape is a number in it. none after a mistake
type Held = Option<Graph>;

#[unsafe(no_mangle)] pub extern "C" fn saber_open() -> *mut Held {
    let empty = Node { make: Make::Given, kind: Kind::default(), round: false, depth: 0, off: 0.0, held: 1, parents: 0, drawn: vec![Drawn { larger: 1.0, fine: f64::INFINITY, shape: Default::default() }], key: vec![] };
    Box::into_raw(Box::new(Some(Graph { nodes: vec![empty], ..Graph::default() })))
}
unsafe fn list<'a, T>(at: *const T, count: usize) -> &'a [T] { if count == 0 { &[] } else { unsafe { from_raw_parts(at, count) } } }
fn call(held: &mut Held, work: impl FnOnce(&mut Graph) -> Or<i64>) -> i64 {
    let Some(mut graph) = held.take() else { return BROKEN };
    let Ok(out) = catch_unwind(AssertUnwindSafe(|| work(&mut graph).unwrap_or_else(|Bad(text)| { graph.answer = text.into_bytes(); -(graph.answer.len() as i64) }))) else { return BROKEN };
    *held = Some(graph);
    out
}
fn numbers(shapes: &[u64]) -> Vec<usize> { shapes.iter().map(|&one| one as usize).collect() }

/// a new shape. what: its name in api/make.rs
/// # Safety
/// every list has to be as long as the number after it says, here and below
#[allow(clippy::too_many_arguments)]
#[unsafe(no_mangle)] pub unsafe extern "C" fn saber_make(held: &mut Held, what: *const u8, a: usize, shapes: *const u64, b: usize, n: *const f64, c: usize, text: *const u8, d: usize, font: *const u8, e: usize) -> i64 {
    let (what, shapes, n, text, font) = unsafe { (list(what, a), list(shapes, b), list(n, c), list(text, d), list(font, e)) };
    call(held, |graph| Ok(graph.make(&String::from_utf8_lossy(what), &numbers(shapes), n, &String::from_utf8_lossy(text), font)? as i64))
}
/// something about a shape. the answer has as many bytes as this gives
/// # Safety
/// as above
#[unsafe(no_mangle)] pub unsafe extern "C" fn saber_ask(held: &mut Held, what: *const u8, a: usize, shapes: *const u64, b: usize) -> i64 {
    let (what, shapes) = unsafe { (list(what, a), list(shapes, b)) };
    call(held, |graph| { graph.answer = graph.ask(&String::from_utf8_lossy(what), shapes[0] as usize)?; Ok(graph.answer.len() as i64) })
}
/// # Safety
/// as above
#[unsafe(no_mangle)] pub unsafe extern "C" fn saber_answer(held: &Held, into: *mut u8, size: usize) {
    if let Some(graph) = held { let size = size.min(graph.answer.len()); unsafe { graph.answer.as_ptr().copy_to(into, size) } }
}
#[unsafe(no_mangle)] pub extern "C" fn saber_drop(held: &mut Held, shape: u64) { call(held, |graph| { graph.release(shape as usize); Ok(0) }); }

/// room for a list that a page hands over
#[cfg(target_family = "wasm")]
#[unsafe(no_mangle)] pub extern "C" fn saber_room(size: usize) -> *mut u64 { Box::into_raw(vec![0u64; size.div_ceil(8)].into_boxed_slice()).cast() }
/// # Safety
/// only what saber_room gave, and its size
#[cfg(target_family = "wasm")]
#[unsafe(no_mangle)] pub unsafe extern "C" fn saber_free(at: *mut u64, size: usize) { drop(unsafe { Box::from_raw(std::ptr::slice_from_raw_parts_mut(at, size.div_ceil(8))) }) }
