// from what a script did to the steps one watches: the same place in a loop is one step that happens many times
import type { Place } from '../run/translate'
import type { Note, Ran, Value } from '../run/runner'
import { caption } from './caption'

/** one time that a step happens. tool: how the right side of a * was made, if it is one simple thing like Line(z=5) */
export interface Time { args: Value[]; more: Record<string, Value>; out: number; tool?: Note }
export interface Step {
  place: Place
  /** Disc, *, hull ... */
  name: string
  times: Time[]
  /** what of the script stands for it */
  chip: { from: number; to: number }
  caption: string
}

/** what has no step of its own right of a *: `flat * Line(z=5)` is one step */
const SIMPLE = new Set(['Point', 'Grid', 'Ring', 'Line', 'Arc', 'Circle', 'Disc', 'Sphere', 'Square', 'Rectangle', 'Cube', 'RectangularPrism'])

export function stepsOf(ran: Ran, places: Place[], source: string): Step[] {
  const steps = new Map<string, Step>(), tools = new Map<number, Note>(), used = new Set<number>()
  const seen = new Set<string>()
  for (const note of ran.notes) {
    const [id, path, name, args, more, out] = note, place = places[id]
    const { inside } = place
    if (inside?.as === 'right' && places[inside.place].name === '*' && SIMPLE.has(name)) {
      tools.set(inside.place, note)
      continue
    }
    if (shapesIn(args).includes(out) && name !== 'export') continue  // + 0 and the like
    const key = `${path} ${id}`, same = JSON.stringify([key, args, more, out])
    if (seen.has(same)) continue
    seen.add(same)
    const step = steps.get(key) ?? { place, name, times: [], chip: place, caption: '' }
    steps.set(key, step)
    const tool = tools.get(id)
    step.times.push({ args, more, out, tool: name === '*' ? tool : undefined })
    used.add(id)
  }
  const list = [...steps.values()]
  for (const step of list) {
    step.chip = chip(step.place, places, used)
    step.caption = caption(step, ran, source)
  }
  return list
}

/** the sign with its right side, or the whole call, unless there are other steps in it */
function chip(place: Place, places: Place[], used: Set<number>) {
  const call = place.args.length || place.at.from === place.from
  const from = call ? place.from : place.at.from
  const inner = places.some(one => used.has(one.id) && one !== place && one.from >= (call ? place.from : place.at.to) && one.to <= place.to)
  return { from, to: inner ? place.at.to : place.to }
}

/** all shapes in some values */
export const shapesIn = (values: Value[]): number[] => values.flatMap(one =>
  one && typeof one === 'object' ? 'shape' in one ? [one.shape] : 'list' in one ? shapesIn(one.list) : [] : [])
