// what there is to see at each moment of a step. Nothing here knows how it is drawn, see view.ts
import type { Shapes, Value } from '../run/runner'
import { shapesIn, type Step, type Time } from './steps'
import { between, dot, HOME, long, moved, type Part, partsOf, placed, plus, type Pose, spin, stiff, then, unit, type V3 } from './matrix'
import type { Picture } from './picture'

/** part: what the step is about. rest: what waits for it. tool: what takes away */
export type Tone = 'part' | 'rest' | 'tool' | 'guide'
export interface Item {
  /** the same thing keeps its key from one moment to the next */
  key: string
  /** what it was at the end of the step before */
  was?: string
  picture: Picture
  pose: Pose
  tone: Tone
  /** on its way from another tone */
  from?: { tone: Tone; t: number }
  /** 0 to 1 */
  seen: number
  /** how much of the outlines, curves and points is drawn already */
  drawn?: number
  /** how much of the faces of a flat is seen */
  filled?: number
  /** how strong the sharp edges are, and whether there is only them */
  edges?: number
  hollow?: boolean
  /** it is drawn first, below all others */
  below?: boolean
  warp?: Warp
}
/** a shape on its way to what it will be */
export type Warp =
  | { kind: 'from'; corners: Float32Array; edges: Float32Array; t: number; glow?: number }  // each corner comes from another place, and glows while it moves
  | { kind: 'along'; corners: Float32Array; edges: Float32Array; t: number }  // only what lies before t on some way
  | { kind: 'around'; t: number }  // only what lies within an angle around z
  | { kind: 'twist'; angle: number; low: number; high: number }
export type Scene = (t: number) => Item[]

const GHOST = 0.16
export const smooth = (x: number) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x) }
/** 0 before a, 1 after b */
const part = (t: number, a: number, b: number) => smooth((t - a) / (b - a))
/** the time of number i of many that follow each other, each with some room */
function turnOf(t: number, i: number, count: number) {
  const long = Math.max(1 / count, Math.min(1, 0.35))
  return count === 1 ? t : Math.min(1, Math.max(0, (t - i / (count - 1) * (1 - long)) / long))
}

/** a shape that is only another one somewhere else is drawn as that one */
export interface Stand { shape: number; pose: Pose }

export class Scenes {
  private stands = new Map<number, Stand>()
  private pictures = new Map<number, Promise<Picture>>()
  private scenes = new Map<number, Promise<Scene>>()

  constructor(readonly steps: Step[], private shapes: Pick<Shapes, 'picture' | 'start'>) {
    for (const step of steps) for (const time of step.times) {
      const [a, b] = time.args, pose = poseOf(step.name, time)
      const shape = [a, b].find(one => one && typeof one === 'object' && 'shape' in one) as { shape: number } | undefined
      if (!pose || !shape || this.stands.has(time.out)) continue
      const stand = this.stands.get(shape.shape) ?? { shape: shape.shape, pose: HOME }
      this.stands.set(time.out, { shape: stand.shape, pose: then(stand.pose, pose) })
    }
  }

  private picture(shape: number) {
    if (!this.pictures.has(shape)) this.pictures.set(shape, this.shapes.picture(shape))
    return this.pictures.get(shape)!
  }

  /** all of step i, from the end of the one before it */
  scene(i: number): Promise<Scene> {
    if (!this.scenes.has(i)) this.scenes.set(i, this.make(i))
    return this.scenes.get(i)!
  }

  private async make(i: number): Promise<Scene> {
    const [play, waiting, before] = await Promise.all([this.play(this.steps[i]), this.waiting(i), i > 0 ? this.bare(i - 1) : undefined])
    const own = (t: number) => [...play((t - 0.14) / 0.76), ...waiting]
    const start = before?.(1) ?? []
    return t => blend(start, own(t), part(t, 0, 0.14))
  }
  private bares = new Map<number, Promise<Scene>>()
  /** a step without what is left of the one before */
  private bare(i: number) {
    if (!this.bares.has(i)) this.bares.set(i, Promise.all([this.play(this.steps[i]), this.waiting(i)]).then(([play, waiting]) => t => [...play(t), ...waiting]))
    return this.bares.get(i)!
  }

