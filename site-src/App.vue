<script setup>
import ArchiveLink from './ArchiveLink.vue'
import ItemLink from './ItemLink.vue'
import { computed, ref, watch, nextTick } from 'vue'
import { base, go, route } from './router.js'
import Icon from './Icon.vue'
import mark from './archive.svg'
import Materials from './Materials.vue'
import Announcements from './Announcements.vue'
import PageNote from './PageNote.vue'
import ItemPassword from './ItemPassword.vue'
import ProblemFiles from './ProblemFiles.vue'
import Rating from './Rating.vue'
import { ratingBand, ratingOptions } from './ratings.js'
import Sources from './Sources.vue'
import { jsonAt, decryptEnvelope, decryptResource, safeMarkdown, textOf, downloadBytes, contestZip } from './resources.js'

const commit = __BUILDER_COMMIT__
const nav = [['home', '首页', '/'], ['book', '题库', '/problems'], ['trophy', '比赛', '/contests'], ['library', '课件', '/resources']]
const types = { default: '传统题', interactive: '交互题', submit_answer: '提交答案题', communication: '通信题' }
const guest = ref({ problems: [], contests: [], materials: [] })
const loading = ref(true)
const failed = ref(false)
const dark = ref(false)
function toggleTheme() {
  function update() {
    dark.value = !dark.value
    return nextTick()
  }
  if (document.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.startViewTransition(update)
  } else {
    update()
  }
}
const admin = ref(null)
// The full manifest URL identifies both the item type and its current version.
const sessions = ref({})
function withAccess(item) {
  if (!item.manifest) return item
  const content = sessions.value[item.manifest]
  return { ...item, locked: !content, reading: content }
}
const index = computed(() => admin.value?.catalog || {
  problems: guest.value.problems.map(withAccess),
  contests: guest.value.contests.map(withAccess),
})
const parts = computed(() => route.value.slice(1).split('/'))
const page = computed(() => parts.value[0] || 'home')
const id = computed(() => /^(?:0|[1-9][0-9]*)$/.test(parts.value[1]) ? parts.value[1] : undefined)
const home = computed(() => page.value === 'home')
const note = computed(() => guest.value.page_notes?.[`/${page.value}/${id.value}`])
const section = computed(() => home.value ? 'home' : page.value.startsWith('problem') ? 'book' : page.value.startsWith('resource') ? 'library' : 'trophy')
const problemsById = computed(() => new Map(index.value.problems.map(p => [p.id, p])))
const problem = computed(() => problemsById.value.get(Number(id.value)))
const contest = computed(() => index.value.contests.find(c => String(c.id) === id.value))
const record = computed(() => admin.value?.problems[id.value])
const event = computed(() => admin.value?.contests[id.value])
const materials = computed(() => admin.value?.materials || guest.value.materials.map(m =>
  ({ ...m, ...sessions.value[m.manifest], locked: !m.public && !sessions.value[m.manifest] })))
const material = computed(() => materials.value.find(m => String(m.id) === id.value))
const related = computed(() => materials.value.filter(m =>
  (page.value === 'problem' && m.problems.includes(problem.value?.id)) ||
  (page.value === 'contest' && m.contests.includes(contest.value?.id))))
