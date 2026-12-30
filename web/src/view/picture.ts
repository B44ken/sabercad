// what the engine says about a shape, made ready to be drawn: smooth normals, and the edges that are sharp

export interface Skin { corners: Float32Array; normals: Float32Array }
export interface Picture {
  points: Float32Array
  /** each a row of corners */
  curves: Float32Array[]
  /** the outlines of flats, closed */
  rings: Float32Array[]
  /** which way the first flat looks */
  up?: [number, number, number]
  flat?: Skin
  solid?: Skin
  /** the sharp edges of the solid, two corners each */
  edges: Float32Array
  low: [number, number, number]
  high: [number, number, number]
}

const SHARP = Math.cos(35 * Math.PI / 180), SLIVER = 0.01  // mm

/** row: the answer of the engine for "picture" */
export function picture(row: Float64Array): Picture {
  let at = 0
  const take = (count: number) => row.subarray(at, at += count)
  const next = () => row[at++]
  const points = Float32Array.from(take(3 * next()))
  const curves = Array.from({ length: next() }, () => Float32Array.from(take(3 * next())))
  const rings: Float32Array[] = [], faces: number[] = [], ways: number[] = []
  let up: Picture['up']
  const flats = next()
  for (let i = 0; i < flats; i++) {
    const normal = take(3)
    up ??= [normal[0], normal[1], normal[2]]
    const corners: number[] = []
    const count = next()
    for (let k = 0; k < count; k++) {
      const ring = take(3 * next())
      for (const x of ring) corners.push(x)
      rings.push(Float32Array.from([...ring, ...ring.subarray(0, 3)]))
    }
    for (const corner of take(3 * next())) {
      faces.push(corners[3 * corner], corners[3 * corner + 1], corners[3 * corner + 2])
      ways.push(...normal)
    }
  }
  const corners = take(3 * next()), triangles = take(3 * next())
  const { edges, ...solid } = shaded(corners, Uint32Array.from(triangles))
  const out: Picture = {
    points, curves, rings, up, edges,
    flat: faces.length ? { corners: Float32Array.from(faces), normals: Float32Array.from(ways) } : undefined,
    solid: triangles.length ? solid : undefined,
    low: [Infinity, Infinity, Infinity], high: [-Infinity, -Infinity, -Infinity],
  }
  for (const list of [points, ...curves, ...rings, corners]) {
    for (let i = 0; i < list.length; i++) {
      out.low[i % 3] = Math.min(out.low[i % 3], list[i])
      out.high[i % 3] = Math.max(out.high[i % 3], list[i])
    }
  }
  return out
}

/** every buffer in it, to hand it over to another thread */
export const buffers = (p: Picture) =>
  [p.points, ...p.curves, ...p.rings, p.edges, p.flat?.corners, p.flat?.normals, p.solid?.corners, p.solid?.normals]
    .flatMap(list => list ? [list.buffer as ArrayBuffer] : [])

/** corners of its own for each triangle, with normals that are smooth over soft edges. Where a round meets a flat side the
 *  side decides, so that it stays flat: a corner counts each side by the area of all its triangles in one plane */