  /** shapes that are done and lie where a later step puts them together with others */
  private async waiting(i: number): Promise<Item[]> {
    const made = new Map<number, number>()
    this.steps.slice(0, i).forEach((step, k) => step.times.forEach(time => made.set(time.out, k)))
    // what is turned or moved now may be needed again where it was
    const goes = ['@', '*'].includes(this.steps[i].name)
    const now = new Set(this.steps[i].times.flatMap(time => [...goes ? [] : shapesIn(time.args), time.out]))
    const next = new Map<number, string>()
    for (const step of this.steps.slice(i + 1)) for (const time of step.times) {
      for (const shape of shapesIn(time.args)) if (!next.has(shape)) next.set(shape, step.name)
    }
    const all = [...made.keys()].filter(shape => ['+', '-', '&', 'sum', 'hull', 'soften', 'shrink', 'export'].includes(next.get(shape) ?? '') && !now.has(shape))
    return Promise.all(all.map(shape => this.item(shape, 'rest', GHOST)))
  }

  private async item(shape: number, tone: Tone = 'part', seen = 1): Promise<Item> {
    const { shape: other, pose } = this.stands.get(shape) ?? { shape, pose: HOME }
    return { key: `${shape}`, picture: await this.picture(other), pose, tone, seen }
  }

  /** what stands for a value: a shape, or points */
  private async itemOf(value: Value, key: string, tone: Tone = 'part'): Promise<Item | undefined> {
    if (!value || typeof value !== 'object') return
    if ('shape' in value) return this.item(value.shape, tone)
    if ('points' in value) return { key, picture: ofPoints(value.points), pose: HOME, tone, seen: 1 }
  }

  private async play({ name, times }: Step): Promise<Scene> {
    const together = ['+', '-', '&'].includes(name) && chain(times)
    if (together) return this.combine(name, together.first, together.others, together.last)
    const plays = await Promise.all(times.map((time, i) => this.once(name, time, i)))
    if (plays.length === 1) return plays[0]
    // one after another. What a later one is made from goes when that starts
    const end = times.map((time, i) => times.findIndex((one, k) => k > i && shapesIn(one.args).includes(time.out)))
    return t => plays.flatMap((play, i) => {
      const own = turnOf(t, i, plays.length)
      return own <= 0 && i > 0 || end[i] > 0 && turnOf(t, end[i], plays.length) > 0 ? [] : play(own)
    })
  }

  /** a step that happens once */
  private async once(name: string, time: Time, nth: number): Promise<Scene> {
    const { args, more } = time
    if (name === 'export') { const out = await this.item(time.out); return () => [{ ...out, key: 'export', was: `${shapesIn(args)[0]}` }] }
    const out = await this.item(time.out)
    if (name === '@') return this.turn(args, out)
    if (name === '*') return this.times(args, out, nth)
    if (name === 'sum') return this.combine('+', undefined, args.flatMap(one => shapesIn([one]).map(shape => ({ shape }))), time.out)
    if (name === '-' || name === '&' || name === '+') return this.combine(name, args[0], [args[1]], time.out)
    if (name === 'hull') {
      const inputs = (await Promise.all(args.flatMap(one => one && typeof one === 'object' && 'list' in one ? one.list : [one]).map((one, i) => this.itemOf(one, `${out.key} ${i}`)))).filter(one => !!one)
      return stretch(inputs, out)
    }
    const input = await this.itemOf(args[0], '')
    if (input && name === 'revolve') return revolve(input, out, Number(args[1] ?? more.angle ?? 360))
    if (input && name === 'twist') {
      const angle = Number(args[1] ?? more.angle), { low, high } = out.picture
      return t => [{ ...out, was: input.key, warp: { kind: 'twist', angle: -angle * (1 - smooth(t)), low: low[2], high: high[2] } }]
    }
    const by = Number(args[1] ?? more.by ?? 1)
    if (input && name === 'soften') return this.become(args[0], input, out, 1, 2 * by)
    if (input && name === 'shrink') return this.become(args[0], input, out, 1, 6 * by, true)
    return draw(out)
  }

