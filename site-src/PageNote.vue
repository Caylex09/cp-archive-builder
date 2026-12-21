<script setup>
import { ref, watch } from 'vue'
import { route } from './router.js'
import Icon from './Icon.vue'
import PublicMarkdown from './PublicMarkdown.vue'

defineProps({ markdown: String })
const panel = ref(null)
const expanded = ref(false)

function open() {
  panel.value.showModal()
  expanded.value = true
}
watch(route, () => panel.value?.close())
</script>

<template>
  <button type="button" class="note-trigger" aria-haspopup="dialog" aria-controls="page-note"
          :aria-expanded="expanded" @click="open">
    <Icon name="file" :size="15" />展开备注<Icon name="right" :size="13" />
  </button>
  <dialog ref="panel" id="page-note" aria-labelledby="page-note-title"
          @click.self="panel.close()" @close="expanded = false">
    <div class="note-head">
      <h2 id="page-note-title"><Icon name="file" :size="19" />公开备注</h2>
      <button type="button" class="note-close" aria-label="关闭备注" autofocus @click="panel.close()">
        <Icon name="close" />
      </button>
    </div>
    <PublicMarkdown v-if="expanded && markdown" :markdown="markdown" bilibili />
    <p v-else-if="!markdown">本页暂无公开备注。</p>
  </dialog>
</template>

<style scoped>
.note-trigger {
  font-size:13px; min-height:32px; padding:5px 9px; gap:5px; white-space:nowrap;
  color:var(--accent); background:transparent; border-color:transparent;
}
.note-trigger:hover { background:var(--soft) }
dialog {
  position:fixed; inset:0; margin:auto;
  width:min(440px, 92vw); max-height:78dvh; overflow:hidden; box-shadow:0 14px 54px #08152b30;
}
dialog[open] { display:flex; flex-direction:column }
dialog:has(iframe) { width:min(750px, 92vw); max-height:90dvh }
dialog::backdrop { background:rgb(12 24 42 / 28%) }
:global(html:has(#page-note[open])) { overflow:hidden }
.note-head {
  display:flex; align-items:center; justify-content:space-between; flex:none;
  padding:12px 14px 12px 22px; border-bottom:1px solid var(--line);
}
h2 { font-size:17px; gap:8px }
.note-close { color:var(--muted); border:0; padding:9px; background:transparent }
.note-close:hover { color:var(--ink); background:var(--sub) }
article, p { padding:20px 22px 24px; overflow-wrap:anywhere; overscroll-behavior:contain }
p { color:var(--muted) }
article :deep(> :last-child) { margin-bottom:0 }
article :deep(a:hover) { text-decoration:underline; text-underline-offset:3px }
article :deep(table) { display:block; overflow-x:auto }
article :deep(iframe) {
  display:block; width:100%; aspect-ratio:16/9; border:0; border-radius:8px;
  margin:16px 0 6px; background:#000;
}
article :deep(.video-link) { display:block; text-align:right; font-size:13px }
@media (max-width:600px) {
  dialog { width:92vw; max-height:84dvh }
}
@media (prefers-reduced-motion: no-preference) {
  dialog[open] { animation:surface 260ms cubic-bezier(.22,.8,.28,1) }
  dialog[open]::backdrop { animation:fade-in 200ms ease-out }
  @keyframes surface {
    from { opacity:0; transform:scale(.93); box-shadow:0 0 0 #08152b00 }
  }
  @keyframes fade-in { from { opacity:0 } }
}
</style>
