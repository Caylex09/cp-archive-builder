<script setup>
import Icon from './Icon.vue'
import PublicMarkdown from './PublicMarkdown.vue'

defineProps({ items: { type: Array, required: true } })
</script>

<template>
  <section aria-labelledby="announcements-heading">
    <h1 id="announcements-heading"><Icon name="announcement" :size="26" />站点公告</h1>
    <p v-if="!items.length" class="notice">暂无公告</p>
    <ol v-else>
      <li v-for="entry in items" :key="entry.date">
        <time :datetime="entry.date">{{ entry.date }}</time>
        <PublicMarkdown class="panel" :markdown="entry.markdown" />
      </li>
    </ol>
  </section>
</template>

<style scoped>
ol { list-style:none; margin:24px 0 0; padding:0 }
li + li { margin-top:24px }
time { display:block; margin-bottom:8px; color:var(--muted); font-variant-numeric:tabular-nums }
article { padding:18px 22px; overflow-wrap:anywhere }
article :deep(> :first-child) { margin-top:0 }
article :deep(> :last-child) { margin-bottom:0 }
article :deep(h2) { font-size:18px; line-height:26px; margin-bottom:6px }
article :deep(p) { margin:6px 0 }
article :deep(table) { display:block; overflow-x:auto }
article :deep(a:hover) { text-decoration:underline; text-underline-offset:3px }
@media (max-width:760px) {
  article { padding:14px 16px }
}
</style>
