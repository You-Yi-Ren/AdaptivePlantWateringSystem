<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { getAdvice, getCultivation, listSpecies, saveCultivation } from '../api/catalog'
import type { Advice, Cultivation, Species } from '../api/catalog'
import { ApiError } from '../api/http'

const props = defineProps<{ deviceId: string | null }>()
const plants = ref<Species[]>([])
const selected = ref('pothos')
const query = ref('')
const filter = ref('all')
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const saved = ref<Cultivation | null>(null)
const name = ref('')
const diameter = ref('')
const drainage = ref(true)
const temperature = ref('')
const light = ref('')
const substrate = ref('unknown')
const currentWeight = ref('')
const referenceWeight = ref('')
const result = ref<Advice | null>(null)
const resultPanel = ref<HTMLElement | null>(null)
const mode = ref('圖鑑條件試算')
const plant = computed(() => plants.value.find(p => p.id === selected.value))
const filtered = computed(() => plants.value.filter(p =>
  (filter.value === 'all' || p.watering_need === filter.value) &&
  [p.name, p.scientific_name, ...p.aliases].join(' ').toLowerCase().includes(query.value.trim().toLowerCase())))
const labels: Record<string, string> = {
  check_substrate: '先檢查介質與資料', wait: '暫時不需補水', consider_watering: '可考慮人工補水',
  fix_drainage: '先改善排水', refill_tank: '先補充水箱', pump_running: '確認水泵運轉狀態',
}
const fields: Record<string, string> = { temperature_c: '溫度', light: '光照', substrate_state: '介質乾濕',
  current_pot_weight_g: '目前盆重', drained_reference_weight_g: '瀝乾參考盆重', recent_reading: '近期裝置量測' }
let generation = 0
watch(() => props.deviceId, async id => {
  const token = ++generation
  saved.value = null; result.value = null; notice.value = ''; error.value = ''
  name.value = ''; diameter.value = ''; drainage.value = true
  if (!id) return
  try {
    const profile = await getCultivation(id)
    if (token !== generation) return
    saved.value = profile; selected.value = profile.species_id; name.value = profile.name
    diameter.value = profile.pot_diameter_cm?.toString() ?? ''; drainage.value = profile.has_drainage
  } catch (e) {
    if (token === generation && !(e instanceof ApiError && e.status === 404)) error.value = String(e)
  }
}, { immediate: true })
watch([selected, temperature, light, substrate, currentWeight, referenceWeight, drainage], () => { result.value = null })
async function load() {
  loading.value = true; error.value = ''
  try { plants.value = await listSpecies() } catch (e) { error.value = String(e) }
  finally { loading.value = false }
}
onMounted(load)
const numberOrNull = (s: string | number) => String(s).trim() === '' ? null : Number(s)
async function save() {
  if (!props.deviceId || !plant.value) return
  const id = props.deviceId; const token = generation
  busy.value = true; error.value = ''; notice.value = ''
  try {
    const p = await saveCultivation(id, { species_id: selected.value, name: name.value.trim() || plant.value.name,
      pot_diameter_cm: numberOrNull(diameter.value), has_drainage: drainage.value,
      planted_at: saved.value?.planted_at ?? null })
    if (token === generation) { saved.value = p; notice.value = '已保存至後端，重新開啟仍會保留。' }
  } catch (e) { if (token === generation) error.value = String(e) }
  finally { busy.value = false }
}
async function calculate(useDevice = false) {
  if (!plant.value) return
  const token = generation; const speciesId = selected.value
  busy.value = true; error.value = ''; result.value = null
  try {
    const response = await getAdvice(speciesId, {
      temperature_c: numberOrNull(temperature.value), light: light.value || null,
      substrate_state: substrate.value, has_drainage: drainage.value,
      current_pot_weight_g: numberOrNull(currentWeight.value), drained_reference_weight_g: numberOrNull(referenceWeight.value),
    }, useDevice ? props.deviceId ?? undefined : undefined)
    if (token === generation && speciesId === selected.value) {
      result.value = response; mode.value = useDevice ? '已保存植物＋裝置量測' : '圖鑑條件試算'
      await nextTick()
      resultPanel.value?.scrollIntoView({ block: 'start', behavior: 'smooth' })
    }
  } catch (e) { if (token === generation) error.value = String(e) }
  finally { busy.value = false }
}
function example() {
  temperature.value = '26'; light.value = 'bright_indirect'; substrate.value = 'top_dry'
  currentWeight.value = '800'; referenceWeight.value = '950'; drainage.value = true
  notice.value = '已填入測試範例，非目前感測數值或預設澆水量。請按「試算照護建議」。'
}
</script>