const session = computed(() => contest.value?.reading)
const detail = computed(() => ({
  problem: { item: problem.value, label: '题目', group: '题库', hint: '解锁后可阅读本题题面和附件。' },
  contest: { item: contest.value, label: '比赛', group: '比赛', hint: '解锁后可阅读本场比赛说明和题面。' },
  resource: { item: material.value, label: '课件', group: '课件', hint: '解锁后可查看这份课件。' },
})[page.value])
const current = computed(() => detail.value?.item)
const currentPassword = computed(() => admin.value?.passwords[page.value]?.[id.value])
const cacheName = 'cp-archive:items:' + base
const itemKeys = new Map()
function saveKeys() {
  try {
    if (itemKeys.size) sessionStorage.setItem(cacheName, JSON.stringify([...itemKeys]))
    else sessionStorage.removeItem(cacheName)
  } catch { /* Storage disabled: keep access in memory only. */ }
}
function grant(kind, item, content) {
  if (content[kind + '_id'] !== item.id) throw Error('Item mismatch')
  sessions.value[item.manifest] = content
}
async function restoreItems() {
  let cached
  try {
    sessionStorage.removeItem('cp-archive:contests:' + base)
    cached = new Map(JSON.parse(sessionStorage.getItem(cacheName)))
  } catch { return }
  if (!cached.size) return
  const groups = { problem: guest.value.problems, contest: guest.value.contests, resource: guest.value.materials }
  await Promise.all(Object.entries(groups).flatMap(([kind, items]) => items.map(async item => {
    const { manifest } = item
    const cachedKey = cached.get(manifest)
    if (!manifest || !cachedKey) return
    itemKeys.set(manifest, cachedKey)
    try {
      const { content } = await decryptEnvelope(manifest, { cachedKey })
      if (itemKeys.get(manifest) === cachedKey) grant(kind, item, content)
    } catch { itemKeys.delete(manifest) }
  })))
  saveKeys()
}
const rows = computed(() => {
  if (!event.value) return session.value?.problems || []
  return event.value.problems.map(entry => {
    const p = admin.value.problems[entry.problem_id]
    return { ...entry, ...p.config, resources: p.resources }
  })
})

const query = ref('')
const expanded = ref(false)
const selectedTypes = ref([])
const selectedRatings = ref([])
const selectedTags = ref([])
const filterCount = computed(() => selectedTypes.value.length + selectedRatings.value.length + selectedTags.value.length)
const tagQuery = ref('')
const contestQuery = ref('')
const tagsOf = p => p.tags || admin.value?.problems[p.id]?.config.tags || []
const tags = computed(() => [...new Set(index.value.problems.flatMap(tagsOf))].sort())
const visibleTags = computed(() => tags.value.filter(t => t.toLowerCase().includes(tagQuery.value.trim().toLowerCase())))
const matches = (item, value) => ('#' + item.id + ' ' + item.title).toLowerCase().includes(value.trim().toLowerCase())
const contestById = computed(() => new Map(index.value.contests.map(c => [c.id, c])))
const problemSources = computed(() => {
  const p = problem.value
  if (page.value !== 'problem' || !p || p.locked) return []
  return (p.reading?.sources ?? p.sources ?? []).map(s => {
    const contest = contestById.value.get(s.contest_id)
    return contest && { ...contest, letter: s.letter }
  }).filter(Boolean)
})
// The builder normalizes all public timestamps to +08:00, independent of browser locale.
function schedule(c) {
  if (!c.start_at) return '时间不详'
  const format = t => t.slice(0, t.slice(17, 19) === '00' ? 16 : 19).replace('T', ' ')
  const start = format(c.start_at)
  if (!c.end_at) return start
  const end = format(c.end_at)
  return start + ' – ' + (start.slice(0, 10) === end.slice(0, 10) ? end.slice(11) : end)
}
const problems = computed(() => index.value.problems.filter(p =>
  matches(p, query.value) &&
  (!selectedTypes.value.length || selectedTypes.value.includes(p.type)) &&
  (!selectedRatings.value.length || selectedRatings.value.includes(ratingBand(p.rating).min)) &&
  selectedTags.value.every(t => tagsOf(p).includes(t))))
const contests = computed(() => index.value.contests.filter(c => matches(c, contestQuery.value)))
const memory = kb => kb / 1024 + ' MB'
function reset() {
  query.value = tagQuery.value = ''
  selectedTypes.value = []
  selectedRatings.value = []
  selectedTags.value = []
}
function toggle(list, value) {
  const i = list.indexOf(value)
  if (i < 0) list.push(value)
  else list.splice(i, 1)
}
function filterTag(t) {
  if (page.value !== 'problems') reset()
  toggle(selectedTags.value, t)
  go('/problems')
}

