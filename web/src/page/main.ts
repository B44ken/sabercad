// the page: the script on one side, what it makes on the other
import { Runner, type Ran, type Shapes } from '../run/runner'
import { type Place, translate } from '../run/translate'
import { stepsOf, type Step } from '../view/steps'
import type { V3 } from '../view/matrix'
import { type Scene, Scenes } from '../view/scene'
import { drawSizes, type Size, sizesOf } from '../view/sizes'
import { View } from '../view/view'
import { createElement } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { Page, type Param, type Shown } from './page'
import { EXAMPLES, first, keep } from './script'
import { type Mistake, Spots } from './spots'

const make = <T extends keyof HTMLElementTagNameMap>(tag: T, className: string) => Object.assign(document.createElement(tag), { className })
const canvas = Object.assign(make('canvas', ''), { tabIndex: 0, role: 'img', ariaLabel: 'the model', ondblclick: () => fit(false) })
const sizes = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
sizes.setAttribute('class', 'sizes')
const stage = make('div', 'stage')
stage.append(canvas, sizes)
let slider: HTMLInputElement | null = null

const root = createRoot(document.querySelector('#page')!), narrow = matchMedia('(max-width: 760px)')
let shown: Shown = { text: '', marks: [], examples: Object.keys(EXAMPLES), said: '', params: [], steps: 0, playing: false, dead: false, size: '', canSave: false, waiting: false, failed: '', narrow: narrow.matches }
const does = {
  open: (name: string) => { open(EXAMPLES[name]) },
  play: () => shown.playing ? pause() : play(time >= steps.length ? 0 : time, steps.length),
  slide: (to: number) => { pause(); go(to) },
  stop: () => { runs++; stop() },
  save: download, param: setParam,
  type: (text: string) => { write(text); soon() },
}
const parts = { stage, slider: (at: HTMLInputElement | null) => { slider = at; if (at) at.value = `${time}` } }
/** changes what the controls show, at once */
function show(changes: Partial<Shown>) {
  shown = { ...shown, ...changes }
  flushSync(() => root.render(createElement(Page, { shown, does, parts })))
}

const calm = matchMedia('(prefers-reduced-motion: reduce)')
const spots = new Spots()
let time = 0, until = 0, last = 0, rest = 0, drawing = 0
show({})
narrow.addEventListener('change', () => show({ narrow: narrow.matches }))

const view = new View(canvas)
let said = '', saying = 0
const runner = new Runner(text => {
  if (/\.stl: size /.test(text)) return
  said += text + '\n'
  saying ||= requestAnimationFrame(() => { saying = 0; show({ said }) })  // a script may print a lot
})

// ---------- running the script

let steps: Step[] = [], scenes: Scenes | undefined, ran: Ran | undefined, shapes: Shapes | undefined, dims: Size[] = []
let timer: ReturnType<typeof setTimeout>, runs = 0, running = 0, played = ''  // the script that the steps are from

function soon(wait = 350) {
  clearTimeout(timer)
  timer = setTimeout(run, wait)
}

/** another text, with the marks where they belong in it */
function write(text: string) {
  spots.move(shown.text, text)
  show({ text, marks: spots.marks })
}

async function open(text: string) {
  pause()
  steps = spots.all = []
  spots.mistake = undefined
  write(text)
  if (!await run()) return
  await fit(true)
  calm.matches ? go(steps.length) : play(0, steps.length)
}

/** true if there is something new to see */
async function run() {
  clearTimeout(timer)
  const source = shown.text, { code, places } = translate(source), id = ++runs
  if (running && performance.now() - running > 700) stop()  // what still runs is for an older script
  running ||= performance.now()
  const waiting = setTimeout(() => { if (id === runs) show({ waiting: true }) }, 1500)
  said = ''
  let now
  try { now = await runner.run(code, !steps.length) } catch (error) {
    if (id === runs) { running = 0; show({ said, waiting: false, failed: (error as Error).message }) }
    return
  } finally { clearTimeout(waiting) }
  if (id !== runs) return
  running = 0
  show({ said, waiting: false, failed: '', example: shown.examples.find(name => EXAMPLES[name] === source) })
  keep(source)
  const { error, left } = now.ran, mistake = error ? mistakeOf(error, places, source) : undefined
  if (left === 'nothing') forget()
  // after a mistake the last model stays, and all of its steps too
  complain(mistake)
  if (error && steps.length) return

  const old = steps.length ? spots.all[current()].chip.from : undefined, atEnd = time >= steps.length, part = time - current()
  played = source
  ran = now.ran
  shapes = now.shapes
  steps = stepsOf(ran.notes, places)
  scenes = new Scenes(steps, shapes)
  dims = []
  if (ran.shape && ran.dims.length) shapes.boxes([ran.shape]).then(([box]) => { dims = sizesOf(now.ran.dims, box); draw() }, () => {})
  show({
    steps: steps.length, dead: false, canSave: !!ran.shape, params: paramsOf(ran, places),
    size: ran.size ? `${ran.size.slice(0, 3).map(x => x.toFixed(1)).join(' × ')} mm, ${(ran.size[3] / 1000).toFixed(1)} cm³` : '',
  })
  spots.all = steps.map(({ chip, place }) => ({ chip, whole: place }))
  show({ marks: spots.marks })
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
  show({ dead: true })
}

