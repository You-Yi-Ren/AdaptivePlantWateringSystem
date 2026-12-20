<script setup lang="ts">
import { computed } from 'vue'
import { OFFLINE_AFTER_SECONDS } from '../config'
import { formatTime } from '../logic/status'
import type { Forecast } from '../api/device'
import type { Connectivity, Reading } from '../types'

const props = defineProps<{
  connectivity: Connectivity
  lastSeen: string | null
  reading: Reading | null
  sensorFault: boolean
  targetMoisture: number | null
  /** 後端判定在線（實體裝置）；null = 使用前端暫定規則 */
  backendOnline: boolean | null
  forecast: Forecast | null
}>()

const forecastText = computed(() => {
  const f = props.forecast
  if (!f) return null
  if (f.hours_until_threshold === null) return f.note
  const h = f.hours_until_threshold
  const when = h < 1 ? `約 ${Math.max(1, Math.round(h * 60))} 分鐘` : `約 ${h.toFixed(1)} 小時`
  return `照目前乾燥速度（${Math.abs(f.drying_rate_pct_per_hour ?? 0).toFixed(1)}%／小時），${when}後降到 ${f.threshold_pct}%`
})

const statusText = computed(
  () => ({ online: '在線', offline: '離線', unknown: '尚無資料' })[props.connectivity],
)
</script>

<template>
  <section class="status" aria-label="目前狀態">
    <div class="row head">
      <span class="pill" :class="connectivity">{{ statusText }}</span>
      <span class="muted small">最後更新：{{ formatTime(lastSeen) }}</span>
    </div>
    <p v-if="backendOnline !== null" class="muted tiny">在線狀態由後端判定：超過 35 秒未收到裝置資料視為離線</p>
    <p v-else class="muted tiny">離線判定為前端暫定：超過 {{ OFFLINE_AFTER_SECONDS }} 秒未收到資料</p>

    <p v-if="!reading" class="muted">此裝置尚無感測資料。</p>
    <dl v-else class="metrics">
      <div class="metric">
        <dt>土壤濕度</dt>
        <dd>
          <span :class="{ warn: sensorFault }">{{ reading.soil_moisture.toFixed(1) }}%</span>
          <span v-if="targetMoisture !== null" class="muted small">目標 {{ targetMoisture }}%</span>
        </dd>
        <div class="bar" role="presentation">
          <div class="bar-fill" :style="{ width: `${reading.soil_moisture}%` }" />
          <div v-if="targetMoisture !== null" class="bar-target" :style="{ left: `${targetMoisture}%` }" />
        </div>
        <span v-if="sensorFault" class="warn small">⚠ 感測數值異常</span>
      </div>
      <div class="metric">
        <dt>水箱水位</dt>
        <dd :class="{ warn: reading.water_level === 'low' }">{{ reading.water_level === 'low' ? '缺水' : '正常' }}</dd>
      </div>
      <div class="metric">
        <dt>水泵</dt>
        <dd>{{ reading.pump_running ? '運轉中' : '停止' }}</dd>
      </div>
      <div class="metric">
        <dt>溫度</dt>
        <dd class="muted" title="後端與硬體尚未提供溫度欄位">—（尚未提供）</dd>
      </div>
      <div v-if="forecastText" class="metric wide">
        <dt>下次澆水預估</dt>
        <dd class="small">{{ forecastText }}</dd>
      </div>
      <div class="metric">
        <dt>量測時間</dt>
        <dd class="small">{{ formatTime(reading.measured_at) }}</dd>
      </div>
      <div class="metric">
        <dt>資料來源</dt>
        <dd class="small">{{ reading.source === 'simulated' ? '模擬器' : '實體裝置' }}</dd>
      </div>
    </dl>
  </section>
</template>

<style scoped>
.status {
  background: var(--status-bg);
  border-radius: 16px;
  padding: 16px;
  display: grid;
  gap: 8px;
}
.row.head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.pill { padding: 2px 12px; border-radius: 999px; font-weight: 700; font-size: 0.85rem; background: var(--muted); color: #fff; }
.pill.online { background: var(--ok); }
.pill.offline { background: var(--danger); }
.tiny { font-size: 0.7rem; margin: 0; }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 12px; margin: 4px 0 0; }
.metric { display: flex; flex-direction: column; gap: 2px; }
.metric:first-child, .metric.wide { grid-column: 1 / -1; }
dt { font-size: 0.8rem; color: var(--muted); }
dd { margin: 0; font-size: 1.15rem; font-weight: 600; display: flex; gap: 8px; align-items: baseline; }
.bar { position: relative; height: 8px; border-radius: 4px; background: rgba(255, 255, 255, 0.15); overflow: visible; }
.bar-fill { height: 100%; border-radius: 4px; background: #4aa3df; transition: width 0.4s; }
.bar-target { position: absolute; top: -3px; width: 2px; height: 14px; background: #fff; }
.warn { color: var(--warn); }
</style>
