<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { listSpecies } from '../api/catalog'
import type { Species } from '../api/catalog'
import { DEVICE_LIMITS, configToInput, validateDeviceConfig } from '../api/device'
import type { DeviceConfig, DeviceConfigInput } from '../api/device'
import type { PlantProfile } from '../types'

const props = defineProps<{ open: boolean; config: DeviceConfig | null; profile: PlantProfile | null }>()
const emit = defineEmits<{ close: []; save: [config: DeviceConfigInput, profile: PlantProfile] }>()

const draft = ref<DeviceConfigInput | null>(null)
const draftProfile = ref<PlantProfile | null>(null)
const customThreshold = ref(false)
const species = ref<Species[]>([])
const speciesError = ref('')

watch(
  () => props.open,
  async (open) => {
    if (!open || !props.config || !props.profile) return
    draft.value = configToInput(props.config)
    draftProfile.value = { ...props.profile }
    customThreshold.value = props.config.dry_pct !== null
    if (draft.value.dry_pct === null) draft.value.dry_pct = props.config.effective_dry_pct
    if (!species.value.length) {
      try { species.value = await listSpecies() } catch (e) { speciesError.value = e instanceof Error ? e.message : String(e) }
    }
  },
  { immediate: true },
)

const payload = computed<DeviceConfigInput | null>(() =>
  draft.value ? { ...draft.value, dry_pct: customThreshold.value ? draft.value.dry_pct : null } : null,
)
const errors = computed(() => (payload.value ? validateDeviceConfig(payload.value) : []))

function onSpecies() {
  const found = species.value.find((s) => s.id === draft.value?.species_id)
  if (found && draftProfile.value) draftProfile.value.species = found.name
}

function submit() {
  if (!payload.value || !draftProfile.value || errors.value.length) return
  emit('save', payload.value, { ...draftProfile.value })
}
</script>

<template>
  <div v-if="open && draft && draftProfile" class="modal-backdrop" @click.self="emit('close')">
    <form class="modal" role="dialog" aria-modal="true" aria-labelledby="device-settings-title" @submit.prevent="submit">
      <header class="modal-head">
        <h2 id="device-settings-title">裝置設定（實體水泵）</h2>
        <button type="button" class="icon-btn" aria-label="關閉" @click="emit('close')">✕</button>
      </header>
      <p class="muted tiny">設定存在後端，裝置約 5 秒內套用。出水秒數與冷卻另有韌體硬上限（最長 5 秒、冷卻至少 30 秒），後端傳多大都不會超過。</p>

      <fieldset>
        <legend>植物</legend>
        <label>名稱 <input v-model.trim="draftProfile.name" maxlength="30" required /></label>
        <label>
          物種
          <select v-model="draft.species_id" @change="onSpecies">
            <option :value="null">未選擇（使用預設門檻）</option>
            <option v-for="s in species" :key="s.id" :value="s.id">{{ s.name }}（{{ s.scientific_name }}）</option>
          </select>
        </label>
        <p v-if="speciesError" class="muted small">無法載入圖鑑：{{ speciesError }}</p>
        <label>種植日期 <input v-model="draftProfile.planted_at" type="date" /></label>
      </fieldset>

      <fieldset>
        <legend>澆水規則</legend>
        <label class="check">
          <input v-model="customThreshold" type="checkbox" /> 自訂啟動門檻
        </label>
        <p v-if="!customThreshold" class="muted small">
          使用物種示範門檻（目前 {{ config?.effective_dry_pct }}%）。這是示範值，尚未用實際土壤校正；儲存後由後端依所選物種決定。
        </p>
        <label v-else>
          啟動門檻（低於即視為偏乾）
          <span class="input-unit">
            <input v-model.number="draft.dry_pct" type="number" :min="DEVICE_LIMITS.dry_pct.min" :max="DEVICE_LIMITS.dry_pct.max" step="1" required />
            <span class="muted small">%</span>
          </span>
        </label>
        <label>
          連續偏乾幾次才澆水（每 10 秒取樣一次）
          <input v-model.number="draft.dry_samples" type="number" :min="DEVICE_LIMITS.dry_samples.min" :max="DEVICE_LIMITS.dry_samples.max" step="1" required />
        </label>
        <label>
          單次出水秒數
          <span class="input-unit">
            <input v-model.number="draft.pump_seconds" type="number" :min="DEVICE_LIMITS.pump_seconds.min" :max="DEVICE_LIMITS.pump_seconds.max" step="1" required />
            <span class="muted small">秒（1–5）</span>
          </span>
        </label>
        <label>
          冷卻秒數
          <span class="input-unit">
            <input v-model.number="draft.cooldown_seconds" type="number" :min="DEVICE_LIMITS.cooldown_seconds.min" :max="DEVICE_LIMITS.cooldown_seconds.max" step="10" required />
            <span class="muted small">秒（30–600）</span>
          </span>
        </label>
        <label class="check"><input v-model="draft.auto_enabled" type="checkbox" /> 啟用自動澆水</label>
      </fieldset>

      <details>
        <summary>感測器校正（進階）</summary>
        <p class="muted small">有真實土壤後，把探針放在乾土與濕土中，從序列埠監控視窗讀取 raw 值填入。</p>
        <label>乾土 raw 值 <input v-model.number="draft.raw_dry" type="number" min="0" max="1023" step="1" required /></label>
        <label>濕土 raw 值 <input v-model.number="draft.raw_wet" type="number" min="0" max="1023" step="1" required /></label>
      </details>

      <ul v-if="errors.length" class="errors">
        <li v-for="e in errors" :key="e">{{ e }}</li>
      </ul>

      <footer class="modal-foot">
        <button type="button" class="btn" @click="emit('close')">取消</button>
        <button type="submit" class="btn primary" :disabled="errors.length > 0">儲存並送到裝置</button>
      </footer>
    </form>
  </div>
</template>

<style scoped>
fieldset { border: 1px solid var(--border); border-radius: 10px; display: grid; gap: 10px; padding: 12px; margin: 0 0 12px; }
legend { padding: 0 6px; font-weight: 600; }
label { display: grid; gap: 4px; font-size: 0.9rem; }
label.check { display: inline-flex; gap: 8px; align-items: center; }
details { margin: 0 0 12px; display: grid; gap: 8px; }
.input-unit { display: flex; align-items: center; gap: 6px; }
.input-unit input { flex: 1; }
.errors { color: var(--danger); font-size: 0.85rem; margin: 0 0 8px; padding-left: 18px; }
.tiny { font-size: 0.72rem; margin: 0 0 8px; }
</style>
