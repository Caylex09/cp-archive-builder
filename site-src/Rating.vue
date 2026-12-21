<script setup>
import { computed } from 'vue'
import { ratingColor, ratingParts } from './ratings.js'

const props = defineProps({ value: [Number, String], band: Object })
const color = computed(() => props.band?.color ?? ratingColor(props.value))
const label = computed(() => props.band?.label ?? String(props.value ?? '未评级'))
const parts = computed(() => ratingParts(label.value, color.value))
</script>

<template>
  <b class="rating" :class="color" :aria-label="band ? undefined : '难度 ' + label">
    <template v-for="(part, i) in parts" :key="i"><span v-if="part.first" class="rating-first">{{ part.first }}</span>{{ part.rest }}</template>
  </b>
</template>
