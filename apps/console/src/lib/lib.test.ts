import { describe, expect, it } from 'vitest'
import { matches } from './hotkeys'
import { parseView, viewToParams, DEFAULT_VIEW } from './view'
import { parseCsv } from './csv'
import { readExperimentFile } from './experiments'
import { actionBlocker, canAct, canUse, homeFor } from './domain'
import { SAMPLE_M1, SAMPLE_M2 } from '../demo/experiment-samples'

const key = (init: KeyboardEventInit) => new KeyboardEvent('keydown', init)

describe('hotkeys.matches', () => {
  it('matches a plain key and ignores modifiers', () => {
    expect(matches(key({ key: 'j' }), 'j')).toBe(true)
    expect(matches(key({ key: 'j', ctrlKey: true }), 'j')).toBe(false)
  })
  it('matches mod+k with Ctrl or Meta', () => {
    expect(matches(key({ key: 'k', ctrlKey: true }), 'mod+k')).toBe(true)
    expect(matches(key({ key: 'k', metaKey: true }), 'mod+k')).toBe(true)
    expect(matches(key({ key: 'k' }), 'mod+k')).toBe(false)
  })
  it('tells a capital letter with Shift from a small letter', () => {
    expect(matches(key({ key: 'A', shiftKey: true }), 'shift+a')).toBe(true)
    expect(matches(key({ key: 'a' }), 'shift+a')).toBe(false)
    expect(matches(key({ key: 'A', shiftKey: true }), 'a')).toBe(false)
  })
})

describe('view codec', () => {
  it('reads the default view from empty params', () => {
    expect(parseView(new URLSearchParams())).toEqual(DEFAULT_VIEW)
  })
  it('round-trips a view and leaves default values out', () => {
    const v = { ...DEFAULT_VIEW, group: 'priority' as const, status: ['open' as const], priority: [5, 4], escalated: true, q: 'snf' }
    const params = viewToParams(v)
    expect(params.get('sort')).toBeNull()
    expect(parseView(params)).toEqual(v)
  })
  it('drops unknown values from the URL', () => {
    const v = parseView(new URLSearchParams('group=evil&status=open,nope&priority=9,3'))
    expect(v.group).toBe(DEFAULT_VIEW.group)
    expect(v.status).toEqual(['open'])
    expect(v.priority).toEqual([3])
  })
})

describe('csv and experiment files', () => {
  it('reads quoted fields and blocks the __proto__ key', () => {
    const rows = parseCsv('a,__proto__\n"x, y",z\n')
    expect(rows[0]!.a).toBe('x, y')
    expect(Object.getPrototypeOf(rows[0])).toBeNull()
    expect(({} as { z?: string }).z).toBeUndefined()
  })
  it('recognises the sample files', () => {
    expect(readExperimentFile('benchmark_results.csv', SAMPLE_M1)).toMatchObject({ ok: true })
    expect(readExperimentFile('retrospective_summary.json', SAMPLE_M2)).toMatchObject({ ok: true })
  })
  it('refuses a wrong file type, a bad JSON file and an unknown CSV', () => {
    expect(readExperimentFile('x.exe', 'a')).toMatchObject({ ok: false })
    expect(readExperimentFile('x.json', '{')).toMatchObject({ ok: false })
    expect(readExperimentFile('x.csv', 'a,b\n1,2\n')).toMatchObject({ ok: false })
  })
  it('refuses a file over 5 MB', () => {
    expect(readExperimentFile('x.csv', 'a'.repeat(5 * 1024 * 1024 + 1))).toMatchObject({ ok: false })
  })
})

describe('role rules', () => {
  it('limits screens by role', () => {
    expect(canUse('union_qa', 'experiments')).toBe(true)
    expect(canUse('dcs_secretary', 'experiments')).toBe(false)
    expect(canUse('lab', 'inbox')).toBe(false)
    expect(canUse('lab', 'lab')).toBe(true)
  })
  it('lets only union QA reopen', () => {
    expect(canAct('union_qa', 'reopen')).toBe(true)
    expect(canAct('dcs_secretary', 'reopen')).toBe(false)
    expect(canAct('lab', 'acknowledge')).toBe(false)
  })
  it('explains why an action is not possible', () => {
    expect(actionBlocker('union_qa', 'resolved', 'acknowledge')).toMatch(/resolved/i)
    expect(actionBlocker('union_qa', 'open', 'acknowledge')).toBeNull()
  })
  it('sends a lab user to the lab screen', () => {
    expect(homeFor('lab')).toBe('/lab')
    expect(homeFor('union_qa')).toBe('/')
  })
})

