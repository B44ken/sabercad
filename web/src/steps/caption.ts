// what a step does, in plain words
import type { Note, Ran, Said, Value } from '../run/runner'
import { shapesIn, type Step, type Time } from './steps'

export const short = (x: number) => String(Number(x.toFixed(Math.abs(x) < 10 ? 2 : 1)))
const mm = (x: unknown) => typeof x === 'number' ? `${short(x)} mm` : ''
const AXES = ['x', 'y', 'z'] as const

export function caption({ name, times, place }: Step, ran: Ran, source: string): string {
  const time = times[0], count = times.length
  const dimension = (value: Value) => {
    if (!value || typeof value !== 'object') return -1
    return 'shape' in value ? ran.dimensions[value.shape] : 'points' in value ? 0 : -1
  }
  const often = count > 1 ? `, ${count} times` : ''
  const written = (from: number, to: number) => {
    const text = source.slice(from, to).trim()
    return /^[A-Za-z_]\w*$/.test(text) ? text : ''
  }
  const left = written(place.from, place.at.from), right = written(place.at.to, place.to)

  switch (name) {
    case '+': {
      if (count > 1) return `add ${count} parts, one after another`
      return left && right && left !== right ? `join ${left} and ${right}` : 'join the two'
    }
    case '-': {
      if (count > 1) return `cut away ${count} pieces, one after another`
      return left && right ? `cut ${right} out of ${left}` : right ? `cut ${right} out of it` : 'cut the red part away'
    }
    case '&': return 'keep only what lies in both' + often
    case 'sum': {
      const all = shapesIn(time.args).length
      return `join ${all === 1 ? 'the one part' : all === 2 ? 'both' : `all ${all}`}` + often
    }
    case '@': return turns(time.args[1]) + often
    case '*': return times_(time) + often
    case 'hull': {
      const all = shapesIn(time.args).length
      return `stretch a skin around ${all === 1 ? 'it' : all === 2 ? 'both' : `all ${all || 'points'}`}` + often
    }
    case 'revolve': {
      const angle = time.args[1] ?? time.more.angle ?? 360
      return (angle === 360 ? 'spin it around the axis' : `spin it by ${short(angle as number)}° around the axis`) + often
    }
    case 'twist': return `twist it by ${short((time.args[1] ?? time.more.angle) as number)}° from bottom to top` + often
    case 'shrink': return `take ${mm(time.args[1] ?? time.more.by)} off all around` + often
    case 'soften': return `round the ${dimension(time.args[0]) === 2 ? 'corners' : 'edges'} by ${mm(time.args[1] ?? time.more.by ?? 1)}` + often
    case 'export': return 'the finished part'
    default: return drawing([0, 0, name, time.args, time.more, time.out], ran.dimensions[time.out]) + often
  }

  function times_({ args: [a, b], tool }: Time): string {
    const points = [b, a].find(one => dimension(one) === 0)
    if (points && typeof points === 'object' && 'points' in points && points.points.length === 1) return moved(points.points[0])
    if (tool && dimension(b) === 0) {
      const number = tool[2] === 'Grid' ? (tool[3][0] as number) * (tool[3][1] as number) : tool[2] === 'Ring' ? tool[3][0] ?? tool[4].count : 1
      return number === 1 ? 'move it' : `put a copy at each of ${number} points`
    }
    if (points) return typeof points === 'object' && 'points' in points ? `put a copy at each of ${points.points.length} points` : 'put a copy at each point'
    if (tool?.[2] === 'Line') {
      const way = straight(tool)
      if (way && !way[0] && !way[1] && way[2]) return `pull it ${way[2] > 0 ? 'up' : 'down'} by ${mm(Math.abs(way[2]))}`
      if (way) return `pull it along a line of ${mm(Math.hypot(...way))}`
    }
    if (tool?.[2] === 'Disc' || tool?.[2] === 'Sphere') {
      const wide = width(tool)
      if (dimension(a) === 1) return `make a ${tool[2] === 'Sphere' ? 'rod' : 'band'} of it, ${mm(wide)} thick`
      return `let it grow by ${mm(wide && wide / 2)} all around`
    }
    if (dimension(b) === 1 || dimension(a) === 1) return 'pull it along the curve'
    return 'spread one over every point of the other'
  }
}

