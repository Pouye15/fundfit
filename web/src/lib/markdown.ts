/** A small, safe reader for the Markdown that FundFit exports (headings, paragraphs, lists,
 * tables, one-line italics). It returns data, never HTML: React renders it as text. */

export type Block =
  | { type: 'heading'; level: 1 | 2 | 3; text: string }
  | { type: 'paragraph'; text: string; italic: boolean }
  | { type: 'list'; items: string[] }
  | { type: 'table'; head: string[]; rows: string[][] }

/** Split a table row on pipes that are not escaped (`\|`). */
export function splitRow(line: string): string[] {
  const cells: string[] = []
  let current = ''
  const body = line.trim().replace(/^\|/, '').replace(/\|$/, (m, offset, whole: string) =>
    whole[offset - 1] === '\\' ? m : '',
  )
  for (let i = 0; i < body.length; i++) {
    const ch = body[i]
    if (ch === '\\' && body[i + 1] === '|') {
      current += '|'
      i++
    } else if (ch === '|') {
      cells.push(current.trim())
      current = ''
    } else {
      current += ch
    }
  }
  cells.push(current.trim())
  return cells
}

const isRule = (line: string) => /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$/.test(line.trim())

export function parseMarkdown(text: string): Block[] {
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  const blocks: Block[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i] ?? ''
    const heading = /^(#{1,3})\s+(.*)$/.exec(line)
    if (!line.trim()) {
      i++
    } else if (heading) {
      blocks.push({ type: 'heading', level: (heading[1]?.length ?? 1) as 1 | 2 | 3, text: heading[2] ?? '' })
      i++
    } else if (line.startsWith('- ')) {
      const items: string[] = []
      while (i < lines.length && (lines[i] ?? '').startsWith('- ')) {
        items.push((lines[i] ?? '').slice(2))
        i++
      }
      blocks.push({ type: 'list', items })
    } else if (line.startsWith('|') && isRule(lines[i + 1] ?? '')) {
      const head = splitRow(line)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && (lines[i] ?? '').startsWith('|')) {
        rows.push(splitRow(lines[i] ?? ''))
        i++
      }
      blocks.push({ type: 'table', head, rows })
    } else {
      const parts: string[] = []
      while (i < lines.length && (lines[i] ?? '').trim() && !/^(#{1,3}\s|- |\|)/.test(lines[i] ?? '')) {
        parts.push((lines[i] ?? '').trim())
        i++
      }
      const joined = parts.join(' ')
      const italic = /^_[^_].*[^_]_$/.test(joined) || /^_[^_]_$/.test(joined)
      blocks.push({ type: 'paragraph', text: italic ? joined.slice(1, -1) : joined, italic })
    }
  }
  return blocks
}