  /** the surface goes to where it is afterwards. ghost: what was there before is seen a little longer */
  private async become(value: Value, input: Item, out: Item, sign: number, reach: number, ghost = false): Promise<Scene> {
    const [before] = shapesIn([value]), start = before === undefined ? undefined : await this.shapes.start(before, Number(out.key), sign, reach)
    if (!start) return t => t >= 1 ? [out] : [{ ...input, seen: 1 - part(t, 0.4, 1) }, { ...out, seen: part(t, 0, 0.6) }]
    if (out.picture.flat && !ghost && sign > 0) {  // what goes away stays below in red for a moment
      return t => t >= 1 ? [out] : [{ ...out, was: input.key, edges: part(t, 0.5, 1), warp: { kind: 'from', ...start, t: part(t, 0, 0.7) } },
        { ...input, key: 'before', tone: 'tool', below: true, edges: 0, seen: 0.9 * Math.min(1, 9 * t, 3 * (1 - t)) }]
    }
    return t => t >= 1 ? [out] : [
      { ...out, was: input.key, edges: ghost ? 1 : part(t, 0.7, 1), warp: { kind: 'from', ...start, t: smooth(t), glow: ghost ? 0 : Math.min(1, 6 * t, 5 * (1 - t)) } },
      ghost ? { ...input, key: 'before', tone: 'rest', seen: GHOST * 1.6 * Math.min(1, 6 * t, 4 * (1 - t)) }
        : { ...input, key: 'before', hollow: true, seen: 1 - part(t, 0.2, 0.7) },
    ]
  }

  private async turn([a, matrix]: Value[], out: Item): Promise<Scene> {
    const input = await this.itemOf(a, 'points')
    const parts = matrix && typeof matrix === 'object' && 'said' in matrix ? partsOf(matrix.said) : []
    if (!input || !parts.length) return () => [out]
    const size = reach(input)
    return t => {
      if (t >= 1) return [out]
      const at = Math.min(parts.length - 1e-9, Math.max(0, t) * parts.length), now = Math.floor(at)
      const pose = parts.slice(0, now + 1).reduce((pose, one, i) => then(pose, one.pose(i < now ? 1 : smooth(at - now))), input.pose)
      return [{ ...input, key: out.key, was: input.key, pose }, ...guide(parts[now], size, Math.min(1, 6 * t, 6 * (1 - t)))]
    }
  }

  /** all that * can be: a move, copies, pulling a flat up, sweeping along a curve */
  private async times(args: Value[], out: Item, nth: number): Promise<Scene> {
    const [a, b] = await Promise.all(args.map((one, i) => this.itemOf(one, `points ${i}`)))
    if (!a || !b) return draw(out)
    const kinds = [a, b].map(one => dimensionOf(one.picture))
    const [thing, way] = kinds[1] === 0 ? [a, b] : kinds[0] === 0 ? [b, a] : kinds[1] === 1 ? [a, b] : kinds[0] === 1 ? [b, a] : [a, undefined]
    if (!way) {  // both have a size in the same directions: the larger one grows by the other
      const large = reach(a) >= reach(b) ? a : b
      return this.become(args[large === a ? 0 : 1], large, out, -1, 2 * reach(large === a ? b : a))
    }
    const kind = dimensionOf(way.picture)
    if (kind === 0) {
      const points = Array.from({ length: way.picture.points.length / 3 }, (_, i) => placed(way.picture.points.slice(3 * i, 3 * i + 3) as unknown as V3, way.pose))
      if (points.length === 1) return t => [{ ...thing, key: out.key, was: thing.key, pose: then(thing.pose, moved(points[0].map(x => x * smooth(t)) as V3)) }]
      return t => t >= 1 ? [out] : points.map((p, i) => {
        const own = smooth(turnOf(t, i, points.length))
        return { ...thing, key: `${out.key} ${i}`, was: thing.key, seen: i === 0 ? 1 : Math.min(1, own * 5), pose: then(thing.pose, moved(p.map(x => x * own) as V3)) }
      })
    }
    const path = way.picture.curves[0], at = (i: number) => placed([path[3 * i], path[3 * i + 1], path[3 * i + 2]], way.pose)
    const count = path.length / 3
    if (dimensionOf(thing.picture) < 3 && count === 2 && way.picture.curves.length === 1) return pull(thing, at(0), at(1), out)
    return sweep(thing, way, Array.from({ length: count }, (_, i) => at(i)), out)
  }

