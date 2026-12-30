// Python as MicroPython takes it, and with a number at every place where a shape can come out.
// Every line stays where it is, so that the lines in errors are right
import type { SyntaxNode } from '@lezer/common'
import { parser } from '@lezer/python'

/** an operation in the script. call: `name(args)`, otherwise `left sign right` */
export interface Place {
  id: number
  from: number
  to: number
  /** the name that is called, or the sign */
  name: string
  /** where the name or the sign stands */
  at: { from: number; to: number }
  /** what stands around it as its left or right side or as an argument */
  inside?: { place: number; as: 'left' | 'right' | 'argument' }
  /** of a call: where each argument stands */
  args: { from: number; to: number; name?: string }[]
}

export interface Translated { code: string; places: Place[]; whole: boolean }

const SIGNS = new Set(['+', '-', '*', '@', '&'])
const PLAIN = new Set(['super', 'locals', 'globals', 'vars', 'dir', 'eval', 'exec', 'print', 'range', 'len', 'isinstance'])
const DISPLAYS: Record<string, string> = { ArrayExpression: 'list', TupleExpression: 'tuple', SetExpression: 'set' }

/** numbered: false for files of the library, which are only made fit for MicroPython */
export function translate(source: string, numbered = true): Translated {
  const places: Place[] = []
  let whole = true
  const text = (from: number, to: number) => source.slice(from, to)
  const words = (node: SyntaxNode) => text(node.from, node.to)

  function children(node: SyntaxNode) {
    const out: SyntaxNode[] = []
    for (let child = node.firstChild; child; child = child.nextSibling) out.push(child)
    return out
  }

  /** the text of a node, with other words for some of its children */
  function write(node: SyntaxNode, how: (child: SyntaxNode, i: number) => string, skip = 0): string {
    let out = '', at = node.from
    children(node).forEach((child, i) => {
      if (i < skip) return
      out += text(at, child.from) + how(child, i)
      at = child.to
    })
    return out + text(at, node.to)
  }

  function emit(node: SyntaxNode, inside?: Place['inside']): string {
    if (node.type.isError) whole = false
    const kids = children(node)
    const names = kids.map(kid => kid.name)
    const deeper = (kid: SyntaxNode) => emit(kid)
    switch (node.name) {
      case 'String': case 'FormatString': case 'ContinuedString': case 'TypeDef': case 'DeleteStatement': case 'ImportStatement':
        return words(node)
      case 'ParenthesizedExpression':
        return write(node, kid => emit(kid, inside))
      case 'BinaryExpression': {
        const [left, sign, right] = kids.filter(kid => kid.name !== 'Comment')
        if (!right || !numbered || !SIGNS.has(words(sign)) || left.name === 'Number' && right.name === 'Number') return write(node, deeper)
        const place = add(node, words(sign), sign, inside)
        return `_saber_op(${place.id}, ` + write(node, kid =>
          kid.from === sign.from ? `, "${words(sign)}", ` : emit(kid, { place: place.id, as: kid.from === left.from ? 'left' : 'right' })) + ')'
      }
      case 'UpdateStatement': {
        const [target, sign] = kids
        const symbol = words(sign).slice(0, -1)
        if (!numbered || target.name !== 'VariableName' || !SIGNS.has(symbol)) return write(node, deeper)
        const place = add(node, symbol, sign, undefined)
        const right = text(sign.to, sign.to) + writeFrom(node, sign.to, kid => emit(kid, { place: place.id, as: 'right' }))
        return `${words(target)} = _saber_update(${place.id}, ${words(target)}, "${symbol}", (${right}))`
      }
      case 'CallExpression': {
        const [callee, list] = kids
        const args = list ? children(list).slice(1, -1) : []
        const generator = names.length === 2 && args.some(one => one.name === 'for')
        if (!list || !numbered || PLAIN.has(words(callee))) {
          return emit(callee) + text(callee.to, list?.from ?? node.to) + (list ? emit(list) : '')
        }
        const place = add(node, words(callee).split('.').at(-1)!, callee, inside)
        place.args = generator ? [] : split(args)
        const within = writeInner(list, kid => emit(kid, { place: place.id, as: 'argument' }))
        const some = args.some(one => one.name !== 'Comment')
        return `_saber_call(${place.id}, ${emit(callee)}${text(callee.to, list.from)}${some ? ', ' : ''}${generator ? `(${within})` : within})`
      }
      case 'ArgList':
        return write(node, deeper)
      case 'ArrayExpression': case 'TupleExpression': case 'SetExpression': {
        if (!names.includes('*')) return write(node, deeper)
        return `_saber_${DISPLAYS[node.name]}(${writeInner(node, deeper)})`
      }
      case 'DictionaryExpression': return `_saber_dict(${pairs(node, kids)})`
      case 'DictionaryComprehensionExpression': {
        const loop = kids.findIndex(kid => kid.name === 'for')
        const pair = kids.slice(1, loop)
        const colon = pair.find(kid => words(kid) === ':')!
        return `_saber_dict(*((${writeInner(node, kid => kid.from === colon.from ? ',' : kid.from === kids[loop].from ? `) ${words(kid)}` : targets(kid, kids) ?? emit(kid))}))`
      }
      case 'ParamList': {  // MicroPython doesn't know the / after which names may be left out
        const slash = kids.findIndex(kid => words(kid) === '/')
        return write(node, (kid, i) => slash >= 0 && (i === slash || i === slash + 1 && words(kid) === ',') ? '' : emit(kid))
      }
      case 'AssignStatement': {
        const last = kids.findLastIndex(kid => kid.name === 'AssignOp')
        return starred(node, last + 1, kids, (kid, i) => i < last ? words(kid) : emit(kid))
      }
      case 'ReturnStatement': return starred(node, 1, kids, deeper)
      case 'ForStatement': case 'ArrayComprehensionExpression': case 'ComprehensionExpression': case 'SetComprehensionExpression':
        return write(node, kid => targets(kid, kids) ?? emit(kid))
      default:
        return write(node, deeper)
    }
  }

  function add(node: SyntaxNode, name: string, at: SyntaxNode, inside: Place['inside']): Place {
    const place: Place = { id: places.length, from: node.from, to: node.to, name, at: { from: at.from, to: at.to }, inside, args: [] }
    places.push(place)
    return place
  }

  /** like write, but only what comes after a position */
  function writeFrom(node: SyntaxNode, from: number, how: (kid: SyntaxNode) => string, to = node.to) {
    let out = '', at = from
    for (const kid of children(node)) {
      if (kid.from < from || kid.to > to) continue
      out += text(at, kid.from) + how(kid)
      at = kid.to
    }
    return out + text(at, to)
  }
  /** what stands between the brackets */
  const writeInner = (node: SyntaxNode, how: (kid: SyntaxNode) => string) =>
    text(node.from, node.from + 1).match(/[([{]/) ? writeFrom(node, node.from + 1, how, node.to - 1) : writeFrom(node, node.from, how)

  /** names between for and in are not touched */
  function targets(kid: SyntaxNode, kids: SyntaxNode[]) {
    let inFor = false
    for (const one of kids) {
      if (one.name === 'in') inFor = false
      if (one.from === kid.from) return inFor ? words(kid) : undefined
      if (one.name === 'for') inFor = true
    }
  }

  /** `return *a, b` and `x = *a, b` are tuples without brackets */
  function starred(node: SyntaxNode, first: number, kids: SyntaxNode[], how: (kid: SyntaxNode, i: number) => string) {
    const has = kids.slice(first).some(kid => kid.name === '*')
    return write(node, (kid, i) => (has && i === first ? ' _saber_tuple(' : '') + how(kid, i) + (has && i === kids.length - 1 ? ')' : ''))
  }

  /** MicroPython forgets the order of a dict, so it becomes a list of pairs */
  function pairs(node: SyntaxNode, kids: SyntaxNode[]) {
    let out = '', at = node.from + 1, open = false
    kids.slice(1, -1).forEach((kid, i) => {
      out += text(at, kid.from)
      const before = kids[i]  // one further left, as the bracket is cut off
      const starts = i === 0 || before.name === ',' || before.name === 'Comment' && !open
      if (kid.name === '**') out += '*'
      else if (before.name === '**') out += `(${emit(kid)}).items()`
      else if (kid.name === ':') out += ','
      else if (kid.name === ',') { out += open ? '),' : ','; open = false }
      else if (kid.name === 'Comment') out += words(kid)
      else {
        if (starts) { out += '('; open = true }
        out += emit(kid)
      }
      at = kid.to
    })
    return out + text(at, node.to - 1) + (open ? ')' : '')  // after the line of a comment
  }

  /** where each argument of a call stands */
  function split(args: SyntaxNode[]) {
    const out: Place['args'] = []
    let from = -1, name: string | undefined
    args.forEach((kid, i) => {
      if (kid.name === ',') { from = -1; name = undefined; return }
      if (args[i + 1]?.name === 'AssignOp') { name = words(kid); return }
      if (kid.name === 'AssignOp' || kid.name === 'Comment') return
      if (from < 0) { from = kid.from; out.push({ from, to: kid.to, name }) } else out[out.length - 1].to = kid.to
    })
    return out
  }

  const code = emit(parser.parse(source).topNode)
  return whole ? { code, places, whole } : { code: source, places: [], whole }
}
