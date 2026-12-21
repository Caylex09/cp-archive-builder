import assert from 'node:assert/strict'
import test from 'node:test'
import { createHmac, generateKeyPairSync, verify } from 'node:crypto'
import worker from '../webhook/worker.mjs'

const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 })
const env = { APP_ID: '123', APP_PRIVATE_KEY: privateKey.export({ type: 'pkcs8', format: 'pem' }), WEBHOOK_SECRET: 'fixture' }
const push = {
  ref: 'refs/heads/main', installation: { id: 42 }, commits: [{ added: ['home/20261220.md'] }],
  repository: { full_name: 'Caylex09/cp-archive', private: true },
}
function send(payload, event = 'push', secret = env.WEBHOOK_SECRET) {
  const body = JSON.stringify(payload)
  return worker.fetch(new Request('https://hooks.example/github', {
    method: 'POST', body, headers: {
      'X-GitHub-Event': event,
      'X-Hub-Signature-256': 'sha256=' + createHmac('sha256', secret).update(body).digest('hex'),
    },
  }), env)
}

test('checks signatures before ping and ignores unrelated or snapshot pushes', async t => {
  const api = t.mock.method(globalThis, 'fetch', () => { throw new Error('unexpected call') })
  assert.equal((await send({}, 'ping', 'wrong')).status, 401)
  assert.equal(await (await send({}, 'ping')).text(), 'pong')
  for (const changes of [
    { ref: 'refs/heads/dev' }, { ref: 'refs/heads/build-state', forced: true }, { deleted: true },
    { repository: { full_name: 'Caylex09/cp-archive-pages', private: false } },
    { repository: { ...push.repository, private: false } },
    { commits: [{ modified: ['.training-state/state.enc', 'README.md'] }] },
  ]) assert.equal((await send({ ...push, ...changes })).status, 204)
  assert.equal((await send({ ...push, installation: null })).status, 400)
  assert.equal(api.mock.callCount(), 0)
})

test('only asks for Builder Actions and sends no private data to the workflow', async t => {
  const api = t.mock.method(globalThis, 'fetch', async url => url.endsWith('/access_tokens')
    ? Response.json({ token: 'fixture-installation' }) : new Response(null, { status: 204 }))
  for (const folder of ['home', 'problems', 'resources', 'contests', 'common']) {
    const commits = [{ removed: [folder + '/私有内容.md'] }]
    assert.equal((await send({ ...push, commits })).status, 202)
  }
  assert.equal(api.mock.callCount(), 10)
  const [auth, dispatch] = api.mock.calls.map(c => c.arguments)
  assert.equal(auth[0], 'https://api.github.com/app/installations/42/access_tokens')
  const [head, data, signature] = auth[1].headers.Authorization.slice(7).split('.')
  assert.ok(verify('RSA-SHA256', Buffer.from(head + '.' + data), publicKey, Buffer.from(signature, 'base64url')))
  assert.equal(JSON.parse(Buffer.from(data, 'base64url')).iss, '123')
  assert.deepEqual(JSON.parse(auth[1].body), { repositories: ['cp-archive-builder'], permissions: { actions: 'write' } })
  assert.equal(dispatch[0], 'https://api.github.com/repos/Caylex09/cp-archive-builder/actions/workflows/deploy.yml/dispatches')
  assert.equal(dispatch[1].headers.Authorization, 'Bearer fixture-installation')
  assert.deepEqual(JSON.parse(dispatch[1].body), { ref: 'main' })
})

test('failed deliveries can be retried and successful deliveries are cached', async t => {
  const cache = new Map()
  globalThis.caches = { default: {
    async match(k) { return cache.get(k) }, async put(k,v) { cache.set(k,v) },
  } }
  t.after(() => { delete globalThis.caches })
  let fail = true
  const api = t.mock.method(globalThis, 'fetch', async () =>
    fail ? new Response('private error', { status: 403 }) : Response.json({ token: 'fixture' }))
  const failed = await send(push)
  assert.equal(failed.status, 502)
  assert.doesNotMatch(await failed.text(), /private error/)
  fail = false
  assert.equal((await send(push)).status, 202)
  assert.equal((await send(push)).status, 200)
  assert.equal(api.mock.callCount(), 3)
})
