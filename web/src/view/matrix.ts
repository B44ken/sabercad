// where things stand: a turn and a move, as three rows of a matrix and a point, the way saber writes them
import type { Said } from '../run/runner'

export type V3 = [number, number, number]
/** where x, y and z go, and the origin */
export interface Pose { x: V3; y: V3; z: V3; at: V3 }

export const HOME: Pose = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1], at: [0, 0, 0] }
export const plus = (a: V3, b: V3, times = 1): V3 => [a[0] + b[0] * times, a[1] + b[1] * times, a[2] + b[2] * times]
export const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
export const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
export const long = (a: V3) => Math.hypot(...a)
export const unit = (a: V3): V3 => { const size = long(a) || 1; return [a[0] / size, a[1] / size, a[2] / size] }
export const between = (a: V3, b: V3, t: number): V3 => plus(a, plus(b, a, -1), t)

export const moved = (by: V3): Pose => ({ ...HOME, at: by })
/** a point that turns and moves with it */
export const placed = (p: V3, { x, y, z, at }: Pose): V3 => plus(plus(plus(at, x, p[0]), y, p[1]), z, p[2])
const turned = (p: V3, pose: Pose) => placed(p, { ...pose, at: [0, 0, 0] })
/** first a, then b */
export const then = (a: Pose, b: Pose): Pose => ({ x: turned(a.x, b), y: turned(a.y, b), z: turned(a.z, b), at: placed(a.at, b) })

export const of = (rows: number[][]): Pose => ({ x: rows[0] as V3, y: rows[1] as V3, z: rows[2] as V3, at: [0, 0, 0] })
/** whether it only turns, and doesn't scale or mirror */
export const stiff = ({ x, y, z }: Pose) => long(plus(cross(x, y), z, -1)) < 1e-9 && Math.abs(long(x) - 1) < 1e-9 && Math.abs(long(y) - 1) < 1e-9

export function spin(axis: number, degrees: number): Pose {
  const a = degrees * Math.PI / 180, rows = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], i = (axis + 1) % 3, k = (axis + 2) % 3
  rows[i][i] = rows[k][k] = Math.cos(a)
  rows[i][k] = Math.sin(a)
  rows[k][i] = -Math.sin(a)
  return of(rows)
}

/** what a step on the way to a matrix does. axis: what it turns around, plane: what it mirrors at */
export interface Part { pose(t: number): Pose; axis?: V3; plane?: number }

/** the turns of a matrix as they stand in the script, one after the other, each from nothing at 0 to all of it at 1 */
export function partsOf(said: Said[]): Part[] {
  return said.flatMap(([name, args, more]): Part[] => {
    const given = ['x', 'y', 'z'].map((axis, i) => args[i] ?? more[axis])
    const unitOf = (i: number): V3 => [+(i === 0), +(i === 1), +(i === 2)]
    if (name === 'Turn') {
      return given.flatMap((angle, i) => angle ? [{ pose: (t: number) => spin(i, t * (angle as number)), axis: unitOf(i) }] : [])
    }
    if (name === 'Mirror' || name === 'Scale') {
      const one = Array.isArray(args[0]) ? args[0] : args.length === 1 && name === 'Scale' && !Object.keys(more).length ? [args[0], args[0], args[0]] : given
      const to = one.map(x => name === 'Mirror' ? x ? -1 : 1 : (x as number) ?? 1)
      const size = (i: number, t: number) => { const x = 1 + (to[i] - 1) * t; return Math.abs(x) < 0.002 ? 0.002 : x }
      const plane = to.findIndex(x => x < 0)
      return [{ pose: t => ({ x: [size(0, t), 0, 0], y: [0, size(1, t), 0], z: [0, 0, size(2, t)], at: [0, 0, 0] }), plane: plane < 0 ? undefined : plane }]
    }
    const rows = name === 'Matrix' ? args[0] as number[][] : facing(args[0] ?? more.direction, args[1] ?? more.up)
    return [toRows(of(rows))]
  })
}

/** like Facing in core/matrix.py */
function facing(direction: unknown, up: unknown): number[][] {
  const z = unit(direction as V3), top = up as V3 ?? (Math.hypot(z[0], z[1]) > 1e-9 ? [0, 0, 1] : [0, 1, 0])
  const y = unit(plus(top, z, -dot(top, z)))
  return [cross(y, z), y, z]
}

/** any matrix. A stiff one turns around one axis, all others go there straight */
function toRows(to: Pose): Part {
  if (!stiff(to)) return { pose: t => ({ x: between(HOME.x, to.x, t), y: between(HOME.y, to.y, t), z: between(HOME.z, to.z, t), at: [0, 0, 0] }) }
  const angle = Math.acos(Math.max(-1, Math.min(1, (to.x[0] + to.y[1] + to.z[2] - 1) / 2)))
  let axis: V3 = [to.y[2] - to.z[1], to.z[0] - to.x[2], to.x[1] - to.y[0]]
  if (long(axis) < 1e-6) {  // nothing or half a turn: then x + turned x lies on the axis, if it isn't zero
    axis = ([HOME.x, HOME.y, HOME.z] as const).map((v, i) => plus(v, [to.x, to.y, to.z][i])).sort((a, b) => long(b) - long(a))[0]
  }
  axis = unit(axis)
  return { axis, pose: t => ({ x: around(HOME.x, axis, angle * t), y: around(HOME.y, axis, angle * t), z: around(HOME.z, axis, angle * t), at: [0, 0, 0] }) }
}
const around = (p: V3, axis: V3, angle: number): V3 =>
  plus(plus([p[0] * Math.cos(angle), p[1] * Math.cos(angle), p[2] * Math.cos(angle)], cross(axis, p), Math.sin(angle)), axis, dot(axis, p) * (1 - Math.cos(angle)))
