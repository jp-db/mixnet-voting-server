import { fileURLToPath, URL } from 'node:url';
import vue from '@vitejs/plugin-vue';
import { defineConfig } from 'vite';

// The voting protocol's WebAssembly build lives in the submodule
// (`make wasm` at the repository root builds evmlr-shuffle/wasm/build64/: wasm64
// with WebAssembly SIMD, for Chrome 133, Firefox 134 and later).
const evmlrWasmDir = fileURLToPath(new URL('../evmlr-shuffle/wasm', import.meta.url));
// The ballot box the dev server proxies to (scripts/e2e.sh sets it when :8000 is taken).
const ballotBox = process.env.BALLOT_BOX_URL ?? 'http://localhost:8000';

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
      '@evmlr': evmlrWasmDir,
    },
  },
  server: {
    fs: { allow: ['.', evmlrWasmDir] },
    // The ballot box (default :8000). Run it with BALLOT_BOX_PUBLIC_URL=http://localhost:5173:
    // that is the origin the browser sends, which the ballot box checks.
    proxy: { '/api': ballotBox, '/auth': ballotBox },
  },
  worker: { format: 'es' },
});