/** where a Line goes, if it is one straight piece from the origin */
function straight([, , , args, more]: Note): number[] | undefined {
  if (args.length === 1 && args[0] && typeof args[0] === 'object' && 'points' in args[0]) return args[0].points[0]
  if (!args.length && !more.end) return AXES.map(axis => Number(more[axis] ?? 0))
}

function moved(by: number[]) {
  const words = [['right', 'left'], ['back', 'forward'], ['up', 'down']]
  const parts = by.flatMap((x, i) => x ? [`${short(Math.abs(x))} ${words[i][x > 0 ? 0 : 1]}`] : [])
  return parts.length ? `move it ${parts.join(', ')}` : 'leave it where it is'
}

function turns(value: Value) {
  if (!value || typeof value !== 'object' || !('said' in value)) return 'turn it'
  return value.said.map(turn).filter(Boolean).join(', then ') || 'leave it as it is'
}

function turn([name, args, more]: Said): string {
  const given = AXES.map((axis, i) => args[i] ?? more[axis])
  switch (name) {
    case 'Turn': return given.flatMap((angle, i) => angle ? [`turn it by ${short(angle as number)}° around ${AXES[i]}`] : []).join(', then ')
    case 'Mirror': return given.flatMap((yes, i) => yes ? [`swap ${['left and right', 'front and back', 'top and bottom'][i]}`] : []).join(', then ')
    case 'Scale': {
      const all = Array.isArray(args[0]) ? args[0] as number[] : args.length === 1 && !Object.keys(more).length ? [args[0], args[0], args[0]] : given.map(x => x ?? 1)
      if (all[0] === all[1] && all[1] === all[2]) return `scale it to ${short(100 * (all[0] as number))}%`
      return all.flatMap((x, i) => x === 1 ? [] : [`scale ${AXES[i]} to ${short(100 * (x as number))}%`]).join(', ')
    }
    case 'Facing': return 'turn its top to a new side'
    default: return 'turn it with a matrix'
  }
}

/** how wide something round is */
function width([, , , args, more]: Note): number | undefined {
  const r = more.r ?? more.radius ?? args[0], d = more.d ?? more.diameter
  return typeof d === 'number' ? d : typeof r === 'number' ? 2 * r : undefined
}

function drawing(note: Note, dimension: number): string {
  const [, , name, args, more] = note, wide = width(note)
  const get = (i: number, key: string) => args[i] ?? more[key]
  switch (name) {
    case 'Disc': return `draw a disc, ${mm(wide)} wide`
    case 'Circle': return `draw a circle, ${mm(wide)} wide`
    case 'Rectangle': return `draw a rectangle, ${short(get(0, 'width') as number)} × ${mm(get(1, 'height'))}`
    case 'Square': return `draw a square, ${mm(get(0, 'size'))} wide`
    case 'Polygon': return 'draw a shape from its corners'
    case 'RegularPolygon': return `draw a shape with ${get(0, 'sides')} equal sides`
    case 'Slot': return 'make a slot along the line'
    case 'Text': return `write ${JSON.stringify(get(0, 'text'))}`
    case 'SVGPath': return dimension === 2 ? 'draw the shape of an SVG path' : 'draw the curve of an SVG path'
    case 'Line': return 'draw a line'
    case 'Arc': return 'draw an arc'
    case 'Spline': return 'draw a smooth curve'
    case 'Sphere': return `make a ball, ${mm(wide)} wide`
    case 'Cube': return `make a cube, ${mm(get(0, 'size'))} wide`
    case 'RectangularPrism': return `make a block, ${short(get(0, 'x') as number)} × ${short(get(1, 'y') as number)} × ${mm(get(2, 'z'))}`
    case 'Thread': return `make a thread, ${mm(wide)} wide and ${mm(more.length)} long`
    case 'Point': return 'set a point'
    case 'Grid': return `set ${get(0, 'nx')} × ${get(1, 'ny')} points`
    case 'Ring': return `set ${get(0, 'count')} points in a ring`
    default: return name
  }
}
