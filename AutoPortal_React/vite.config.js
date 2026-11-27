import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';

const localFonts = fileURLToPath(new URL('./src/fonts/local-fonts.css', import.meta.url));

export default defineConfig({
  base: './',
  plugins: [react()],
  resolve: {
    // 把主题里的远程 Google Fonts 换成本地 woff2，断网也能开
    alias: [
      {find: /^@astryxdesign\/theme-neutral\/fonts\.css$/, replacement: localFonts},
      {find: /^@astryxdesign\/theme-neutral\/fonts$/, replacement: localFonts},
    ],
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    assetsInlineLimit: 0,
  },
});