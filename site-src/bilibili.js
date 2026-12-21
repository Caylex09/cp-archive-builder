// Derive both links from the video identifiers, never copy arbitrary embed attributes.
export function bilibiliLinks(src) {
  if (!src) return null
  let url
  try {
    url = new URL(src.startsWith('//') ? 'https:' + src : src)
  } catch {
    return null
  }
  if (url.origin !== 'https://player.bilibili.com' || url.pathname !== '/player.html'
      || url.username || url.password) return null
  const bvid = url.searchParams.get('bvid')
  if (!/^BV[a-zA-Z0-9]{10}$/.test(bvid)) return null
  const player = new URL('https://player.bilibili.com/player.html')
  const video = new URL('https://www.bilibili.com/video/' + bvid + '/')
  player.searchParams.set('bvid', bvid)
  for (const key of ['aid', 'cid', 'p']) {
    const value = url.searchParams.get(key)
    if (!/^[1-9]\d*$/.test(value)) continue
    player.searchParams.set(key, value)
    if (key === 'p') video.searchParams.set(key, value)
  }
  player.searchParams.set('isOutside', 'true')
  player.searchParams.set('autoplay', '0')
  return { player: player.href, video: video.href }
}

export function replacePlayers(fragment) {
  const doc = fragment.ownerDocument
  for (const frame of fragment.querySelectorAll('iframe')) {
    const links = bilibiliLinks(frame.getAttribute('src'))
    if (!links) {
      frame.remove()
      continue
    }
    const player = doc.createElement('iframe')
    player.src = links.player
    player.title = '哔哩哔哩视频播放器'
    player.allowFullscreen = true
    player.referrerPolicy = 'strict-origin-when-cross-origin'
    const link = doc.createElement('a')
    link.href = links.video
    link.textContent = '在哔哩哔哩打开 ↗'
    link.className = 'video-link'
    frame.replaceWith(player, link)
  }
}
