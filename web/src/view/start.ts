// where each corner of a shape comes from when its edges were rounded, or it shrank or grew: straight out of its surface, or into
// it, until the shape from before is met
import type { Picture } from './picture'

export interface Start { corners: Float32Array; edges: Float32Array }

/** sign: 1 if the shape was larger before, -1 if it was smaller. reach: how far away it can have been */
export function start(before: Picture, after: Picture, sign: number, reach: number): Start | undefined {
  const skin = after.solid ?? after.flat
  if (!skin) return
  const ways = after.solid ? waysOfSolid(after.solid) : waysOfRings(after.rings, after.up!)
  const hit = after.solid && before.solid ? triangles(before.solid.corners) : segments(before.rings, after.up ?? [0, 0, 1])
  const known = new Map<string, number[]>()
  const all = (list: Float32Array) => {
    const out = new Float32Array(list)
    for (let i = 0; i < list.length; i += 3) {
      const name = nameOf(list, i)
      let from = known.get(name)
      if (!from) {
        const way = ways.get(name), p = [list[i], list[i + 1], list[i + 2]]
        const size = way && Math.hypot(...way), d = way && size ? way.map(x => x / size * sign) : undefined
        const far = d ? hit(p, d, reach) : 0
        from = d ? p.map((x, k) => x + d[k] * far) : p
        known.set(name, from)
      }
      out.set(from, i)
    }
    return out
  }
  return { corners: all(skin.corners), edges: all(after.edges) }
}

const nameOf = (list: Float32Array, i: number) => `${list[i]} ${list[i + 1]} ${list[i + 2]}`

/** out of the surface at each corner */
function waysOfSolid({ corners, normals }: { corners: Float32Array; normals: Float32Array }) {
  const out = new Map<string, number[]>(), seen = new Set<string>()
  for (let i = 0; i < corners.length; i += 3) {
    // a side counts once, however many triangles it has here
    const name = nameOf(corners, i), side = `${name} ${[0, 1, 2].map(k => normals[i + k].toFixed(2))}`
    if (seen.has(side)) continue
    seen.add(side)
    const way = out.get(name) ?? [0, 0, 0]
    for (let k = 0; k < 3; k++) way[k] += normals[i + k]
    out.set(name, way)
  }
  return out
}
/** out of the outline, within its plane. What is filled lies left of it */
function waysOfRings(rings: Float32Array[], up: number[]) {
  const out = new Map<string, number[]>()
  for (const ring of rings) for (let i = 0; i + 3 < ring.length; i += 3) {
    const d = [0, 1, 2].map(k => ring[i + 3 + k] - ring[i + k]), size = Math.hypot(...d) || 1
    const way = [d[1] * up[2] - d[2] * up[1], d[2] * up[0] - d[0] * up[2], d[0] * up[1] - d[1] * up[0]].map(x => x / size)
    for (const at of [i, i + 3]) {
      const sum = out.get(nameOf(ring, at)) ?? [0, 0, 0]
      out.set(nameOf(ring, at), sum.map((x, k) => x + way[k]))
    }
  }
  return out
}

/** how far it is from p along d to something, or 0 if there is nothing within reach */
type Hit = (p: number[], d: number[], reach: number) => number
const NEAR = -1e-3  // what already lies on it is 0 away

function segments(rings: Float32Array[], up: number[]): Hit {
  return (p, d, reach) => {
    const side = [up[1] * d[2] - up[2] * d[1], up[2] * d[0] - up[0] * d[2], up[0] * d[1] - up[1] * d[0]]
    let best = reach
    for (const ring of rings) for (let i = 0; i + 3 < ring.length; i += 3) {
      let a = 0, b = 0, da = 0, db = 0
      for (let k = 0; k < 3; k++) {
        const u = ring[i + k] - p[k], v = ring[i + 3 + k] - p[k]
        a += u * side[k]; b += v * side[k]; da += u * d[k]; db += v * d[k]
      }
      if (a * b > 1e-9 || Math.abs(a - b) < 1e-12) continue
      const far = da + (db - da) * a / (a - b)
      if (far > NEAR && far < best) best = far
    }
    return best === reach ? 0 : Math.max(0, best)
  }
}

/** a tree of boxes, each around at most 4 triangles or two smaller boxes */
function triangles(corners: Float32Array): Hit {
  const count = corners.length / 9, order = new Uint32Array(count).map((_, i) => i)
  const middle = new Float32Array(3 * count)
  for (let i = 0; i < count; i++) for (let k = 0; k < 3; k++) middle[3 * i + k] = (corners[9 * i + k] + corners[9 * i + 3 + k] + corners[9 * i + 6 + k]) / 3
  interface Box { low: number[]; high: number[]; from: number; to: number; parts?: [Box, Box] }
  const box = (from: number, to: number): Box => {
    const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity]
    for (let i = from; i < to; i++) for (let k = 0; k < 9; k++) {
      const x = corners[9 * order[i] + k]
      low[k % 3] = Math.min(low[k % 3], x)
      high[k % 3] = Math.max(high[k % 3], x)
    }
    const out: Box = { low, high, from, to }
    if (to - from > 4) {
      const sizes = high.map((x, k) => x - low[k]), axis = sizes.indexOf(Math.max(...sizes)), half = from + to >> 1
      order.subarray(from, to).sort((a, b) => middle[3 * a + axis] - middle[3 * b + axis])
      out.parts = [box(from, half), box(half, to)]
    }
    return out
  }
  const root = box(0, count)

  return (p, d, reach) => {
    let best = reach
    const todo = [root]
    while (todo.length) {
      const { low, high, from, to, parts } = todo.pop()!
      let near = NEAR, far = best
      for (let k = 0; k < 3 && near <= far; k++) {
        const a = (low[k] - 1e-4 - p[k]) / d[k], b = (high[k] + 1e-4 - p[k]) / d[k]
        if (d[k] === 0) { if (p[k] < low[k] - 1e-4 || p[k] > high[k] + 1e-4) near = Infinity } else { near = Math.max(near, Math.min(a, b)); far = Math.min(far, Math.max(a, b)) }
      }
      if (near > far) continue
      if (parts) { todo.push(...parts); continue }
      for (let i = from; i < to; i++) best = Math.min(best, triangle(9 * order[i], p, d))
    }
    return best >= reach ? 0 : Math.max(0, best)
  }

  function triangle(i: number, p: number[], d: number[]) {
    const c = corners
    const ux = c[i + 3] - c[i], uy = c[i + 4] - c[i + 1], uz = c[i + 5] - c[i + 2], vx = c[i + 6] - c[i], vy = c[i + 7] - c[i + 1], vz = c[i + 8] - c[i + 2]
    const qx = d[1] * vz - d[2] * vy, qy = d[2] * vx - d[0] * vz, qz = d[0] * vy - d[1] * vx, det = ux * qx + uy * qy + uz * qz
    if (Math.abs(det) < 1e-12) return Infinity
    const sx = p[0] - c[i], sy = p[1] - c[i + 1], sz = p[2] - c[i + 2], a = (sx * qx + sy * qy + sz * qz) / det
    if (a < -1e-4 || a > 1.0001) return Infinity
    const rx = sy * uz - sz * uy, ry = sz * ux - sx * uz, rz = sx * uy - sy * ux, b = (d[0] * rx + d[1] * ry + d[2] * rz) / det
    if (b < -1e-4 || a + b > 1.0001) return Infinity
    const far = (vx * rx + vy * ry + vz * rz) / det
    return far > NEAR ? far : Infinity
  }
}
