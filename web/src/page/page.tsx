// what is around the script and the model: b44ui's controls. React only draws them again when something in Shown changes
import { Alert, App, Btn, Card, D, Field, Grid, Muted, Resize, Segmented } from 'b44ui'
import { Editor, type Mark } from './Editor'
import { type ReactNode, type Ref, useCallback, useEffect, useRef, useState } from 'react'

export interface Param { place: number; label: string; min: number; max: number; step: number; value: number }
export interface Shown {
  text: string
  marks: Mark[]
  /** what is wrong with the script */
  mistake?: string
  examples: string[]
  example?: string
  /** what the script printed */
  said: string
  params: Param[]
  steps: number
  playing: boolean
  /** the last run was stopped or the engine is gone: the picture is only a picture */
  dead: boolean
  size: string
  canSave: boolean
  waiting: boolean
  failed: string
  /** script and model below each other */
  narrow: boolean
}
interface Does {
  type(text: string): void
  clickAt(at: number): void
  hoverAt(at: number | undefined): void
  cursorAt(at: number): void
  open(example: string): void
  play(): void
  slide(to: number): void
  stop(): void
  save(): void
  param(place: number, value: string): void
}
/** these are not React's: it only gives them their place. slider: moves 60 times a second */
interface Parts { stage: HTMLElement; slider: Ref<HTMLInputElement> }

export function Page({ shown, does, parts }: { shown: Shown; does: Does; parts: Parts }) {
  const { narrow, said, params, steps, dead, waiting, failed } = shown
  const script = <Card key="script" p={0} gap={0} grow={narrow} minWd={0} overflow="hidden">
    <D row p={8}><Segmented as="nav" aria-label="Examples" state={[shown.example, does.open]} options={shown.examples} /></D>
    <Editor className="editor" grow borderRadius={0} label="the script" lang="python" state={[shown.text, does.type]} marks={shown.marks} fontSize={narrow ? 16 : 13}
      clickAt={does.clickAt} hoverAt={does.hoverAt} cursorAt={does.cursorAt} />
    {shown.mistake && <D p={8}><Alert className="mistake">{shown.mistake}</Alert></D>}
    {params.length > 0 && <Grid className="params" cols={2} p="12px 16px" borderRadius={0} borderTop="1px solid var(--line)">
      {params.map(param => <Slider key={param.place} {...param} change={value => does.param(param.place, value)} />)}
    </Grid>}
    {said && <Muted className="said" p="8px 16px" maxHt="8em" overflow="auto" borderRadius={0} borderTop="1px solid var(--line)" whiteSpace="pre-wrap" fontFamily="var(--mono)" fontSize={12}>{said}</Muted>}
  </Card>
  const model = <Card key="model" as="main" p={0} gap={0} grow={narrow} minWd={0} overflow="hidden" position="relative">
    <Own node={parts.stage} />
    <D className="status" role="status" row align="center mid" p="0 16px">
      {waiting && <><Muted>still working on it</Muted><Btn sm click={does.stop}>Stop</Btn></>}
      {failed && <Alert>{failed}</Alert>}
    </D>
    <D className="controls" row align="mid" gap={12} p="8px 16px">
      <Btn minWd={72} click={does.play} disabled={!steps || dead}>{shown.playing ? 'Pause' : 'Play'}</Btn>
      <input ref={parts.slider} type="range" min={0} max={steps || 1} step={0.01} defaultValue={0} disabled={!steps || dead} aria-label="position in the steps"
        onInput={event => does.slide(Number(event.currentTarget.value))} />
    </D>
    <D className="facts" row align="between mid" p="0 16px 12px">
      <Muted whiteSpace="nowrap">{shown.size}</Muted>
      <Btn sm click={does.save} disabled={!shown.canSave || dead}>Download STL</Btn>
    </D>
  </Card>
  return <App ht="100dvh" minHt={0} p={8} gap={8} align="top">
    {narrow ? [model, script] : <Resize initial={Math.min(600, 0.42 * innerWidth)} min={320}>{[script, model]}</Resize>}
  </App>
}

function Own({ node }: { node: HTMLElement }): ReactNode {
  return <D grow minWd={0} borderRadius={0} ref={useCallback((at: HTMLDivElement | null) => { at?.append(node) }, [node])} />
}

/** goes ahead of the script while it is dragged, and follows it otherwise */
function Slider({ label, min, max, step, value, change }: Param & { change(value: string): void }) {
  const [now, setNow] = useState(value), input = useRef<HTMLInputElement>(null)
  useEffect(() => { if (document.activeElement !== input.current) setNow(value) }, [value])
  return <Field label={<D row align="between"><span>{label}</span><Muted fontSize={12}>{now}</Muted></D>}>
    <input ref={input} type="range" min={min} max={max} step={step} value={now} aria-label={label} onChange={() => {}}
      onInput={event => { setNow(Number(event.currentTarget.value)); change(event.currentTarget.value) }} />
  </Field>
}
