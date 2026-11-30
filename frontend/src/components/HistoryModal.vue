<script setup lang="ts">
import { ref, watch } from 'vue'
import { getReadingHistory } from '../api/readings'
import { formatTime } from '../logic/status'
import type { Reading } from '../types'

// ✅ 已串接後端：GET /api/v1/devices/{device_id}/readings
const PAGE_SIZE = 50

const props = defineProps<{ open: boolean; deviceId: string | null; plantName: string }>()
const emit = defineEmits<{ close: [] }>()

const items = ref<Reading[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const hasMore = ref(false)

async function load(reset: boolean) {
  if (!props.deviceId) return
  loading.value = true
  error.value = null
  try {
    const page = await getReadingHistory(props.deviceId, PAGE_SIZE, reset ? 0 : items.value.length)
    items.value = reset ? page.items : [...items.value, ...page.items]
    hasMore.value = page.items.length === PAGE_SIZE
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.open, props.deviceId] as const,
  ([open]) => {
    if (open) load(true)
  },
  { immediate: true },
)
</script>

<template>
  <div v-if="open" class="modal-backdrop" @click.self="emit('close')">
    <section class="modal wide" role="dialog" aria-modal="true" aria-labelledby="history-title">
      <header class="modal-head">
        <h2 id="history-title">歷史紀錄｜{{ plantName }}</h2>
        <button type="button" class="icon-btn" aria-label="關閉" @click="emit('close')">✕</button>
      </header>
      <p class="muted tiny">連續上傳時以 offset 分頁，資料可能位移（後端 README 已註記，日後改游標分頁）。澆水事件紀錄需等後端命令 API。</p>

      <p v-if="error" class="error">{{ error }}</p>
      <p v-else-if="!loading && !items.length" class="muted">尚無資料</p>

      <div v-if="items.length" class="table-wrap">
        <table>
          <thead>
            <tr><th>量測時間</th><th>濕度</th><th>水位</th><th>水泵</th><th>來源</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td>{{ formatTime(r.measured_at) }}</td>
              <td class="num">{{ r.soil_moisture.toFixed(1) }}%</td>
              <td :class="{ warn: r.water_level === 'low' }">{{ r.water_level === 'low' ? '缺水' : '正常' }}</td>
              <td>{{ r.pump_running ? '運轉' : '停止' }}</td>
              <td>{{ r.source === 'simulated' ? '模擬' : '裝置' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <footer class="modal-foot">
        <button v-if="hasMore" type="button" class="btn" :disabled="loading" @click="load(false)">載入更多</button>
        <button type="button" class="btn" :disabled="loading" @click="load(true)">重新整理</button>
        <button type="button" class="btn primary" @click="emit('close')">關閉</button>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.table-wrap { overflow: auto; max-height: 55vh; border: 1px solid var(--border); border-radius: 10px; }
table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }
th { position: sticky; top: 0; background: var(--surface-2); }
.num { font-variant-numeric: tabular-nums; text-align: right; }
.warn { color: var(--warn); }
.error { color: var(--danger); }
.tiny { font-size: 0.72rem; margin: 0 0 8px; }
</style>