  /** + - and &: the others come to the first one */
  private async combine(sign: string, first: Value | undefined, others: Value[], last: number): Promise<Scene> {
    const [out, base, ...rest] = await Promise.all([this.item(last), first === undefined ? undefined : this.itemOf(first, 'first'),
      ...others.map((one, i) => this.itemOf(one, `${last} ${i}`, sign === '-' ? 'tool' : 'part'))])
    const all = rest.filter(one => !!one).map((one, i, list) => ({ ...one, key: list.findIndex(other => other.key === one.key) < i ? `${one.key} ${i}` : one.key }))
    const size = reach(out), center = middle(base ?? out)
    if (sign === '+') {
      const away = all.map(one => long(plus(middle(one), center, -1)) > 1e-6 * size ? unit(plus(middle(one), center, -1)) : [0, 0, 1] as V3)
      return t => t >= 1 ? [out] : [...base ? [base] : [], ...all.map((one, i) => {
        const own = base ? turnOf(t, i, all.length) : t
        return { ...one, edges: 1 - part(t, 0.8, 1), pose: then(one.pose, moved(away[i].map(x => x * 0.16 * size * Math.sin(Math.PI * smooth(own))) as V3)) }
      })]
    }
    if (!base) return () => [out]
    const from = all.map(one => outOf(one, base)), within = from.every(way => long(way) === 0)
    return t => {
      if (t >= 1) return [out]
      const gone = part(t, 0.58, 1), cut = t > 0.55
      const tools = all.map((one, i): Item => {
        const come = part(turnOf(t / 0.5, i, all.length), 0, 1), off = cut ? gone : 1 - come
        return { ...one, seen: sign === '&' ? cut ? 0 : 0.4 * come : 0.75 * (cut ? 1 - gone : come), pose: then(one.pose, moved(from[i].map(x => x * off) as V3)) }
      })
      if (sign === '&') return cut ? [out, { ...base, key: 'off', tone: 'tool', seen: 0.5 * (1 - gone) }] : [base, ...tools.map(one => ({ ...one, tone: 'rest' as Tone }))]
      const seen = within ? 1 - 0.7 * part(t, 0, 0.25) * (1 - part(t, 0.75, 1)) : 1  // or one wouldn't see what happens inside
      return [cut ? { ...out, was: base.key, seen } : { ...base, seen }, ...tools]
    }
  }
}

/** the pose that a step gives to its shape, if it does nothing else */
function poseOf(name: string, { args: [a, b] }: Time): Pose | undefined {
  if (name === '@' && b && typeof b === 'object' && 'rows' in b) { const pose = of3(b.rows); return stiff(pose) ? pose : undefined }
  if (name !== '*') return
  for (const one of [a, b]) if (one && typeof one === 'object' && 'points' in one && one.points.length === 1) return moved(one.points[0])
}
const of3 = (rows: number[][]): Pose => ({ x: rows[0] as V3, y: rows[1] as V3, z: rows[2] as V3, at: [0, 0, 0] })

/** `body = body - hole` again and again: the first body, all holes, and the last body */
function chain(times: Time[]) {
  const others: Value[] = []
  for (const [i, { args: [a, b] }] of times.entries()) {
    const before = times[i - 1]?.out
    if (i === 0 || shapesIn([a])[0] === before) others.push(b)
    else if (shapesIn([b])[0] === before) others.push(a)
    else return
  }
  return { first: times[0].args[0], others, last: times.at(-1)!.out }
}

