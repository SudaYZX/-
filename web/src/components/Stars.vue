<script setup>
import Icon from './Icon.vue'

defineProps({
  modelValue: { type: Number, default: 0 },
  readonly: Boolean,
  size: { type: Number, default: 18 },
})
const emit = defineEmits(['update:modelValue'])
</script>

<template>
  <div class="stars">
    <button v-for="score in 5" :key="score" type="button"
            :class="{ on: score <= (modelValue || 0) }" :disabled="readonly"
            :aria-label="score + ' 分'" @click="emit('update:modelValue', score)">
      <Icon name="star" :size="size" />
    </button>
  </div>
</template>
