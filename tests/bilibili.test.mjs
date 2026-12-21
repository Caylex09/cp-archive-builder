import assert from 'node:assert/strict'
import test from 'node:test'
import { bilibiliLinks } from '../site-src/bilibili.js'

const src = '//player.bilibili.com/player.html?isOutside=true&aid=115434896559300&bvid=BV1mqsfzbEk8&cid=33388560686&p=1'

test('Bilibili embeds preserve the selected part and disable autoplay', () => {
  const { player, video } = bilibiliLinks(src + '&autoplay=1&extra=ignore')
  const url = new URL(player)
  assert.equal(url.origin + url.pathname, 'https://player.bilibili.com/player.html')
  assert.deepEqual(Object.fromEntries(url.searchParams), {
    bvid: 'BV1mqsfzbEk8', aid: '115434896559300', cid: '33388560686', p: '1', isOutside: 'true', autoplay: '0'
  })
  assert.equal(video, 'https://www.bilibili.com/video/BV1mqsfzbEk8/?p=1')
  assert.equal(bilibiliLinks('https:' + src.replace('&p=1', '&p=2')).video, video.replace('?p=1', '?p=2'))
})

test('only the HTTPS Bilibili player with a valid BV identifier can be embedded', () => {
  for (const invalid of [null, '', 'http:' + src, src.replace('.com', '.com.example.org'),
    src.replace('player.html', 'index.html'), src.replace('bvid=', 'unknown='), src.replace('BV1', 'xx')]) {
    assert.equal(bilibiliLinks(invalid), null)
  }
})
