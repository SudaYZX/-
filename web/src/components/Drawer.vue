<script setup>
import Icon from './Icon.vue'

defineProps({ title: String, subtitle: String })
const emit = defineEmits(['close'])
</script>

<template>
  <div class="overlay" @click.self="emit('close')">
    <aside class="drawer" role="dialog" aria-modal="true">
      <header class="drawer-head">
        <div>
          <h2>{{ title }}</h2>
          <div v-if="subtitle" class="small muted">{{ subtitle }}</div>
        </div>
        <div class="spacer" />
        <button class="btn ghost sm" aria-label="关闭" @click="emit('close')">
          <Icon name="close" :size="16" />
        </button>
      </header>
      <div class="drawer-body"><slot /></div>
      <footer v-if="$slots.footer" class="drawer-foot"><slot name="footer" /></footer>
    </aside>
  </div>
</template>
