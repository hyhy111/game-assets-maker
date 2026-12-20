import { baseCompile } from '@intlify/message-compiler'
import { readFileSync, writeFileSync } from 'node:fs'
import { languages } from '../src/locales/preferences.ts'

function flat(obj, prefix = '', result = {}) {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix + key
    if (value && typeof value === 'object' && !Array.isArray(value)) flat(value, path + '.', result)
    else result[path] = value
  }
  return result
}

const keys = Object.keys(languages)
const fixture = process.argv.indexOf('--fixture')
const data = fixture > 0 ? JSON.parse(readFileSync(process.argv[fixture + 1], 'utf8')) : null
const packs =
  data?.packs ??
  Object.fromEntries(
    await Promise.all(
      keys.map(async (code) => [code, (await import('../src/locales/' + code + '.ts')).default]),
    ),
  )
const source = flat(packs['zh-CN'])
const snapshot = new URL('./locale-source.json', import.meta.url)
const previous = data?.previous ?? JSON.parse(readFileSync(snapshot, 'utf8'))
const changes = []
for (const path of new Set([...Object.keys(source), ...Object.keys(previous)])) {
  if (previous[path] !== source[path]) {
    changes.push(path)
    console.log(!(path in source) ? 'deleted' : path in previous ? 'changed' : 'added', path)
  }
}

function tokens(s) {
  return (
    s.match(/\{[^{}]+\}|Ctrl\+[A-Z]|[↑↓←→↗]|Seedance|Seedream|Game Assets Maker|ForFuner AI|WebP|PNG|\n/g) ||
    []
  )
    .sort()
    .join('|')
}
const flatEnglish = flat(packs.en || {})
let errors = 0
for (const code of data ? Object.keys(packs) : keys) {
  const messages = flat(packs[code])
  for (const path of new Set([...Object.keys(source), ...Object.keys(messages)])) {
    const msg = messages[path]
    try {
      if (!(path in source)) throw Error('extra')
      if (!(path in messages)) throw Error('missing')
      if (typeof msg !== 'string' || !msg.trim()) throw Error('empty')
      baseCompile(msg, {
        onError(e) {
          throw e
        },
      })
      if (tokens(msg) !== tokens(source[path]))
        throw Error('tokens ' + tokens(msg) + ' vs ' + tokens(source[path]))
      if (/\.models\./.test(path) && msg !== source[path]) throw Error('model name')
      if (/[⁇▁�]/u.test(msg)) throw Error('invalid character')
      if (
        process.argv.includes('--review') &&
        !['zh-CN', 'en'].includes(code) &&
        /[a-z]{3}/i.test(msg) &&
        msg === flatEnglish[path]
      )
        console.warn('review English', code, path)
      if (!['zh-CN', 'zh-TW', 'ja'].includes(code) && /\p{Script=Han}/u.test(msg))
        console.warn('review', code, path)
    } catch (e) {
      console.error(code, path, e.message)
      errors++
    }
  }
}
if (errors) process.exitCode = 1
else if (!data && process.argv.includes('--snapshot')) {
  const selected = process.argv.slice(process.argv.indexOf('--snapshot') + 1)
  for (const path of changes) {
    if (selected.includes(path) || selected.includes('--all')) previous[path] = source[path]
  }
  writeFileSync(snapshot, JSON.stringify(previous, null, 2) + '\n')
} else if (changes.length) process.exitCode = 1
console.log(Object.keys(packs).length, 'packs,', Object.keys(source).length, 'keys,', errors, 'errors')
