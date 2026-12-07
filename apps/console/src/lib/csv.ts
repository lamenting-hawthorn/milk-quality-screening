// Small CSV reader for the files that the experiment tools write. It handles quoted fields.
// A quote inside an unquoted field is a literal character, as in `5" pipe,x`.
export function parseCsv(input: string): Record<string, string>[] {
  // A byte order mark at the start of the file is not part of the first header.
  const text = input.charCodeAt(0) === 0xfeff ? input.slice(1) : input
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false
  for (let i = 0; i < text.length; i++) {
    const c = text[i]!
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++ }
      else if (c === '"') quoted = false
      else field += c
    } else if (c === '"' && field === '') quoted = true // A quote opens quoted mode only at the start of a field.
    else if (c === ',') { row.push(field); field = '' }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++
      row.push(field); field = ''
      if (row.some((x) => x !== '')) rows.push(row)
      row = []
    } else field += c
  }
  row.push(field)
  if (row.some((x) => x !== '')) rows.push(row)
  const head = (rows.shift() ?? []).map((h) => h.trim().toLowerCase())
  // A null-prototype object blocks keys such as "__proto__" in a hostile file.
  return rows.map((r) => {
    const o = Object.create(null) as Record<string, string>
    head.forEach((h, i) => { o[h] = r[i] ?? '' })
    return o
  })
}
