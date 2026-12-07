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

import { computeStats } from './stats'
import { enabledFromError } from './providers'

describe('computeStats', () => {
  it('returns zero values for no cases', () => {
    const s = computeStats([])
    expect(s.total).toBe(0)
    expect(s.confirmation.rate).toBeNull()
    expect(s.medianHoursToResolve).toBeNull()
  })
})

describe('enabledFromError', () => {
  it('reads the list of enabled providers from the server text', () => {
    expect(enabledFromError("Provider 'x' is off (enabled: template, anthropic)")).toEqual(['template', 'anthropic'])
    expect(enabledFromError('Something else')).toBeNull()
  })
})
