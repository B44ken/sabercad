// the page: the script on one side, what it makes on the other
import { Runner, type Ran } from '../run/runner'
import { type Place, translate } from '../run/translate'
import { short } from '../steps/caption'
import { stepsOf, type Step } from '../steps/steps'
import { long, plus, type V3 } from '../view/matrix'
import { boxOf, type Item, type Scene, Scenes } from '../view/scene'
import { type Frame, View } from '../view/view'
import { Editor, type Mistake } from './editor'
import { h } from './h'
import { EXAMPLES, first, keep } from './script'

const examples: HTMLElement = <nav class="examples" aria-label="Examples">
  {Object.keys(EXAMPLES).map(name => <button onclick={() => open(EXAMPLES[name])}>{name}</button>)}
</nav>
const script: HTMLElement = <div class="editor" />
const params: HTMLElement = <div class="params" hidden />
const said: HTMLElement = <pre class="said" hidden />
const canvas: HTMLCanvasElement = <canvas tabindex="0" role="img" aria-label="the model" />
const caption: HTMLElement = <p class="caption" aria-live="polite" />
const button: HTMLButtonElement = <button onclick={() => playing ? pause() : play(time >= steps.length ? 0 : time, steps.length)} disabled>Play</button>
const slider: HTMLInputElement = <input type="range" min="0" max="1" step="0.01" aria-label="position in the steps" disabled oninput={() => { pause(); go(Number(slider.value)) }} />
const facts: HTMLElement = <span />
const save: HTMLButtonElement = <button onclick={download} disabled>Download STL</button>

document.body.append(
  <section class="script">{examples}{script}{params}{said}</section>,
  <main class="model">
    <div class="stage">{canvas}</div>
    {caption}
    <div class="controls">{button}{slider}</div>
    <div class="facts">{facts}{save}</div>
  </main>,
)

const view = new View(canvas)
const editor = new Editor(script, () => soon(), (step, clicked) => clicked && !calm.matches ? play(step, step + 1) : (pause(), go(step + 1)))
const runner = new Runner(text => { if (!/\.stl: size /.test(text)) { said.hidden = false; said.textContent += text + '\n' } })
const calm = matchMedia('(prefers-reduced-motion: reduce)')

// ---------- running the script

let steps: Step[] = [], scenes: Scenes | undefined, ran: Ran | undefined
let timer: ReturnType<typeof setTimeout>, runs = 0, running = 0

function soon(wait = 350) {
  clearTimeout(timer)
  timer = setTimeout(run, wait)
}

function open(text: string) {
  editor.text = text
  time = 0
  run().then(() => calm.matches ? go(steps.length) : play(0, steps.length))
}

async function run() {
  clearTimeout(timer)
  const source = editor.text, { code, places } = translate(source), id = ++runs
  // what still runs is for an older script
  if (running && performance.now() - running > 700) runner.stop()
  running ||= performance.now()
  const waiting = setTimeout(() => { if (id === runs) { caption.textContent = 'still working on it '; caption.append(<button onclick={stop}>Stop</button>) } }, 1500)
  const old = scenes
  scenes = undefined  // its shapes may be gone from now on
  said.textContent = ''
  said.hidden = true
  let now: Ran
  try { now = await runner.run(code) } catch (error) {
    if (id === runs) { running = 0; caption.textContent = (error as Error).message }
    return
  } finally { clearTimeout(waiting) }
  if (id !== runs) return
  running = 0
  for (const one of examples.children) one.setAttribute('aria-pressed', `${EXAMPLES[one.textContent!] === source}`)
  keep(source)
  const mistake = now.error ? mistakeOf(now.error, places, source) : undefined
  if (now.kept) {
    scenes = old
    return editor.complain(mistake)
  }
  const atEnd = !steps.length || time >= steps.length
  ran = now
  steps = stepsOf(now, places, source)
  scenes = new Scenes(steps, shape => own === scenes ? runner.picture(shape) : new Promise(() => {}))
  const own = scenes
  frames.length = 0
  slider.max = `${steps.length}`
  slider.disabled = button.disabled = !steps.length
  save.disabled = !now.shape
  facts.textContent = now.size ? `${now.size.slice(0, 3).map(x => x.toFixed(1)).join(' × ')} mm, ${short(now.size[3] / 1000)} cm³` : ''
  editor.show(steps.map((step, i) => ({ chip: step.chip, whole: step.place, step: i })), mistake)
  showParams(now, places)
  if (!playing) go(atEnd ? steps.length : Math.min(time, steps.length))
}

function stop() {
  runs++
  running = 0
  runner.stop()
  caption.textContent = 'stopped'
}

function mistakeOf({ kind, text, trace, place }: NonNullable<Ran['error']>, places: Place[], source: string): Mistake {
  const line = Number([...trace.matchAll(/"model\.py", line (\d+)/g)].at(-1)?.[1] ?? 1)
  const at = place === null ? undefined : places[place]
  const lineOf = (at: number) => source.slice(0, at).split('\n').length
  const fits = at && lineOf(at.from) <= line && line <= lineOf(at.to)
  return { line, at: fits ? at : undefined, text: kind === 'ValueError' || kind === 'TypeError' ? text : `${kind}: ${text}` }
}

