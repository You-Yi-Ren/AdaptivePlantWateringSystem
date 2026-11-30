<script setup lang="ts">
import type { ButtonLocks } from '../logic/status'
import type { WateringMode } from '../types'

defineProps<{
  mode: WateringMode
  pumpRunning: boolean
  locks: ButtonLocks
  backendReady: boolean
}>()
defineEmits<{ 'toggle-mode': []; 'toggle-water': []; emergency: [] }>()
</script>

<template>
  <div class="controls">
    <button
      type="button"
      class="ctrl mode"
      :class="mode"
      :disabled="locks.mode.disabled"
      :title="locks.mode.reason || '切換手動／自動澆水'"
      @click="$emit('toggle-mode')"
    >
      <span class="ctrl-label">{{ mode === 'auto' ? '自動澆水' : '手動澆水' }}</span>
      <span class="ctrl-sub">點擊切換為{{ mode === 'auto' ? '手動' : '自動' }}</span>
    </button>

    <button
      type="button"
      class="ctrl water"
      :class="{ running: pumpRunning }"
      :disabled="locks.water.disabled"
      :title="locks.water.reason || (pumpRunning ? '停止澆水' : '開始澆水')"
      @click="$emit('toggle-water')"
    >
      <span class="ctrl-label">{{ pumpRunning ? '停止' : '澆水' }}</span>
      <span class="ctrl-sub">{{ locks.water.reason || (pumpRunning ? '水泵運轉中' : '手動出水') }}</span>
    </button>

    <button
      type="button"
      class="ctrl stop"
      :disabled="locks.emergency.disabled"
      :title="locks.emergency.reason || '立即停止水泵'"
      @click="$emit('emergency')"
    >
      <span class="ctrl-label">立即停泵</span>
    </button>

    <p v-if="!backendReady" class="pending-note">🚧 澆水命令 API 尚未完成，按鍵目前只會提示</p>
  </div>
</template>

<style scoped>
.controls { display: flex; flex-direction: column; gap: 10px; height: 100%; }
.ctrl {
  flex: 1;
  min-height: 72px;
  border: none;
  border-radius: 14px;
  color: #fff;
  font: inherit;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 8px;
  transition: filter 0.15s, transform 0.05s;
}
.ctrl:not(:disabled):hover { filter: brightness(1.08); }
.ctrl:not(:disabled):active { transform: scale(0.98); }
.ctrl:disabled { opacity: 0.4; cursor: not-allowed; filter: grayscale(0.6); }
.ctrl-label { font-weight: 700; font-size: 1.05rem; }
.ctrl-sub { font-size: 0.75rem; opacity: 0.9; text-align: center; }
.mode { background: #b8661a; }
.mode.auto { background: #2e7d32; }
.water { background: #1e88c8; }
.water.running { background: #0d5d8f; }
.stop { background: #1b1b1b; border: 2px solid #e53935; flex: 0 0 64px; min-height: 64px; }
.pending-note { margin: 0; font-size: 0.72rem; color: var(--muted); text-align: center; }
</style>
