import { Fragment } from 'react'

function inline(text: string) {
  return text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g).map((part, index) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) return <code key={index}>{part.slice(1, -1)}</code>
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) return <strong key={index}>{part.slice(2, -2)}</strong>
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) return <em key={index}>{part.slice(1, -1)}</em>
    return <Fragment key={index}>{part}</Fragment>
  })
}

const cells = (row: string) => row.trim().replace(/^\||\|$/g, '').split('|').map(value => value.trim())
const bullet = /^\s*(?:[-*+] |\d+[.)] )/
const ordered = /^\s*\d+[.)] /

export function ChatProse({ text }: { text: string }) {
  const lines = text.split(/\r?\n/)
  const blocks = []
  for (let index = 0; index < lines.length;) {
    const start = index
    const line = lines[index++]
    if (!line.trim()) continue
    if (line.startsWith('```')) {
      const code = []
      while (index < lines.length && !lines[index].startsWith('```')) code.push(lines[index++])
      index++
      blocks.push(<pre key={start}><code>{code.join('\n')}</code></pre>)
    } else if (line.includes('|') && lines[index]?.includes('|') &&
        cells(lines[index]).every(value => /^:?-{3,}:?$/.test(value))) {
      const headers = cells(line)
      const rows = []
      index++
      while (lines[index]?.includes('|') && cells(lines[index]).length === headers.length) rows.push(cells(lines[index++]))
      blocks.push(<div className="table-scroll" key={start}><table><thead><tr>{headers.map((value, column) =>
        <th key={column} scope="col">{inline(value)}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) =>
        <tr key={rowIndex}>{row.map((value, column) => <td key={column}>{inline(value)}</td>)}</tr>)}</tbody></table></div>)
    } else if (bullet.test(line)) {
      const isOrdered = ordered.test(line)
      const items = [line.replace(bullet, '')]
      while (index < lines.length && bullet.test(lines[index]) && ordered.test(lines[index]) === isOrdered) {
        items.push(lines[index++].replace(bullet, ''))
      }
      const List = isOrdered ? 'ol' : 'ul'
      blocks.push(<List key={start}>{items.map((item, number) => <li key={number}>{inline(item)}</li>)}</List>)
    } else if (/^#{1,6} /.test(line)) {
      blocks.push(<h3 key={start}>{inline(line.replace(/^#{1,6} /, ''))}</h3>)
    } else {
      blocks.push(<p key={start}>{inline(line)}</p>)
    }
  }
  return <div className="chat-prose">{blocks}</div>
}
