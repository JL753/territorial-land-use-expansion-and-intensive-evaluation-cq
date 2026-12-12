/// <reference lib="webworker" />

// This file is compiled by the build plugin; the allowlist is generated from
// emitted public files, not from requests seen while using the workspace.
declare const LAND_SHELL: { cacheName: string; precache: readonly string[] }

const scope = self as unknown as ServiceWorkerGlobalScope
const shellRoutes = new Set(['/', '/map', '/analysis', '/assistant', '/data', '/reports', '/login'])
const publicAssets = new Set(LAND_SHELL.precache.filter((path) => path !== '/'))

scope.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(LAND_SHELL.cacheName)
    await cache.addAll(LAND_SHELL.precache.map((path) => new Request(new URL(path, scope.location.origin), {
      credentials: 'omit', cache: 'reload', redirect: 'error',
    })))
    await scope.skipWaiting()
  })())
})

scope.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys()
    await Promise.all(names.filter((name) => name.startsWith('land-shell-') && name !== LAND_SHELL.cacheName)
      .map((name) => caches.delete(name)))
    await scope.clients.claim()
  })())
})

async function readPublic(path: string): Promise<Response | undefined> {
  return (await caches.open(LAND_SHELL.cacheName)).match(path)
}

scope.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== scope.location.origin) return

  if (request.mode === 'navigate') {
    if (!shellRoutes.has(url.pathname)) return
    // An online 404/503 stays a 404/503. Only loss of connectivity uses the shell.
    event.respondWith(fetch(request).catch(async () => (await readPublic('/')) ?? Response.error()))
  } else if (!url.search && publicAssets.has(url.pathname)) {
    event.respondWith(readPublic(url.pathname).then((response) => response ?? fetch(request)))
  }
  // No API handling, runtime cache writes, download fallback, or background sync.
})

export {}