import { confirmField, editField, evaluateSave, isFlagged, loadGate } from './review-gate'
import { fieldKey, hasImplausibleValue, rowReady, rowsFromExtraction } from './lab-scan'
import type { Extraction } from '../api/types'

describe('role rules by screen', () => {
  it('keeps overview, runs and societies for union QA, as the API does', () => {
    for (const f of ['overview', 'societies', 'runs'] as const) {
      expect(canUse('union_qa', f)).toBe(true)
      expect(canUse('dcs_secretary', f)).toBe(false)
      expect(canUse('lab', f)).toBe(false)
    }
  })
  it('opens farmers and receipts to staff, not to the lab', () => {
    expect(canUse('dcs_secretary', 'farmers')).toBe(true)
    expect(canUse('device', 'receipts')).toBe(true)
    expect(canUse('lab', 'farmers')).toBe(false)
  })
  it('sends each role to a screen that it may open', () => {
    expect(homeFor('dcs_secretary')).toBe('/cases')
    expect(homeFor('device')).toBe('/cases')
  })
})

describe('review gate', () => {
  it('blocks the save while a flagged field is pending', () => {
    const g = loadGate(['r0:result'])
    expect(evaluateSave(g, false).check).toBe('unchecked')
    expect(evaluateSave(confirmField(g, 'r0:result'), false).check).toBe('ok')
  })
  it('counts an edit as a look at the field', () => {
    const g = editField(loadGate(['r0:result']), 'r0:result')
    expect(isFlagged(g, 'r0:result')).toBe(false)
  })
  it('asks for a second save when a value is out of range, and asks again after an edit', () => {
    const first = evaluateSave(loadGate([]), true)
    expect(first.check).toBe('range')
    expect(evaluateSave(first.gate, true).check).toBe('ok')
    const edited = editField(first.gate, 'r0:result')
    expect(evaluateSave(edited, true).check).toBe('range')
  })
  it('never lets a pending field pass because of an earlier range question', () => {
    const asked = evaluateSave(loadGate(['r0:test']), true)
    expect(asked.check).toBe('unchecked')
  })
})

describe('lab scan rows', () => {
  const field = (value: unknown, status: 'ok' | 'review' | 'missing', issues: string[] = []) => ({ value, confidence: 0.9, status, issues })
  const proposal = {
    status: 'proposed', requires_confirmation: true, doc_type: 'lab_result', backend: 'test', photo_sha256: 'a'.repeat(64), fields: {}, warnings: [],
    rows: [{ sample_id: field('S-1', 'ok'), test: field('Urea', 'ok'), result: field(36.9, 'review', ['implausible: outside 0..10']), unit: field('mg', 'ok'), method: field(null, 'missing') }],
  } as unknown as Extraction
  it('flags every field that is not clean, and ignores an empty method', () => {
    const { rows, gate } = rowsFromExtraction(proposal)
    expect(isFlagged(gate, fieldKey(rows[0]!.key, 'result'))).toBe(true)
    expect(isFlagged(gate, fieldKey(rows[0]!.key, 'sample_id'))).toBe(false)
    expect(isFlagged(gate, fieldKey(rows[0]!.key, 'method'))).toBe(false)
  })
  it('needs an outcome that a person chooses', () => {
    const { rows } = rowsFromExtraction(proposal)
    expect(rowReady(rows[0]!)).toBe(false)
    expect(rowReady({ ...rows[0]!, outcome: 'within_limits' })).toBe(true)
  })
  it('sees a value that the reader called implausible and that nobody changed', () => {
    const { rows } = rowsFromExtraction(proposal)
    expect(hasImplausibleValue(rows[0]!)).toBe(true)
    expect(hasImplausibleValue({ ...rows[0]!, values: { ...rows[0]!.values, result: '3.69' } })).toBe(false)
  })
})

describe('csv quote handling', () => {
  it('treats a quote inside an unquoted field as a literal character', () => {
    expect(parseCsv('a,b\n5" pipe,x\ny,z\n')).toEqual([{ a: '5" pipe', b: 'x' }, { a: 'y', b: 'z' }])
  })
  it('still reads a quoted field with a comma', () => {
    expect(parseCsv('a,b\n"1,5",x\n')).toEqual([{ a: '1,5', b: 'x' }])
  })
})
