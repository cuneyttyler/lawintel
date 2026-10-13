// A deliberately small Markdown reader for assistant answers.
//
// Models format their answers with Markdown whether or not they are asked
// to, and shown raw that is a page of asterisks and pound signs. This turns
// the handful of constructs they actually use — headings, bold, italics,
// inline code, bullet and numbered lists, rules — into a structure the
// component renders as ordinary elements. Nothing here produces HTML, so
// there is no HTML to sanitise: text stays text. Anything it does not
// recognise (a table, a link) is left as the characters the model wrote.
//
// Citation markers ([2] or [2.1]) are recognised here too, since they can
// sit inside any of the above.

export type Inline =
  | { kind: 'text'; text: string; bold: boolean; italic: boolean; code: boolean }
  | { kind: 'marker'; label: string }

export type Block =
  | { kind: 'heading'; level: number; inlines: Inline[] }
  | { kind: 'paragraph'; inlines: Inline[] }
  | { kind: 'list'; ordered: boolean; items: { depth: number; inlines: Inline[] }[] }
  | { kind: 'rule' }

interface Style {
  bold: boolean
  italic: boolean
}

// Order matters: code first (its contents are literal), then bold before
// italic so that ** is not read as two italics.
const INLINE =
  /`([^`\n]+)`|\*\*(?=\S)([^\n]+?)(?<=\S)\*\*|__(?=\S)([^\n]+?)(?<=\S)__|\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*|\[(\d{1,2})(?:\.(\d{1,2}))?\]/g

export function parseInline(text: string, style: Style = { bold: false, italic: false }): Inline[] {
  const out: Inline[] = []
  const push = (value: string, code = false) => {
    if (value) out.push({ kind: 'text', text: value, bold: style.bold, italic: style.italic, code })
  }
  let cursor = 0
  for (const match of text.matchAll(INLINE)) {
    const index = match.index ?? 0
    push(text.slice(cursor, index))
    if (match[1] !== undefined) push(match[1], true)
    else if (match[2] !== undefined) out.push(...parseInline(match[2], { ...style, bold: true }))
    else if (match[3] !== undefined) out.push(...parseInline(match[3], { ...style, bold: true }))
    else if (match[4] !== undefined) out.push(...parseInline(match[4], { ...style, italic: true }))
    else out.push({ kind: 'marker', label: match[6] ? `${match[5]}.${match[6]}` : match[5] })
    cursor = index + match[0].length
  }
  push(text.slice(cursor))
  return out
}

const HEADING = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/
const LIST_ITEM = /^(\s*)(?:([-*•])|(\d{1,3})[.)])\s+(.*)$/
const RULE = /^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$/

export function parseMarkdown(source: string): Block[] {
  const blocks: Block[] = []
  let paragraph: string[] = []

  const flush = () => {
    if (paragraph.length) blocks.push({ kind: 'paragraph', inlines: parseInline(paragraph.join('\n')) })
    paragraph = []
  }

  for (const line of source.replace(/\r\n/g, '\n').split('\n')) {
    if (!line.trim()) {
      flush()
      continue
    }
    if (RULE.test(line)) {
      flush()
      blocks.push({ kind: 'rule' })
      continue
    }
    const heading = HEADING.exec(line)
    if (heading) {
      flush()
      blocks.push({ kind: 'heading', level: heading[1].length, inlines: parseInline(heading[2]) })
      continue
    }
    const item = LIST_ITEM.exec(line)
    if (item) {
      flush()
      const ordered = item[3] !== undefined
      const depth = Math.min(Math.floor(item[1].length / 2), 3)
      const last = blocks[blocks.length - 1]
      const entry = { depth, inlines: parseInline(item[4]) }
      // A nested item keeps the list it is nested in, whatever its own bullet style.
      if (last?.kind === 'list' && (last.ordered === ordered || depth > 0)) last.items.push(entry)
      else blocks.push({ kind: 'list', ordered, items: [entry] })
      continue
    }
    const last = blocks[blocks.length - 1]
    if (!paragraph.length && last?.kind === 'list' && /^\s{2,}\S/.test(line)) {
      // An indented line straight after a list item continues that item.
      const target = last.items[last.items.length - 1]
      target.inlines.push(...parseInline(` ${line.trim()}`))
      continue
    }
    paragraph.push(line)
  }
  flush()
  return blocks
}
