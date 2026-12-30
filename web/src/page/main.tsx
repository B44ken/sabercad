// the page: the script on one side, what it makes on the other
import { Runner, type Ran, type Shapes } from '../run/runner'
import { type Place, translate } from '../run/translate'
import { stepsOf, type Step } from '../view/steps'
import type { V3 } from '../view/matrix'
import { type Scene, Scenes } from '../view/scene'
import { drawSizes, type Size, sizesOf } from '../view/sizes'
import { View } from '../view/view'
import { Editor, type Mistake } from './editor'
import { h } from './h'
import { EXAMPLES, first, keep } from './script'

const examples: HTMLElement = <nav class="examples" aria-label="Examples">
  {Object.keys(EXAMPLES).map(name => <button onclick={() => open(EXAMPLES[name])}>{name}</button>)}
</nav>
const script: HTMLElement = <div class="editor" />
const params: HTMLElement = <div class="params" hidden />
const said: HTMLElement = <pre class="said" hidden />
const canvas: HTMLCanvasElement = <canvas tabindex="0" role="img" aria-label="the model" ondblclick={() => fit(false)} />
const sizes = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
sizes.setAttribute('class', 'sizes')
const status: HTMLElement = <p class="status" role="status" />
const button: HTMLButtonElement = <button onclick={() => playing ? pause() : play(time >= steps.length ? 0 : time, steps.length)} disabled>Play</button>
const slider: HTMLInputElement = <input type="range" min="0" max="1" step="0.01" aria-label="position in the steps" disabled oninput={() => { pause(); go(Number(slider.value)) }} />
const facts: HTMLElement = <span />
const save: HTMLButtonElement = <button onclick={download} disabled>Download STL</button>

document.body.append(
  <section class="script">{examples}{script}{params}{said}</section>,
  <main class="model">
    <div class="stage">{canvas}{sizes}{status}</div>
    <div class="controls">{button}{slider}</div>
    <div class="facts">{facts}{save}</div>
  </main>,
)

const view = new View(canvas)
const editor = new Editor(script, () => soon(), (step, clicked) => clicked && !calm.matches ? play(step, step + 1) : (pause(), go(step + 1)))
const runner = new Runner(text => { if (!/\.stl: size /.test(text)) { said.hidden = false; said.textContent += text + '\n' } })
const calm = matchMedia('(prefers-reduced-motion: reduce)')

// ---------- running the script

let steps: Step[] = [], scenes: Scenes | undefined, ran: Ran | undefined, shapes: Shapes | undefined, dims: Size[] = []
let timer: ReturnType<typeof setTimeout>, runs = 0, running = 0

function soon(wait = 350) {
  clearTimeout(timer)
  timer = setTimeout(run, wait)
}

async function open(text: string) {
  pause()
  editor.text = text
  steps = []
  if (!await run()) return
  await fit(true)
  calm.matches ? go(steps.length) : play(0, steps.length)
}

