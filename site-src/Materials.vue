<script setup>
import ItemLink from './ItemLink.vue'
import { computed, ref } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({ items: Array, problems: Array, contests: Array })
const query = ref('')
function fileSize(bytes) {
  if (bytes == null) return '—'
  return bytes < 1048576 ? Math.ceil(bytes / 1024) + ' KB' : (bytes / 1048576).toFixed(2) + ' MB'
}
const results = computed(() => {
  const search = query.value.trim().toLowerCase()
  return props.items.filter(m =>
    [m.title, m.date, m.file, ...props.problems.filter(p => m.problems.includes(p.id)).map(p => p.title),
      ...props.contests.filter(c => m.contests.includes(c.id)).map(c => c.title)]
      .some(v => v?.toLowerCase().includes(search)))
})
</script>

<template>
  <section>
    <div class="title">
      <h1><Icon name="library" :size="22"/>讲课课件</h1>
      <span>共 {{ results.length }} 份课件</span>
    </div>
    <div class="filters">
      <label class="search"><Icon name="search"/><input v-model="query" type="search" placeholder="搜索课件名称、日期、题目或比赛" aria-label="搜索课件"></label>
    </div>
    <div class="panel">
      <div class="grid materials headings"><span>课件名称</span><span>讲课日期</span><span>格式</span><span>大小</span></div>
      <div class="grid materials row" v-for="m in results" :key="m.id">
        <ItemLink :to="'/resource/' + m.id" :locked="m.locked">{{ m.title }}</ItemLink>
        <time :datetime="m.date">{{ m.date || '未记录' }}</time>
        <span class="kind">{{ m.format || (m.url ? '外链' : m.file.split('.').pop().toUpperCase()) }}</span>
        <span>{{ fileSize(m.size) }}</span>
      </div>
      <div v-if="!results.length" class="notice">{{ items.length ? '没有匹配的课件' : '暂无可查看的课件' }}</div>
    </div>
  </section>
</template>
