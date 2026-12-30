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
page.on('pageerror', error => check('no error on the page', false, error))
page.on('console', message => { if (message.type() === 'error') check('nothing on the console', false, message.text()) })
await page.setViewport({ width: 1200, height: 760 })

const wait = (ms: number) => new Promise(done => setTimeout(done, ms))
const state = () => page.evaluate(() => {
  const slider = document.querySelector<HTMLInputElement>('.controls input')!
  return { time: +slider.value, steps: +slider.max, off: slider.disabled, play: document.querySelector('.controls button')!.textContent, words: slider.ariaValueText,
    mistake: document.querySelector('.mistake')?.textContent, wrong: document.querySelector('.wrong')?.textContent, facts: document.querySelector('.facts')!.textContent, hash: location.hash,
    script: [...document.querySelectorAll('.cm-line')].map(line => line.textContent).join('\n'), camera: (window as any).view.matrix.join() as string }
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
    const line = [...document.querySelectorAll('.cm-line')].find(line => line.textContent!.includes(text))
    if (!line) return
    let left = line.textContent!.indexOf(text) + text.length
    const walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT)
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      const length = node.textContent!.length
      if (left > length) { left -= length; continue }
      const range = document.createRange()
      range.setStart(node, left - 1)
      range.setEnd(node, left)
      const box = range.getBoundingClientRect()
      return [box.right - 1, (box.top + box.bottom) / 2]
    }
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

console.log('a script without end')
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
check('with the camera where it was', again.camera === small.camera)

console.log(bad ? `${bad} bad` : 'all right')
await browser.close()
server.stop()