function shaded(corners: Float64Array, triangles: Uint32Array) {
  const count = triangles.length / 3, normal = new Float64Array(triangles.length), area = new Float64Array(count)
  for (let t = 0; t < count; t++) {
    const [a, b, c] = [0, 1, 2].map(i => 3 * triangles[3 * t + i])
    const ux = corners[b] - corners[a], uy = corners[b + 1] - corners[a + 1], uz = corners[b + 2] - corners[a + 2]
    const vx = corners[c] - corners[a], vy = corners[c + 1] - corners[a + 1], vz = corners[c + 2] - corners[a + 2]
    const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, size = Math.hypot(x, y, z) || 1e-30
    normal.set([x / size, y / size, z / size], 3 * t)
    area[t] = size / 2
  }
  const same = (s: number, t: number) =>
    normal[3 * s] * normal[3 * t] + normal[3 * s + 1] * normal[3 * t + 1] + normal[3 * s + 2] * normal[3 * t + 2]

  // the other side of each edge
  const beside = new Int32Array(triangles.length).fill(-1), open = new Map<number, number>()
  const size = corners.length / 3
  for (let e = 0; e < triangles.length; e++) {
    const a = triangles[e], b = triangles[e % 3 === 2 ? e - 2 : e + 1]
    const other = open.get(b * size + a)
    if (other === undefined) open.set(a * size + b, e)
    else { beside[e] = other; beside[other] = e; open.delete(b * size + a) }
  }

  // slivers, as they are left where faces nearly meet, look like the face at their longest side
  const sliver = new Int32Array(count).fill(-1)
  for (let t = 0; t < count; t++) {
    const sides = [0, 1, 2].map(i => {
      const a = 3 * triangles[3 * t + i], b = 3 * triangles[3 * t + (i + 1) % 3]
      return Math.hypot(corners[b] - corners[a], corners[b + 1] - corners[a + 1], corners[b + 2] - corners[a + 2])
    })
    const longest = Math.max(...sides)
    if (2 * area[t] < SLIVER * longest) sliver[t] = Math.floor(beside[3 * t + sides.indexOf(longest)] / 3)
  }
  for (let t = 0; t < count; t++) {
    let face = t
    for (let i = 0; i < 9 && sliver[face] >= 0; i++) face = sliver[face]
    if (face !== t && sliver[face] < 0) normal.copyWithin(3 * t, 3 * face, 3 * face + 3)
  }

  const plane = groups(count), fan = groups(triangles.length)
  const sharp: [number, number][] = [], line = groups(size), length = new Uint32Array(size)
  for (let e = 0; e < triangles.length; e++) {
    const f = beside[e], s = Math.floor(e / 3), t = Math.floor(f / 3)
    if (f < e) continue
    const turn = same(s, t)
    if (turn > 1 - 1e-7) plane.join(s, t)
    const a = e, b = e % 3 === 2 ? e - 2 : e + 1, c = f, d = f % 3 === 2 ? f - 2 : f + 1
    if (turn > SHARP) { fan.join(a, d); fan.join(b, c) }
    else { sharp.push([triangles[a], triangles[b]]); line.join(triangles[a], triangles[b]) }
  }
  // one or two edges alone are only a round that is a little coarse
  for (const [a] of sharp) length[line.of(a)]++
  const edges = sharp.filter(([a]) => length[line.of(a)] > 2).flat().flatMap(corner => [...corners.subarray(3 * corner, 3 * corner + 3)])

  const whole = new Float64Array(count), sum = new Float64Array(3 * triangles.length)
  for (let t = 0; t < count; t++) whole[plane.of(t)] += area[t]
  const out: Skin = { corners: new Float32Array(3 * triangles.length), normals: new Float32Array(3 * triangles.length) }
  for (let e = 0; e < triangles.length; e++) {
    const t = Math.floor(e / 3), weight = sliver[t] >= 0 ? 0 : whole[plane.of(t)] * angle(e), into = 3 * fan.of(e)
    for (let i = 0; i < 3; i++) sum[into + i] += normal[3 * t + i] * weight
  }
  for (let e = 0; e < triangles.length; e++) {
    const from = 3 * fan.of(e), length = Math.hypot(sum[from], sum[from + 1], sum[from + 2])
    for (let i = 0; i < 3; i++) {
      out.corners[3 * e + i] = corners[3 * triangles[e] + i]
      out.normals[3 * e + i] = length ? sum[from + i] / length : normal[3 * Math.floor(e / 3) + i]
    }
  }
  return { ...out, edges: Float32Array.from(edges) }

  /** of a triangle at one of its corners */
  function angle(e: number) {
    const first = e - e % 3, p = 3 * triangles[e], q = 3 * triangles[first + (e + 1) % 3], r = 3 * triangles[first + (e + 2) % 3]
    const u = [0, 1, 2].map(i => corners[q + i] - corners[p + i]), v = [0, 1, 2].map(i => corners[r + i] - corners[p + i])
    const dot = u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
    return Math.acos(Math.max(-1, Math.min(1, dot / (Math.hypot(...u) * Math.hypot(...v) || 1))))
  }
}

/** numbers that are put together step by step */
function groups(count: number) {
  const up = new Uint32Array(count).map((_, i) => i)
  const of = (i: number) => {
    while (up[i] !== i) i = up[i] = up[up[i]]
    return i
  }
  return { of, join: (a: number, b: number) => { up[of(a)] = of(b) } }
}
