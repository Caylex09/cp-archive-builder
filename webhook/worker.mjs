import { createHmac, timingSafeEqual, webcrypto } from 'node:crypto'
import { Buffer } from 'node:buffer'

const api = 'https://api.github.com'
const owner = 'Caylex09'
const builder = 'cp-archive-builder'
const content = /^(common|contests|home|problems|resources)\//

function encode(obj) {
  return Buffer.from(JSON.stringify(obj)).toString('base64url')
}

async function appJWT(id, pem) {
  const der = Buffer.from(pem.replace(/-----[A-Z ]+-----|\s/g, ''), 'base64')
  const key = await webcrypto.subtle.importKey('pkcs8', der,
    { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['sign'])
  const now = Math.floor(Date.now() / 1000)
  const message = encode({ alg: 'RS256', typ: 'JWT' }) + '.' +
    encode({ iss: id, iat: now - 60, exp: now + 300 })
  const signature = await webcrypto.subtle.sign('RSASSA-PKCS1-v1_5', key, Buffer.from(message))
  return message + '.' + Buffer.from(signature).toString('base64url')
}

function relevant(push) {
  if (push.repository?.full_name !== owner + '/cp-archive' || push.repository.private !== true ||
      push.ref !== 'refs/heads/main' || push.deleted || !Array.isArray(push.commits)) return false
  // A large or forced push may omit files from its commit list.
  return push.forced || push.commits.length >= 2048 || push.commits.some(commit =>
    ['added', 'modified', 'removed'].some(k => commit[k]?.some(path => content.test(path))))
}

function post(path, auth, body) {
  return fetch(api + path, {
    method: 'POST', redirect: 'manual', signal: AbortSignal.timeout(4000),
    headers: {
      Authorization: 'Bearer ' + auth, Accept: 'application/vnd.github+json',
      'Content-Type': 'application/json', 'User-Agent': 'cp-archive-webhook',
      'X-GitHub-Api-Version': '2022-11-28',
    },
    body: JSON.stringify(body),
  })
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url)
    if (url.pathname !== '/github') return new Response('Not found', { status: 404 })
    if (request.method !== 'POST') return new Response('POST only', { status: 405 })
    if (!env.WEBHOOK_SECRET || !env.APP_PRIVATE_KEY || !env.APP_ID)
      return new Response('Not configured', { status: 503 })

    const signature = request.headers.get('X-Hub-Signature-256') || ''
    if (!/^sha256=[a-f0-9]{64}$/.test(signature)) return new Response('Unauthorized', { status: 401 })
    const body = Buffer.from(await request.arrayBuffer())
    const expected = createHmac('sha256', env.WEBHOOK_SECRET).update(body).digest()
    if (!timingSafeEqual(expected, Buffer.from(signature.slice(7), 'hex')))
      return new Response('Unauthorized', { status: 401 })

    const event = request.headers.get('X-GitHub-Event')
    if (event === 'ping') return new Response('pong')
    if (event !== 'push') return new Response(null, { status: 204 })
    let payload
    try { payload = JSON.parse(body.toString('utf8')) }
    catch { return new Response('Invalid JSON', { status: 400 }) }
    if (!relevant(payload)) return new Response(null, { status: 204 })
    const installation = payload.installation?.id
    if (!Number.isSafeInteger(installation) || installation <= 0)
      return new Response('Missing App installation', { status: 400 })

    // Best-effort deduplication within a Cloudflare location. Cache no private data.
    const cache = globalThis.caches?.default
    const cacheKey = url.origin + '/processed/' + expected.toString('hex')
    if (cache && await cache.match(cacheKey).catch(() => false)) return new Response('Already accepted')
    let stage = 'App signing'
    try {
      const jwt = await appJWT(env.APP_ID, env.APP_PRIVATE_KEY)
      stage = 'App authorization'
      const tokenResponse = await post('/app/installations/' + installation + '/access_tokens',
        jwt, {
          repositories: [builder], permissions: { actions: 'write' },
        })
      if (!tokenResponse.ok) return new Response('App authorization failed (' + tokenResponse.status + ')', { status: 502 })
      const { token } = await tokenResponse.json()
      if (!token) return new Response('Missing installation token', { status: 502 })
      stage = 'Builder dispatch'
      const result = await post('/repos/' + owner + '/' + builder +
        '/actions/workflows/deploy.yml/dispatches', token, { ref: 'main' })
      if (!result.ok) return new Response('Builder dispatch failed (' + result.status + ')', { status: 502 })
      if (cache) await cache.put(cacheKey, new Response('ok', {
        headers: { 'Cache-Control': 'public, max-age=86400' },
      })).catch(() => {})
      return new Response('Build requested', { status: 202 })
    } catch (error) {
      return new Response(stage + ' failed (' + error.name + ')', { status: 502 })
    }
  },
}
