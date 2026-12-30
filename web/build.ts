// bun build.ts: makes dist/, a folder for any web server. With --watch it also serves it and builds again after each change
import { cp, mkdir, rm } from 'node:fs/promises'
import { watch } from 'node:fs'
import { translate } from './src/run/translate'

const here = import.meta.dir, out = `${here}/dist`, saber = `${here}/../saber`
const python = `${here}/node_modules/@micropython/micropython-webassembly-pyscript`

async function build() {
  await rm(out, { recursive: true, force: true })
  await mkdir(out, { recursive: true })
  for (const [entry, target] of [['index.html', 'browser'], ['src/run/worker.ts', 'browser']] as const) {
    await Bun.build({ entrypoints: [`${here}/${entry}`], outdir: out, target, minify: true, define: { 'process.env.NODE_ENV': '"production"' }, publicPath: './', naming: { entry: '[name].[ext]' } })
  }

  // saber's own files, except for the engine, and what the browser needs besides
  const files: Record<string, string> = {}
  for await (const path of new Bun.Glob('**/*.py').scan(saber)) files[`/lib/saber/${path}`] = await Bun.file(`${saber}/${path}`).text()
  for await (const path of new Bun.Glob('*.py').scan(`${here}/src/python`)) {
    files[path === 'engine.py' ? '/lib/saber/core/engine.py' : `/lib/${path}`] = await Bun.file(`${here}/src/python/${path}`).text()
  }
  for (const path in files) {
    const { code, whole } = translate(files[path], false)
    if (!whole) throw new Error(`${path} can't be read`)
    files[path] = code
  }
  await Bun.write(`${out}/python.json`, JSON.stringify(files))
  for (const file of ['engine.js', 'engine.wasm', 'fonts']) await cp(`${here}/${file}`, `${out}/${file}`, { recursive: true })
  for (const file of ['micropython.mjs', 'micropython.wasm']) await cp(`${python}/${file}`, `${out}/${file}`)
}

await build()
let size = 0
for await (const path of new Bun.Glob('**/*').scan(out)) size += Bun.gzipSync(await Bun.file(`${out}/${path}`).bytes()).length
console.log(`${out}: ${(size / 1e6).toFixed(2)} MB compressed`)

if (process.argv.includes('--watch')) {
  let soon: Timer
  watch(`${here}/src`, { recursive: true }, () => {
    clearTimeout(soon)
    soon = setTimeout(() => build().then(() => console.log('built'), error => console.error(error)), 100)
  })
  const server = Bun.serve({
    port: Number(process.env.PORT ?? 8000),
    async fetch(request) {
      const path = decodeURIComponent(new URL(request.url).pathname).replace(/\/$/, '/index.html')
      const file = Bun.file(out + path)
      return await file.exists() ? new Response(file, { headers: { 'cache-control': 'no-store' } }) : new Response('not here', { status: 404 })
    },
  })
  console.log(`${server.url}`)
}
