// runs scripts, away from the page so that it never waits: MicroPython with saber in it, and saber's engine
import type { Engine } from '../../engine.js'
import { buffers, picture } from '../view/picture'
import { start as startOf } from '../view/start'
import type { Answer, Question, Ran } from './runner'

const beside = (file: string) => new URL(file, self.location.href).href
const send = (answer: Answer, give: Transferable[] = []) => self.postMessage(answer, { transfer: give })

let engine: Engine
const loadEngine = async () => { engine = await (await import(beside('engine.js'))).load() }
const fonts = new Map<string, Uint8Array>()  // by what stands in the file that Python finds
// MicroPython doesn't say when a shape is gone. All of a run stay until the next one went well
let made: number[] = [], good: { run: number; shapes: number[] } | undefined

const started = start()
async function start() {
  const [{ loadMicroPython }, files] = await Promise.all([
    import(beside('micropython.mjs')),
    fetch(beside('python.json')).then(got => got.json() as Promise<Record<string, string>>),
    loadEngine(),
  ])
  const python = await loadMicroPython({ url: beside('micropython.wasm'), heapsize: 64 << 20, pystack: 256 << 10, stdout: (text: string) => send({ print: text }) })
  Object.assign(self, { saber: { make, ask, look } })

  /** what the engine says, or a text if it is a mistake: MicroPython can't catch what is thrown here */
  function make(what: string, shapes: number[], numbers: number[], text: string, font: string) {
    try {
      const shape = engine.make(what, shapes, numbers, text, fonts.get(font))
      made.push(shape)
      return shape
    } catch (error) { return (error as Error).message }
  }
  function ask(what: string, shapes: number[]) {
    try {
      const answer = engine.ask(what, shapes)
      python.FS.writeFile('/answer', answer)
      return answer.length
    } catch (error) { return (error as Error).message }
  }
  /** for re */
  function look(pattern: string, text: string, at: number, rightThere: boolean) {
    const found = new RegExp(pattern.replaceAll('(?P<', '(?<'), rightThere ? 'y' : 'g')
    found.lastIndex = at
    const out = found.exec(text)
    return out && [out.index, ...out]
  }

  for (const [path, text] of Object.entries(files)) {
    python.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')))
    python.FS.writeFile(path, text)
  }
  python.runPython('import missing, sys; sys.argv.append("model.py")')
  return { python, run: python.pyimport('record').run as (code: string) => string }
}

/** Text looks for a font of the computer. Where it looks lies a file with only a name, and here is the font */
async function loadFonts() {
  const { python } = await started, folder = '/usr/share/fonts/truetype/liberation/'
  python.FS.mkdirTree(folder)
  await Promise.all(['Regular', 'Bold'].map(async weight => {
    const name = `LiberationSans-${weight}.ttf`
    fonts.set(name, new Uint8Array(await (await fetch(beside(`fonts/${name}`))).arrayBuffer()))
    python.FS.writeFile(folder + name, name)
  }))
}

const drop = (shapes: number[]) => { for (const shape of shapes) engine.drop(shape) }

async function run(code: string, id: number, anew: boolean): Promise<Ran> {
  const { run } = await started
  if (anew && good) { drop(good.shapes); good = undefined }
  made = []
  if (code.includes('Text') && !fonts.size) await loadFonts()
  const out = JSON.parse(run(code)) as Ran
  try { if (out.shape) out.size = [...numbers('size', out.shape)] } catch (error) { out.error ??= { kind: '', text: (error as Error).message, trace: '', place: null } }
  if (out.error?.text.startsWith('a mistake in the engine')) {
    await loadEngine()
    good = undefined
    out.left = 'nothing'
  } else if (out.error && good) {
    drop(made)
    out.left = 'before'
  } else {
    if (good) drop(good.shapes)
    good = { run: id, shapes: made }
  }
  return out
}

const numbers = (what: string, shape: number) => new Float64Array(engine.ask(what, [shape]).buffer)

let turn: Promise<unknown> = started  // one after the other
self.onmessage = ({ data }: MessageEvent<Question>) => {
  turn = turn.then(async () => {
    try {
      if (data.what === 'run') return send({ id: data.id, ran: await run(data.code, data.id, data.anew) })
      if (data.run !== good?.run) throw new Error('these shapes are gone')
      if (data.what === 'stl') return send({ id: data.id, stl: engine.ask('stl', [data.shape]) })
      if (data.what === 'boxes') return send({ id: data.id, boxes: data.shapes.map(shape => [...numbers('box', shape)]) })
      if (data.what === 'start') {
        const start = startOf(picture(numbers('picture', data.before)), picture(numbers('picture', data.shape)), data.sign, data.reach)
        return send({ id: data.id, start }, start ? [start.corners.buffer, start.edges.buffer] : [])
      }
      const out = picture(numbers('picture', data.shape))
      send({ id: data.id, picture: out }, buffers(out))
    } catch (error) { send({ id: data.id, failed: (error as Error).message }) }
  })
}
started.then(() => send({ ready: true }), error => send({ failed: `${error}` }))
