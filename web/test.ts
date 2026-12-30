// bun test.ts: opens every script of ../tests and ../example in the built page, in Chrome, and compares the size it shows with the
// STL that python3 made. then it does what one does there: types, makes a mistake, stops a script
import { deflateRawSync } from 'node:zlib'
import puppeteer from 'puppeteer-core'

const root = `${import.meta.dir}/..`
const server = Bun.serve({ port: 0, fetch: request => new Response(Bun.file(import.meta.dir + '/dist' + new URL(request.url).pathname.replace(/\/$/, '/index.html'))) })
const browser = await puppeteer.launch({ executablePath: process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' })
const page = await browser.newPage()
let bad = 0
const check = (what: string, right: unknown, more?: unknown) => { if (!right) { bad++; console.log('BAD', what, more ?? '') } }
page.on('error', error => check('the page lives', false, error))
page.on('pageerror', error => check('no error on the page', false, error))
await page.setViewport({ width: 1200, height: 760 })
await page.evaluateOnNewDocument(() => {
  new PerformanceObserver(list => { for (const { duration } of list.getEntries()) (window as any).held = Math.max((window as any).held ?? 0, duration) }).observe({ type: 'longtask', buffered: true })
})

const wait = (ms: number) => new Promise(done => setTimeout(done, ms))
const state = () => page.evaluate(() => ({
  facts: document.querySelector('.facts')!.textContent!, mistake: document.querySelector('.mistake')?.textContent ?? '', camera: (window as any).view.matrix.join(),
  script: document.querySelector('textarea')!.value, held: (window as any).held ?? 0,  // ms that the page didn't answer
}))
const until = (what: string, test: string) => page.waitForFunction(test, { timeout: 20_000 }).catch(() => check(what, false))
async function open(script: string) {
  await page.goto('about:blank')
  await page.goto(`${server.url}#${deflateRawSync(script).toString('base64url')}`)
  await until('it runs', `/ mm/.test(document.querySelector('.facts')?.textContent) || document.querySelector('.mistake')?.textContent`)
  await wait(300)
  await state()  // answers only when the page isn't held any more, and how long that was is known a moment later
  await wait(100)
  return state()
}
/** the size of an STL and what is in it, in cm3 */
async function measured(file: string) {
  const data = new DataView(await Bun.file(file).arrayBuffer()), low = [Infinity, Infinity, Infinity], high = low.map(x => -x)
  let volume = 0
  for (let at = 84; at < data.byteLength; at += 50) {
    const [a, b, c] = [12, 24, 36].map(from => [0, 4, 8].map(k => data.getFloat32(at + from + k, true)))
    for (const p of [a, b, c]) p.forEach((x, k) => { low[k] = Math.min(low[k], x); high[k] = Math.max(high[k], x) })
    volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6000
  }
  return [...high.map((x, k) => x - low[k]), volume]
}

const OTHER = ['algebra/text', 'algebra/values', 'algebra/threads']  // another font here, and no threads
for (const path of [...new Bun.Glob('tests/*/*.stl').scanSync(root)].map(path => path.slice(6, -4)).filter(path => !OTHER.includes(path)).sort()) {
  const { facts, mistake, held } = await open(await Bun.file(`${root}/${path.startsWith('example') ? '' : 'tests/'}${path}.py`).text())
  const got = facts.match(/[\d.]+/g)?.map(Number) ?? [], want = await measured(`${root}/tests/${path}.stl`)
  check(path, got.length === 4 && want.every((x, i) => Math.abs(x - got[i]) < 0.1), mistake || `${facts} instead of ${want.map(x => x.toFixed(2))}`)
  check(`${path} doesn't hold the page`, held < 1000, `${held} ms`)
}

const spring = await open('from math import *\nfrom saber import *\nexport(Curve(lambda t: (4*sin(14*t), 4*cos(14*t), t), end=14) * Cube(1))\n')
check("a long curve doesn't hold the page", spring.held < 1000, `${spring.held} ms`)

const start = await open('from saber import *\nsize = param("size", 20, 10, 40)\nexport(Cube(size))')
const shows = (text: string) => until(`it shows ${text}`, `document.querySelector('.facts').textContent.startsWith('${text}')`)
await page.focus('.params input')
await page.keyboard.press('ArrowRight')
await shows('21.0')
check('a slider writes into the script', (await state()).script.includes('"size", 21,'))
await page.focus('textarea')
await page.evaluate(() => { const area = document.querySelector('textarea')!; area.selectionStart = area.selectionEnd = area.value.length })
await page.keyboard.type('\noops')
await until('a mistake is shown', `document.querySelector('.mistake')?.textContent.includes('oops')`)
for (const _ of 'oops') await page.keyboard.press('Backspace')
await page.keyboard.type('while 1: pass')
await until('Stop comes', `document.querySelector('.status button')`)
await page.click('.status button')
await page.focus('textarea')
for (const _ of 'while 1: pass') await page.keyboard.press('Backspace')
await until('all is well again', `!document.querySelector('.mistake')?.textContent && !document.querySelector('.controls input').disabled`)
const end = await state()
check('the camera stayed', end.facts.startsWith('21.0') && end.camera === start.camera, [start, end])

const time = () => page.evaluate(() => +document.querySelector<HTMLInputElement>('.controls input')!.value)
const focused = () => page.evaluate(() => document.activeElement!.tagName)
const press = async (key: string, ...held: string[]) => { for (const one of held) await page.keyboard.down(one as any); await page.keyboard.press(key as any); for (const one of held) await page.keyboard.up(one as any); await wait(60) }
await open('from saber import *\na = Cube(9)\nb = Sphere(6)\nexport(a - b)')
await page.keyboard.press('Escape')
check('Esc goes to the editor', await focused() === 'TEXTAREA')
await page.keyboard.press('ArrowRight')
await page.click('.editor textarea')
await press('Enter', 'Control')
const playing = await time()
await wait(300)
check('Ctrl+Enter plays and leaves the editor', await time() > playing && await focused() === 'BODY')
await press('ArrowLeft', 'Meta')
check('Cmd+left goes to the start', await time() === 0)
await press('ArrowRight')
check('right goes on by one step', await time() === 1)
await page.focus('.controls input')
await press('ArrowRight', 'Meta')
check('Cmd+right goes to the end, from the slider too', await time() === 4, await time())
await press('ArrowLeft')
await page.focus('textarea')
for (const key of ['ArrowUp', 'ArrowLeft', 'ArrowDown']) await press(key)
check('the cursor moves no step', await time() === 3, await time())

console.log(bad ? `${bad} bad` : 'all right')
await browser.close()
server.stop()
process.exit(bad)
