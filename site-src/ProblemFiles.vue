<script setup>
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import FilePreview from './FilePreview.vue'
import { fileTree } from './problemFiles.js'

const props = defineProps({ record: Object, title: String })
const dialog = ref(null)
const visible = ref(false)
const showingTree = ref(false)
const path = ref('statement.md')
const query = ref('')
const openFolders = ref(new Set())
const tree = computed(() => {
  const match = query.value.trim().toLowerCase()
  return fileTree(props.record.files.filter(name => name.toLowerCase().includes(match)))
})
const rows = computed(() => {
  const result = []
  function visit(nodes) {
    for (const node of nodes) {
      const expanded = node.children ? !!query.value.trim() || openFolders.value.has(node.path) : undefined
      result.push({ ...node, expanded })
      if (expanded) visit(node.children)
    }
  }
  visit(tree.value)
  return result
})

function open() {
  visible.value = true
  showingTree.value = false
  query.value = ''
  dialog.value.showModal()
}
function select(node) {
  if (node.children) {
    if (node.expanded) openFolders.value.delete(node.path)
    else openFolders.value.add(node.path)
    return
  }
  path.value = node.path
  showingTree.value = false
  const parts = node.path.split('/')
  for (let i = 1; i < parts.length; i++) openFolders.value.add(parts.slice(0, i).join('/'))
}
</script>

<template>
  <button type="button" aria-haspopup="dialog" @click="open"><Icon name="folder" />题目文件</button>
  <dialog ref="dialog" id="problem-files" aria-labelledby="files-title" @click.self="dialog.close()" @close="visible = false">
    <div class="heading">
      <h2 id="files-title"><Icon name="folder" :size="19"/>题目文件</h2>
      <span class="problem-name">{{ title }}</span>
      <button class="close" type="button" aria-label="关闭题目文件" autofocus @click="dialog.close()"><Icon name="close"/></button>
    </div>
    <div v-if="visible" class="browser" :class="{ 'show-tree': showingTree }">
      <aside aria-label="文件目录">
        <label class="finder">
          <Icon name="search" :size="15"/>
          <input type="search" v-model="query" aria-label="查找文件" placeholder="查找文件">
        </label>
        <div class="tree">
          <button v-for="node in rows" :key="node.path" type="button" :title="node.path"
                  :aria-expanded="node.expanded" :aria-current="node.path === path ? 'true' : undefined"
                  :style="{ paddingInlineStart: (8 + node.depth * 16) + 'px' }"
                  :disabled="!!node.children && !!query.trim()" @click="select(node)">
            <Icon v-if="node.children" name="right" class="toggle" :size="12"/>
            <Icon :name="node.children ? 'folder' : 'file'" :size="16"/>
            <span>{{ node.name }}</span>
          </button>
          <p v-if="!rows.length">没有匹配的文件</p>
        </div>
      </aside>
      <FilePreview :key="path" :path="path" :files="record.file_resources" />
    </div>
    <button class="switch" type="button" @click="showingTree = !showingTree">
      <Icon :name="showingTree ? 'file' : 'folder'" :size="16"/>
      {{ showingTree ? '返回文件' : '切换文件' }}
    </button>
  </dialog>
</template>

<style scoped>
:global(html:has(#problem-files[open])) { overflow:hidden }
dialog {
  position:fixed; inset:0; margin:auto; width:min(1180px,94vw); height:min(850px,88dvh);
  max-height:94dvh; max-width:96vw; overflow:hidden;
}
dialog[open], aside { display:flex; flex-direction:column }
.heading { display:flex; align-items:center; gap:14px; padding:12px 16px 12px 20px; border-bottom:1px solid var(--line) }
h2 { flex:none; font-size:16px; gap:7px }
.problem-name, .tree span { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
.problem-name { border-left:1px solid var(--line); padding-left:14px; color:var(--muted) }
.close, .tree button { border:0; color:var(--muted); background:transparent; min-height:32px; padding:6px }
.close { margin-left:auto }
.close:hover { background:var(--sub); color:var(--ink) }
.browser { display:grid; grid-template-columns:clamp(218px,24%,290px) minmax(0,1fr); grid-template-rows:100%; flex:1; min-height:0 }
aside { background:var(--sub); min-height:0; border-right:1px solid var(--line) }
.finder { position:relative; display:flex; align-items:center; margin:14px 12px 8px }
.finder svg { position:absolute; left:10px; color:var(--muted) }
.finder input { width:100%; min-width:0; padding:6px 8px 6px 31px; font-size:13px; min-height:32px }
.tree { padding:4px 8px 12px; overflow:auto; overscroll-behavior:contain }
.tree button { width:100%; justify-content:flex-start; gap:6px; font-size:13px; font-weight:400; text-align:left; color:var(--ink) }
.tree button:not([aria-expanded]) svg { margin-left:18px; color:var(--muted) }
.tree button[aria-expanded] svg + svg { color:var(--accent) }
.tree [aria-expanded=true] .toggle { transform:rotate(90deg) }
.tree button:hover { background:var(--bg) }
.tree button[aria-current] { background:var(--soft); color:var(--accent); font-weight:600 }
.tree button:disabled { opacity:1; cursor:default }
.tree p { padding:14px; color:var(--muted); font-size:13px }
.switch { display:none }
@media (max-width:720px) {
  dialog { height:92dvh }
  .heading { padding:9px 12px; gap:10px }
  .browser { grid-template-columns:minmax(0,1fr) }
  .browser:not(.show-tree) aside, .show-tree > :last-child { display:none }
  aside { border:0 }
  .switch { display:flex; flex:none; border:0; border-top:1px solid var(--line); border-radius:0; min-height:42px; color:var(--accent) }
}
@media (prefers-reduced-motion:no-preference) {
  dialog[open] { animation:rise 200ms ease-out }
  @keyframes rise { from { opacity:0; transform:scale(.96) } }
}
</style>
