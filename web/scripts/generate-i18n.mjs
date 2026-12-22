import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'

const root = process.cwd()
const md = readFileSync(join(root, '2026-12-21_211423-i18n-app.md'), 'utf8')
const locales = ['id', 'en', 'zh', 'ar']
const out = { id: {}, en: {}, zh: {}, ar: {} }
let count = 0

for (const line of md.split(/\r?\n/)) {
  if (!line.startsWith('| `')) continue
  const cells = line.split('|').slice(1, -1).map((c) => c.trim())
  if (cells.length < 5) continue
  const key = cells[0].replace(/^`|`$/g, '')
  if (!/^[a-z0-9]+(\.[a-zA-Z0-9_]+)+$/.test(key)) continue
  locales.forEach((locale, i) => {
    const value = cells[i + 1]
      .replace(/^`|`$/g, '')
      .replace(/\\\|/g, '|')
      .replace(/\u200e/g, '')
      .trim()
    out[locale][key] = value
  })
  count++
}

// Keys used by the app chrome that live in common/app but are not in a table.
out.id['app.title'] = 'Gabriel'
out.en['app.title'] = 'Gabriel'
out.zh['app.title'] = 'Gabriel'
out.ar['app.title'] = 'Gabriel'

mkdirSync(join(root, 'src/i18n'), { recursive: true })
const ts = `// Generated from 2026-12-21_211423-i18n-app.md — do not hand-edit strings.\nexport const locales = ['id', 'en', 'zh', 'ar'] as const\nexport type Locale = (typeof locales)[number]\n\nexport const strings = ${JSON.stringify(out, null, 2)} as const\n\nexport type MessageKey = keyof typeof strings.id\n`
writeFileSync(join(root, 'src/i18n/strings.ts'), ts)
console.log(`Generated ${count} keys × 4 locales`)
