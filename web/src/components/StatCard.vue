<script setup>
import Icon from './Icon.vue'

defineProps({ label: String, value: [String, Number], foot: String, icon: { type: String, default: 'grid' } })
</script>

<template>
  <div class="stat">
    <div class="stat-label">
      <Icon :name="icon" :size="14" />
      {{ label }}
    </div>
    <div class="stat-value">{{ value }}<small v-if="$slots.unit"><slot name="unit" /></small></div>
    <div v-if="foot" class="stat-foot">{{ foot }}</div>
  </div>
</template>
