import { cp, rm, readdir, copyFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { join } from 'node:path'

const root = process.cwd()
const dist = join(root, 'dist')
const src = join(dist, 'app.html')
const dst = join(root, 'index.html')

if (!existsSync(src)) throw new Error('dist/app.html not found — build failed')

await copyFile(src, dst)
await rm(join(root, 'assets'), { recursive: true, force: true })
await cp(join(dist, 'assets'), join(root, 'assets'), { recursive: true })
const files = await readdir(join(root, 'assets'))
console.log(`Preview siap: index.html + assets/ (${files.length} berkas)`)
