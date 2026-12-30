// runs scripts, away from the page so that it never waits: MicroPython with saber in it, and saber's engine
import type { Engine } from '../../engine.js'
import { buffers, picture } from '../view/picture'
import type { Answer, Question, Ran } from './runner'

const beside = (file: string) => new URL(file, self.location.href).href
const send = (answer: Answer, give: Transferable[] = []) => self.postMessage(answer, { transfer: give })

let engine: Engine
const loadEngine = async () => { engine = await (await import(beside('engine.js'))).load() }
const fonts = new Map<string, Uint8Array>()  // by what stands in the file that Python finds
const made: number[] = []  // MicroPython doesn't say when a shape is gone. All go before the next run

const started = start()
async function start() {
  const [{ loadMicroPython }, files] = await Promise.all([
    import(beside('micropython.mjs')),
    fetch(beside('python.json')).then(got => got.json() as Promise<Record<string, string>>),
    loadEngine(),
  ])
  const python = await loadMicroPython({ url: beside('micropython.wasm'), heapsize: 64 << 20, pystack: 256 << 10, stdout: (text: string) => send({ print: text }) })
  Object.assign(self, { saber: { make, ask, look, forget } })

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
  /** all shapes of the run before */
  function forget() {
    for (const shape of made) engine.drop(shape)
    made.length = 0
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

let broken = false
async function run(code: string): Promise<Ran> {
  const { run } = await started
  if (broken) { made.length = 0; await loadEngine() }
  broken = false
  if (code.includes('Text') && !fonts.size) await loadFonts()
  const out = JSON.parse(run(code)) as Ran
  if (out.kept) return out
  out.dimensions = {}
  try {
    for (const shape of new Set(made)) out.dimensions[shape] = numbers('dimension', shape)[0]
    if (out.shape) out.size = [...numbers('size', out.shape)]
  } catch { broken = true }
  broken ||= !!out.error?.text.startsWith('a mistake in the engine')
  return out
}

const numbers = (what: string, shape: number) => new Float64Array(engine.ask(what, [shape]).buffer)

let turn: Promise<unknown> = started  // one after the other
self.onmessage = ({ data }: MessageEvent<Question>) => {
  turn = turn.then(async () => {
    try {
      if (data.what === 'run') return send({ id: data.id, ran: await run(data.code) })
      if (data.what === 'stl') return send({ id: data.id, stl: engine.ask('stl', [data.shape]) })
      const out = picture(numbers('picture', data.shape))
      send({ id: data.id, picture: out }, buffers(out))
    } catch (error) { send({ id: data.id, failed: (error as Error).message }) }
  })
}
started.then(() => send({ ready: true }), error => send({ failed: `${error}` }))
