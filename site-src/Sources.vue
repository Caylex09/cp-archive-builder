<script setup>
import ItemLink from './ItemLink.vue'
defineProps({ sources: Array })
</script>

<template>
  <section class="sources">
    <h2>本题曾用于以下比赛</h2>
    <ul>
      <li v-for="s in sources" :key="s.id">
        <ItemLink :to="'/contest/' + s.id" :locked="s.locked" :letter="s.letter">{{ s.title }}</ItemLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.sources { margin:0 0 22px }
h2 { font-size:15px; font-weight:600 }
ul { margin:6px 0 0; padding-left:1.4em }
li + li { margin-top:4px }
li::marker { color:var(--muted) }
</style>