function stop() {
  running = 0
  runner.stop()
  pause()
  forget()
  complain()
  show({ waiting: false })
}

function complain(mistake?: Mistake) {
  spots.mistake = undefined
  if (mistake) {
    const lines = shown.text.split('\n'), line = lines[mistake.line - 1] ?? '', from = lines.slice(0, mistake.line - 1).join('\n').length + +(mistake.line > 1)
    spots.mistake = mistake.at ?? { from: from + line.length - line.trimStart().length, to: from + line.trimEnd().length }
  }
  show({ marks: spots.marks, mistake: mistake && `line ${mistake.line}: ${mistake.text}` })
}

function mistakeOf({ kind, text, trace, place }: NonNullable<Ran['error']>, places: Place[], source: string): Mistake {
  const line = Number([...trace.matchAll(/"model\.py", line (\d+)/g)].at(-1)?.[1] ?? 1)
  const at = place === null ? undefined : places[place]
  const lineOf = (at: number) => source.slice(0, at).split('\n').length
  const fits = at && lineOf(at.from) <= line && line <= lineOf(at.to)
  return { line, at: fits ? at : undefined, text: kind === 'ValueError' || kind === 'TypeError' ? text : `${kind}: ${text}` }
}

// ---------- param(...): its slider writes into the script

const valueAt = (place?: Place) => place?.args.find((one, i) => one.name === 'value' || i === 1 && !one.name)

/** those that are called once: a place in the script that runs twice has two values, or two names */
function paramsOf({ params }: Ran, places: Place[]): Param[] {
  return params.filter(([place]) => valueAt(places[place]) && params.filter(one => one[0] === place).length === 1).map(([place, args, more]) => {
    const get = (i: number, name: string) => (args[i] ?? more[name]) as number
    return { place, label: String(args[0] ?? more.label), value: get(1, 'value'), min: get(2, 'min'), max: get(3, 'max'), step: get(4, 'step') ?? 1 }
  })
}
function setParam(place: number, value: string) {
  const at = valueAt(translate(shown.text).places[place])  // other sliders may have moved it
  if (!at) return
  write(shown.text.slice(0, at.from) + value + shown.text.slice(at.to))
  soon(60)
}

// ---------- the time: step 3 goes from 2 to 3

/** the number of the step that is seen */
const current = () => Math.min(steps.length - 1, Math.max(0, Math.ceil(time - 1e-6) - 1))

function go(to: number) {
  time = to
  if (slider) slider.value = `${time}`
  draw()
}
const REST = 400  // ms between two steps
/** how long a step takes, in ms */
const long_ = (step: Step) => Math.min(5200, 1500 + 90 * (step.times.length - 1)) * (step.name === 'export' ? 0.5 : 1)

function play(from: number, to: number) {
  until = to
  rest = 0
  go(from)
  if (shown.playing) return
  show({ playing: true })
  last = performance.now()
  requestAnimationFrame(tick)
}
function pause() { if (shown.playing) show({ playing: false }) }
function tick(now: number) {
  if (!shown.playing) return
  const step = steps[Math.min(steps.length - 1, Math.floor(time))]
  if (now >= rest && !drawing && scenes && step) {
    const past = Math.min(50, Math.max(0, now - last))  // the first frame can have begun before the click
    go(Math.min(until, Math.floor(time) + 1, time + past / long_(step)))
    if (past && Number.isInteger(time)) rest = now + REST
  }
  last = now
  if (steps.length && time >= until) return pause()
  requestAnimationFrame(tick)
}

/** what stands in the script for a step, for those who can't see it */
function wordsOf(step: number) {
  const { from, to } = spots.all[step].whole
  return shown.text.slice(from, Math.min(to, from + 80))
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
  const words = `step ${i + 1}: ${wordsOf(i)}`
  canvas.ariaLabel = words
  if (slider) slider.ariaValueText = words
  if (spots.now !== i) { spots.now = i; show({ marks: spots.marks }) }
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
  const name = Object.keys(EXAMPLES).find(name => EXAMPLES[name] === shown.text) ?? 'model'
  Object.assign(document.createElement('a'), { href: url, download: `${name}.stl` }).click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

document.addEventListener('keydown', async event => {
  const at = event.target as HTMLElement, command = event.metaKey || event.ctrlKey, writes = at.matches('textarea, input') && at !== slider
  if (event.altKey || event.shiftKey) return
  if (event.key === 'Enter' && command) {
    event.preventDefault()
    at.blur()
    if (shown.text !== played && !await run()) return  // what was typed just now
    if (steps.length && !shown.dead && !(shown.playing && at.tagName === 'TEXTAREA')) does.play()
    return
  }
  const to = { ArrowLeft: command ? 0 : Math.ceil(time) - 1, ArrowRight: command ? steps.length : Math.floor(time) + 1 }[event.key]
  if (event.key === 'Escape' && at.tagName !== 'TEXTAREA') document.querySelector<HTMLElement>('.editor textarea')!.focus()
  else if (writes) return
  else if (to !== undefined) { pause(); go(Math.min(steps.length, Math.max(0, to))) }
  else if (event.key === ' ' && !command && [document.body, canvas].includes(at)) { if (steps.length && !shown.dead) does.play() }
  else return
  event.preventDefault()
})
if (location.hostname === 'localhost') Object.assign(window, { view })  // for tests
addEventListener('hashchange', () => first().then(open))

first().then(open)
