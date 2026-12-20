import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

// Candidate list only. Debug traces and application data need manual classification.
const root = fileURLToPath(new URL('../src/', import.meta.url))
const candidates = new Map()
for (const file of readdirSync(root, { recursive: true }).sort()) {
  const path = relative(root, join(root, file)).split(sep).join('/')
  if (path.startsWith('locales/') || !/\.(ts|vue)$/.test(path)) continue
  const group = path.split('/').slice(0, -1).join('/') || 'src'
  const lines = readFileSync(join(root, file), 'utf8').split(/\r?\n/)
  for (const [i, line] of lines.entries()) {
    if (/^\s*(\/\/|\/\*|\*|<!--)/.test(line)) continue
    if (!/(['"\x60>][^'"\x60<>]*\p{Script=Han})/u.test(line)) continue
    if (!candidates.has(group)) candidates.set(group, [])
    candidates.get(group).push(path + ':' + (i + 1) + ' ' + line.trim().slice(0, 110))
  }
}
for (const [group, lines] of candidates) {
  console.log('\n## ' + group + ' (' + lines.length + ')\n')
  for (const line of lines) console.log('    ' + line)
}
