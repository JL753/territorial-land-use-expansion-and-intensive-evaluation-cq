import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { appendFileSync, existsSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'

const frontend = fileURLToPath(new URL('../', import.meta.url))
const repository = fileURLToPath(new URL('../../', import.meta.url))
const host = '127.0.0.1'
const windows = process.platform === 'win32'
const controller = new AbortController()
const owned = []
const cancelled = new Promise((resolve) => {
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.once(signal, () => {
      const error = new Error(`E2E runner interrupted by ${signal}`)
      controller.abort(error)
      resolve({ error, code: signal === 'SIGINT' ? 130 : 143 })
    })
  }
})

function port(name, fallback) {
  const raw = process.env[name] ?? String(fallback)
  if (!/^[0-9]{1,5}$/.test(raw) || Number(raw) < 1024 || Number(raw) > 65535) {
    throw new Error(`${name} must be a loopback port between 1024 and 65535`)
  }
  return Number(raw)
}

async function assertFree(port) {
  const guard = createServer()
  await new Promise((resolve, reject) => {
    guard.once('error', (error) => reject(new Error(`Cannot reserve ${host}:${port} (${error.code}); not reusing that service`)))
    guard.listen({ host, port, exclusive: true }, resolve)
  })
  await new Promise((resolve) => guard.close(resolve))
}

function start(label, executable, args, env, cwd = repository) {
  controller.signal.throwIfAborted()
  const child = spawn(executable, args, { cwd, env, stdio: 'inherit', detached: !windows, shell: false })
  const processInfo = { label, child, outcome: undefined, exited: undefined }
  processInfo.exited = new Promise((resolve) => {
    const complete = (outcome) => { processInfo.outcome = outcome; resolve(outcome) }
    child.once('error', (error) => complete({ error }))
    child.once('exit', (code, signal) => complete({ code, signal }))
  })
  owned.push(processInfo)
  return processInfo
}

function failedProcess(label, result) {
  return result.error ?? new Error(`${label} exited (code ${result.code ?? 'none'}, signal ${result.signal ?? 'none'})`)
}

async function run(step, services = []) {
  const result = await Promise.race([step.exited, cancelled, ...services.map(async (service) => ({
    error: failedProcess(service.label, await service.exited),
  }))])
  if (result.code !== 0 || result.error) throw failedProcess(step.label, result)
}

async function stop({ child, exited }) {
  if (!child.pid || child.exitCode !== null || child.signalCode !== null) return
  if (windows) {
    // Windows venv executables can launch a child interpreter. Only kill the tree we started.
    const executable = join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'taskkill.exe')
    const killer = spawn(executable, ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' })
    await new Promise((resolve) => { killer.once('exit', resolve); killer.once('error', resolve) })
  } else {
    try { process.kill(-child.pid, 'SIGTERM') } catch (error) { if (error.code !== 'ESRCH') throw error }
  }
  if (!(await Promise.race([exited.then(() => true), delay(2500, false, { ref: false })]))) {
    if (windows) child.kill('SIGKILL')
    else {
      try { process.kill(-child.pid, 'SIGKILL') } catch (error) { if (error.code !== 'ESRCH') throw error }
    }
    await exited
  }
}

async function ready(url, readyCheck, services) {
  const deadline = Date.now() + 60_000
  let last = 'not connected'
  while (Date.now() < deadline) {
    controller.signal.throwIfAborted()
    for (const service of services) {
      if (service.outcome) throw failedProcess(service.label, service.outcome)
    }
    try {
      const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(1500) })
      if (readyCheck(response, await response.json())) return
      last = `HTTP ${response.status} without matching E2E readiness proof`
    } catch (error) { last = error.message }
    await delay(200, undefined, { signal: controller.signal })
  }
  throw new Error(`E2E readiness check timed out for ${url}: ${last}`)
}

