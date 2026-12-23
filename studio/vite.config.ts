import { defineConfig, normalizePath } from 'vite';
import { dirname, resolve } from 'node:path';
import { readFileSync } from 'node:fs';
import type { Plugin } from 'vite';
import { createHopOverrides, useHopLocalFonts } from './hop-overrides.ts';

const version = /__version__ = "([^"]+)"/.exec(
  readFileSync(resolve(import.meta.dirname, '../hhwpeditor/__init__.py'), 'utf-8'),
)![1];
const upstreamSrc = resolve(import.meta.dirname, 'third_party/rhwp/rhwp-studio/src');
const hopSrc = resolve(import.meta.dirname, 'src');
const rhwpWasmModule = normalizePath(resolve(import.meta.dirname, 'vendor/rhwp-core/rhwp.js'));
const rhwpWasmDir = dirname(rhwpWasmModule);
const rhwpWasmPackage = JSON.parse(readFileSync(resolve(rhwpWasmDir, 'package.json'), 'utf-8'));

/** 엔진(data/engine)과 글꼴(data/fonts)은 앱이 직접 내주므로 빌드 결과에 복사하지 않는다. */
function engineFromApp(): Plugin {
  const bundled = "new URL('rhwp_bg.wasm', import.meta.url)";
  return {
    name: 'engine-from-app',
    enforce: 'pre',
    transform(code, id) {
      if (normalizePath(id) !== rhwpWasmModule) return null;
      if (!code.includes(bundled)) throw new Error('rhwp.js의 엔진 주소를 찾지 못했습니다.');
      return code.replace(bundled, "new URL('/engine/rhwp_bg.wasm', globalThis.location.href)");
    },
  };
}

export default defineConfig({
  base: './',
  plugins: [engineFromApp(), useHopLocalFonts(upstreamSrc, hopSrc)],
  build: { outDir: '../hhwpeditor/web', emptyOutDir: true, chunkSizeWarningLimit: 3000 },
  define: {
    __APP_VERSION__: JSON.stringify(rhwpWasmPackage.version),
    __HOP_VERSION__: JSON.stringify(version),
  },
  resolve: {
    alias: [
      ...createHopOverrides(hopSrc),
      { find: '@wasm/rhwp.js', replacement: rhwpWasmModule },
      // Shared upstream workers import the package relative to rhwp-shared/pdf.
      { find: '../../pkg/rhwp.js', replacement: rhwpWasmModule },
      { find: '@/upstream', replacement: resolve(hopSrc, 'upstream') },
      { find: '@upstream', replacement: upstreamSrc },
      { find: '@', replacement: upstreamSrc },
    ],
  },
});