// ---------- sliders for param(...). They write into the script

function showParams({ params: all }: Ran, places: Place[]) {
  const once = all.filter(([place], i) => all.findIndex(one => one[0] === place) === i && all.filter(one => one[0] === place).length === 1)
  params.hidden = !once.length
  if (params.contains(document.activeElement)) return  // it is being dragged
  params.replaceChildren(...once.flatMap(([place, args, more]) => {
    const get = (i: number, name: string) => (args[i] ?? more[name]) as number
    const at = places[place].args.find((one, i) => one.name === 'value' || i === 1 && !one.name)
    if (!at) return []
    const shown: HTMLElement = <output>{get(1, 'value')}</output>
    const span = { from: at.from, to: at.to }
    const input: HTMLInputElement = <input type="range" min={get(2, 'min')} max={get(3, 'max')} step={get(4, 'step') ?? 1} value={get(1, 'value')}
      aria-label={args[0] ?? more.label} oninput={() => {
        // other sliders may have moved it
        const now = translate(editor.text).places[place].args.find((one, i) => one.name === 'value' || i === 1 && !one.name) ?? span
        editor.replace({ from: now.from, to: now.to }, input.value)
        shown.textContent = input.value
        soon(60)
      }} />
    return [<span>{args[0] ?? more.label}</span>, input, shown]
  }))
}

// ---------- the time: step 3 goes from 2 to 3

let time = 0, playing = false, until = 0, last = 0, drawing = 0
const frames: Frame[] = []

function go(to: number) {
  time = to
  slider.value = `${time}`
  draw()
}
/** how long a step takes, in ms */
const long_ = (step: Step) => Math.min(5200, 1500 + 90 * (step.times.length - 1)) * (step.name === 'export' ? 0.5 : 1)

function play(from: number, to: number) {
  until = to
  go(from)
  if (playing) return
  playing = true
  button.textContent = 'Pause'
  last = performance.now()
  requestAnimationFrame(tick)
}
function pause() { playing = false; button.textContent = 'Play' }
function tick(now: number) {
  if (!playing) return
  const step = steps[Math.min(steps.length - 1, Math.floor(time))]
  if (!drawing && scenes && step) go(Math.min(until, Math.min(Math.floor(time) + 1, time + Math.min(50, now - last) / long_(step))))
  last = now
  if (steps.length && time >= until) return pause()
  requestAnimationFrame(tick)
}

async function draw() {
  const own = scenes, id = ++drawing
  if (!own || !steps.length) { drawing = 0; return }
  const i = Math.min(steps.length - 1, Math.max(0, Math.ceil(time - 1e-6) - 1)), t = time - i
  let scene: Scene
  try { scene = await own.scene(i) } catch (error) { if (id === drawing) { drawing = 0; console.error(error) } return }
  if (id !== drawing) return
  drawing = 0
  if (own !== scenes) return
  if (steps[i + 1]) own.scene(i + 1).catch(() => {})
  const words = `${i + 1}. ${steps[i].caption}`
  if (caption.textContent !== words) { caption.textContent = words; canvas.setAttribute('aria-label', `the model, step ${words}`) }
  caption.setAttribute('aria-live', playing ? 'off' : 'polite')
  editor.step(i)
  frames[i] ??= frame(scene, frames[i - 1])
  view.look(frames[i])
  view.show(scene(t))
}

/** where to look from so that all of a step is seen. It stays as before if that will do */
function frame(scene: Scene, before?: Frame): Frame {
  const boxes = [0.14, 0.4, 0.6, 1].flatMap(t => scene(t)).filter((item: Item) => item.tone !== 'guide' && item.tone !== 'tool').map(boxOf)
  if (!boxes.length) return before ?? { at: [0, 0, 0], r: 50 }
  const low = [0, 1, 2].map(i => Math.min(...boxes.map(box => box[0][i]))) as V3, high = [0, 1, 2].map(i => Math.max(...boxes.map(box => box[1][i]))) as V3
  const now = { at: low.map((x, i) => (x + high[i]) / 2) as V3, r: Math.max(0.5, long(plus(high, low, -1)) / 2) }
  return before && long(plus(before.at, now.at, -1)) + now.r < before.r * 1.06 && now.r > before.r * 0.55 ? before : now
}

async function download() {
  if (!ran?.shape) return
  const url = URL.createObjectURL(new Blob([await runner.stl(ran.shape)], { type: 'model/stl' }))
  const name = Object.keys(EXAMPLES).find(name => EXAMPLES[name] === editor.text) ?? 'model'
  ;(<a href={url} download={`${name}.stl`} /> as HTMLAnchorElement).click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

document.addEventListener('keydown', event => {
  if ((event.target as Element).closest('.cm-editor, input') || event.metaKey || event.ctrlKey || event.altKey) return
  const step = { ArrowLeft: Math.ceil(time) - 1, ArrowRight: Math.floor(time) + 1 }[event.key]
  if (step !== undefined) { pause(); go(Math.min(steps.length, Math.max(0, step))) }
  else if (event.key === ' ' && event.target === document.body || event.key === ' ' && event.target === canvas) button.click()
  else return
  event.preventDefault()
})
addEventListener('hashchange', () => first().then(open))

first().then(open)
