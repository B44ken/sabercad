// where the steps stand in the script, also while it is changed
import { changed, type Mark } from './Editor'

export interface Span { from: number; to: number }
/** chip: what is marked. whole: the expression it belongs to */
export interface Spot { chip: Span; whole: Span }
export interface Mistake { line: number; text: string; at?: Span }

const inside = ({ from, to }: Span, at: number) => from <= at && at < to
const same = (a: Span, b: Span) => a.from === b.from && a.to === b.to

export class Spots {
  /** one for each step */
  all: Spot[] = []
  now = -1
  mistake?: Span
  private over?: Span

  /** after typing */
  move(before: string, after: string) {
    const { from, to, by } = changed(before, after), more = by.length - (to - from)
    const moved = (at: Span) => {
      const start = at.from >= to ? at.from + more : at.from <= from ? at.from : from + by.length
      return { from: start, to: Math.max(start, at.to <= from ? at.to : at.to >= to ? at.to + more : from) }
    }
    this.all = this.all.map(({ chip, whole }) => ({ chip: moved(chip), whole: moved(whole) }))
    this.mistake &&= moved(this.mistake)
    this.over = undefined
  }

  /** the step at a letter: its mark if there is one, or the smallest expression around it. A place that runs twice has two steps, then it is the one after now */
  at(at: number, next = true) {
    const { all, now } = this
    const chips = all.filter(({ chip }) => inside(chip, at)).map(one => one.chip)
    const wholes = all.filter(({ whole }) => inside(whole, at))
    const chip = (chips.length ? chips : wholes.map(one => one.whole)).sort((a, b) => a.to - a.from - (b.to - b.from))[0]
    if (!chip) return
    const steps = all.flatMap((one, i) => same(chips.length ? one.chip : one.whole, chip) ? [i] : [])
    return steps.includes(now) ? next ? steps[(steps.indexOf(now) + 1) % steps.length] : now : steps[0]
  }
  /** true if another mark is seen */
  hover(at: number | undefined) {
    const old = this.over, step = at === undefined ? undefined : this.at(at, false)
    this.over = step === undefined ? undefined : this.all[step].chip
    return old?.from !== this.over?.from || old?.to !== this.over?.to
  }

  get marks(): Mark[] {
    const out: Mark[] = [], now = this.all[this.now]?.chip
    if (this.over && !(now && same(now, this.over))) out.push(this.over)
    if (now) out.push({ ...now, tone: 'accent' })
    if (this.mistake) out.push({ ...this.mistake, tone: 'bad' })
    return out.filter(({ from, to }) => from < to)
  }
}
