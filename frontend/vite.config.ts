import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import { viteStaticCopy } from 'vite-plugin-static-copy'
import { cesiumSections, publicShell } from './shell.build.ts'

const cesiumPackage = 'node_modules/cesium/Build/Cesium/'
const cesiumAssets = fileURLToPath(new URL(`./${cesiumPackage}`, import.meta.url))

export default defineConfig({
  base: '/',
  plugins: [vue(), viteStaticCopy({
    targets: cesiumSections.map((directory) => ({
      src: `${cesiumPackage}${directory}/**/*`, dest: 'cesium',
      rename: { stripBase: 4 }, // Preserve the section and nested paths, not node_modules/cesium/Build/Cesium.
    })),
  }), publicShell(cesiumAssets)],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    proxy: {
      '/atlas/indicators.json': { target: process.env.LAND_DEV_API_TARGET || 'http://127.0.0.1:8000', changeOrigin: false },
      '/admin': { target: process.env.LAND_DEV_API_TARGET || 'http://127.0.0.1:8000', changeOrigin: false },
      '/static/admin': { target: process.env.LAND_DEV_API_TARGET || 'http://127.0.0.1:8000', changeOrigin: false },
      '/api': { target: process.env.LAND_DEV_API_TARGET || 'http://127.0.0.1:8000', changeOrigin: false },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
  test: {
    environment: 'jsdom',
    // Use the worker's test API directly on Windows; avoid a second import of its suite state.
    globals: true,
    include: ['src/**/*.spec.ts'],
  },
})
