<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { SETTINGS_LIMITS, describeFormula, validateSettings } from '../api/plants'
import type { PlantProfile, WateringSettings } from '../types'

const props = defineProps<{
  open: boolean
  settings: WateringSettings | null
  profile: PlantProfile | null
  backendReady: boolean
}>()
const emit = defineEmits<{ close: []; save: [settings: WateringSettings, profile: PlantProfile] }>()

const draft = ref<WateringSettings | null>(null)
const draftProfile = ref<PlantProfile | null>(null)

watch(
  () => props.open,
  (open) => {
    if (open && props.settings && props.profile) {
      draft.value = { ...props.settings }
      draftProfile.value = { ...props.profile }
    }
  },
  { immediate: true },
)

const errors = computed(() => (draft.value ? validateSettings(draft.value) : []))

type NumericKey = keyof typeof SETTINGS_LIMITS
const fields: { key: NumericKey; label: string; unit: string; weightedOnly?: boolean }[] = [
  { key: 'target_moisture', label: '目標濕度', unit: '%' },
  { key: 'threshold_moisture', label: '啟動門檻（低於即澆水）', unit: '%' },
  { key: 'weight_moisture', label: '權重：濕度差', unit: '', weightedOnly: true },
  { key: 'weight_trend', label: '權重：下降趨勢', unit: '', weightedOnly: true },
  { key: 'max_seconds_per_run', label: '單次出水秒數上限', unit: '秒' },
  { key: 'cooldown_seconds', label: '冷卻秒數', unit: '秒' },
]

function submit() {
  if (!draft.value || !draftProfile.value || errors.value.length) return
  emit('save', { ...draft.value }, { ...draftProfile.value })
}
</script>

<template>
  <div v-if="open && draft && draftProfile" class="modal-backdrop" @click.self="emit('close')">
    <form class="modal" role="dialog" aria-modal="true" aria-labelledby="settings-title" @submit.prevent="submit">
      <header class="modal-head">
        <h2 id="settings-title">澆水公式參數／門檻設定</h2>
        <button type="button" class="icon-btn" aria-label="關閉" @click="emit('close')">✕</button>
      </header>
      <p v-if="!backendReady" class="muted tiny">🚧 後端尚無設定 API，目前只存在此瀏覽器</p>

      <fieldset>
        <legend>植物資料</legend>
        <label>名稱 <input v-model.trim="draftProfile.name" maxlength="30" required /></label>
        <label>品種 <input v-model.trim="draftProfile.species" maxlength="30" /></label>
        <label>種植日期 <input v-model="draftProfile.planted_at" type="date" /></label>
      </fieldset>

      <fieldset>
        <legend>澆水公式</legend>
        <label class="radio"><input v-model="draft.formula" type="radio" value="threshold" /> 門檻式</label>
        <label class="radio"><input v-model="draft.formula" type="radio" value="weighted" /> 加權式</label>
        <p class="muted small formula">{{ describeFormula(draft) }}</p>

        <template v-for="f in fields" :key="f.key">
          <label v-if="!f.weightedOnly || draft!.formula === 'weighted'">
            {{ f.label }}
            <span class="input-unit">
              <input
                v-model.number="draft![f.key]"
                type="number"
                :min="SETTINGS_LIMITS[f.key].min"
                :max="SETTINGS_LIMITS[f.key].max"
                :step="SETTINGS_LIMITS[f.key].step"
                required
              />
              <span class="muted small">{{ f.unit }}</span>
            </span>
          </label>
        </template>
      </fieldset>

      <ul v-if="errors.length" class="errors">
        <li v-for="e in errors" :key="e">{{ e }}</li>
      </ul>

      <footer class="modal-foot">
        <button type="button" class="btn" @click="emit('close')">取消</button>
        <button type="submit" class="btn primary" :disabled="errors.length > 0">儲存並套用</button>
      </footer>
    </form>
  </div>
</template>

<style scoped>
fieldset { border: 1px solid var(--border); border-radius: 10px; display: grid; gap: 10px; padding: 12px; margin: 0 0 12px; }
legend { padding: 0 6px; font-weight: 600; }
label { display: grid; gap: 4px; font-size: 0.9rem; }
label.radio { display: inline-flex; gap: 6px; align-items: center; }
.input-unit { display: flex; align-items: center; gap: 6px; }
.input-unit input { flex: 1; }
.formula { margin: 0; }
.errors { color: var(--danger); font-size: 0.85rem; margin: 0 0 8px; padding-left: 18px; }
.tiny { font-size: 0.72rem; margin: 0 0 8px; }
</style>
