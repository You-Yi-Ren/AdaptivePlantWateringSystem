<script setup lang="ts">
import { getConnectivity } from '../logic/status'
import type { DeviceSummary } from '../types'

defineProps<{
  open: boolean
  devices: DeviceSummary[]
  selectedId: string | null
  plantName: (deviceId: string) => string
  lastSeen: (deviceId: string) => string | null
}>()
defineEmits<{ close: []; select: [deviceId: string]; settings: []; history: [] }>()
</script>

<template>
  <Transition name="fade">
    <div v-if="open" class="scrim" @click="$emit('close')" />
  </Transition>
  <Transition name="slide">
    <nav v-if="open" class="drawer" aria-label="主選單">
      <div class="drawer-head">
        <strong>選單</strong>
        <button class="icon-btn" type="button" aria-label="關閉選單" @click="$emit('close')">✕</button>
      </div>

      <section>
        <h2 class="section-title">切換植物</h2>
        <p v-if="!devices.length" class="muted small">尚無裝置資料，請先執行模擬器或連接裝置。</p>
        <ul class="plant-list">
          <li v-for="d in devices" :key="d.device_id">
            <button
              type="button"
              class="plant-item"
              :class="{ active: d.device_id === selectedId }"
              @click="$emit('select', d.device_id)"
            >
              <span class="dot" :class="getConnectivity(lastSeen(d.device_id))" />
              <span class="plant-item-text">
                <span>{{ plantName(d.device_id) }}</span>
                <span class="muted small">{{ d.device_id }}｜{{ d.reading_count }} 筆</span>
              </span>
            </button>
          </li>
        </ul>
      </section>

      <section class="actions">
        <h2 class="section-title">目前植物</h2>
        <button type="button" class="menu-action" :disabled="!selectedId" @click="$emit('settings')">
          ⚙️ 澆水公式參數／門檻設定
        </button>
        <button type="button" class="menu-action" :disabled="!selectedId" @click="$emit('history')">
          📈 歷史紀錄
        </button>
      </section>
    </nav>
  </Transition>
</template>

<style scoped>
.scrim {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 40;
}
.drawer {
  position: fixed;
  inset: 0 auto 0 0;
  width: min(320px, 86vw);
  background: var(--surface);
  border-right: 1px solid var(--border);
  z-index: 41;
  padding: 16px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.drawer-head { display: flex; justify-content: space-between; align-items: center; }
.plant-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
.plant-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}
.plant-item.active { border-color: var(--accent); background: var(--accent-bg); }
.plant-item-text { display: flex; flex-direction: column; }
.dot { width: 10px; height: 10px; border-radius: 50%; background: var(--muted); flex: none; }
.dot.online { background: var(--ok); }
.dot.offline { background: var(--danger); }
.actions { display: grid; gap: 8px; }
.menu-action {
  padding: 12px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: inherit;
  text-align: left;
  cursor: pointer;
  font: inherit;
}
.menu-action:disabled { opacity: 0.5; cursor: not-allowed; }
.slide-enter-active, .slide-leave-active { transition: transform 0.2s ease; }
.slide-enter-from, .slide-leave-to { transform: translateX(-100%); }
.fade-enter-active, .fade-leave-active { transition: opacity 0.2s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
