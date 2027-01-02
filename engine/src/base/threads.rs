// work that can be done side by side
use std::ops::Range;
use std::sync::{OnceLock, atomic::{AtomicUsize, Ordering::Relaxed}};

thread_local! { static BUSY: std::cell::Cell<bool> = const { std::cell::Cell::new(false) } } // parts of parts would only get in each other's way

pub fn threads() -> usize {
    static COUNT: OnceLock<usize> = OnceLock::new();
    if BUSY.get() || cfg!(target_family = "wasm") { 1 } else { *COUNT.get_or_init(|| std::env::var("SABER_THREADS").ok().and_then(|n| n.parse().ok()).unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get()))) }
}
/// what `work` makes of each part of 0..count, in order. so nothing depends on how many parts there are. least: what is worth a thread
pub fn in_parts<T: Send>(count: usize, least: usize, work: impl Fn(Range<usize>) -> T + Sync) -> Vec<T> {
    let parts = (8 * threads()).min(count / least.max(1));
    if threads() == 1 || parts < 2 { return vec![work(0..count)] }
    let next = AtomicUsize::new(0);
    let some = || {
        let (was, mut out) = (BUSY.replace(true), vec![]);
        loop { let i = next.fetch_add(1, Relaxed); if i >= parts { break } out.push((i, work(count * i / parts..count * (i + 1) / parts))) }
        BUSY.set(was);
        out
    };
    let mut all = std::thread::scope(|scope| {
        let others: Vec<_> = (1..threads().min(parts)).map(|_| scope.spawn(some)).collect();
        let mut all = some();
        for one in others { all.extend(one.join().unwrap_or_else(|mistake| std::panic::resume_unwind(mistake))) }
        all
    });
    all.sort_unstable_by_key(|one| one.0);
    all.into_iter().map(|one| one.1).collect()
}
/// the same for one thing at a time
pub fn side_by_side<T: Send>(count: usize, least: usize, work: impl Fn(usize) -> T + Sync) -> Vec<T> {
    let mut all = in_parts(count, least, |part| part.map(&work).collect::<Vec<T>>());
    if all.len() == 1 { all.pop().unwrap() } else { all.into_iter().flatten().collect() }
}