/** from one picture to the next: what is in both stays, the rest fades */
function blend(before: Item[], now: Item[], t: number): Item[] {
  if (t >= 1) return now
  const left = new Map(before.map(one => [one.key, one]))
  const out = now.map((one): Item => {
    const old = left.get(one.key) ?? left.get(one.was ?? '')
    if (old) left.delete(old.key)
    return { ...one, seen: old ? old.seen + (one.seen - old.seen) * t : one.seen * t, from: old && old.tone !== one.tone ? { tone: old.tone, t } : undefined }
  })
  return [...out, ...[...left.values()].map(one => ({ ...one, seen: one.seen * (1 - t) }))]
}

export const dimensionOf = (p: Picture) => p.solid ? 3 : p.flat ? 2 : p.curves.length ? 1 : 0
export function boxOf({ picture: { low, high }, pose }: Item): [V3, V3] {
  const all = Array.from({ length: 8 }, (_, i) => placed([i & 1 ? high[0] : low[0], i & 2 ? high[1] : low[1], i & 4 ? high[2] : low[2]], pose))
  return [0, 1].map(k => [0, 1, 2].map(axis => Math[k ? 'max' : 'min'](...all.map(p => p[axis]))) as V3) as [V3, V3]
}
const middle = (item: Item): V3 => { const [low, high] = boxOf(item); return between(low, high, 0.5) }
const reach = (item: Item) => { const [low, high] = boxOf(item); return long(plus(high, low, -1)) || 1 }

/** the way a tool comes in: from where it sticks out most, and not at all if it lies within */
function outOf(tool: Item, body: Item): V3 {
  const [low, high] = boxOf(tool), [from, to] = boxOf(body)
  if (dimensionOf(tool.picture) === 2) return [0, 0, reach(body) * 0.35]
  const out = [0, 1, 2].flatMap(i => [[high[i] - to[i], i, 1], [from[i] - low[i], i, -1]]).sort((a, b) => b[0] - a[0] || b[1] - a[1])[0]
  if (out[0] <= 1e-6) return [0, 0, 0]
  const way: V3 = [0, 0, 0]
  way[out[1]] = out[2] * Math.min(high[out[1]] - low[out[1]], reach(body)) * 0.9
  return way
}

const EMPTY: Picture = { points: new Float32Array(), curves: [], rings: [], edges: new Float32Array(), low: [0, 0, 0], high: [0, 0, 0] }
function ofPoints(points: V3[]): Picture {
  const axis = (k: 'min' | 'max') => [0, 1, 2].map(i => points.reduce((out, p) => Math[k](out, p[i]), k === 'min' ? Infinity : -Infinity)) as V3
  return { ...EMPTY, points: Float32Array.from(points.flat()), low: axis('min'), high: axis('max') }
}

/** the axis or the plane of a turn */
function guide({ axis, plane }: Part, size: number, seen: number): Item[] {
  if (axis) {
    const end = axis.map(x => x * size * 0.8) as V3
    return [{ key: 'axis', picture: { ...EMPTY, curves: [Float32Array.from([...end.map(x => -x), ...end])] }, pose: HOME, tone: 'guide', seen: 0.7 * seen }]
  }
  if (plane === undefined) return []
  const u = [0, 0, 0] as V3, v = [0, 0, 0] as V3
  u[(plane + 1) % 3] = v[(plane + 2) % 3] = size * 0.55
  const corners = [plus(u, v), plus(u, v, -1), plus(u.map(x => -x) as V3, v, -1), plus(u.map(x => -x) as V3, v)]
  const faces = Float32Array.from([0, 1, 2, 0, 2, 3].flatMap(i => corners[i]))
  return [{ key: 'plane', picture: { ...EMPTY, flat: { corners: faces, normals: faces } }, pose: HOME, tone: 'guide', seen: 0.22 * seen }]
}

