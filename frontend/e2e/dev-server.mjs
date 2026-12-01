import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { createServer } from 'vite'

const root = process.env.LAND_E2E_ROOT
const marker = process.env.LAND_E2E_RUN_ID
const port = Number(process.env.LAND_E2E_VITE_PORT)
if (!root || !marker || readFileSync(join(root, '.land-e2e'), 'ascii') !== marker ||
  !Number.isSafeInteger(port) || port < 1024 || port > 65535 ||
  !/^http:\/\/127\.0\.0\.1:\d{4,5}$/.test(process.env.LAND_DEV_API_TARGET ?? '')) {
  throw new Error('Start isolated Vite via e2e/run.mjs')
}
// Load the real Vite config without sharing the user's optimizer cache or dotenv files.
const server = await createServer({
  mode: 'e2e', envDir: false, cacheDir: join(root, 'vite-cache'),
  server: { host: '127.0.0.1', port, strictPort: true, hmr: false },
})
await server.listen()
