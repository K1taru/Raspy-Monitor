import https from 'node:https';
import http from 'node:http';
import { readFileSync } from 'node:fs';

const origin = new URL(process.env.PUBLIC_ORIGIN);
const fixtureClientIps = new Map([
  ['chromium', '203.0.113.45'],
  ['firefox', '203.0.113.46'],
  ['webkit', '203.0.113.47'],
]);
const server = https.createServer({
  cert: readFileSync(process.argv[2]),
  key: readFileSync(process.argv[3]),
}, (request, response) => {
  const { 'x-raspy-fixture-browser': browser, ...headers } = request.headers;
  const forwarded = http.request({
    hostname: '127.0.0.1',
    port: process.env.PORT,
    method: request.method,
    path: request.url,
    headers: {
      ...headers,
      Host: origin.host,
      'CF-Connecting-IP': fixtureClientIps.get(browser) ?? '203.0.113.44',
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
