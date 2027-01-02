// a map that keeps its entries in a list, in the order they came in, so nothing depends on a random seed. the last one fills the place of one that goes
use std::hash::{Hash, Hasher};

pub struct Map<K, V> { entries: Vec<(K, V)>, table: Vec<u32> }
pub type Set<K> = Map<K, ()>;
const FREE: u32 = u32::MAX;

#[derive(Default)]
struct Mixed(u64);
impl Hasher for Mixed {
    #[inline] fn write_u64(&mut self, x: u64) { self.0 = (self.0.rotate_left(26) ^ x).wrapping_mul(0x9e37_79b9_7f4a_7c15) }
    #[inline] fn write_usize(&mut self, x: usize) { self.write_u64(x as u64) }
    #[inline] fn write_i64(&mut self, x: i64) { self.write_u64(x as u64) }
    fn write(&mut self, all: &[u8]) { for part in all.chunks(8) { let mut x = [0; 8]; x[..part.len()].copy_from_slice(part); self.write_u64(u64::from_le_bytes(x)) } }
    #[inline] fn finish(&self) -> u64 { self.0 ^ self.0 >> 32 }
}

impl<K, V> Default for Map<K, V> { fn default() -> Self { Map { entries: vec![], table: vec![] } } }
impl<K: Hash + Eq, V> Map<K, V> {
    #[inline] fn home(&self, key: &K) -> usize { let mut h = Mixed::default(); key.hash(&mut h); h.finish() as usize & (self.table.len() - 1) }
    /// the place in the table where a key is, or would be
    #[inline] fn find(&self, key: &K) -> usize {
        let mut at = self.home(key);
        while self.table[at] != FREE && self.entries[self.table[at] as usize].0 != *key { at = (at + 1) & (self.table.len() - 1) }
        at
    }
    #[inline] pub fn index(&self, key: &K) -> Option<usize> {
        if self.entries.is_empty() { return None }
        Some(self.table[self.find(key)]).filter(|&i| i != FREE).map(|i| i as usize)
    }
    #[inline] pub fn get(&self, key: &K) -> Option<&V> { self.index(key).map(|i| &self.entries[i].1) }
    #[inline] pub fn get_mut(&mut self, key: &K) -> Option<&mut V> { self.index(key).map(|i| &mut self.entries[i].1) }
    #[inline] pub fn contains(&self, key: &K) -> bool { self.index(key).is_some() }
    pub fn len(&self) -> usize { self.entries.len() }
    pub fn is_empty(&self) -> bool { self.entries.is_empty() }
    pub fn iter(&self) -> impl Iterator<Item = (&K, &V)> { self.entries.iter().map(|(k, v)| (k, v)) }
    pub fn keys(&self) -> impl Iterator<Item = &K> { self.entries.iter().map(|one| &one.0) }
    pub fn values(&self) -> impl Iterator<Item = &V> { self.entries.iter().map(|one| &one.1) }
    /// whether the key is new
    #[inline] pub fn insert(&mut self, key: K, value: V) -> bool {
        let (count, mut value) = (self.entries.len(), Some(value));
        let place = self.entry(key, || value.take().unwrap());
        if let Some(value) = value { *place = value }
        self.entries.len() > count
    }
    /// the value of a key. a new one starts as `value` says
    #[inline] pub fn entry(&mut self, key: K, value: impl FnOnce() -> V) -> &mut V {
        if 2 * self.entries.len() >= self.table.len() { self.grow() }
        let at = self.find(&key);
        if self.table[at] == FREE { self.table[at] = self.entries.len() as u32; self.entries.push((key, value())) }
        &mut self.entries[self.table[at] as usize].1
    }
    fn grow(&mut self) {
        self.table = vec![FREE; (2 * self.table.len()).max(16)];
        for i in 0..self.entries.len() {
            let mut at = self.home(&self.entries[i].0);
            while self.table[at] != FREE { at = (at + 1) & (self.table.len() - 1) }
            self.table[at] = i as u32;
        }
    }
    pub fn remove(&mut self, key: &K) -> Option<V> {
        let i = self.index(key)?;
        let (mut hole, all) = (self.find(key), self.table.len() - 1);
        let mut at = (hole + 1) & all;
        while self.table[at] != FREE { // one that would not be found across the hole moves into it
            let home = self.home(&self.entries[self.table[at] as usize].0);
            if at.wrapping_sub(home) & all >= at.wrapping_sub(hole) & all { self.table[hole] = self.table[at]; hole = at }
            at = (at + 1) & all;
        }
        self.table[hole] = FREE;
        let last = self.entries.len() - 1;
        if i != last { let at = self.find(&self.entries[last].0); self.table[at] = i as u32 }
        Some(self.entries.swap_remove(i).1)
    }
}
impl<K: Hash + Eq, V> FromIterator<(K, V)> for Map<K, V> { fn from_iter<T: IntoIterator<Item = (K, V)>>(all: T) -> Self { let mut out = Map::default(); for (k, v) in all { out.insert(k, v); } out } }

#[test]
fn like_a_map() {
    let (mut mine, mut theirs, mut seed) = (Map::default(), std::collections::HashMap::new(), 1u64);
    for _ in 0..200000 {
        seed = seed * 48271 % 2147483647;
        let key = [seed % 500 * 4096, seed % 3];
        if seed / 7 % 3 == 0 { assert_eq!(mine.remove(&key), theirs.remove(&key)) } else { assert_eq!(mine.insert(key, seed), theirs.insert(key, seed).is_none()) }
        assert!(mine.len() == theirs.len() && mine.get(&key) == theirs.get(&key));
    }
    for (key, value) in &theirs { assert_eq!(mine.get(key), Some(value)) }
}
