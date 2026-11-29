import https from 'node:https';
import http from 'node:http';
import { readFileSync } from 'node:fs';

const origin = new URL(process.env.PUBLIC_ORIGIN);
const server = https.createServer({
  cert: readFileSync(process.argv[2]),
  key: readFileSync(process.argv[3]),
}, (request, response) => {
  const forwarded = http.request({
    hostname: '127.0.0.1',
    port: process.env.PORT,
    method: request.method,
    path: request.url,
    headers: {
      ...request.headers,
      Host: origin.host,
      'CF-Connecting-IP': '203.0.113.44',
      'X-Raspy-Origin': process.env.TUNNEL_ORIGIN_SECRET,
      'X-Raspy-Transport': 'https',
    },
  }, (upstream) => {
    response.writeHead(upstream.statusCode, upstream.headers);
    upstream.pipe(response);
  });
  forwarded.on('error', () => response.writeHead(503).end());
  request.pipe(forwarded);
});
server.listen(Number(origin.port), '127.0.0.1');
