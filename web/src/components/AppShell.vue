<script setup>
import Icon from './Icon.vue'

defineProps({
  title: String,
  subtitle: String,
  groups: { type: Array, default: () => [] },
  active: String,
  session: Object,
  accounts: Array,
  roleLabel: { type: String, default: '' },
})
const emit = defineEmits(['navigate', 'switch'])

const initials = id => String(id || '?').slice(-2)
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">教</div>
        <div class="brand-text">
          <div class="brand-name">教务客服平台</div>
          <div class="brand-sub">{{ roleLabel }}</div>
        </div>
      </div>

      <nav class="nav">
        <div v-for="group in groups" :key="group.label" class="nav-group">
          <div class="nav-label">{{ group.label }}</div>
          <button v-for="item in group.items" :key="item.key" class="nav-item"
                  :class="{ active: item.key === active }" @click="emit('navigate', item.key)">
            <Icon :name="item.icon" :size="16" />
            <span>{{ item.label }}</span>
            <span v-if="item.count" class="nav-count">{{ item.count }}</span>
          </button>
        </div>
      </nav>

      <div class="sidebar-foot">
        <div class="account">
          <div class="avatar">{{ initials(session?.id) }}</div>
          <div class="account-meta">
            <div class="account-name truncate">{{ session?.id || '未连接' }}</div>
            <div class="account-role">{{ roleLabel }}</div>
          </div>
        </div>
        <select v-if="accounts?.length > 1" class="select mt-8" :value="session?.id"
                style="height: 30px; font-size: 12.5px" @change="emit('switch', $event.target.value)">
          <option v-for="id in accounts" :key="id" :value="id">{{ id }}</option>
        </select>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div>
          <h1>{{ title }}</h1>
          <div v-if="subtitle" class="sub">{{ subtitle }}</div>
        </div>
        <div class="topbar-actions">
          <slot name="actions" />
        </div>
      </header>
      <slot />
    </div>
  </div>
</template>
