// Build src/api/schema.d.ts from the OpenAPI schema of apps/api, without a running server.
//   npm run gen:api            write the file
//   npm run check:api-types    fail when the committed file is stale (used in CI)
import { execFileSync } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const consoleDir = path.resolve(here, '..')
const repo = path.resolve(consoleDir, '../..')
const target = path.join(consoleDir, 'src/api/schema.d.ts')
const check = process.argv.includes('--check')

const venvPython = path.join(repo, '.venv/bin/python')
const python = process.env.PYTHON ?? (existsSync(venvPython) ? venvPython : 'python3')
const tool = path.join(consoleDir, 'tools/openapi/node_modules/.bin/openapi-typescript')
if (!existsSync(tool)) {
  console.error('Run "npm ci" in apps/console/tools/openapi first.')
  process.exit(2)
}

const work = mkdtempSync(path.join(tmpdir(), 'console-api-'))
try {
  const schema = path.join(work, 'openapi.json')
  const out = path.join(work, 'schema.d.ts')
  execFileSync(python, [path.join(repo, 'apps/api/scripts/dump_openapi.py'), schema], { stdio: ['ignore', 'ignore', 'inherit'] })
  execFileSync(tool, [schema, '-o', out, '--root-types', '--root-types-no-schema-prefix'], { stdio: ['ignore', 'ignore', 'inherit'] })
  const banner = '// GENERATED from the FastAPI OpenAPI schema by scripts/gen-api.mjs. Do not edit. Run "npm run gen:api".\n'
  const next = banner + readFileSync(out, 'utf8')
  if (check) {
    const current = existsSync(target) ? readFileSync(target, 'utf8') : ''
    if (current !== next) {
      console.error('src/api/schema.d.ts is stale. Run "npm run gen:api" in apps/console and commit the result.')
      process.exit(1)
    }
    console.log('src/api/schema.d.ts is up to date.')
  } else {
    writeFileSync(target, next)
    console.log(`Wrote ${path.relative(consoleDir, target)}`)
  }
} finally {
  rmSync(work, { recursive: true, force: true })
}