<template>
  <section class="catalog">
    <header><h2>植物圖鑑與照護試算</h2><p class="muted">先選植物，再比較不同條件下的建議。無硬體也能試算，不會啟動水泵。</p></header>
    <p v-if="error" role="alert" class="error">{{ error }} <button class="btn small" @click="load">重新載入圖鑑</button></p>
    <p v-if="loading" role="status">圖鑑載入中…</p>
    <div class="filters">
      <label>搜尋植物<input v-model="query" placeholder="中文名、學名或別名"></label>
      <label>澆水需求<select v-model="filter"><option value="all">全部</option><option value="low">低需水</option><option value="moderate">中需水</option></select></label>
    </div>
    <div class="cards">
      <button v-for="p in filtered" :key="p.id" class="plant-card" :class="{ selected: selected === p.id }"
        :aria-pressed="selected === p.id" :disabled="busy" @click="selected = p.id">
        <strong>{{ p.name }}</strong><small>{{ p.scientific_name }}</small>
        <span>{{ p.temperature_c[0] }}–{{ p.temperature_c[1] }}°C · {{ p.watering_need === 'low' ? '低需水' : '中需水' }}</span>
      </button>
    </div>
    <p v-if="!loading && !filtered.length" class="muted">沒有符合條件的植物。</p>
    <template v-if="plant">
      <article class="panel">
        <h3>{{ plant.name }}的栽培參考</h3>
        <dl><dt>溫度</dt><dd>{{ plant.temperature_c.join('–') }}°C。{{ plant.temperature_note }}</dd>
          <dt>光照</dt><dd>{{ plant.light_note }}</dd><dt>澆水</dt><dd>{{ plant.watering_note }}</dd>
          <dt>介質</dt><dd>{{ plant.growing_medium }}</dd></dl>
        <details><summary>照護提示與資料來源</summary><ul><li v-for="tip in plant.tips" :key="tip">{{ tip }}</li></ul>
          <a v-for="(url, i) in plant.source_urls" :key="url" :href="url" target="_blank" rel="noopener noreferrer">RHS 參考 {{ i + 1 }} </a>
          <p class="muted">查閱日期 {{ plant.reviewed_on }}。實際需求依品種與栽培環境調整。</p></details>
      </article>
      <form class="panel" @submit.prevent="calculate(false)">
        <h3>測試條件</h3><p class="muted">以下皆為手動輸入。盆徑可留白，尺寸確定後再設定。</p>
        <fieldset :disabled="busy"><div class="inputs">
          <label>溫度（°C，可留白）<input v-model="temperature" type="number" min="-20" max="60" step="any"></label>
          <label>光照<select v-model="light"><option value="">未知</option><option value="low">低光</option><option value="bright_indirect">明亮散射光</option><option value="direct_sun">直射日光</option></select></label>
          <label>介質狀態<select v-model="substrate"><option value="unknown">尚未檢查</option><option value="wet">仍濕潤</option><option value="top_dry">只有表層乾燥</option><option value="dry">介質已乾透</option></select></label>
          <label>排水孔<select v-model="drainage"><option :value="true">有排水孔</option><option :value="false">沒有排水孔</option></select></label>
          <label>目前盆重（g，可留白）<input v-model="currentWeight" type="number" min="0.1" max="100000" step="any"></label>
          <label>澆透瀝乾參考盆重（g）<input v-model="referenceWeight" type="number" min="0.1" max="100000" step="any"></label>
        </div><p class="muted">盆重須成對填寫，使用同一盆器與介質。未校正時不提供毫升數。</p>
        <div class="actions"><button type="button" class="btn" @click="example">填入測試範例</button><button class="btn primary" type="submit">{{ busy ? '處理中…' : '試算照護建議' }}</button></div>
        </fieldset>
      </form>
      <section class="panel">
        <h3>套用到裝置</h3><p>目前裝置：{{ deviceId ?? '尚無裝置，可先使用上方試算' }}</p>
        <p class="muted">此處儲存圖鑑栽培資料；不會改動原本的澆水模式與控制參數。</p>
        <form @submit.prevent="save"><fieldset :disabled="busy || !deviceId"><div class="inputs">
          <label>植物名稱<input v-model="name" maxlength="80" :placeholder="plant.name"></label>
          <label>盆口直徑（cm，可留白）<input v-model="diameter" type="number" min="0.1" max="200" step="any"></label>
        </div><div class="actions"><button class="btn" type="submit">保存目前植物與盆器設定</button></div></fieldset></form>
        <p v-if="saved" class="muted">後端已保存：{{ plants.find(p => p.id === saved?.species_id)?.name ?? saved.species_id }}（{{ saved.name }}）</p>
        <button class="btn" :disabled="busy || !deviceId || saved?.species_id !== selected" @click="calculate(true)">結合裝置資料取得建議</button>
        <p class="muted">請先保存目前植物。裝置建議會額外檢查量測時效、水位與泵浦狀態。</p>
      </section>
      <p v-if="notice" role="status" class="notice">{{ notice }}</p>
      <section v-if="result" ref="resultPanel" class="result panel" aria-live="polite">
        <p class="muted">{{ plant.name }} · {{ mode }}</p><h3>{{ labels[result.action] ?? result.action }}</h3>
        <p class="amount">{{ result.estimated_water_ml === null ? '暫不提供補水量' : `估算補水量 ${result.estimated_water_ml} mL` }}</p>
        <ul><li v-for="message in result.messages" :key="message">{{ message }}</li></ul>
        <p v-if="result.missing_inputs.length">尚缺：{{ result.missing_inputs.map(f => fields[f] ?? f).join('、') }}</p>
        <details><summary>估算依據與適用限制</summary><p>{{ result.estimate_basis }}</p></details>
        <p class="muted">僅供人工參考，不會發出澆水命令。</p>
      </section>
    </template>
  </section>
