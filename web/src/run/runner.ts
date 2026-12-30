// the page's side of the worker
import type { Picture } from '../view/picture'
import type { Start } from '../view/start'

/** run: the shapes of which run, by the id of its question */
type Wish =
  | { what: 'run'; code: string; anew: boolean }
  | { what: 'boxes'; run: number; shapes: number[] }
  | { what: 'picture' | 'stl'; run: number; shape: number }
  | { what: 'start'; run: number; before: number; shape: number; sign: number; reach: number }
export type Question = Wish & { id: number }
export interface Answer {
  id?: number
  ready?: true
  print?: string
  failed?: string
  ran?: Ran
  /** low and high corner of each */
  boxes?: number[][]
  picture?: Picture
  start?: Start
  stl?: Uint8Array<ArrayBuffer>
}

/** something in a script, as python/record.py tells it */
export type Value = null | boolean | number | string
  | { shape: number } | { points: [number, number, number][] } | { list: Value[] }
  | { rows: number[][]; said: Said[] }
/** a turn as it stands in the script: its name, its values by place and by name */
export type Said = [name: string, args: unknown[], more: Record<string, unknown>]
/** place, a number for the calls that led there, name, values, values by name, the new shape */
export type Note = [place: number, path: number, name: string, args: Value[], more: Record<string, Value>, out: number]

export interface Ran {
  /** after an error. before: all from the last good run is still there. nothing: the engine had to start again */
  left?: 'before' | 'nothing'
  notes: Note[]
  error: null | { kind: string; text: string; trace: string; place: number | null }
  params: [place: number, args: Value[], more: Record<string, Value>][]
  dims: [label: string, ...what: (string | [number, number, number])[]][]
  /** what was exported */
  shape: number | null
  size?: number[]
}

export class Runner {
  private worker!: Worker
  private waiting = new Map<number, { done(answer: Answer): void; fail(error: Error): void }>()
  private last = 0

  constructor(private print: (text: string) => void) { this.begin() }

  private begin() {
    this.worker = new Worker(new URL('worker.js', document.baseURI), { type: 'module' })
    this.worker.onmessage = ({ data }: MessageEvent<Answer>) => {
      if (data.print !== undefined) return this.print(data.print)
      if (data.id === undefined) return data.failed && this.failAll(data.failed)
      const one = this.waiting.get(data.id)
      this.waiting.delete(data.id)
      if (data.failed !== undefined) one?.fail(new Error(data.failed))
      else one?.done(data)
    }
    this.worker.onerror = event => this.failAll(event.message || 'the worker could not start')
  }

  private failAll(why: string) {
    for (const one of this.waiting.values()) one.fail(new Error(why))
    this.waiting.clear()
  }

  private ask(question: Wish) {
    const id = ++this.last
    return new Promise<Answer>((done, fail) => {
      this.waiting.set(id, { done, fail })
      this.worker.postMessage({ id, ...question })
    })
  }

  /** runs a script, and gives what it did and a way to its shapes. anew: those of the last good run aren't needed any more */
  async run(code: string, anew: boolean) {
    const { ran, id } = await this.ask({ what: 'run', code, anew }), run = id!
    return { ran: ran!, shapes: {
      boxes: async (shapes: number[]) => (await this.ask({ what: 'boxes', run, shapes })).boxes!,
      picture: async (shape: number) => (await this.ask({ what: 'picture', run, shape })).picture!,
      /** where the corners of a shape come from, see view/start.ts */
      start: async (before: number, shape: number, sign: number, reach: number) => (await this.ask({ what: 'start', run, before, shape, sign, reach })).start,
      stl: async (shape: number) => (await this.ask({ what: 'stl', run, shape })).stl!,
    } }
  }

  /** gives up whatever runs. All shapes are gone */
  stop() {
    this.worker.terminate()
    this.failAll('stopped')
    this.begin()
  }
}

export type Shapes = Awaited<ReturnType<Runner['run']>>['shapes']
