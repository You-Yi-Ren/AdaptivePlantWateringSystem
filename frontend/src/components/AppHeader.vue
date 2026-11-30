<script setup lang="ts">
defineProps<{ title: string; unreadCount: number }>()
defineEmits<{ menu: []; notifications: [] }>()
</script>

<template>
  <header class="app-header">
    <button class="icon-btn" type="button" aria-label="開啟選單" @click="$emit('menu')">
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
        <path d="M4 6h16M4 12h16M4 18h16" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
      </svg>
    </button>

    <h1 class="plant-title">{{ title }}</h1>

    <button
      class="icon-btn bell"
      type="button"
      :aria-label="unreadCount ? `通知，${unreadCount} 則未讀` : '通知'"
      @click="$emit('notifications')"
    >
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
        <path
          d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16Zm4 4a2 2 0 0 0 4 0"
          fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"
        />
      </svg>
      <span v-if="unreadCount" class="badge">{{ unreadCount > 99 ? '99+' : unreadCount }}</span>
    </button>
  </header>
</template>

<style scoped>
.app-header {
  display: grid;
  grid-template-columns: 48px 1fr 48px;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
  position: sticky;
  top: 0;
  z-index: 10;
}
.plant-title {
  margin: 0;
  text-align: center;
  font-size: 1.25rem;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.bell { position: relative; }
.badge {
  position: absolute;
  top: 2px;
  right: 0;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 9px;
  background: var(--danger);
  color: #fff;
  font-size: 11px;
  line-height: 18px;
  font-weight: 700;
}
</style>