/** something new */
function draw(out: Item): Scene {
  const { picture } = out, kind = dimensionOf(picture)
  if (kind < 3) return t => [{ ...out, drawn: part(t, 0, kind === 2 ? 0.75 : 1), filled: part(t, 0.55, 1) }]
  const center = between(picture.low, picture.high, 0.5)
  return t => {
    const size = Math.max(0.001, smooth(t))
    const grown: Pose = { x: [size, 0, 0], y: [0, size, 0], z: [0, 0, size], at: center.map(x => x * (1 - size)) as V3 }
    return [{ ...out, pose: then(grown, out.pose) }]
  }
}

/** a flat stands up and goes around z */
function revolve(flat: Item, out: Item, angle: number): Scene {
  const size = reach(out)
  return t => {
    if (t >= 1) return [out]
    const up = then(flat.pose, spin(0, 90 * part(t, 0, 0.28))), now = angle * part(t, 0.3, 1)
    const line = guide({ pose: () => HOME, axis: [0, 0, 1] }, size, Math.min(1, 6 * t, 6 * (1 - t)))
    if (now <= 0) return [{ ...flat, pose: up }, ...line]
    return [{ ...out, warp: { kind: 'around', t: now / 180 * Math.PI } }, { ...flat, key: `${flat.key} end`, was: flat.key, pose: then(up, spin(2, now)) }, { ...flat, pose: up }, ...line]
  }
}

/** a flat or a curve becomes a solid or a flat along a straight line */
function pull(thing: Item, from: V3, to: V3, out: Item): Scene {
  const way = plus(to, from, -1), length = long(way), along = unit(way)
  const up = thing.picture.up ? unit(plus(placed(thing.picture.up, { ...thing.pose, at: [0, 0, 0] }), [0, 0, 0])) : along
  const lean = dot(up, along)
  const start = thing.picture.flat ? thing.picture.flat.corners : thing.picture.curves[0]
  const base = dot(up, plus(placed([start[0], start[1], start[2]], thing.pose), from))
  if (Math.abs(lean) < 1e-6 || dimensionOf(out.picture) !== 3) return t => t >= 1 ? [out] : [{ ...thing, seen: 1 - part(t, 0.4, 1) }, { ...out, seen: part(t, 0, 0.6) }]
  /** each corner starts in the flat, straight below where it ends */
  const start_ = (list: Float32Array) => {
    const back = new Float32Array(list.length)
    for (let i = 0; i < list.length; i += 3) {
      const p: V3 = [list[i], list[i + 1], list[i + 2]], far = Math.min(length, Math.max(0, (dot(up, placed(p, out.pose)) - base) / lean))
      back.set(plus(p, along, -far), i)
    }
    return back
  }
  const corners = start_(out.picture.solid!.corners), edges = start_(out.picture.edges)
  return t => t >= 1 ? [out] : [{ ...out, was: thing.key, warp: { kind: 'from', corners, edges, t: Math.max(0.002, smooth(t)) } }]
}

