// bun tests/page.ts: opens the page in Chrome and checks what a user does with it. The camera has to stay where it is
import { mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { deflateRawSync } from 'node:zlib'
import puppeteer from 'puppeteer-core'

const dist = `${import.meta.dir}/../dist`
const server = Bun.serve({ port: 0, fetch: request => new Response(Bun.file(dist + new URL(request.url).pathname.replace(/\/$/, '/index.html'))) })
const browser = await puppeteer.launch({ executablePath: process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', args: ['--use-angle=metal'] })
const page = await browser.newPage()
let bad = 0
const check = (what: string, right: unknown, more: unknown = '') => { bad += +!right; console.log(right ? '  ok ' : '  BAD', what, right ? '' : more) }
page.on('error', error => check('the page lives', false, error))
let over = false
browser.process()!.on('exit', (code, signal) => { if (!over) console.log('  BAD Chrome went away', new Date().toLocaleTimeString(), code, signal) })
page.on('pageerror', error => check('no error on the page', false, error))
page.on('console', message => { if (message.type() === 'error') check('nothing on the console', false, message.text()) })
await page.setViewport({ width: 1200, height: 760 })

const wait = (ms: number) => new Promise(done => setTimeout(done, ms))
const state = () => page.evaluate(() => {
  const slider = document.querySelector<HTMLInputElement>('.controls input')!
  return { time: +slider.value, steps: +slider.max, off: slider.disabled, play: document.querySelector('.controls button')!.textContent, words: slider.ariaValueText,
    mistake: document.querySelector('.mistake')?.textContent, wrong: document.querySelector('.editor [data-tone=bad]')?.textContent, now: document.querySelector('.editor [data-tone=accent]')?.textContent, facts: document.querySelector('.facts')!.textContent, hash: location.hash,
    script: document.querySelector<HTMLTextAreaElement>('.editor textarea')!.value, camera: (window as any).view.matrix.join() as string }
})
const ready = () => page.waitForFunction(() => (window as any).view && !document.querySelector<HTMLInputElement>('.controls input')!.disabled)
async function open(name: string) {
  await page.goto('about:blank')
  await page.goto(`${server.url}#${name}`)
  await ready()
  await wait(400)
}
const slide = (to: number) => page.evaluate(to => {
  const slider = document.querySelector<HTMLInputElement>('.controls input')!
  slider.value = `${to}`
  slider.dispatchEvent(new Event('input', { bubbles: true }))
}, to)
/** puts the cursor behind some text */
async function behind(text: string) {
  const at = await page.evaluate(text => {
    const node = document.querySelector('.editor pre[style*=hidden]')!.firstChild!, at = node.textContent!.indexOf(text)
    if (at < 0) return
    const range = document.createRange()
    range.setStart(node, at + text.length - 1)
    range.setEnd(node, at + text.length)
    const box = range.getBoundingClientRect()
    return [box.right - 1, (box.top + box.bottom) / 2]
  }, text)
  if (!at) throw new Error(`${text} isn't there`)
  await page.mouse.click(at[0], at[1])
  await wait(100)
}

for (const name of ['heart', 'mug', 'gear', 'bolt']) {
  console.log(name)
  await open(name)
  const first = await state(), seen = new Set<string>()
  check('plays by itself', first.play === 'Pause')
  while ((await state()).play === 'Pause') { seen.add((await state()).camera); await wait(60) }
  const end = await state()
  check('plays to the end', end.time === end.steps, end.time)
  for (let i = 0; i <= 20; i++) { await slide(end.steps * i / 20); await wait(30); seen.add((await state()).camera) }
  check('the camera stays', seen.size === 1, `${seen.size} places`)
}

console.log('edits')
await open('heart')
const before = await state()
await behind('@ Scale(1, 0.8, 1)')
await wait(400)
const clicked = await state()
check('a click plays its step', clicked.time > 7 && clicked.time <= 8 && /Scale/.test(clicked.words!), clicked)
await wait(2200)
await behind('Turn(y=20')
await wait(1900)
const step = await state()
check('and stops after it', step.play === 'Play' && step.time === 5, step.time)
await page.keyboard.type('0')
await wait(900)
const edited = await state()
check('an edit keeps the step', edited.time === 5 && /y=200/.test(edited.words!), edited)
check('and the camera', edited.camera === before.camera)
check('and changes the part', edited.facts !== before.facts)
check('and the address', edited.hash !== before.hash)
await page.keyboard.type('x')
await wait(900)
const wrong = await state()
check('a mistake is shown', wrong.mistake?.includes('SyntaxError'), wrong.mistake)
await slide(3.5)
await wait(300)
check('and the last model is still there', !(await state()).off && (await state()).facts === edited.facts)
await page.keyboard.press('Backspace')
await wait(900)
check('and gone again', !(await state()).mistake)
const lines = (await state()).script.split('\n')
await page.goto('about:blank')
await page.goto(`${server.url}${edited.hash}`)
await ready()
check('the address brings the script back', (await state()).script === lines.join('\n'))

console.log('param, dim and STL')
const link = (script: string) => deflateRawSync(script).toString('base64url')
await open(link('from saber import *\n\nsize = param("size", 20, 10, 40)\nbox = Cube(size)\ndim("width", "x")\nexport(box - Disc(d=5) * Line(z=50) * (0, 0, -25))\n'))
await slide(99)
await wait(300)
const small = await state()
check('dim is shown', await page.evaluate(() => /width 20/.test(document.querySelector('.sizes')!.textContent!)))
const folder = mkdtempSync(`${tmpdir()}/saber-`)
await (await browser.target().createCDPSession()).send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: folder })
await page.evaluate(() => [...document.querySelectorAll('button')].find(one => one.textContent === 'Download STL')!.click())
await wait(1200)
const file = readdirSync(folder).find(name => name.endsWith('.stl')), stl = file && readFileSync(`${folder}/${file}`)
check('the STL is whole', stl && stl.length > 84 && stl.length === 84 + 50 * stl.readUInt32LE(80), file)
rmSync(folder, { recursive: true })
await page.evaluate(() => {
  const input = document.querySelector<HTMLInputElement>('.params input')!
  input.value = '30'
  input.dispatchEvent(new Event('input', { bubbles: true }))
})
await wait(600)
const large = await state()
check('a param slider writes into the script', /param\("size", 30, 10, 40\)/.test(large.script), large.script)
check('and makes the part anew', /^30\.0/.test(large.facts), large.facts)
check('and the camera stays', large.camera === small.camera)

console.log('the editor')
/** the boxes of one letter in the code and in the textarea's own text, which only a copy of it in a div can tell */
const layers = () => page.evaluate(() => {
  const area = document.querySelector<HTMLTextAreaElement>('.editor textarea')!, pres = [...document.querySelectorAll<HTMLElement>('.editor pre')], box = document.querySelector('.editor')!
  const copy = document.createElement('div'), style = getComputedStyle(area)
  for (const name of style) copy.style.setProperty(name, style.getPropertyValue(name))
  copy.textContent = area.value + '\n'
  copy.style.visibility = 'hidden'
  area.parentElement!.append(copy)
  const line = area.value.split('\n').sort((a, b) => b.length - a.length)[0], at = area.value.indexOf(line) + (line.length >> 1)
  const letter = (layer: Element) => {
    const walk = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT)
    let left = at
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      if (left >= node.textContent!.length) { left -= node.textContent!.length; continue }
      const range = document.createRange()
      range.setStart(node, left)
      range.setEnd(node, left + 1)
      const { left: x, top: y, width } = range.getBoundingClientRect()
      return [x, y, width]
    }
  }
  const letters = [...pres, copy].map(letter).filter(one => one !== undefined), sizes = [...pres, area].map(one => `${one.offsetWidth} ${one.offsetHeight} ${one.offsetLeft} ${one.offsetTop}`)
  copy.remove()
  const inner = [area.scrollWidth - area.clientWidth, area.scrollHeight - area.clientHeight, area.scrollLeft, area.scrollTop].join()
  return { letters, off: Math.max(...letters.flatMap(one => one.map((x, i) => Math.abs(x - letters[0][i])))), sizes: [...new Set(sizes)], inner, wide: box.scrollWidth - box.clientWidth, count: pres.length }
})
const aligned = async (what: string) => { const all = await layers(); check(`the layers lie on each other: ${what}`, all.letters.length >= 3 && all.off < 0.5 && all.sizes.length === 1 && all.inner === '0,0,0,0' && all.count >= 3, all) }
const undo = async (redo = false) => { await page.keyboard.down('Meta'); if (redo) await page.keyboard.down('Shift'); await page.keyboard.press('z', { commands: [redo ? 'redo' : 'undo'] }); if (redo) await page.keyboard.up('Shift'); await page.keyboard.up('Meta'); await wait(100) }
await open('gear')
await slide(4)
await wait(300)
await aligned('gear')
check('long lines run on to the side', (await layers()).wide > 0)
await open(link('from saber import *\n\nsize = param("size", 20, 10, 40)\nname = "🦷 é 漢字 👨‍👩‍👧 -> != fi"  # 🦷\tafter a tab, and a long, long, long, long, long, long comment\nexport(Cube(size))\n'))
await aligned('emoji and tabs')
const start = (await state()).script
await behind('import *')
await page.keyboard.type('  # hi')
await wait(600)
const typed = (await state()).script, knob = await page.evaluate(() => { const { left, top, width, height } = document.querySelector('.params input')!.getBoundingClientRect(); return [left, top + height / 2, width] })
await page.mouse.move(knob[0] + knob[2] / 3, knob[1])
await page.mouse.down()
for (let i = 1; i <= 12; i++) { await page.mouse.move(knob[0] + knob[2] * (1 / 3 + i / 30), knob[1]); await wait(30) }
await page.mouse.up()
await wait(500)
const dragged = await state(), size = Number(/"size", (\d+)/.exec(dragged.script)?.[1])
check('a real drag of a param slider goes all the way', size >= 30 && size <= 34, dragged.script)
check('and the focus stays at the slider', await page.evaluate(() => document.activeElement === document.querySelector('.params input')))
await aligned('after the slider')
await behind('Cube(size)')
await undo()
check('one undo takes the whole drag back', (await state()).script === typed, (await state()).script)
for (let i = 0; i < 5 && (await state()).script !== start; i++) await undo()  // word by word
check('and what was typed before', (await state()).script === start, (await state()).script)
await undo(true)
check('redo', (await state()).script !== start)
await open(link('from saber import *\n\ndef cube(x):\n    y = x\n    return Cube(y)\n\nexport(cube(20) * (0, 0, 5))\n'))
await behind('y = x')
await page.keyboard.press('Tab')
check('Tab goes to the next stop', /    y = x   \n/.test((await state()).script), (await state()).script)
await undo()
const tabless = (await state()).script
await page.keyboard.down('Shift')
await page.keyboard.press('ArrowDown')
await page.keyboard.up('Shift')
await page.keyboard.press('Tab')
check('Tab moves lines', /\n        y = x\n        return/.test((await state()).script), (await state()).script)
await page.keyboard.down('Shift')
await page.keyboard.press('Tab')
await page.keyboard.up('Shift')
check('Shift+Tab moves them back', (await state()).script === tabless, (await state()).script)
await undo()
await undo()
check('and both can be undone', (await state()).script === tabless, (await state()).script)
await behind('def cube(x):')
await page.keyboard.press('Enter')
await page.keyboard.type('z = 1')
check('Enter indents', /x\):\n    z = 1\n/.test((await state()).script), (await state()).script)
await wait(700)
const still = (await state()).time
const [from, to] = await page.evaluate(() => { const box = document.querySelector('.editor pre[style*=hidden]')!.getBoundingClientRect(); return [[box.left + 20, box.top + 160], [box.left + 200, box.top + 160]] })
await page.mouse.move(from[0], from[1])
await page.mouse.down()
await page.mouse.move(to[0], to[1], { steps: 4 })
await page.mouse.up()
await wait(200)
check('a drag selects and chooses no step', (await state()).time === still && await page.evaluate(() => { const area = document.querySelector<HTMLTextAreaElement>('.editor textarea')!; return area.selectionEnd > area.selectionStart }))
await page.mouse.move(from[0] + 170, from[1])
await wait(100)
check('the step under the mouse is marked', await page.evaluate(() => /0, 0, 5/.test(document.querySelector('.editor [data-tone=plain]')?.textContent ?? '')))
await page.evaluate(() => document.querySelector<HTMLTextAreaElement>('.editor textarea')!.focus())
await page.keyboard.press('End')
await page.keyboard.type(' # ' + 'long '.repeat(40))
check('the cursor stays in the picture', await page.evaluate(() => { const box = document.querySelector('.editor')!; return box.scrollLeft > 0 && box.scrollLeft + box.clientWidth > box.scrollWidth - 60 }))
await aligned('after typing to the side')

console.log('a script without end')
await open(link('from saber import *\n\nsize = param("size", 30, 10, 40)\nbox = Cube(size)\nexport(box)\n'))
await wait(1500)
const calmed = (await state()).camera
await behind('box = Cube(size)')
await page.keyboard.press('End')
await page.keyboard.type('\nwhile True: pass')
await page.waitForFunction(() => /Stop/.test(document.querySelector('.status')!.textContent!), { timeout: 8000 })
await page.evaluate(() => document.querySelector<HTMLButtonElement>('.status button')!.click())
await wait(300)
check('Stop stops it', (await state()).off && !await page.evaluate(() => document.querySelector('.status')!.textContent))
for (let i = 0; i < 'while True: pass'.length; i++) await page.keyboard.press('Backspace')
await wait(2500)
const again = await state()
check('and the script runs again', !again.off && /^30\.0/.test(again.facts), again)
check('with the camera where it was', again.camera === calmed)

console.log(bad ? `${bad} bad` : 'all right')
over = true
await browser.close()
server.stop()
