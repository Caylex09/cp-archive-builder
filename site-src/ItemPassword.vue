<script setup>
import { ref } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({ password: String, label: String })
const revealed = ref(false)
const copied = ref(false)
async function copy() {
  try {
    await navigator.clipboard.writeText(props.password)
    copied.value = true
  } catch {
    // A selectable password remains available when clipboard access is off.
    copied.value = false
  }
}
</script>

<template>
  <button :aria-expanded="revealed" @click="revealed = !revealed; copied = false">
    <Icon name="shield" :size="16" />{{ revealed ? '隐藏密码' : '查看' + label + '密码' }}
  </button>
  <template v-if="revealed">
    <code class="item-secret">{{ password }}</code>
    <button @click="copy">{{ copied ? '已复制' : '复制密码' }}</button>
  </template>
</template>
