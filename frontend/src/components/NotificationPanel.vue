<script setup lang="ts">
import { formatTime } from '../logic/status'
import type { AlertKind, PlantAlert } from '../types'

defineProps<{ open: boolean; alerts: PlantAlert[]; backendReady: boolean }>()
defineEmits<{ close: []; read: [id: string]; 'read-all': []; 'clear-read': [] }>()

const ICONS: Record<AlertKind, string> = {
  low_water: '💧',
  sensor_fault: '⚠️',
  offline: '📡',
  auto_watered: '✅',
}
</script>

<template>
  <div v-if="open" class="scrim" @click="$emit('close')" />
  <Transition name="pop">
    <section v-if="open" class="panel" aria-label="通知">
      <header class="panel-head">
        <strong>通知</strong>
        <div class="head-actions">
          <button type="button" class="link" :disabled="!alerts.some((a) => !a.read)" @click="$emit('read-all')">全部已讀</button>
          <button type="button" class="link" :disabled="!alerts.some((a) => a.read)" @click="$emit('clear-read')">清除已讀</button>
          <button type="button" class="icon-btn" aria-label="關閉通知" @click="$emit('close')">✕</button>
        </div>
      </header>
      <p v-if="!backendReady" class="muted tiny">🚧 目前由前端依感測資料產生；自動澆水完成通知需等後端</p>
      <p v-if="!alerts.length" class="muted empty">目前沒有通知</p>
      <ul v-else class="list">
        <li v-for="a in alerts" :key="a.id" class="item" :class="{ unread: !a.read }">
          <span class="icon" aria-hidden="true">{{ ICONS[a.kind] }}</span>
          <div class="body">
            <p class="msg">{{ a.message }}</p>
            <p class="muted tiny">{{ formatTime(a.created_at) }}</p>
          </div>
          <button v-if="!a.read" type="button" class="link" @click="$emit('read', a.id)">標為已讀</button>
        </li>
      </ul>
    </section>
  </Transition>
</template>

<style scoped>
.scrim { position: fixed; inset: 0; z-index: 30; }
.panel {
  position: fixed;
  top: 64px;
  right: 12px;
  width: min(380px, calc(100vw - 24px));
  max-height: min(520px, 70vh);
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow);
  z-index: 31;
  padding: 12px;
}
.panel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.head-actions { display: flex; gap: 6px; align-items: center; }
.list { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
.item { display: flex; gap: 10px; align-items: flex-start; padding: 10px; border-radius: 10px; background: var(--surface-2); }
.item.unread { border-left: 4px solid var(--danger); }
.icon { font-size: 1.2rem; }
.body { flex: 1; }
.msg { margin: 0; font-size: 0.9rem; }
.tiny { font-size: 0.72rem; margin: 2px 0 0; }
.empty { text-align: center; padding: 24px 0; }
.pop-enter-active, .pop-leave-active { transition: opacity 0.15s, transform 0.15s; }
.pop-enter-from, .pop-leave-to { opacity: 0; transform: translateY(-6px); }
</style>