</template>

<style scoped>
.catalog { display:grid; gap:16px; } p { margin:8px 0; } h3 { margin:0 0 12px; }
.panel { background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:20px; }
.filters,.inputs { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; }
.plant-card { display:grid; gap:6px; text-align:left; padding:16px; background:var(--surface); color:var(--text); border:1px solid var(--border); border-radius:12px; cursor:pointer; font:inherit; }
.plant-card small { color:var(--muted); } .plant-card.selected { border:2px solid var(--accent); background:var(--accent-bg); padding:15px; }
label { display:grid; gap:6px; font-size:.9rem; } input,select { box-sizing:border-box; width:100%; min-width:0; }
select { padding:10px; border:1px solid var(--border); border-radius:8px; background:var(--surface-2); color:inherit; font:inherit; }
fieldset { border:0; padding:0; margin:0; min-width:0; } .actions { display:flex; flex-wrap:wrap; gap:10px; margin-top:14px; }
dl { display:grid; grid-template-columns:50px 1fr; gap:10px; } dd { margin:0; } dt { color:var(--muted); }
.result { border-color:var(--accent); } .amount { font-size:1.5rem; font-weight:700; } li { margin:8px 0; }
.notice { padding:12px; background:var(--accent-bg); border-radius:8px; } .error { color:var(--warn); } a { color:var(--accent); } summary { cursor:pointer; }
@media(max-width:520px) { .filters,.inputs { grid-template-columns:1fr; } .panel { padding:14px; } }
</style>