const dialog = ref(null)
const password = ref('')
const itemPassword = ref('')
const busy = ref(false)
const loginError = ref('')
const message = ref('')
let timer
function notify(text) {
  message.value = text
  clearTimeout(timer)
  timer = setTimeout(() => { message.value = '' }, 3600)
}
function askAdmin() {
  cancelLogin()
  dialog.value.showModal()
}
let attempt = 0
function cancelLogin() {
  attempt++
  itemPassword.value = ''
  password.value = loginError.value = ''
  busy.value = false
  dialog.value?.close()
}
async function login(asAdmin) {
  const input = asAdmin ? password.value : itemPassword.value
  if (!input || busy.value) return
  const token = ++attempt
  busy.value = true
  loginError.value = ''
  try {
    const pointer = asAdmin ? await jsonAt('admin.json') : current.value
    const { content, raw } = await decryptEnvelope(pointer.manifest, { password: input })
    if (token !== attempt) return
    if (asAdmin) {
      admin.value = content
      cancelLogin()
      notify('管理员已登录')
    } else {
      grant(page.value, pointer, content)
      itemKeys.set(pointer.manifest, btoa(String.fromCharCode(...raw)))
      saveKeys()
      itemPassword.value = ''
    }
  } catch {
    if (token === attempt) loginError.value = '密码错误或资料不可用，请检查后重试。'
  } finally {
    if (token === attempt) busy.value = false
  }
}
function lock(all) {
  if (all) {
    reset()
    contestQuery.value = ''
    expanded.value = false
    admin.value = null
    sessions.value = {}
    itemKeys.clear()
    notify('管理员资料已锁定')
  } else {
    const { manifest } = current.value
    delete sessions.value[manifest]
    itemKeys.delete(manifest)
    notify(detail.value.label + '已锁定')
  }
  saveKeys()
  cancelLogin()
  clearReader()
}

const pdf = ref('')
const selected = ref('')
const html = ref('')
const source = ref('')
const reading = ref(false)
let urls = []
let revision = 0
function clearReader() {
  revision++
  reading.value = false
  pdf.value = selected.value = html.value = source.value = ''
  urls.forEach(url => URL.revokeObjectURL(url))
  urls = []
}
async function read(name, resource, attachments = {}, markdown = true) {
  clearReader()
  const current = revision
  const links = []
  selected.value = name
  reading.value = true
  try {
    const bytes = await decryptResource(resource)
    if (current !== revision) return
    if (page.value === 'resource' && /\.pdf$/i.test(name)) {
      pdf.value = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
      urls.push(pdf.value)
    } else if (markdown) {
      const title = page.value === 'problem' && name === 'statement.md' ? problem.value.title
        : page.value === 'resource' ? material.value.title
        : name === '完整题面' ? (event.value?.title || contest.value?.title) : null
      const rendered = await safeMarkdown(textOf(bytes), attachments, links, title)
      if (current === revision) {
        html.value = rendered
        urls = links
      }
    } else {
      source.value = /\.(cpp|cc|c|h|hpp|py|sh|js|txt|ya?ml|json|in|java|pas|rs)$/i.test(name)
        ? textOf(bytes) : '此文件不支持在线预览，请下载后查看。'
    }
  } catch {
    if (current === revision) source.value = '资料读取失败，请刷新后重试。'
  } finally {
    if (current === revision) reading.value = false
    else links.forEach(url => URL.revokeObjectURL(url))
  }
}
function openContest(name) {
  const c = event.value?.resources || session.value
  if (name === '比赛说明') return read(name, c.contest_md, c.contest_attachments)
  if (name === '内部备注') return read(name, c.contest_readme)
  const assets = {}
  for (const [key, value] of Object.entries(c.contest_attachments || {})) assets['contest-assets/' + key] = value
  for (const p of rows.value) {
    for (const [key, value] of Object.entries(p.resources.attachments)) assets['problems/' + p.letter + '/' + key] = value
  }
  read(name, c.statement, assets)
}
const downloading = ref(false)
async function download(name, resource) {
  const auth = admin.value
  if (downloading.value || (!auth && !(page.value === 'resource' && resource === material.value?.content))) return
  downloading.value = true
  try {
    const bytes = resource ? await decryptResource(resource) : await contestZip(auth, id.value)
    if (auth === admin.value && (auth || resource === material.value?.content)) downloadBytes(bytes, name)
  } catch { notify('下载失败，请检查文件后重试。') }
  finally { downloading.value = false }
}

