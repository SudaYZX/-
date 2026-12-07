<script setup>
defineProps({ value: String, tone: { type: String, default: '' } })
</script>

<template>
  <span class="badge" :class="tone"><span v-if="tone" class="dot" />{{ value }}</span>
</template>
