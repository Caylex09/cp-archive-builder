<script setup>
import { ref, computed, onMounted, onBeforeUnmount, shallowRef } from 'vue'
import Icon from './Icon.vue'
import { decryptResource, downloadBytes, safeMarkdown, textOf } from './resources.js'
import { fileType } from './problemFiles.js'

// The parent keys this component by path. Discard late responses after switching files.
const props = defineProps({ files: Object, path: String })
const kind = fileType(props.path)
const name = props.path.split('/').pop()
const data = shallowRef(null)
const source = ref(null)
const markdown = ref('')
const raw = ref(false)
const highlighted = ref('')
const url = ref('')
const message = ref('加载中…')
const copyStatus = ref('')
const links = []
let disposed = false
let timer

const lines = computed(() => {
  if (!source.value || source.value.length > 250000) return ''
  const count = source.value.replace(/\n$/, '').split('\n').length
  return count > 10000 ? '' : Array.from({ length: count }, (_, i) => i + 1).join('\n')
})

function release() {
  for (const link of links.splice(0)) URL.revokeObjectURL(link)
}
onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timer)
  release()
})
onMounted(async () => {
  try {
    const bytes = await decryptResource(props.files[props.path])
    if (disposed) return
    data.value = bytes
    if (!bytes.length) { message.value = '空文件'; return }
    if (kind === 'binary' || (['text', 'markdown'].includes(kind) && bytes.length > 2 * 1024 * 1024)) {
      message.value = '此文件不支持在线预览，请下载后查看。'
      return
    }
    message.value = ''
    if (kind === 'image' || kind === 'pdf') {
      const ext = name.split('.').pop().toLowerCase()
      const type = kind === 'pdf' ? 'application/pdf' : 'image/' + (ext === 'jpg' ? 'jpeg' : ext)
      url.value = URL.createObjectURL(new Blob([bytes], { type }))
      links.push(url.value)
      return
    }
    source.value = textOf(bytes)
    if (kind === 'markdown') {
      const html = await safeMarkdown(source.value, props.files, links)
      if (!disposed) markdown.value = html
    } else if (bytes.length <= 250000 && /\.(cpp|cc|c|h|hpp|py|sh|ya?ml|json)$/i.test(name)) {
      const { highlight } = await import('./highlight.js')
      if (!disposed) highlighted.value = highlight(name, source.value)
    }
  } catch {
    if (source.value !== null) raw.value = true
    else message.value = '文件读取失败，请重新打开。'
  } finally {
    if (disposed) release()
  }
})

async function copy() {
  try {
    await navigator.clipboard.writeText(source.value)
    copyStatus.value = '已复制'
  } catch { copyStatus.value = '复制失败' }
  if (!disposed) {
    clearTimeout(timer)
    timer = setTimeout(() => { copyStatus.value = '' }, 1800)
  }
}
</script>

<template>
  <section class="preview" aria-label="文件预览">
    <div class="toolbar">
      <span class="path" :title="path">{{ path }}</span>
      <button v-if="kind === 'markdown' && markdown" type="button" @click="raw = !raw">
        <Icon :name="raw ? 'book' : 'code'" :size="15"/>{{ raw ? '预览' : '源码' }}
      </button>
      <button v-if="source !== null" type="button" title="复制源码" aria-label="复制源码" @click="copy">
        <Icon :name="copyStatus === '已复制' ? 'tick' : 'copy'" :size="15"/><span v-if="copyStatus" role="status">{{ copyStatus }}</span>
      </button>
      <button type="button" title="下载文件" aria-label="下载文件" :disabled="!data" @click="downloadBytes(data, name)">
        <Icon name="download" :size="16"/>
      </button>
    </div>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <iframe v-else-if="kind === 'pdf'" :src="url" :title="name"></iframe>
    <div v-else-if="kind === 'image'" class="image"><img :src="url" :alt="name"></div>
    <article v-else-if="kind === 'markdown' && !raw && markdown" v-html="markdown"></article>
    <div v-else class="code-pane" tabindex="0">
      <pre v-if="lines" aria-hidden="true" class="numbers">{{ lines }}</pre>
      <pre v-if="highlighted" class="code" v-html="highlighted"></pre>
      <pre v-else class="code">{{ source }}</pre>
    </div>
  </section>
</template>

<style scoped>
.preview { display:flex; flex-direction:column; min-height:0; min-width:0 }
.toolbar { display:flex; align-items:center; gap:4px; padding:10px 14px 10px 20px; border-bottom:1px solid var(--line) }
.path { flex:1; font:13px/1.5 ui-monospace, Consolas, monospace; overflow-wrap:anywhere }
.toolbar button { color:var(--muted); font-size:13px; min-height:31px; padding:6px 8px; border-color:transparent; gap:5px }
.toolbar button:hover { color:var(--accent); background:var(--soft) }
iframe { flex:1; width:100%; border:0 }
article, .code-pane, .image { flex:1; min-height:0; overflow:auto; overscroll-behavior:contain }
.image { padding:20px; text-align:center }
.image img { max-width:100% }
.code-pane { display:flex; align-items:flex-start }
.code-pane pre { flex:none; font:13px/1.7 ui-monospace, Consolas, monospace; tab-size:4; padding:16px 18px; overflow:visible }
.numbers { color:var(--muted); background:var(--sub); text-align:right; user-select:none; min-height:100%; position:sticky; left:0 }
.code :deep(.hljs-comment), .code :deep(.hljs-meta) { color:var(--muted) }
.code :deep(.hljs-string), .code :deep(.hljs-literal) { color:var(--green) }
.code :deep(.hljs-title), .code :deep(.hljs-attr), .code :deep(.hljs-number) { color:var(--accent) }
.code :deep(:is(.hljs-keyword, .hljs-type, .hljs-built_in)) { color:var(--syntax-keyword) }
@media (max-width:720px) {
  .toolbar { flex-wrap:wrap; padding:7px 9px }
  .code-pane pre { padding:12px 10px }
}
</style>
