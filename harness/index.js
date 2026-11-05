import { readFileSync } from 'node:fs'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'lore2art-harness'
export const inject = ['skills']

export function apply(ctx) {
  const path = fileURLToPath(new URL('../skills/lore2art/SKILL.md', import.meta.url))
  const markdown = readFileSync(path, 'utf8')
  const [, frontmatter, content] = /^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/.exec(markdown)
  const description = /^description: (.+)$/m.exec(frontmatter)[1]
  ctx.skills.register({
    name: 'lore2art',
    source: 'runtime',
    description,
    content,
    path,
    resourceBase: { kind: 'directory', path: dirname(path) },
  })
}
