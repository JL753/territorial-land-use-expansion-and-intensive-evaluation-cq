async function registerShellWorker(): Promise<void> {
  if (!window.isSecureContext || !('serviceWorker' in navigator)) return
  const script = '/land-shell-worker.js'
  try {
    // Plain Vite preview does not opt in to the Django-hosted offline shell.
    const release = await fetch(script, {
      method: 'HEAD', cache: 'no-store', credentials: 'omit', redirect: 'error',
    })
    if (release.ok && release.headers.get('Service-Worker-Allowed') === '/') {
      await navigator.serviceWorker.register(script, { scope: '/', type: 'module' })
    }
  } catch {
    // A failed or offline install must not prevent the application from loading.
  }
}

void registerShellWorker()
