// where scripts come from and where they are kept: examples, the address, and this browser
import bolt from '../../../example/bolt.py' with { type: 'text' }
import gear from '../../../example/gear.py' with { type: 'text' }
import heart from '../../../example/heart.py' with { type: 'text' }
import mug from '../../../example/mug.py' with { type: 'text' }

export const EXAMPLES: Record<string, string> = { heart, mug, gear, bolt } as unknown as Record<string, string>
const KEPT = 'saber script'

/** the one in the address, or the last one here, or the heart */
export async function first(): Promise<string> {
  const name = decodeURIComponent(location.hash.slice(1))
  if (Object.hasOwn(EXAMPLES, name)) return EXAMPLES[name]
  if (name) try { return await unpacked(name) } catch { /* not one of ours */ }
  try { return localStorage.getItem(KEPT) || EXAMPLES.heart } catch { return EXAMPLES.heart }
}

/** writes it into the address and keeps it here */
export async function keep(script: string) {
  const name = Object.keys(EXAMPLES).find(name => EXAMPLES[name] === script)
  history.replaceState(null, '', `#${name ?? await packed(script)}`)
  try { localStorage.setItem(KEPT, script) } catch { /* not allowed here */ }
}

const through = (data: BlobPart, stream: CompressionStream | DecompressionStream) =>
  new Response(new Blob([data]).stream().pipeThrough(stream)).arrayBuffer()

async function packed(text: string) {
  const bytes = new Uint8Array(await through(text, new CompressionStream('deflate-raw')))
  return btoa(Array.from(bytes, one => String.fromCharCode(one)).join('')).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '')
}
async function unpacked(text: string) {
  const bytes = Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), one => one.charCodeAt(0))
  return new TextDecoder().decode(await through(bytes, new DecompressionStream('deflate-raw')))
}