function environment(root, report, options) {
  const { production, baseUrl, backend, vite, model } = options
  const runId = randomBytes(20).toString('hex')
  writeFileSync(join(root, '.land-e2e'), runId, { flag: 'wx', mode: 0o600 })
  // No user DB, model credentials, or preview environment enters the child processes.
  const inherited = Object.fromEntries(Object.entries(process.env).filter(([key]) =>
    !/^(?:(?:LAND|DJANGO|OLLAMA|OPENAI|VITE)_|PYTHONPATH$|PYTHONHOME$|NODE_OPTIONS$)/i.test(key)))
  return {
    ...inherited,
    DJANGO_SETTINGS_MODULE: 'config.settings_e2e', DJANGO_DEBUG: production ? '0' : '1',
    DJANGO_SECRET_KEY: `land-e2e-${randomBytes(32).toString('hex')}`, DJANGO_HTTPS: '0', PYTHONUTF8: '1',
    LAND_DB_PATH: join(root, 'db.sqlite3'), LAND_LIBRARY_ROOT: join(root, 'library'),
    LAND_DEV_API_TARGET: `http://${host}:${backend}`, LAND_SERVE_FRONTEND: production ? '1' : '0',
    LAND_FRONTEND_DIST: join(frontend, 'dist'),
    LAND_E2E_ROOT: root, LAND_E2E_RUN_ID: runId, LAND_E2E_PRODUCTION: production ? '1' : '0',
    LAND_E2E_BASE_URL: baseUrl, LAND_E2E_VITE_PORT: String(vite), LAND_E2E_MODEL_PORT: String(model),
    LAND_E2E_FIXTURES: join(root, 'fixtures'), LAND_E2E_REPORT_DIR: report,
    LAND_E2E_USERNAME: `e2e-${runId}`, LAND_E2E_PASSWORD: randomBytes(32).toString('hex'),
    LAND_E2E_BROWSER_CHANNEL: process.env.LAND_E2E_BROWSER_CHANNEL ?? '',
    LAND_E2E_SOFTWARE_WEBGL: process.env.LAND_E2E_SOFTWARE_WEBGL ?? '',
  }
}

async function main() {
  const given = process.argv.slice(2)
  const production = given.includes('--production')
  const playwright = given.filter((arg) => arg !== '--production')
  if (playwright.some((arg) => /^(?:--config|--output)(?:=|$)|^-c/.test(arg))) {
    throw new Error('The E2E runner owns the Playwright config and artifacts directory')
  }
  if (production && !existsSync(join(frontend, 'dist', 'index.html'))) {
    throw new Error('Production E2E needs the public frontend/dist build. Run npm run build first.')
  }
  const backend = port('LAND_E2E_BACKEND_PORT', 8800)
  const vite = port('LAND_E2E_VITE_PORT', 5273)
  const model = port('LAND_E2E_MODEL_PORT', 11571)
  const ports = production ? [backend, model] : [backend, vite, model]
  if (new Set(ports).size !== ports.length) throw new Error('E2E service ports must be distinct')
  for (const value of ports) await assertFree(value)
  const playwrightCli = join(frontend, 'node_modules', '@playwright', 'test', 'cli.js')
  if (!existsSync(playwrightCli)) throw new Error('Install frontend dependencies before running Playwright')

  const temporary = realpathSync(tmpdir())
  const root = mkdtempSync(join(temporary, 'land-e2e-'))
  try {
    const report = mkdtempSync(join(temporary, 'land-e2e-report-'))
    if (process.env.GITHUB_ACTIONS === 'true' && process.env.GITHUB_OUTPUT) {
      appendFileSync(process.env.GITHUB_OUTPUT, `report-dir=${report}\n`)
    }
    const baseUrl = `http://${host}:${production ? backend : vite}`
    const env = environment(root, report, { production, baseUrl, backend, vite, model })
    const venv = join(repository, '.venv', windows ? 'Scripts/python.exe' : 'bin/python')
    const python = process.env.LAND_E2E_PYTHON || (existsSync(venv) ? venv : windows ? 'python' : 'python3')
    const manage = (...args) => start(args[0], python, ['manage.py', ...args], env)
    const helper = (command) => start(command, python, ['-m', 'config.e2e_support', command], env)
    console.log(`Isolated SQLite and archive: ${root}; Playwright artifacts: ${report}`)
    await run(manage('migrate', '--noinput'))
    await run(helper('create-user'))
    await run(manage('write_acceptance_fixtures', '--output', env.LAND_E2E_FIXTURES))

    const provider = helper('provider')
    await ready(`http://${host}:${model}/api/tags`, (r, data) =>
      r.ok && data.models?.[0]?.name === `land-e2e-${env.LAND_E2E_RUN_ID}:test`, [provider])
    const services = [provider, manage('runserver', `${host}:${backend}`, '--noreload'),
      manage('run_job_worker', '--idle-seconds', '1')]
    if (!production) services.push(start('Vite', process.execPath, ['e2e/dev-server.mjs'], env, frontend))
    await ready(`${baseUrl}/api/v1/auth/session`, (r, data) =>
      r.ok && r.headers.get('x-land-e2e-run') === env.LAND_E2E_RUN_ID && data.authenticated === false, services)
    await run(start('Playwright', process.execPath, [playwrightCli, 'test', ...playwright], env, frontend), services)
  } finally {
    try {
      await Promise.all(owned.reverse().map(stop))
    } finally {
      rmSync(root, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
    }
  }
}

try {
  await main()
} catch (error) {
  console.error(error.message)
  process.exitCode = controller.signal.aborted ? (await cancelled).code : 1
}
