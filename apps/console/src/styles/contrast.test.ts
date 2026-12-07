/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// The vitest config sets `css: false`, which empties CSS imports, so the test reads the files from disk.
const themeCss = readFileSync(join(import.meta.dirname, 'theme.css'), 'utf8')
const tailwindTheme = readFileSync(createRequire(join(import.meta.dirname, 'x.js')).resolve('tailwindcss/theme.css'), 'utf8')

// WCAG contrast check for the BoardUI theme tokens, in the light and the dark theme.
// The test reads the real CSS files. It does not copy token values.

type Mode = 'light' | 'dark'
type Rgb = { r: number; g: number; b: number }

const TEXT_MIN = 4.5 // WCAG 1.4.3, text
const GRAPHIC_MIN = 3 // WCAG 1.4.11, icons and chart marks

// Surfaces that carry text, icons and charts. Each one is opaque in both themes.
const SURFACES = ['background-full', 'background-primary-default', 'background-secondary-default']
// Charts sit on the page and on cards. They do not sit on the secondary panel surface.
const CHART_SURFACES = ['background-full', 'background-primary-default']

// Disabled tokens are exempt (WCAG 1.4.3 and 1.4.11, inactive components).
// The quaternary icon and the chart track, cursor and neutral tokens only decorate. They carry no data.
const TEXT_TOKENS = [
  'text-primary',
  'text-secondary',
  'text-tertiary',
  'text-placeholder',
  'text-error-primary',
  'text-destructive',
]
const ICON_TOKENS = [
  'foreground-icon-primary',
  'foreground-icon-secondary',
  'foreground-icon-tertiary',
  'foreground-icon-error',
]
const CHART_TOKENS = [
  ...Array.from({ length: 9 }, (_, i) => `chart-${i + 1}`),
  ...Array.from({ length: 9 }, (_, i) => `chart-${i + 1}-active`),
  'chart-agents-bar',
  'chart-agents-bar-active',
]

// ---- CSS reading -------------------------------------------------------------------------

type Declarations = Map<string, string>

/** Collect the declarations of every top-level rule, grouped by selector. */
function readRules(css: string): Map<string, Declarations> {
  const source = css.replace(/\/\*[\s\S]*?\*\//g, '')
  const rules = new Map<string, Declarations>()
  let depth = 0
  let start = 0
  let selector = ''
  for (let i = 0; i < source.length; i++) {
    const ch = source[i]
    if (ch === '{') {
      if (depth === 0) {
        selector = source.slice(start, i).split(';').pop()!.trim()
        start = i + 1
      }
      depth++
    } else if (ch === '}') {
      depth--
      if (depth === 0) {
        const into = rules.get(selector) ?? new Map<string, string>()
        for (const [name, value] of readDeclarations(source.slice(start, i))) into.set(name, value)
        rules.set(selector, into)
        start = i + 1
      }
    }
  }
  return rules
}

/** Read `--name: value;` pairs. Nested blocks, such as media queries, are skipped. */
function readDeclarations(body: string): Declarations {
  const out: Declarations = new Map()
  let flat = ''
  let depth = 0
  for (const ch of body) {
    if (ch === '{') depth++
    else if (ch === '}') depth--
    else if (depth === 0) flat += ch
  }
  for (const m of flat.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) out.set(m[1]!, m[2]!.trim().replace(/\s+/g, ' '))
  return out
}

function merge(...maps: (Declarations | undefined)[]): Declarations {
  const out: Declarations = new Map()
  for (const m of maps) if (m) for (const [k, v] of m) out.set(k, v)
  return out
}

const tailwindRules = readRules(tailwindTheme)
const themeRules = readRules(themeCss)
const primitives = merge(tailwindRules.get('@theme default'), themeRules.get('@theme'))

function variablesFor(mode: Mode): Declarations {
  const light = merge(primitives, themeRules.get(':root'))
  return mode === 'light' ? light : merge(light, themeRules.get('.dark'))
}

// ---- Colour maths ------------------------------------------------------------------------

const clamp01 = (n: number) => Math.min(1, Math.max(0, n))

function oklabToRgb(L: number, a: number, b: number): Rgb {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  const linear = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ]
  const [r, g, bl] = linear.map((c) => {
    const v = clamp01(c)
    return v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055
  })
  return { r: r!, g: g!, b: bl! }
}

function rgbToOklab({ r, g, b }: Rgb): [number, number, number] {
  const lin = [r, g, b].map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  const l = Math.cbrt(0.4122214708 * lin[0]! + 0.5363325363 * lin[1]! + 0.0514459929 * lin[2]!)
  const m = Math.cbrt(0.2119034982 * lin[0]! + 0.6806995451 * lin[1]! + 0.1073969566 * lin[2]!)
  const s = Math.cbrt(0.0883024619 * lin[0]! + 0.2817188376 * lin[1]! + 0.6299787005 * lin[2]!)
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

function parseHex(hex: string): Rgb {
  const h = hex.length === 4 ? [...hex.slice(1)].map((c) => c + c).join('') : hex.slice(1)
  const n = Number.parseInt(h, 16)
  return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255 }
}

