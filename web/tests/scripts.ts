// bun tests/scripts.ts [NAME ...]: runs all of saber's test scripts and examples the way the page does, in Chrome, and compares
// with python3: the size and the volume of what is exported, or what is printed and the error. Takes dist/ as it is
import { $, Glob } from 'bun'
import puppeteer from 'puppeteer-core'
import { translate } from '../src/run/translate'
import type { Ran } from '../src/run/runner'

const root = `${import.meta.dir}/../..`, dist = `${import.meta.dir}/../dist`
const names = process.argv.slice(2)
const scripts = ['tests/*/*.py', 'example/*.py'].flatMap(where => [...new Glob(where).scanSync(root)]).filter(path => !names.length || names.some(name => path.includes(name))).sort()

const server = Bun.serve({ port: 0, fetch: request => new Response(Bun.file(dist + new URL(request.url).pathname)) })
const browser = await puppeteer.launch({ executablePath: process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' })
const page = await browser.newPage()
await page.goto(`${server.url}python.json`)
await page.evaluate(() => {
  const worker = new Worker('/worker.js', { type: 'module' }), page = globalThis as any
  let said: string[] = [], done: (answer: unknown) => void
  worker.onmessage = ({ data }) => data.print !== undefined ? said.push(data.print) : data.id && done({ ...data, said })
  page.go = (code: string) => new Promise(ready => { said = []; done = ready; worker.postMessage({ id: 1, what: 'run', code, anew: true }) })
})

/** in python3: what is printed, and the size and volume at the end */
const BESIDE = `
import sys, runpy
sys.argv = sys.argv[1:]
code = 0
try: runpy.run_path(sys.argv[0], run_name='__main__')
except Exception as wrong: print(f'{type(wrong).__name__}: {wrong}')
from saber.output import shown
from saber.core.engine import numbers
if shown['shape']: print('@', *numbers('size', shown['shape'].at))`

let bad = 0
for (const path of scripts) {
  const folder = (await $`mktemp -d`.text()).trim()
  const real = (await $`cd ${folder} && PYTHONPATH=${root} python3 -B -c ${BESIDE} ${root}/${path}; rm -rf ${folder}`.nothrow().quiet()).stdout.toString().trim().split('\n')
  const { code, places, whole } = translate(await Bun.file(`${root}/${path}`).text())
  const start = performance.now()
  const { ran, failed, said } = await page.evaluate(code => (globalThis as any).go(code), code) as { ran?: Ran; failed?: string; said: string[] }
  const took = performance.now() - start
  const wrong: string[] = whole ? [] : ['not read as a whole']
  if (failed) wrong.push(failed)
  if (ran?.error && !path.includes('errors/')) wrong.push(ran.error.trace.trim())
  const lines = [...said, ...ran?.error ? [`${ran.error.kind}: ${ran.error.text}`] : []].join('\n').split('\n').filter(line => !/\.stl: size/.test(line))
  const want = real.filter(line => line[0] !== '@' && !/\.stl: size/.test(line))
  for (const [i, line] of want.entries()) if (line !== (lines[i] ?? '')) wrong.push(`line ${i + 1}: ${lines[i]}\n      instead of ${line}`)
  const size = real.find(line => line[0] === '@')?.split(' ').slice(1).map(Number)
  if (size && !size.every((x, i) => Math.abs(x - (ran?.size?.[i] ?? NaN)) < 1e-4 * Math.max(1, x))) wrong.push(`size ${ran?.size} instead of ${size}`)
  bad += +!!wrong.length
  console.log(`${path}: ${took.toFixed(0)} ms, ${ran?.notes?.length ?? 0} notes at ${places.length} places${wrong.length ? `\n   ${wrong.slice(0, 6).join('\n   ')}` : ''}`)
}
console.log(`${scripts.length} scripts, ${bad} bad`)
await browser.close()
server.stop()
