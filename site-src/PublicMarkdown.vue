<script setup>
import { ref, watch } from 'vue'
import { markdownDocument } from './resources.js'
import { base, follow, hrefFor, isArchivePath } from './router.js'

const props = defineProps({ markdown: { type: String, required: true }, bilibili: Boolean })
const html = ref('')

watch(() => props.markdown, async (value, _, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  html.value = ''
  try {
    const doc = await markdownDocument(value, { bilibili: props.bilibili })
    if (!current) return
    for (const link of doc.querySelectorAll('a[href]')) {
      const href = link.getAttribute('href')
      if (isArchivePath(href)) link.setAttribute('href', hrefFor(href))
      else if (/^https?:\/\//i.test(href)) {
        link.target = '_blank'
        link.rel = 'noopener noreferrer'
      } else link.removeAttribute('href')
    }
    html.value = doc.body.innerHTML
  } catch {
    if (current) html.value = '内容加载失败，请刷新重试。'
  }
}, { immediate: true })

function openLink(event) {
  const href = event.target.closest('a')?.getAttribute('href')
  if (!href?.startsWith(base)) return
  const path = href.slice(base.length - 1)
  if (isArchivePath(path)) follow(event, path)
}
</script>

<template>
  <article @click="openLink" v-html="html"></article>
</template>
