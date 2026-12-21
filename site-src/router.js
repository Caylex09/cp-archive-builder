import { ref } from 'vue'

// Vite sets this to "/" locally and to the project's path on Pages.
export const base = import.meta.env.BASE_URL
export const hrefFor = path => base + path.slice(1)
export const isArchivePath = path => /^\/(?:(?:admin|problems|contests|resources|(?:problem|contest)\/(?:0|[1-9]\d*)|resource\/[1-9]\d*)\/?)?$/.test(path)

export function follow(event, path) {
  if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
      event.shiftKey || event.altKey || event.target.closest('a')?.target) return
  event.preventDefault()
  go(path)
}

function readPath() {
  const path = location.pathname.slice(base.length - 1)
  // Convert old bookmarks in place, without adding a second history entry.
  const legacy = location.hash.slice(1)
  if (isArchivePath(legacy)) {
    history.replaceState(null, '', hrefFor(legacy) + location.search)
    return legacy
  }
  return path === '/index.html' ? '/' : path
}

export const route = ref(readPath())

export function go(path, replace = false) {
  if (path === route.value) return
  if (replace) history.replaceState(null, '', hrefFor(path))
  else history.pushState(null, '', hrefFor(path))
  route.value = path
}

function syncRoute() {
  route.value = readPath()
}
window.addEventListener('popstate', syncRoute)
window.addEventListener('hashchange', syncRoute)
