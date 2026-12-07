import { describe, expect, it } from 'vitest'
import { parseCsv } from './csv'
import { MAX_FILE_BYTES, MAX_ROWS, readExperimentFile } from './experiments'

// Edge cases for the CSV reader. The tests read the code as it is and do not change it.

const plain = (rows: Record<string, string>[]) => rows.map((r) => ({ ...r }))

describe('parseCsv: empty input', () => {
  it('gives no rows for an empty file', () => {
    expect(parseCsv('')).toEqual([])
  })
  it('gives no rows for a file of blank lines', () => {
    expect(parseCsv('\n\r\n\n')).toEqual([])
  })
  it('gives no rows for a header with no data', () => {
    expect(parseCsv('a,b\n')).toEqual([])
    expect(parseCsv('a,b')).toEqual([])
  })
})

describe('parseCsv: byte order mark', () => {
  it('removes the BOM from the first header', () => {
    expect(plain(parseCsv('﻿name,age\nAsha,41\n'))).toEqual([{ name: 'Asha', age: '41' }])
  })
  it('removes the BOM before a quoted first header', () => {
    expect(plain(parseCsv('﻿"name",age\nAsha,41\n'))).toEqual([{ name: 'Asha', age: '41' }])
  })
  it('keeps a BOM that is inside a data value', () => {
    expect(parseCsv('a\n﻿x\n')[0]!.a).toBe('﻿x')
  })
})

describe('parseCsv: line endings', () => {
  it('reads CRLF, LF and lone CR as row ends', () => {
    const expected = [{ a: '1', b: '2' }, { a: '3', b: '4' }]
    expect(plain(parseCsv('a,b\r\n1,2\r\n3,4\r\n'))).toEqual(expected)
    expect(plain(parseCsv('a,b\n1,2\n3,4'))).toEqual(expected)
    expect(plain(parseCsv('a,b\r1,2\r3,4'))).toEqual(expected)
  })
  it('keeps CRLF inside a quoted field', () => {
    const rows = parseCsv('a,b\r\n"line one\r\nline two",x\r\n')
    expect(rows).toHaveLength(1)
    expect(rows[0]!.a).toBe('line one\r\nline two')
    expect(rows[0]!.b).toBe('x')
  })
  it('keeps a lone LF and a lone CR inside a quoted field', () => {
    const rows = parseCsv('a\n"x\ny"\n"p\rq"\n')
    expect(rows.map((r) => r.a)).toEqual(['x\ny', 'p\rq'])
  })
  it('does not treat a comma inside quotes as a separator', () => {
    expect(parseCsv('a,b\n"x, y",z\n')[0]).toMatchObject({ a: 'x, y', b: 'z' })
  })
})

describe('parseCsv: quotes', () => {
  it('reads a doubled quote inside a quoted field as one quote', () => {
    expect(parseCsv('a\n"he said ""hi"""\n')[0]!.a).toBe('he said "hi"')
  })
  it('reads a field that is only a doubled quote', () => {
    expect(parseCsv('a,b\n"""",x\n')[0]).toMatchObject({ a: '"', b: 'x' })
  })
  it('keeps an empty quoted field as an empty value', () => {
    expect(parseCsv('a,b\n"",x\n')[0]).toMatchObject({ a: '', b: 'x' })
  })
  it('does not throw when a quote is never closed, and reads the rest of the file as one field', () => {
    const rows = parseCsv('a,b\n"open,1\n2,3\n')
    expect(rows).toHaveLength(1)
    expect(rows[0]!.a).toBe('open,1\n2,3\n')
    expect(rows[0]!.b).toBe('')
  })
  // BUG (src/lib/csv.ts, owned by another agent): a quote in the middle of an unquoted field opens
  // quoted mode. Python csv and most readers keep it as a literal character. Here the field swallows
  // the next comma and row end, so two rows become one. RFC 4180 calls this input invalid, but the
  // reader should not lose a row. Expected: two rows, with the literal quote kept.
  it.fails('keeps a quote in the middle of an unquoted field as a literal character', () => {
    const rows = parseCsv('a,b\n5" pipe,x\ny,z\n')
    expect(rows).toHaveLength(2)
    expect(rows[0]).toMatchObject({ a: '5" pipe', b: 'x' })
  })
})

describe('parseCsv: shape of rows', () => {
  it('lowers and trims the header names', () => {
    expect(parseCsv(' Name , AGE \nx,1\n')[0]).toMatchObject({ name: 'x', age: '1' })
  })
  it('fills missing cells with an empty string and drops extra cells', () => {
    const rows = parseCsv('a,b,c\n1\n1,2,3,4\n')
    expect(plain(rows)).toEqual([{ a: '1', b: '', c: '' }, { a: '1', b: '2', c: '3' }])
  })
  it('skips blank lines between rows', () => {
    expect(parseCsv('a\n1\n\n\n2\n')).toHaveLength(2)
  })
  it('uses the last value when a header name repeats', () => {
    expect(parseCsv('a,a\n1,2\n')[0]!.a).toBe('2')
  })
  it('does not add a prototype to a row', () => {
    expect(Object.getPrototypeOf(parseCsv('a\n1\n')[0])).toBeNull()
  })
})

describe('readExperimentFile: row and size limits', () => {
  const header = 'kind,scenario,level,class,n,events,rate,ci_low,ci_high\n'
  const body = (count: number) => 'detection,s,1,c,10,1,0.1,0.0,0.3\n'.repeat(count)

  it('reads a file at the row limit', () => {
    expect(readExperimentFile('benchmark_results.csv', header + body(MAX_ROWS))).toMatchObject({ ok: true })
  })
  it('refuses a file one row over the limit', () => {
    expect(readExperimentFile('benchmark_results.csv', header + body(MAX_ROWS + 1))).toEqual({
      ok: false,
      error: 'The file has more than 50,000 rows.',
    })
  })
  it('does not count the header row or trailing blank lines against the limit', () => {
    expect(readExperimentFile('benchmark_results.csv', header + body(MAX_ROWS) + '\n\n')).toMatchObject({ ok: true })
  })
  it('refuses a file over the size limit before it reads any row', () => {
    const big = 'a'.repeat(MAX_FILE_BYTES + 1)
    expect(readExperimentFile('benchmark_results.csv', big)).toEqual({ ok: false, error: 'The file is larger than 5 MB.' })
  })
  it('refuses an empty CSV file because no columns match', () => {
    expect(readExperimentFile('benchmark_results.csv', '')).toMatchObject({ ok: false })
  })
})
