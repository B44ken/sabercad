// where the steps stand in the script, also while it is changed
import { changed, type Mark } from './Editor'

export interface Span { from: number; to: number }
/** chip: what is marked. whole: the expression it belongs to */
export interface Spot { chip: Span; whole: Span }
export interface Mistake { line: number; text: string; at?: Span }

export class Spots {
  /** one for each step */
  all: Spot[] = []
  now = -1
  mistake?: Span

  /** after typing */
  move(before: string, after: string) {
    const { from, to, by } = changed(before, after), more = by.length - (to - from)
    const moved = (at: Span) => {
      const start = at.from >= to ? at.from + more : at.from <= from ? at.from : from + by.length
      return { from: start, to: Math.max(start, at.to <= from ? at.to : at.to >= to ? at.to + more : from) }
    }
    this.all = this.all.map(({ chip, whole }) => ({ chip: moved(chip), whole: moved(whole) }))
    this.mistake &&= moved(this.mistake)
  }

  get marks(): Mark[] {
    const out: Mark[] = [], now = this.all[this.now]?.chip
    if (now) out.push({ ...now, tone: 'accent' })
    if (this.mistake) out.push({ ...this.mistake, tone: 'bad' })
    return out.filter(({ from, to }) => from < to)
  }
}
