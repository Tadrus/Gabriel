import { readFileSync } from 'node:fs'

const src = readFileSync('src/i18n/strings.ts', 'utf8')
const match = src.match(/export const strings = (\{[\s\S]*\}) as const/)
if (!match) throw new Error('strings object not found')
const strings = JSON.parse(match[1])
const locales = ['id', 'en', 'zh', 'ar']
const base = strings.id
const baseKeys = Object.keys(base)
let errors = 0

for (const locale of locales) {
  const dict = strings[locale]
  const keys = Object.keys(dict)
  const missing = baseKeys.filter((key) => !(key in dict))
  const extra = keys.filter((key) => !(key in base))
  if (missing.length) {
    errors += missing.length
    console.error(`${locale}: missing keys: ${missing.slice(0, 8).join(', ')}`)
  }
  if (extra.length) {
    errors += extra.length
    console.error(`${locale}: extra keys: ${extra.slice(0, 8).join(', ')}`)
  }
  for (const key of baseKeys) {
    const value = dict[key]
    if (typeof value !== 'string' || value.trim() === '') {
      errors++
      console.error(`${locale}: empty value for ${key}`)
      continue
    }
    const expected = new Set((base[key].match(/\{[a-zA-Z0-9_]+\}/g) ?? []).sort())
    const actual = new Set((value.match(/\{[a-zA-Z0-9_]+\}/g) ?? []).sort())
    if (expected.size !== actual.size || [...expected].some((item) => !actual.has(item))) {
      errors++
      console.error(`${locale}: placeholder mismatch for ${key}`)
    }
  }
}

if (errors) {
  console.error(`i18n check failed: ${errors} issue(s)`)
  process.exit(1)
}
console.log(`i18n check passed: ${baseKeys.length} keys × ${locales.length} locales, no missing/empty/placeholder mismatches`)