function navigate() {
  cancelLogin()
  window.scrollTo(0, 0)
  if (page.value === 'admin') {
    go('/', true)
    if (!admin.value) nextTick(() => askAdmin())
  }
}
watch(route, navigate)
watch([route, admin, current, loading], () => {
  clearReader()
  if (loading.value || failed.value) return
  if (page.value === 'problem' && problem.value) {
    const refs = record.value?.file_resources
    if (refs) read('statement.md', refs['statement.md'], refs)
    else if (problem.value.reading) read('statement.md', problem.value.reading.statement, problem.value.reading.attachments)
  }
  if (page.value === 'resource' && material.value?.file) {
    const { file, content, attachments } = material.value
    if (/\.(pdf|md|txt)$/i.test(file)) read(file, content, attachments, /\.md$/i.test(file))
  }
  if (page.value === 'contest' && (event.value || session.value)) openContest('比赛说明')
})
async function load() {
  loading.value = true
  failed.value = false
  try {
    guest.value = await jsonAt('index.json')
    await restoreItems()
  }
  catch { failed.value = true }
  finally { loading.value = false }
}
if (page.value === 'admin') navigate()
load()
</script>

<template>
  <div class="site" :class="{ dark }">
    <header>
      <div class="wrap bar">
        <ArchiveLink class="brand" to="/"><img :src="mark" alt="">CP Archive</ArchiveLink>
        <nav>
          <ArchiveLink v-for="[icon, label, href] in nav" :key="href" :to="href"
            :aria-current="section === icon ? 'page' : null">
            <Icon :name="icon" />{{ label }}
          </ArchiveLink>
          <a href="https://blog.cyx2009.top/" target="_blank" rel="noopener noreferrer" aria-label="博客（新标签页打开）">
            <Icon name="external"/>博客
          </a>
          <a href="https://cyx2009.top/" target="_blank" rel="noopener noreferrer" aria-label="About Me（新标签页打开）">
            <Icon name="external"/>About Me
          </a>
        </nav>
        <div class="actions">
          <button class="theme" :aria-label="dark ? '切换浅色模式' : '切换深色模式'" @click="toggleTheme">
            <Icon :name="dark ? 'sun' : 'moon'" :size="19" />
          </button>
          <button v-if="admin" @click="lock(true)"><Icon name="lock" :size="16" />锁定管理员</button>
          <button v-else @click="askAdmin()"><Icon name="shield" :size="17" />管理员登录</button>
        </div>
      </div>
    </header>
    <main class="wrap">
      <div v-if="loading" class="notice">加载中…</div>
      <div v-else-if="failed" class="notice">无法加载目录。<button @click="load">重试</button></div>
      <Announcements v-else-if="home" :items="guest.announcements || []" />
      <section v-else-if="page === 'problems'">
        <div class="title">
          <h1><Icon name="book" :size="22" />题库</h1>
          <span>共 {{ problems.length }} 道题目</span>
        </div>
        <div class="problem-filters" @keydown.esc="expanded = false">
          <div class="filters">
            <label class="search"><Icon name="search"/><input v-model="query" type="search" placeholder="搜索题号或题名" aria-label="搜索题号或题名"></label>
            <button aria-controls="choices" :aria-expanded="expanded" @click="expanded = !expanded">
              <Icon name="filter" :size="16"/>筛选
              <span v-if="filterCount" class="count">{{ filterCount }}</span>
              <Icon name="right" :size="15" class="chevron"/>
            </button>
            <button class="reset" @click="reset">重置</button>
          </div>
          <div v-show="expanded" id="choices" class="panel choices">
            <div role="group" aria-labelledby="rating-label">
              <div class="group-label"><strong id="rating-label">难度</strong><span>符合任一分段</span></div>
              <div class="options">
                <button v-for="band in ratingOptions" :key="band.min" :aria-pressed="selectedRatings.includes(band.min)"
                        @click="toggle(selectedRatings, band.min)">
                  <Icon v-if="selectedRatings.includes(band.min)" name="check" :size="14"/>
                  <Rating :band="band" />
                </button>
              </div>
            </div>
            <div role="group" aria-labelledby="types-label">
              <div class="group-label"><strong id="types-label">题目类型</strong><span>符合任一项</span></div>
              <div class="options">
                <button v-for="(label, key) in types" :key="key" :aria-pressed="selectedTypes.includes(key)" @click="toggle(selectedTypes, key)">
                  <Icon v-if="selectedTypes.includes(key)" name="check" :size="14"/>{{ label }}
                </button>
              </div>
            </div>
            <div role="group" aria-labelledby="tags-label">
              <div class="group-label"><strong id="tags-label">题目标签</strong><span>同时包含所有选中标签</span>
                <input v-if="tags.length > 10" v-model="tagQuery" type="search" aria-label="查找标签" placeholder="查找标签">
              </div>
              <div class="options">
                <button v-for="t in visibleTags" :key="t" :aria-pressed="selectedTags.includes(t)" @click="toggle(selectedTags, t)">
                  <Icon v-if="selectedTags.includes(t)" name="check" :size="14"/>{{ t }}
                </button>
                <span v-if="!visibleTags.length">{{ tags.length ? '没有匹配的标签' : '暂无标签' }}</span>
              </div>
            </div>
          </div>
          <div v-if="filterCount && !expanded" class="options summary">
            <button v-for="band in ratingOptions.filter(b => selectedRatings.includes(b.min))" :key="'rating-' + band.min"
                    @click="toggle(selectedRatings, band.min)" :aria-label="'移除难度 ' + band.label">
              难度 <Rating :band="band" /> <Icon name="close" :size="14"/>
            </button>
            <button v-for="key in selectedTypes" :key="'type-' + key" @click="toggle(selectedTypes, key)" :aria-label="'移除类型 ' + types[key]">
              {{ types[key] }} <Icon name="close" :size="14"/>
            </button>
            <button v-for="t in selectedTags" :key="'tag-' + t" @click="toggle(selectedTags, t)" :aria-label="'移除标签 ' + t">
              {{ t }} <Icon name="close" :size="14"/>
            </button>
          </div>
        </div>
        <div class="panel">
          <div class="grid problems headings"><span>题号</span><span>题目名称</span><span>难度</span><span>题目类型</span><span>时间限制</span><span>空间限制</span><span>标签</span></div>
          <div class="grid problems row" v-for="p in problems" :key="p.id">
            <span class="number">#{{ p.id }}</span>
            <ItemLink :to="'/problem/' + p.id" :locked="p.locked">{{ p.title }}</ItemLink>
            <Rating :value="p.rating" />
            <span>{{ types[p.type] }}</span><span>{{ p.time_limit }} ms</span><span>{{ memory(p.memory_limit) }}</span>
            <div class="tags"><button v-for="t in tagsOf(p)" :key="t" @click="filterTag(t)">{{ t }}</button></div>
          </div>
          <div v-if="!problems.length" class="notice">{{ index.problems.length ? '没有符合筛选条件的题目' : '暂无题目' }}</div>
        </div>
      </section>
      <section v-else-if="page === 'contests'">
        <div class="title">
          <h1><Icon name="trophy" :size="22" />比赛</h1>
          <span>共 {{ contests.length }} 场比赛</span>
        </div>
        <div class="filters">
          <label class="search"><Icon name="search"/><input v-model="contestQuery" type="search" placeholder="搜索比赛编号或名称" aria-label="搜索比赛编号或名称"></label>
        </div>
        <div class="panel">
          <div class="grid contests headings"><span>编号</span><span>比赛名称</span><span>举办时间</span><span>题目数量</span></div>
          <div class="grid contests row" v-for="c in contests" :key="c.id">
            <span class="number">#{{ c.id }}</span>
            <ItemLink :to="'/contest/' + c.id" :locked="c.locked">{{ c.title }}</ItemLink>
            <span class="schedule">{{ schedule(c) }}</span>
            <span>{{ c.problem_count }} 道题</span>
          </div>
          <div v-if="!contests.length" class="notice">{{ index.contests.length ? '没有匹配的比赛' : '暂无比赛' }}</div>
        </div>
      </section>
      <Materials :key="admin ? 1 : 0" v-else-if="page === 'resources'" :items="materials"
                 :problems="index.problems" :contests="index.contests" />
      <template v-else-if="current">
        <div class="detail-heading">
          <ArchiveLink class="crumb" :to="'/' + page + 's'">{{ detail.group }} <Icon name="right" :size="14"/> #{{ id }}</ArchiveLink>
          <PageNote :markdown="note" />
        </div>
        <div class="title">
          <h1>{{ page === 'contest' && event ? event.title : current.title }} <Icon v-if="current.locked" name="lock" :size="19"/></h1>
          <div class="actions item-actions">
            <ItemPassword v-if="admin" :key="route" :password="currentPassword" :label="detail.label" />
            <button v-else-if="!current.locked && !current.public && current.manifest" @click="lock(false)">重新锁定</button>
            <button v-if="page === 'resource' && material.content" :disabled="downloading" @click="download(material.file, material.content)">
              <Icon name="download"/>下载 {{ material.file.split('.').pop().toUpperCase() }}
            </button>
            <ProblemFiles v-if="page === 'problem' && record" :key="id" :record="record" :title="problem.title" />
            <button v-if="page === 'problem' && record" :disabled="downloading" @click="download(id + '.zip', record.admin_archive)"><Icon name="download"/>下载题目包</button>
            <button v-if="page === 'contest' && event" :disabled="downloading" @click="download('contest-' + id + '.zip')"><Icon name="download"/>下载比赛包</button>
          </div>
        </div>
        <div v-if="page === 'resource'" class="meta">
          <span>{{ material.public ? '公开' : material.locked ? '需要密码' : '已解锁' }}</span>
          <time v-if="material.date" :datetime="material.date">{{ material.date }}</time>
          <a v-if="pdf" :href="pdf" target="_blank" rel="noopener noreferrer">新窗口打开 PDF ↗</a>
          <ItemLink v-for="p in index.problems.filter(p => material.problems.includes(p.id))" :key="'p'+p.id" :to="'/problem/' + p.id" :locked="p.locked">题目 · {{ p.title }}</ItemLink>
          <ItemLink v-for="c in index.contests.filter(c => material.contests.includes(c.id))" :key="'c'+c.id" :to="'/contest/' + c.id" :locked="c.locked">比赛 · {{ c.title }}</ItemLink>
        </div>
        <div v-else-if="page === 'problem'" class="meta">
          <span>难度 <Rating :value="problem.rating" /></span>
          <span>{{ types[problem.type] }}</span><span>{{ problem.time_limit }} ms</span><span>{{ memory(problem.memory_limit) }}</span>
          <div class="tags"><button v-for="t in tagsOf(problem)" :key="t" @click="filterTag(t)">{{ t }}</button></div>
        </div>
        <Sources v-if="problemSources.length" :sources="problemSources" />
        <div v-if="page === 'contest'" class="meta schedule">{{ schedule(contest) }}</div>
        <form v-if="current.locked" class="panel login" @submit.prevent="login(false)">
          <h2>输入{{ detail.label }}密码</h2>
          <p>{{ detail.hint }}</p>
          <input type="password" required v-model="itemPassword" :placeholder="detail.label + '密码'" :aria-label="detail.label + '密码'" autocomplete="off">
          <div v-if="loginError && !dialog?.open" role="alert">{{ loginError }}</div>
          <button class="primary" :disabled="busy">{{ busy ? '验证中…' : '解锁' + detail.label }}</button>
        </form>
        <div v-else-if="page === 'resource'" class="panel">
          <div v-if="material.url" class="notice"><a :href="material.url" target="_blank" rel="noopener noreferrer">打开课件 ↗</a></div>
          <iframe v-else-if="pdf" class="pdf" :src="pdf" :title="material.title"></iframe>
          <article v-else-if="html" v-html="html"></article>
          <pre v-else-if="reading || source">{{ reading ? '加载中…' : source }}</pre>
          <div v-else class="notice">{{ material.file }}，请下载后查看。</div>
        </div>
        <div v-else-if="page === 'problem'" class="panel">
          <article v-if="html" v-html="html"></article>
          <pre v-else>{{ reading ? '加载中…' : source }}</pre>
        </div>
        <div v-else class="panel">
          <div class="tools">
            <button v-for="name in ['比赛说明', '完整题面']" :key="name" :class="{ active: selected === name }" @click="openContest(name)">{{ name }}</button>
            <button v-if="event?.resources.contest_readme" :class="{ active: selected === '内部备注' }" @click="openContest('内部备注')">内部备注</button>
            <button v-if="event?.files_resources?.['sol.md']" :disabled="downloading" @click="download('sol.md', event.files_resources['sol.md'])"><Icon name="download" :size="16"/>下载题解汇总</button>
            <button v-if="event" :disabled="downloading" @click="download('statement.md', event.resources.statement)"><Icon name="download" :size="16"/>下载题面</button>
          </div>
          <div class="tools paper" v-for="p in rows" :key="p.letter">
            <button class="link" @click="read(p.letter, p.resources.statement, p.resources.attachments)">{{ p.letter }}. {{ p.title }}</button>
            <span>难度 <Rating :value="problemsById.get(p.problem_id)?.rating" /></span>
            <span>{{ p.time_limit }} ms</span><span>{{ memory(p.memory_limit) }}</span>
            <ItemLink v-if="problemsById.has(p.problem_id)" :to="'/problem/' + p.problem_id" :locked="problemsById.get(p.problem_id).locked">题库 #{{ p.problem_id }}</ItemLink>
            <span>{{ p.file_io ? p.file_io + '.in / ' + p.file_io + '.out' : 'stdin / stdout' }}</span>
          </div>
          <article v-if="html" v-html="html"></article>
          <pre v-else>{{ reading ? '加载中…' : source }}</pre>
        </div>
      </template>
      <div v-else class="notice">未找到此页面。<ArchiveLink to="/">返回首页</ArchiveLink></div>
      <div v-if="related.length" class="meta related">
        <strong>相关课件</strong>
        <ItemLink v-for="m in related" :key="m.id" :to="'/resource/' + m.id" :locked="m.locked">{{ m.title }}</ItemLink>
      </div>
    </main>
    <footer class="wrap site-footer">
      <ArchiveLink class="footer-brand" to="/"><img :src="mark" alt="">CP Archive</ArchiveLink>
      <div class="footer-credits">
        <span>© 2026 <a href="https://github.com/Caylex09" target="_blank" rel="noopener noreferrer">Caylex</a></span>
        <span aria-hidden="true">·</span>
        <span>Built with <svg class="heart" viewBox="0 0 24 24" width="14" height="14" role="img" aria-label="love">
          <path fill="currentColor" d="M12 21 3.5 12.6C-2 7 5.7-1 11.3 4.7l.7.7.7-.7C18.3-1 26 7 20.5 12.6Z"/>
        </svg></span>
      </div>
      <div class="footer-links">
        <a href="https://github.com/Caylex09/album" target="_blank" rel="noopener noreferrer">GitHub <Icon name="external" :size="13"/></a>
        <a v-if="commit" class="version" :href="`https://github.com/Caylex09/cp-archive-builder/commit/${commit}`"
           target="_blank" rel="noopener noreferrer" title="查看当前版本的提交">
          <Icon name="commit" :size="15"/>{{ commit.slice(0, 6) }}
        </a>
      </div>
    </footer>
    <dialog ref="dialog" aria-labelledby="login-title" @cancel.prevent="cancelLogin" @click.self="cancelLogin">
      <form class="login" @submit.prevent="login(true)">
        <button class="dismiss" type="button" aria-label="关闭" @click="cancelLogin"><Icon name="close"/></button>
        <h2 id="login-title"><Icon name="shield" :size="22"/>管理员登录</h2>
        <p>登录后可查看全部内容、源文件和各项密码。</p>
        <input autofocus type="password" v-model="password" placeholder="管理员密码" aria-label="管理员密码" required autocomplete="off">
        <div v-if="loginError" role="alert">{{ loginError }}</div>
        <button class="primary" :disabled="busy">{{ busy ? '验证中…' : '登录' }}</button>
      </form>
    </dialog>
    <div class="toast" role="status" v-if="message">{{ message }}</div>
  </div>
</template>
