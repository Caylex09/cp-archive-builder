<script setup>
import { follow, hrefFor } from './router.js'

defineProps({ to: { type: String, required: true } })
</script>

<template>
  <a :href="hrefFor(to)" @click.stop="follow($event, to)"><slot /></a>
</template>
