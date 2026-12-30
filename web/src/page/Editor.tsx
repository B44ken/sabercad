// a code editor for b44ui: a real textarea with clear text, over <Code>, over the marks.
// All of them lie in one cell of a grid that is as large as the text, and what is around it scrolls. So nothing has to be kept in step
import { Code, D, type Props } from 'b44ui'
import { type CSSProperties, type KeyboardEvent, memo, useLayoutEffect, useRef } from 'react'

export interface Mark { from: number; to: number; tone?: 'accent' | 'bad' }

// the box of <Code>. Everything else has to lie exactly on it
const PAD = 12, LINE = 12.5 * 1.5
const layer: CSSProperties = {
  gridArea: '1 / 1', margin: 0, padding: PAD, border: 0, boxSizing: 'border-box', whiteSpace: 'pre', overflowWrap: 'normal', tabSize: 2,
  font: `12.5px/${LINE}px var(--mono)`, letterSpacing: 0, textAlign: 'left',
}
const Colored = memo(Code), fill: CSSProperties = { gridArea: '1 / 1', display: 'grid' }

const css = `
textarea.b44-code:focus-visible { outline: none !important; }
textarea.b44-code::selection { background: hsl(220 60% 70% / .28); }`
const looks: Record<string, CSSProperties> = {
  plain: { background: 'var(--line)' },
  accent: { background: 'color-mix(in srgb, var(--accent) 32%, transparent)' },
  bad: { textDecoration: 'underline wavy var(--bad) 1px', textUnderlineOffset: 3 },
}
const INDENT = 4

/** state: a text that comes from outside can be undone too. All other props go to the box that scrolls */
export function Editor({ state: [text, setText], lang, marks = [], label, ...props }: Props & {
  state: [string, (text: string) => void], lang?: string, marks?: Mark[], label?: string
}) {
  const box = useRef<HTMLDivElement>(null), area = useRef<HTMLTextAreaElement>(null)
  const mine = useRef(false), leave = useRef(false)
  const last = useRef({ from: -1, time: 0 })  // the last change from outside

  // the browser's own undo only knows what looks like typing
  useLayoutEffect(() => {
    const at = area.current!
    if (at.value === text) return
    if (!at.value) { at.value = text; return }
    const { scrollTop, scrollLeft } = box.current!, before = document.activeElement as HTMLElement | null, mode = at.inputMode
    let { selectionStart: start, selectionEnd: end } = at
    mine.current = true
    at.inputMode = 'none'  // no keyboard on a phone
    at.focus({ preventScroll: true })
    // one drag of a slider is one thing to undo
    if (last.current.from >= 0 && Math.abs(changed(at.value, text).from - last.current.from) < 8 && performance.now() - last.current.time < 800) document.execCommand('undo')
    const { from, to, by } = changed(at.value, text)
    at.setSelectionRange(from, to)
    if (from < to || by) document.execCommand(by ? 'insertText' : 'delete', false, by)
    if (at.value !== text) at.value = text
    last.current = { from, time: performance.now() }
    const moved = (x: number) => x >= to ? x + by.length - (to - from) : Math.min(x, from + by.length)
    at.setSelectionRange(moved(start), moved(end))
    if (before !== at) { at.blur(); before?.focus({ preventScroll: true }) }
    at.inputMode = mode
    mine.current = false
    box.current!.scrollTo(scrollLeft, scrollTop)
  }, [text])

  function keys(event: KeyboardEvent<HTMLTextAreaElement>) {
    const at = event.currentTarget, { value, selectionStart: from, selectionEnd: to } = at
    if (event.key === 'Escape') { leave.current = true; return }  // then Tab goes on to the next control
    const free = leave.current
    if (event.key !== 'Shift') leave.current = false
    if (event.nativeEvent.isComposing || event.metaKey || event.ctrlKey || event.altKey) return
    const begin = value.lastIndexOf('\n', from - 1) + 1, before = value.slice(begin, from)
    const put = (start: number, end: number, by: string) => { at.setSelectionRange(start, end); document.execCommand(by ? 'insertText' : 'delete', false, by) }
    if (event.key === 'Tab' && !free) {
      event.preventDefault()
      if (!event.shiftKey && !value.slice(from, to).includes('\n')) return put(from, to, ' '.repeat(INDENT - before.length % INDENT))
      const close = value.indexOf('\n', to > from && value[to - 1] === '\n' ? to - 1 : to), end = close < 0 ? value.length : close
      const old = value.slice(begin, end), lines = old.split('\n').map(one => event.shiftKey ? one.replace(/^(\t| {1,4})/, '') : one && ' '.repeat(INDENT) + one)
      const by = lines.join('\n')
      if (by === old) return
      put(begin, end, by)
      const first = lines[0].length - old.split('\n')[0].length
      if (from === to) at.setSelectionRange(Math.max(begin, from + first), Math.max(begin, from + first))
      else at.setSelectionRange(begin, begin + by.length)
    } else if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      put(from, to, `\n${/^[ \t]*/.exec(before)![0]}${lang === 'python' && /:\s*(#.*)?$/.test(before) ? ' '.repeat(INDENT) : ''}`)
    } else if (event.key === 'Backspace' && from === to && /^ +$/.test(before)) {
      event.preventDefault()
      put(from - ((before.length - 1) % INDENT + 1), from, '')
    }
  }

  return <D ref={box} overflow="auto" minWd={0} minHt={0} background="var(--code)" {...props} style={{ colorScheme: 'dark', ...props.style as CSSProperties }}>
    <style href="b44-code" precedence="default">{css}</style>
    <div style={{ display: 'grid', minWidth: '100%', minHeight: '100%', width: 'max-content' }}>
      {marks.map(({ from, to, tone = 'plain' }, i) => <pre key={i} aria-hidden style={{ ...layer, color: 'transparent' }}>
        {text.slice(0, from)}<span data-tone={tone} style={{ borderRadius: 3, boxDecorationBreak: 'clone', WebkitBoxDecorationBreak: 'clone', ...looks[tone] }}>{text.slice(from, to)}</span>
      </pre>)}
      <pre aria-hidden style={{ ...layer, visibility: 'hidden' }}>{`${text}\n`}</pre>
      <Colored lang={lang ?? 'text'} background="none" aria-hidden style={fill}>{text}</Colored>
      <textarea ref={area} className="b44-code" aria-label={label} wrap="off" spellCheck={false} autoCapitalize="off" autoCorrect="off" autoComplete="off"
        style={{ ...layer, position: 'relative', width: '100%', height: '100%', minWidth: 0, resize: 'none', outline: 'none', overflow: 'hidden', background: 'none', color: 'transparent', WebkitTextFillColor: 'transparent', caretColor: 'var(--ink)', borderRadius: 0 }}
        onInput={event => { if (!mine.current) { last.current.from = -1; setText(event.currentTarget.value) } }}
        onKeyDown={keys} />
    </div>
  </D>
}

/** the one piece that is different: from..to of a became by */
export function changed(a: string, b: string) {
  const most = Math.min(a.length, b.length)
  let from = 0, same = 0
  while (from < most && a[from] === b[from]) from++
  while (same < most - from && a[a.length - 1 - same] === b[b.length - 1 - same]) same++
  return { from, to: a.length - same, by: b.slice(from, b.length - same) }
}