/** something goes along a curve and leaves a trace */
function sweep(thing: Item, way: Item, path: V3[], out: Item): Scene {
  const at = [0]
  for (let i = 1; i < path.length; i++) at.push(at[i - 1] + long(plus(path[i], path[i - 1], -1)))
  const whole = at[at.length - 1]
  // a tree of balls, each around a few pieces of the curve or two smaller balls: most are too far away to look into
  interface Ball { from: number; to: number; center: V3; size: number; parts?: [Ball, Ball] }
  const ball = (from: number, to: number): Ball => {
    const half = (from + to) >> 1, center = path[half]
    let size = 0
    for (let k = from; k <= to; k++) size = Math.max(size, long(plus(path[k], center, -1)))
    return { from, to, center, size, parts: to - from > 4 ? [ball(from, half), ball(half, to)] : undefined }
  }
  const root = ball(0, path.length - 1)
  /** how far along the curve the nearest place of it is */
  const nearest = ([x, y, z]: V3) => {
    const gap = ({ center: [a, b, c], size }: Ball) => Math.sqrt((x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2) - size
    let least = Infinity, best = 0
    const look = ({ from, to, parts }: Ball) => {
      if (parts) {
        const [a, b] = parts, i = gap(a), j = gap(b)
        for (const [one, off] of (i <= j ? [[a, i], [b, j]] : [[b, j], [a, i]]) as [Ball, number][]) if (off < least) look(one)
        return
      }
      for (let k = from + 1; k <= to; k++) {
        const [a, b, c] = path[k - 1], [d, e, f] = path[k], u = d - a, v = e - b, w = f - c
        const s = Math.min(1, Math.max(0, (u * (x - a) + v * (y - b) + w * (z - c)) / (u * u + v * v + w * w || 1)))
        const off = Math.sqrt((x - a - s * u) ** 2 + (y - b - s * v) ** 2 + (z - c - s * w) ** 2)
        if (off < least - 1e-9) { least = off; best = at[k - 1] + s * (at[k] - at[k - 1]) }
      }
    }
    look(root)
    return best / whole
  }
  const known = new Map<string, number>()  // triangles share their corners
  const far = (list: Float32Array) => Float32Array.from({ length: list.length / 3 }, (_, i) => {
    const p: V3 = [list[3 * i], list[3 * i + 1], list[3 * i + 2]], name = `${p}`
    if (!known.has(name)) known.set(name, nearest(placed(p, out.pose)))
    return known.get(name)!
  })
  const skin = out.picture.solid ?? out.picture.flat
  if (!skin) return draw(out)
  const corners = far(skin.corners), edges = far(out.picture.edges)
  return t => {
    if (t >= 1) return [out]
    const now = smooth(t)
    let k = 1
    while (k < at.length - 1 && at[k] < now * whole) k++
    const here = between(path[k - 1], path[k], (now * whole - at[k - 1]) / (at[k] - at[k - 1] || 1))
    return [{ ...out, drawn: 0, warp: { kind: 'along', corners, edges, t: now } }, { ...thing, pose: then(thing.pose, moved(here)) }, { ...way, tone: 'guide' }]
  }
}

/** the skin starts tight around the first shape and grows until it is around all. Each corner of it starts where the first
 *  shape reaches furthest in the same direction, so it stays convex all the way */
function stretch(inputs: Item[], out: Item): Scene {
  const skin = out.picture.solid, first = inputs[0]
  if (!skin || !first) return t => t >= 1 ? [out] : [...inputs, { ...out, seen: part(t, 0, 1) }]
  const { points, curves, rings, solid } = first.picture
  const seen = new Set<string>(), corners: V3[] = []
  for (const list of [points, ...curves, ...rings, solid?.corners ?? []]) for (let i = 0; i < list.length; i += 3) {
    const key = `${list[i]} ${list[i + 1]} ${list[i + 2]}`
    if (!seen.has(key)) { seen.add(key); corners.push(placed([list[i], list[i + 1], list[i + 2]], first.pose)) }
  }
  // corners at the same place start at the same place, or the skin would tear
  const ways = new Map<string, V3>(), { corners: ends, normals } = skin
  const key = (i: number) => `${ends[i]} ${ends[i + 1]} ${ends[i + 2]}`
  for (let i = 0; i < ends.length; i += 3) {
    ways.set(key(i), plus(ways.get(key(i)) ?? [0, 0, 0], [normals[i], normals[i + 1], normals[i + 2]]))
  }
  const starts = new Map<string, V3>()
  for (const [key, way] of ways) {
    let most = -Infinity, best = corners[0]
    for (const p of corners) { const far = dot(p, way); if (far > most) { most = far; best = p } }
    starts.set(key, best)
  }
  const from = new Float32Array(ends.length)
  for (let i = 0; i < ends.length; i += 3) from.set(starts.get(key(i))!, i)
  return t => t >= 1 ? [out] : [...inputs, { ...out, edges: part(t, 0.9, 1), seen: part(t, 0, 0.1), warp: { kind: 'from', corners: from, edges: out.picture.edges, t: smooth(t) } }]
}
