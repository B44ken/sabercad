// what .tsx files become: <p class="x">hi</p> is h('p', { class: 'x' }, 'hi') and makes a real element
type Child = Node | string | number | false | null | undefined | Child[]
type Props = Record<string, unknown> | null

export function h(tag: string | ((props: any) => Element), props: Props, ...children: Child[]): any {
  if (typeof tag === 'function') return tag({ ...props, children })
  const out = document.createElement(tag)
  for (const [name, value] of Object.entries(props ?? {})) {
    if (name.startsWith('on')) out.addEventListener(name.slice(2), value as EventListener)
    else if (value !== false && value != null) out.setAttribute(name, value === true ? '' : String(value))
  }
  out.append(...children.flat(Infinity as 1).filter(one => one !== false && one != null) as (Node | string)[])
  return out
}

type Handlers = { [name in keyof HTMLElementEventMap as `on${name}`]?: (event: HTMLElementEventMap[name]) => void }
export declare namespace h.JSX {
  type Element = any
  type IntrinsicElements = { [tag in keyof HTMLElementTagNameMap]: Handlers & { [name: string]: unknown } }
  interface ElementChildrenAttribute { children: unknown }
}
