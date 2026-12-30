// the page's side of the worker
import type { Picture } from '../view/picture'

export type Question =
  | { id: number; what: 'run'; code: string }
  | { id: number; what: 'picture' | 'stl'; shape: number }
export interface Answer {
  id?: number
  ready?: true
  print?: string
  failed?: string
  ran?: Ran
  picture?: Picture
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
  /** nothing ran, as it is no Python. All from the run before is still there, and here is only the error */
  kept?: true
  notes: Note[]
  error: null | { kind: string; text: string; trace: string; place: number | null }
  params: [place: number, args: Value[], more: Record<string, Value>][]
  dims: [label: string, ...what: (string | [number, number, number])[]][]
  /** what was exported */
  shape: number | null
  size?: number[]
  dimensions: Record<number, number>
}

export class Runner {
  private worker!: Worker
  private waiting = new Map<number, { done(answer: Answer): void; fail(error: Error): void }>()
  private last = 0

  constructor(private print: (text: string) => void) { this.start() }

  private start() {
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

  private ask(question: { what: 'run'; code: string } | { what: 'picture' | 'stl'; shape: number }) {
    const id = ++this.last
    return new Promise<Answer>((done, fail) => {
      this.waiting.set(id, { done, fail })
      this.worker.postMessage({ id, ...question })
    })
  }

  run = async (code: string) => (await this.ask({ what: 'run', code })).ran!
  picture = async (shape: number) => (await this.ask({ what: 'picture', shape })).picture!
  stl = async (shape: number) => (await this.ask({ what: 'stl', shape })).stl!

  /** gives up whatever runs. All shapes are gone */
  stop() {
    this.worker.terminate()
    this.failAll('stopped')
    this.start()
  }
}
