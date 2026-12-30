// the sizes that dim(...) shows: a line and a number over the picture
import type { Ran } from '../run/runner'
import { long, plus, type V3 } from './matrix'

export interface Size { from: V3; to: V3; text: string }

/** box: low and high corner of the finished part */
export function sizesOf(dims: Ran['dims'], box: number[]): Size[] {
  const low = box.slice(0, 3) as V3, high = box.slice(3) as V3, room = 0.07 * long(plus(high, low, -1))
  return dims.map(([label, ...what]) => {
    let [from, to] = what as [V3, V3]
    if (typeof what[0] === 'string') {  // beside the box: x in front, y to the left, z in front at the right
      const axis = 'xyz'.indexOf(what[0])
      from = axis === 0 ? [low[0], low[1] - room, low[2]] : axis === 1 ? [low[0] - room, low[1], low[2]] : [high[0] + room, low[1], low[2]]
      to = [...from]
      to[axis] = high[axis]
    }
    return { from, to, text: `${label} ${Number(long(plus(to, from, -1)).toFixed(2))}` }
  })
}

/** place: where a point in space is seen */
export function drawSizes(into: SVGElement, sizes: Size[], place: (p: V3) => [number, number]) {
  const make = (tag: string, attributes: Record<string, number>, text = '') => {
    const out = document.createElementNS('http://www.w3.org/2000/svg', tag)
    for (const [name, value] of Object.entries(attributes)) out.setAttribute(name, value.toFixed(1))
    out.textContent = text
    return out
  }
  into.replaceChildren(...sizes.flatMap(({ from, to, text }) => {
    const [x1, y1] = place(from), [x2, y2] = place(to), length = Math.hypot(x2 - x1, y2 - y1) || 1
    const x = (y1 - y2) / length * 5, y = (x2 - x1) / length * 5  // across the line, for its ends
    return [
      make('line', { x1, y1, x2, y2 }),
      ...[[x1, y1], [x2, y2]].map(([a, b]) => make('line', { x1: a - x, y1: b - y, x2: a + x, y2: b + y })),
      make('text', { x: (x1 + x2) / 2, y: (y1 + y2) / 2 + 4 }, text),
    ]
  }))
}
