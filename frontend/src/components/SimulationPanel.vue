<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { listSpecies, type Species } from '../api/catalog'
import { getJson, requestJson } from '../api/http'

interface State {
  device_id: string; species_id: string; species_name: string; soil_moisture: number
  water_level: 'ok' | 'low'; online: boolean; auto: boolean; pump_running: boolean
  growth_stage: string; symptom: string; threshold: number; target: number
  reason: string; cooldown_seconds: number; max_pump_seconds: number; last_seen: number
  blocked_reason: string | null; advice: string[]
  events: { id: number; kind: string; reason: string; created_at: string; moisture: number; duration_seconds: number | null }[]
}
const devices = ref<string[]>([]), species = ref<Species[]>([]), selected = ref('')
const newId = ref('demo-plant-01'), speciesId = ref('pothos')
const stage = ref('growing'), symptom = ref('none')
const moisture = ref(25), waterLevel = ref<'ok' | 'low'>('ok'), online = ref(true)
const state = ref<State | null>(null), busy = ref(false), error = ref(''), disconnected = ref(false)
let timer: ReturnType<typeof setInterval> | undefined, generation = 0, polling = false, disposed = false
const path = () => `/api/v1/simulation/devices/${encodeURIComponent(selected.value)}`
const message = (e: unknown) => e instanceof Error ? e.message : '操作失敗'
function fields(s: State) {
  speciesId.value = s.species_id; stage.value = s.growth_stage; symptom.value = s.symptom
  moisture.value = Math.round(s.soil_moisture); waterLevel.value = s.water_level; online.value = s.online
}
async function refresh() {
  if (!selected.value || busy.value || polling) return
  const ticket = generation, url = path()
  polling = true
  try {
    const s = await getJson<State>(url)
    if (!disposed && ticket === generation) {
      state.value = s
      if (disconnected.value) error.value = ''
      disconnected.value = false
    }
  } catch (e) {
    if (!disposed && ticket === generation) { error.value = message(e); disconnected.value = true }
  } finally { polling = false }
}
async function choose() {
  generation++; state.value = null; error.value = ''; busy.value = true
  try { state.value = await getJson<State>(path()); fields(state.value); disconnected.value = false }
  catch (e) { error.value = message(e); disconnected.value = true }
  finally { busy.value = false }
}
async function mutate(suffix: string, method: string, data: unknown) {
  generation++; busy.value = true; error.value = ''
  try { state.value = await requestJson<State>(path() + suffix, method, data); disconnected.value = false }
  catch (e) { error.value = message(e) }
  finally { busy.value = false }
}
async function create() {
  generation++; busy.value = true; error.value = ''
  try {
    const s = await requestJson<State>('/api/v1/simulation/devices', 'POST', {
      device_id: newId.value, species_id: speciesId.value, growth_stage: stage.value, symptom: symptom.value,
    })
    devices.value = [...devices.value, s.device_id]; selected.value = s.device_id; state.value = s
    fields(s); disconnected.value = false
  } catch (e) { error.value = message(e) }
  finally { busy.value = false }
}
function uuid() {
  // crypto.randomUUID is unavailable on plain HTTP LAN origins; getRandomValues is supported.
  const b = crypto.getRandomValues(new Uint8Array(16)); b[6] = (b[6]! & 15) | 64; b[8] = (b[8]! & 63) | 128
  const h = Array.from(b, v => v.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`
}
async function command(action: string) { await mutate('/commands', 'POST', { action, request_id: uuid() }) }
onMounted(async () => {
  busy.value = true
  try {
    [species.value, devices.value] = await Promise.all([listSpecies(), getJson<string[]>('/api/v1/simulation/devices')])
    if (devices.value.length) { selected.value = devices.value[0]!; await choose() }
  } catch (e) { error.value = message(e) }
  finally { busy.value = false }
  if (!disposed) timer = setInterval(refresh, 1000)
})
onUnmounted(() => { disposed = true; generation++; clearInterval(timer) })
</script>

<template>
  <section class="simulation">
    <div class="intro">
      <span class="tag">模擬裝置 · 尚未連接實體水泵</span>
      <h2>植物遠端控制台</h2>
      <p>伺服器持續模擬水分與澆水；關閉此頁不會停止自動模式。相同伺服器的其他瀏覽器可查看及操作同一裝置。</p>
      <p class="muted">門檻、吸水速度及時間上限均為展示參數，尚未依盆器或感測器校正。</p>
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="disconnected" role="alert" class="error">無法更新伺服器狀態；下方數值可能已過期，請恢復連線。</p>
    <div class="card">
      <label>選擇模擬裝置
        <select v-model="selected" :disabled="busy || !devices.length" @change="choose"><option value="" disabled>尚無裝置</option><option v-for="id in devices" :key="id">{{ id }}</option></select>
      </label>
      <details :open="!devices.length">
        <summary>新增模擬盆栽</summary>
        <label>裝置名稱（demo- 開頭）<input v-model="newId" :disabled="busy" maxlength="55" /></label>
        <p class="muted">採用下方選擇的植物與生長紀錄。</p>
        <button class="btn" :disabled="busy || !species.length" @click="create">建立模擬盆栽</button>
      </details>
    </div>
    <div class="card">
      <h3>植物與生長紀錄</h3>
      <div class="form-grid">
        <label>植物<select v-model="speciesId" :disabled="busy"><option v-for="p in species" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
        <label>生長階段（手動紀錄）<select v-model="stage" :disabled="busy"><option value="seedling">幼苗</option><option value="growing">成長中</option><option value="mature">成熟</option></select></label>
        <label>觀察症狀<select v-model="symptom" :disabled="busy"><option value="none">暫無異常</option><option value="yellow_leaves">葉片發黃</option><option value="wilting">萎蔫</option><option value="slow_growth">生長緩慢</option></select></label>
      </div>
      <button v-if="state" class="btn" :disabled="busy || disconnected" @click="mutate('/settings', 'PUT', { species_id: speciesId, growth_stage: stage, symptom })">儲存設定與紀錄</button>
      <p class="muted">變更設定後會停泵並關閉自動模式，確認後再開啟。</p>
    </div>
    <template v-if="state">
      <div class="card live" aria-live="polite">
        <h3>{{ state.species_name }} <small>{{ state.device_id }}</small></h3>
        <div class="metrics">
          <div><strong>{{ state.soil_moisture.toFixed(1) }}%</strong><span>模擬土壤水分</span></div>
          <div><strong :class="{ pumping: state.pump_running }">{{ state.pump_running ? '澆水中' : '已停止' }}</strong><span>模擬水泵</span></div>
          <div><strong>{{ state.water_level === 'ok' ? '充足' : '缺水' }}</strong><span>水箱</span></div>
        </div>
        <progress :value="state.soil_moisture" max="100" aria-label="土壤水分" />
        <p>啟動門檻：低於 {{ state.threshold }}% · 停止目標：{{ state.target }}% · 單次最多 {{ state.max_pump_seconds }} 秒</p>
        <p>{{ state.online ? '模擬裝置連線中' : '模擬裝置離線' }} · {{ state.auto ? '自動模式' : '手動模式' }} · {{ state.reason }}</p>
        <p v-if="state.cooldown_seconds > 0">等待水分滲透：{{ Math.ceil(state.cooldown_seconds) }} 秒</p>
        <small>最後資料：{{ new Date(state.last_seen * 1000).toLocaleString() }}</small>
        <div class="actions">
          <button class="btn primary" :disabled="busy || disconnected || (!state.auto && !!state.blocked_reason)" @click="command(state.auto ? 'auto_off' : 'auto_on')">{{ state.auto ? '關閉自動澆水' : '開啟自動澆水' }}</button>
          <button class="btn" :disabled="busy || disconnected || state.auto || state.pump_running || !!state.blocked_reason || state.soil_moisture >= state.target" @click="command('water')">手動澆水</button>
          <button class="btn stop" :disabled="busy" @click="command('stop')">停止並關閉自動模式</button>
        </div>
        <p v-if="state.blocked_reason" class="muted">啟動限制：{{ state.blocked_reason }}</p>
      </div>
      <div class="card">
        <h3>模擬情境</h3>
        <p class="muted">可將水分設為 25%，比較黃金葛與蘆薈的判斷差異。</p>
        <div class="form-grid">
          <label>土壤水分（%）<input v-model.number="moisture" type="number" min="0" max="100" :disabled="busy" /></label>
          <label>水箱<select v-model="waterLevel" :disabled="busy"><option value="ok">充足</option><option value="low">缺水</option></select></label>
          <label>連線<select v-model="online" :disabled="busy"><option :value="true">在線</option><option :value="false">離線</option></select></label>
        </div>
        <button class="btn" :disabled="busy || disconnected" @click="mutate('/scenario', 'PUT', { soil_moisture: moisture, water_level: waterLevel, online })">套用模擬情境</button>
      </div>
      <div class="card"><h3>生長與照護建議</h3><ul><li v-for="text in state.advice" :key="text">{{ text }}</li></ul></div>
      <div class="card"><h3>操作與澆水紀錄</h3><p class="muted">保存在伺服器，顯示最近 30 筆。所有澆水均為模擬。</p>
        <div class="table-wrap"><table><thead><tr><th>時間</th><th>事件</th><th>水分</th><th>澆水秒數</th></tr></thead><tbody>
          <tr v-for="e in state.events" :key="e.id"><td>{{ new Date(e.created_at).toLocaleTimeString() }}</td><td>{{ e.reason }}</td><td>{{ e.moisture.toFixed(1) }}%</td><td>{{ e.duration_seconds ?? '—' }}</td></tr>
        </tbody></table></div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.simulation { display:grid; gap:16px; }
.intro p, li { line-height:1.65; }
.tag { display:inline-block; background:#d9f2df; color:#214c32; border-radius:20px; padding:6px 12px; font-size:13px; }
.card { background:var(--surface, #fff); padding:18px; border:1px solid var(--border, #ddd); border-radius:14px; }
h2, h3 { margin:8px 0 14px; } small { font-size:12px; font-weight:normal; }
.form-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:14px; }
label { display:grid; gap:7px; margin-bottom:10px; } input, select { width:100%; padding:10px; border-radius:8px; border:1px solid #aaa; color:inherit; background:var(--surface, #fff); box-sizing:border-box; }
.metrics { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }
.metrics strong { display:block; font-size:clamp(20px,4vw,30px); margin-bottom:5px; }
.metrics span { font-size:13px; } progress { width:100%; height:18px; accent-color:#39965b; margin-top:16px; }
.pumping { color:#208b4c; } .actions { display:flex; flex-wrap:wrap; gap:10px; margin-top:16px; }
.stop { border:1px solid #bd4141; color:#bd4141; } .error { padding:12px; background:#ffe9e9; color:#912626; border-radius:8px; }
.table-wrap { overflow-x:auto; } table { border-collapse:collapse; width:100%; font-size:13px; } th,td { padding:10px 6px; text-align:left; border-bottom:1px solid #ddd; }
summary { cursor:pointer; padding:10px 0; } ul { padding-left:20px; } li + li { margin-top:8px; }
</style>
