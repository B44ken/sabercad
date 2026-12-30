// answers what web/tests/engine.py asks. first how many bytes come, then JSON
import { readSync, writeSync } from 'node:fs'
import { load } from '../engine.js'

const engine = await load()
function read(size) {
  const out = Buffer.alloc(size)
  for (let had = 0; had < size;) {
    const more = readSync(0, out, had, size - had)
    if (!more) process.exit()
    had += more
  }
  return out
}
function write(kind, bytes) {
  const out = Buffer.concat([Buffer.alloc(5), bytes])
  out.writeUInt8(kind, 0)
  out.writeUInt32LE(bytes.length, 1)
  for (let had = 0; had < out.length;) had += writeSync(1, out, had)
}
for (;;) {
  const [name, ...rest] = JSON.parse(read(read(4).readUInt32LE()))
  try {
    if (name === 'make') rest[4] = Buffer.from(rest[4], 'base64')
    const out = engine[name](...rest)
    write(0, name === 'ask' ? out : Buffer.from(String(out ?? '')))
  } catch (error) { write(1, Buffer.from(error.message)) }
}
