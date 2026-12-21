<script setup>
import ArchiveLink from './ArchiveLink.vue'
import Icon from './Icon.vue'

defineProps({ to: String, locked: Boolean, letter: String })
</script>

<template>
  <span class="item-name">
    <ArchiveLink :to="to"><slot /></ArchiveLink><span v-if="letter"> · {{ letter }}</span><span v-if="locked">&nbsp;<Icon name="lock" :size="13"/></span>
  </span>
</template>
