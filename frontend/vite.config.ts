import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import { dirname, resolve } from 'node:path';
import { readFileSync, existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';

const rootDir = dirname(fileURLToPath(import.meta.url));

function localBridgeTokenPlugin(): Plugin {
  return {
    name: 'jarvis-local-bridge-token',
    configureServer(server) {
      server.middlewares.use('/api/bridge-token', (req, res) => {
        const remote = req.socket.remoteAddress || '';
        const isLocal = remote === '127.0.0.1' || remote === '::1' || remote === '::ffff:127.0.0.1';
        if (!isLocal) {
          res.statusCode = 403;
          res.end(JSON.stringify({ error: 'localhost only' }));
          return;
        }
        const tokenPath = resolve(homedir(), '.jarvis', 'data', 'bridge_secret');
        res.setHeader('Content-Type', 'application/json');
        if (!existsSync(tokenPath)) {
          res.statusCode = 404;
          res.end(JSON.stringify({ error: 'token file not found' }));
          return;
        }
        const token = readFileSync(tokenPath, 'utf-8').trim();
        res.end(JSON.stringify({ token }));
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), localBridgeTokenPlugin()],
  root: '.',
  build: {
    outDir: '../src-tauri/dist',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: resolve(rootDir, 'index.html'),
        panel: resolve(rootDir, 'panel.html'),
      },
      output: {
        manualChunks: {
          three: ['three'],
        },
      },
    },
  },
  resolve: {
    alias: {
      '@': resolve(rootDir, './src'),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
});
