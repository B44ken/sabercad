// the script, with a button at each step
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands'
import { python } from '@codemirror/lang-python'
import { bracketMatching, HighlightStyle, indentUnit, syntaxHighlighting } from '@codemirror/language'
import { EditorState, StateEffect, StateField, Transaction } from '@codemirror/state'
import { Decoration, type DecorationSet, EditorView, keymap, WidgetType } from '@codemirror/view'
import { tags } from '@lezer/highlight'

export interface Span { from: number; to: number }
/** chip: what looks like a button. whole: the expression it belongs to */
export interface Button { chip: Span; whole: Span; step: number }
export interface Mistake { line: number; text: string; at?: Span }

const setMarks = StateEffect.define<{ buttons: Button[]; now: number; mistake?: Mistake }>()

class Message extends WidgetType {
  constructor(readonly text: string) { super() }
  eq(other: Message) { return other.text === this.text }
  toDOM() {
    const out = document.createElement('div')
    out.className = 'mistake'
    out.textContent = this.text
    return out
  }
}

const marks = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(old, change) {
    old = old.map(change.changes)
    for (const effect of change.effects) {
      if (!effect.is(setMarks)) continue
      const { doc } = change.state, { buttons, now, mistake } = effect.value
      const all = buttons.filter(({ chip }) => chip.to <= doc.length && chip.from < chip.to).map(({ chip, step }) =>
        Decoration.mark({ class: step === now ? 'step now' : 'step', attributes: { 'data-step': `${step}` } }).range(chip.from, chip.to))
      if (mistake && mistake.line >= 1) {
        const line = doc.line(Math.min(doc.lines, mistake.line))
        const { from, to } = mistake.at && mistake.at.to <= doc.length ? mistake.at : line
        if (from < to) all.push(Decoration.mark({ class: 'wrong' }).range(from, to))
        const last = doc.lineAt(to)
        all.push(Decoration.widget({ widget: new Message(mistake.text), block: true, side: 1 }).range(last.to))
      }
      old = Decoration.set(all, true)
    }
    return old
  },
  provide: field => EditorView.decorations.from(field),
})

const colors = syntaxHighlighting(HighlightStyle.define([
  { tag: tags.comment, class: 'c-comment' },
  { tag: [tags.string, tags.special(tags.string)], class: 'c-string' },
  { tag: [tags.number, tags.bool, tags.null], class: 'c-number' },
  { tag: [tags.keyword, tags.operatorKeyword, tags.definitionKeyword, tags.moduleKeyword, tags.controlKeyword], class: 'c-keyword' },
]))

export class Editor {
  readonly view: EditorView
  private buttons: Button[] = []
  private now = -1
  private mistake?: Mistake

  /** changed: after typing. chosen: a step was clicked, or the cursor went there with the keyboard */
  constructor(parent: Element, changed: () => void, chosen: (step: number, clicked: boolean) => void) {
    this.view = new EditorView({
      parent,
      state: EditorState.create({
        extensions: [
          history(), EditorView.lineWrapping, python(), indentUnit.of('    '), bracketMatching(), colors, marks,
          keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
          EditorView.contentAttributes.of({ 'aria-label': 'the script', spellcheck: 'false', autocapitalize: 'off', autocorrect: 'off' }),
          EditorView.domEventHandlers({
            click: (event, view) => {
              if (!view.state.selection.main.empty) return
              const button = (event.target as Element).closest?.('.step') as HTMLElement | null
              const at = view.posAtCoords({ x: event.clientX, y: event.clientY })
              const step = button ? this.next(Number(button.dataset.step)) : at === null ? undefined : this.around(at)
              if (step !== undefined) chosen(step, true)
            },
          }),
          EditorView.updateListener.of(update => {
            if (update.docChanged) {
              const to = (at: Span) => ({ from: update.changes.mapPos(at.from, 1), to: update.changes.mapPos(at.to, -1) })
              this.buttons = this.buttons.map(one => ({ ...one, chip: to(one.chip), whole: to(one.whole) }))
              if (update.transactions.some(one => one.annotation(Transaction.addToHistory) !== false)) changed()
            } else if (update.selectionSet && update.transactions.some(one => one.isUserEvent('select') && !one.isUserEvent('select.pointer'))) {
              const { main } = update.state.selection, step = main.empty ? this.around(main.head) : undefined
              if (step !== undefined) chosen(step, false)
            }
          }),
        ],
      }),
    })
  }

  get text() { return this.view.state.doc.toString() }
  /** from outside, so it doesn't count as typing */
  set text(text: string) {
    this.view.dispatch({ changes: { from: 0, to: this.view.state.doc.length, insert: text }, annotations: Transaction.addToHistory.of(false) })
  }
  replace(at: Span, text: string) { this.view.dispatch({ changes: { ...at, insert: text } }) }

  show(buttons: Button[], mistake?: Mistake) { this.buttons = buttons; this.mistake = mistake; this.mark() }
  complain(mistake?: Mistake) { this.mistake = mistake; this.mark() }
  /** the step that is seen now */
  step(now: number) {
    if (now === this.now) return
    this.now = now
    this.mark()
  }
  private mark() {
    // a function that is called twice has two steps at one place, and one button
    const places = new Map<string, Button>()
    for (const one of this.buttons) {
      const key = `${one.chip.from} ${one.chip.to}`
      if (!places.has(key) || one.step === this.now) places.set(key, one)
    }
    this.view.dispatch({ effects: setMarks.of({ buttons: [...places.values()], now: this.now, mistake: this.mistake }) })
  }

  /** where a step begins, also after typing */
  placeOf(step: number) { return this.buttons[step].chip.from }
  /** what stands in the script for a step, for those who can't see it */
  wordsOf(step: number) {
    const { from, to } = this.buttons[step].whole
    return this.view.state.sliceDoc(from, Math.min(to, from + 80))
  }

  /** the smallest step around a place in the text */
  private around(at: number) {
    const all = this.buttons.filter(({ whole }) => whole.from <= at && at <= whole.to)
    const best = all.sort((a, b) => a.whole.to - a.whole.from - (b.whole.to - b.whole.from))[0]
    return best && (all.some(one => one.step === this.now && one.whole.from === best.whole.from && one.whole.to === best.whole.to) ? this.now : best.step)
  }
  /** of several steps at one place the one after now */
  private next(step: number) {
    const { chip } = this.buttons.find(one => one.step === step)!
    const same = this.buttons.filter(one => one.chip.from === chip.from && one.chip.to === chip.to).map(one => one.step)
    return same.length > 1 && same.includes(this.now) ? same[(same.indexOf(this.now) + 1) % same.length] : step
  }
}
