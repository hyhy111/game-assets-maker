import assert from 'node:assert/strict'
import test from 'node:test'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import {
  initialPreference,
  languages,
  resolveLocale,
  subscriptionLanguage,
} from '../src/locales/preferences.ts'

test('match preferred language independently from subscription and region', () => {
  assert.equal(Object.keys(languages).length, 12)
  for (const code in languages) {
    assert.equal(resolveLocale(code), code)
    assert.equal(subscriptionLanguage(code), code.startsWith('zh') ? 'zh' : 'en')
  }
  for (const [input, expected] of Object.entries({
    zh_Hant_CN: 'zh-TW',
    'zh-Hans-TW': 'zh-CN',
    ZH_hK: 'zh-TW',
    zh_MO: 'zh-TW',
    zh_SG: 'zh-CN',
    zh: 'zh-CN',
    pt_PT: 'pt-BR',
    ja_JP: 'ja',
    'ar-SA': 'en',
    '?': 'en',
  }))
    assert.equal(resolveLocale(input), expected)
  assert.equal(resolveLocale(), 'en')
})

test('upgrade never reads credentials, explicit auto survives first login', () => {
  const storage = {
    getItem(key) {
      return this[key]
    },
  }
  storage.locale = initialPreference(storage, 'locale')
  assert.equal(storage.locale, 'auto')
  Object.defineProperty(storage, 'gam:auth:token', {
    get() {
      throw Error('credential read')
    },
  })
  for (const value of ['auto', 'zh-CN', 'en', 'de']) {
    storage.locale = value
    assert.equal(initialPreference(storage, 'locale'), value)
  }
  delete storage.locale
  assert.equal(initialPreference(storage, 'locale'), 'zh-CN')
})

test('all shipped locale packs match the source snapshot and message tokens', () => {
  const result = spawnSync(process.execPath, ['--experimental-strip-types', 'scripts/locales.mjs'], {
    encoding: 'utf8',
  })
  assert.equal(result.status, 0, result.stdout + result.stderr)
})

test('read-only locale CLI detects invalid messages and exact source changes', (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'gam-i18n-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const file = join(dir, 'sample.json')
  const source = { a: { label: 'Hello {name}', added: 'New' } }
  function run(en, previous = { 'a.label': 'Hello {name}', 'a.added': 'New' }) {
    const data = JSON.stringify({ packs: { 'zh-CN': source, en }, previous })
    writeFileSync(file, data)
    const result = spawnSync(
      process.execPath,
      ['--experimental-strip-types', 'scripts/locales.mjs', '--fixture', file],
      { encoding: 'utf8' },
    )
    assert.equal(readFileSync(file, 'utf8'), data)
    return result
  }
  assert.equal(run(source).status, 0)
  for (const label of [undefined, ' ', '{wrong}', 'bad {']) {
    const r = run({ a: { label, added: 'New', extra: 'X' } })
    assert.equal(r.status, 1)
    assert.match(r.stderr, /en a.label/)
    assert.match(r.stderr, /en a.extra extra/)
  }
  const r = run(source, { 'a.label': 'Old', 'a.removed': 'Gone' })
  assert.equal(r.status, 1)
  assert.deepEqual(r.stdout.trim().split(/\r?\n/).slice(0, -1), [
    'changed a.label',
    'added a.added',
    'deleted a.removed',
  ])
})