/** true if there is something new to see */
async function run() {
  clearTimeout(timer)
  const source = editor.text, { code, places } = translate(source), id = ++runs
  if (running && performance.now() - running > 700) stop()  // what still runs is for an older script
  running ||= performance.now()
  const waiting = setTimeout(() => { if (id === runs) status.replaceChildren('still working on it ', <button onclick={() => { runs++; stop() }}>Stop</button>) }, 1500)
  said.textContent = ''
  said.hidden = true
  let now
  try { now = await runner.run(code, !steps.length) } catch (error) {
    if (id === runs) { running = 0; status.textContent = (error as Error).message }
    return
  } finally { clearTimeout(waiting) }
  if (id !== runs) return
  running = 0
  status.textContent = ''
  for (const one of examples.children) one.setAttribute('aria-pressed', `${EXAMPLES[one.textContent!] === source}`)
  keep(source)
  const { error, left } = now.ran, mistake = error ? mistakeOf(error, places, source) : undefined
  if (left === 'nothing') forget()
  // after a mistake the last model stays, and all of its steps too
  if (error && steps.length) return editor.complain(mistake)

  const old = steps.length ? editor.placeOf(current()) : undefined, atEnd = time >= steps.length, part = time - current()
  ran = now.ran
  shapes = now.shapes
  steps = stepsOf(ran.notes, places)
  scenes = new Scenes(steps, shapes)
  dims = []
  if (ran.shape && ran.dims.length) shapes.boxes([ran.shape]).then(([box]) => { dims = sizesOf(now.ran.dims, box); draw() }, () => {})
  slider.max = `${steps.length}`
  slider.disabled = button.disabled = !steps.length
  save.disabled = !ran.shape
  facts.textContent = ran.size ? `${ran.size.slice(0, 3).map(x => x.toFixed(1)).join(' × ')} mm, ${(ran.size[3] / 1000).toFixed(1)} cm³` : ''
  editor.show(steps.map((step, i) => ({ chip: step.chip, whole: step.place, step: i })), mistake)
  showParams(ran, places)
  if (old) {
    pause()
    go(atEnd ? steps.length : nearest(old) + part)
  }
  return steps.length > 0
}

/** the step at a place in the script, or the one that begins closest to it */
function nearest(from: number) {
  let best = 0
  steps.forEach(({ chip }, i) => { if (Math.abs(chip.from - from) < Math.abs(steps[best].chip.from - from)) best = i })
  return best
}

/** the last picture stays, but there is nothing behind it any more */
function forget() {
  scenes = undefined
  slider.disabled = button.disabled = save.disabled = true
}

function stop() {
  running = 0
  runner.stop()
  pause()
  forget()
  status.textContent = ''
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
/** the number of the step that is seen */
const current = () => Math.min(steps.length - 1, Math.max(0, Math.ceil(time - 1e-6) - 1))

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
  const i = current(), t = time - i
  let scene: Scene
  try { scene = await own.scene(i) } catch (error) { if (id === drawing) { drawing = 0; console.error(error) } return }
  if (id !== drawing) return
  drawing = 0
  if (own !== scenes) return
  if (steps[i + 1]) own.scene(i + 1).catch(() => {})
  const words = `step ${i + 1}: ${editor.wordsOf(i)}`
  if (canvas.ariaLabel !== words) canvas.ariaLabel = slider.ariaValueText = words
  editor.step(i)
  view.show(scene(t))
}
view.drawn = place => drawSizes(sizes, time > steps.length - 0.5 ? dims : [], place)

/** one view for the whole script: all of the finished part, and what there is on the way to it, unless that lies far off */
async function fit(anew: boolean) {
  if (!shapes || !steps.length) return
  const all = steps.flatMap(({ times }) => times.length > 40 ? [times[0], times.at(-1)!] : times).map(time => time.out)
  let boxes: number[][]
  try { boxes = await shapes.boxes([...all, ran?.shape ?? all.at(-1)!]) } catch { return }
  const last = boxes.at(-1)!, room = 0.18 * Math.hypot(...[0, 1, 2].map(i => last[i + 3] - last[i]))
  const low = [0, 1, 2].map(i => Math.max(last[i] - room, Math.min(...boxes.map(box => box[i]))))
  const high = [3, 4, 5].map(i => Math.min(last[i] + room, Math.max(...boxes.map(box => box[i]))))
  view.fit({ at: low.map((x, i) => (x + high[i]) / 2) as V3, wide: Math.hypot(high[0] - low[0], high[1] - low[1]) / 2 || 1, high: (high[2] - low[2]) / 2 }, anew, last[4] - last[1] > 1.2 * (last[3] - last[0]))
}

async function download() {
  if (!ran?.shape || !shapes) return
  const url = URL.createObjectURL(new Blob([await shapes.stl(ran.shape)], { type: 'model/stl' }))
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
if (location.hostname === 'localhost') Object.assign(window, { view })  // for tests
addEventListener('hashchange', () => first().then(open))

first().then(open)
