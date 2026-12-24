import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const workspace = path.resolve(root, '..');
const modelRoot = path.join(workspace, '黑暗初代光之巨人_还原版');

function argValue(names, fallback) {
  for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    for (const name of names) {
      if (a === name && process.argv[i + 1]) return process.argv[i + 1];
      if (a.startsWith(`${name}=`)) return a.slice(name.length + 1);
    }
  }
  return fallback;
}

const port = Number(argValue(['--port', '-p'], process.env.PORT || 7100));
const host = String(argValue(['--host', '-H'], process.env.HOST || '127.0.0.1'));

const mime = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.stl': 'model/stl',
  '.3mf': 'model/3mf',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
};

const server = http.createServer((req, res) => {
  try {
    const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
    let pathname = decodeURIComponent(url.pathname);
    if (pathname === '/') pathname = '/index.html';

    let filePath;
    if (pathname.startsWith('/models/')) {
      const rel = pathname.slice('/models/'.length);
      if (!rel || rel.includes('..') || !/\.(stl|3mf)$/i.test(rel)) throw new Error('bad model name');
      filePath = path.resolve(modelRoot, rel);
      if (!filePath.startsWith(modelRoot + path.sep)) throw new Error('forbidden');
    } else {
      filePath = path.resolve(root, `.${pathname}`);
      if (!filePath.startsWith(root + path.sep) && filePath !== root) throw new Error('forbidden');
    }

    if (!fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('Not found');
      return;
    }
    res.writeHead(200, {
      'Content-Type': mime[path.extname(filePath).toLowerCase()] || 'application/octet-stream',
      'Cache-Control': 'no-cache',
    });
    fs.createReadStream(filePath).pipe(res);
  } catch {
    res.writeHead(400);
    res.end('Bad request');
  }
});

server.listen(port, host, () => {
  console.log(`Dark Light Giant FDM preview: http://${host}:${port}/`);
});