function parseOklch(text: string): Rgb {
  const m = /^oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+|none)/.exec(text)
  if (!m) throw new Error(`Unsupported oklch value: ${text}`)
  const L = m[2] ? Number(m[1]) / 100 : Number(m[1])
  const hue = ((m[4] === 'none' ? 0 : Number(m[4])) * Math.PI) / 180
  return oklabToRgb(L, Number(m[3]) * Math.cos(hue), Number(m[3]) * Math.sin(hue))
}

/** Split `a, b` at the top-level comma. */
function splitArgs(text: string): string[] {
  const parts: string[] = []
  let depth = 0
  let current = ''
  for (const ch of text) {
    if (ch === '(') depth++
    if (ch === ')') depth--
    if (ch === ',' && depth === 0) {
      parts.push(current.trim())
      current = ''
    } else current += ch
  }
  parts.push(current.trim())
  return parts
}

function mix(space: string, first: Rgb, second: Rgb, firstShare: number): Rgb {
  const t = 1 - firstShare
  if (space === 'srgb') {
    return { r: first.r + (second.r - first.r) * t, g: first.g + (second.g - first.g) * t, b: first.b + (second.b - first.b) * t }
  }
  const a = rgbToOklab(first)
  const b = rgbToOklab(second)
  return oklabToRgb(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
}

/** Resolve a token or CSS value to an opaque sRGB colour. Transparent values are not supported. */
function toRgb(value: string, vars: Declarations, trail: string[] = []): Rgb {
  const text = value.trim()
  const variable = /^var\((--[\w-]+)\)$/.exec(text)
  if (variable) {
    const name = variable[1]!
    if (trail.includes(name)) throw new Error(`Token loop: ${[...trail, name].join(' -> ')}`)
    const next = vars.get(name)
    if (next === undefined) throw new Error(`Unknown token ${name} (from ${trail.at(-1) ?? 'start'})`)
    return toRgb(next, vars, [...trail, name])
  }
  if (text.startsWith('#')) return parseHex(text)
  if (text.startsWith('oklch(')) return parseOklch(text)
  if (text.startsWith('color-mix(')) {
    const args = splitArgs(text.slice('color-mix('.length, -1))
    const space = /^in (srgb|oklab)$/.exec(args[0]!)?.[1]
    if (!space) throw new Error(`Unsupported colour space: ${text}`)
    const [colourA, shareA] = /^(.*\S)\s+([\d.]+)%$/.exec(args[1]!)?.slice(1) ?? [args[1]!, '50']
    return mix(space, toRgb(colourA!, vars, trail), toRgb(args[2]!.replace(/\s+[\d.]+%$/, ''), vars, trail), Number(shareA) / 100)
  }
  throw new Error(`Unsupported colour value: ${text}`)
}

function luminance({ r, g, b }: Rgb): number {
  const [R, G, B] = [r, g, b].map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * R! + 0.7152 * G! + 0.0722 * B!
}

function contrast(a: Rgb, b: Rgb): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi! + 0.05) / (lo! + 0.05)
}

// ---- Tests -------------------------------------------------------------------------------

const MODES: Mode[] = ['light', 'dark']

describe('contrast helpers', () => {
  it('give 21:1 for black on white and 1:1 for equal colours', () => {
    expect(contrast(parseHex('#000'), parseHex('#fff'))).toBeCloseTo(21, 5)
    expect(contrast(parseHex('#777'), parseHex('#777'))).toBe(1)
  })
  it('convert a known oklch value (Tailwind neutral-500 is about #737373)', () => {
    const { r, g, b } = parseOklch('oklch(55.6% 0 0)')
    expect(Math.round(r * 255)).toBeGreaterThanOrEqual(113)
    expect(Math.round(g * 255)).toBeLessThanOrEqual(117)
    expect(Math.abs(r - b)).toBeLessThan(0.01)
  })
  it('read the light and the dark theme blocks', () => {
    expect(variablesFor('light').get('--color-text-primary')).toBeDefined()
    expect(variablesFor('dark').get('--color-text-primary')).not.toBe(variablesFor('light').get('--color-text-primary'))
  })
})

describe.each(MODES)('token contrast, %s theme', (mode) => {
  const vars = variablesFor(mode)
  const check = (tokens: string[], minimum: number, surfaces = SURFACES) =>
    describe.each(tokens)('%s', (token) => {
      it.each(surfaces)(`reaches ${minimum}:1 on %s`, (surface) => {
        const ratio = contrast(toRgb(`var(--color-${token})`, vars), toRgb(`var(--color-${surface})`, vars))
        expect(ratio, `${mode}: ${token} on ${surface} is ${ratio.toFixed(2)}:1`).toBeGreaterThanOrEqual(minimum)
      })
    })

  describe('text', () => check(TEXT_TOKENS, TEXT_MIN))
  describe('icons', () => check(ICON_TOKENS, GRAPHIC_MIN))
  describe('chart marks', () => check(CHART_TOKENS, GRAPHIC_MIN, CHART_SURFACES))
})
