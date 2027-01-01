// saber's engine, for a page, a web worker or node. it does what saber/core/engine.py does with the library
const BROKEN = 'a mistake in the engine of saber itself, please report it. The engine has to be loaded again'

export async function load() {
  const { instance: { exports: c } } = await WebAssembly.instantiate(await file())
  c.__wasm_call_ctors()
  const graph = c.saber_open()
  let broken = false

  const room = size => c.blood_alloc(size || 1, 16) >>> 0
  // calls with lists that lie in the engine's memory meanwhile, each as its place and its length
  function call(name, ...lists) {
    if (broken) throw new Error(BROKEN)
    const places = lists.map(list => room(list.byteLength))
    try {
      lists.forEach((list, i) => new Uint8Array(c.memory.buffer, places[i]).set(bytes(list)))
      const out = Number(c[name](graph, ...lists.flatMap((list, i) => [places[i], list.length])))
      lists.forEach((list, i) => c.blood_free(places[i], list.byteLength || 1))
      return out
    } catch (error) {
      broken = true
      throw new Error(BROKEN, { cause: error })
    }
  }
  function checked(out) {
    if (out < 0) throw new Error(new TextDecoder().decode(answer(-out)))
    return out
  }
  function answer(size) {
    const place = room(size)
    c.saber_answer(graph, place, size)
    const out = new Uint8Array(c.memory.buffer, place, size).slice()
    c.blood_free(place, size || 1)
    return out
  }
  return {
    /** the number of a new shape */
    make: (what, shapes = [], numbers = [], text = '', font = new Uint8Array()) =>
      checked(call('saber_make', utf8(what), whole(shapes), Float64Array.from(numbers), utf8(text), font)),
    /** something about shapes, as bytes */
    ask: (what, shapes) => answer(checked(call('saber_ask', utf8(what), whole(shapes)))),
    drop(shape) { if (!broken) c.saber_drop(graph, BigInt(shape)) },
  }
}

const utf8 = text => new TextEncoder().encode(text)
const whole = shapes => BigUint64Array.from(shapes, BigInt)
const bytes = list => new Uint8Array(list.buffer, list.byteOffset, list.byteLength)

async function file() {
  const at = new URL('./engine.wasm', import.meta.url)
  if (at.protocol === 'file:') return (await import('node:fs/promises')).readFile(at)
  const got = await fetch(at)
  if (!got.ok) throw new Error(`engine.wasm: ${got.status} ${got.statusText}`)
  return got.arrayBuffer()
}
