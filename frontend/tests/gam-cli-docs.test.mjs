import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import test from 'node:test'
import en from '../src/locales/en.ts'
import zh from '../src/locales/zh-CN.ts'
import { MODEL_RESOLUTIONS, SEEDREAM_55 } from '../src/seedream-ui.ts'

const skills = new URL('../../.agents/skills/', import.meta.url)
const skip = !existsSync(new URL('AGENTS.md', skills)) && 'GAM Skills submodule is not initialized'

test('gam-cli field names and card labels match both UI languages', { skip }, () => {
  const table = readFileSync(new URL('gam-cli/references/ui-field-names.md', skills), 'utf8')
  const seen = new Set()
  let prefix
  for (const line of table.split(/\r?\n/)) {
    if (line === '## 图片生成') prefix = 'seedream'
    if (line === '## 视频生成') prefix = 'seedance'
    if (!line.startsWith('| ') || !line.includes('`')) continue
    const cells = line.split('|').slice(1, -1).map(cell => cell.trim())
    const [zhName, enName, keys] = cells.slice(-3)
    const [key, short] = keys.split(' / ').map(name => name.replaceAll('`', ''))
    assert.ok(!seen.has(key), key)
    seen.add(key)
    if (cells.length === 5) {
      const field = cells[0].replaceAll('`', '')
      const property = field === 'prompt' ? 'promptTitle' : field.replace(/_(.)/g, (_, c) => c.toUpperCase())
      assert.equal(key, `${prefix}.create.${property}`)
    } else if (key.includes('.models.')) {
      const model = cells[0].split('`')[1]
      const kind = cells[0].startsWith('图片模型') ? 'seedream' : 'seedance'
      if (kind === 'seedream') assert.ok(Object.hasOwn(MODEL_RESOLUTIONS, model), model)
      const property = model === SEEDREAM_55 ? 'seedream55' : model
      assert.equal(key, `${kind}.models.${property}`)
    }
    for (const [locale, label] of [
      [zh, zhName],
      [en, enName],
    ]) {
      const parts = key.split('.')
      const property = parts.pop()
      const group = parts.reduce((obj, part) => obj[part], locale)
      assert.equal(typeof group[property], 'string', key)
      if (short) {
        assert.equal(short, property + 'Short')
        assert.equal(typeof group[short], 'string', short)
      }
      const card = short && group[short] !== group[property] ? `（卡片：${group[short]}）` : ''
      assert.equal(label, group[property] + card, key)
    }
  }
  for (const key of [
    'seedream.create.promptTitle',
    'seedance.create.promptTitle',
    'aiCreation.generationSource',
    'aiCreation.customApiKey',
    'aiCreation.forfunerAI',
    'seedance.create.adaptive',
  ]) {
    assert.ok(seen.has(key), key)
  }
})
