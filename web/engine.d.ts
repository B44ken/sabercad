/** saber's engine: engine.js and engine.wasm */
export interface Engine {
  make(what: string, shapes?: number[], numbers?: number[], text?: string, font?: Uint8Array): number
  ask(what: string, shapes: number[]): Uint8Array<ArrayBuffer>
  drop(shape: number): void
}
export function load(): Promise<Engine>
