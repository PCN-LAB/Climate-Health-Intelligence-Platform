#!/usr/bin/env node
// Standalone mock API server for the CHIP dashboard. Plain Node `http`,
// zero npm dependencies, so it can run independently of Vite (useful for
// `npm run preview`, CI smoke tests, or pointing a locally-built bundle at
// a real host + separate mock process).
//
// The Vite dev server does NOT need this process running — it mounts the
// same handler in-process (see vite.config.ts) so `npm run dev` alone is
// enough for day-to-day development. This file exists because the task
// explicitly asks for a runnable mock/server.mjs and because it's handy for
// testing a production build (`npm run build && npm run preview`) against a
// real HTTP server on a separate port.
//
// Usage: node mock/server.mjs [port]   (default port 8787)

import { createServer } from 'node:http';
import { handleApiRequest } from './handlers.mjs';

const port = Number(process.argv[2]) || Number(process.env.PORT) || 8787;

const server = createServer((req, res) => {
  const handled = handleApiRequest(req, res);
  if (!handled) {
    res.writeHead(404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ title: 'Not found', status: 404, detail: req.url }));
  }
});

server.listen(port, () => {
  console.log(`[mock] CHIP mock API listening on http://localhost:${port}`);
  console.log('[mock] Try: curl "http://localhost:' + port + '/api/meta"');
});
