<script setup lang="ts">
import { computed } from 'vue'
import type { GrowthStage } from '../logic/status'
import type { Connectivity } from '../types'

const props = defineProps<{
  stage: GrowthStage
  days: number | null
  species: string
  moisture: number | null
  threshold: number
  pumpRunning: boolean
  connectivity: Connectivity
}>()

// 依天數改變圖樣：幼苗 / 成長 / 成熟
const leafCount = computed(() => ({ seedling: 2, growing: 4, mature: 6 })[props.stage])
const stemHeight = computed(() => ({ seedling: 40, growing: 80, mature: 115 })[props.stage])
const thirsty = computed(() => props.moisture !== null && props.moisture < props.threshold)
const stageLabel = computed(() => ({ seedling: '幼苗期', growing: '成長期', mature: '成熟期' })[props.stage])

const leaves = computed(() =>
  Array.from({ length: leafCount.value }, (_, i) => {
    const side = i % 2 === 0 ? -1 : 1
    const y = 190 - 22 - (i * (stemHeight.value - 20)) / Math.max(leafCount.value - 1, 1)
    return { side, y, size: 1 - i * 0.06 }
  }),
)
</script>

<template>
  <figure class="plant-visual" :class="{ offline: connectivity === 'offline', thirsty }">
    <svg viewBox="0 0 200 260" role="img" :aria-label="`植物插圖：${stageLabel}${thirsty ? '，土壤偏乾' : ''}`">
      <!-- 水滴：裝置回報水泵運轉時顯示 -->
      <g v-if="pumpRunning" class="drops">
        <path v-for="x in [80, 100, 120]" :key="x" :d="`M${x} 20 q-6 10 0 14 q6 -4 0 -14Z`" :style="{ animationDelay: `${(x - 80) * 15}ms` }" />
      </g>

      <g class="plant" :class="{ droop: thirsty }">
        <path class="stem" :d="`M100 190 C 96 ${190 - stemHeight / 2}, 104 ${190 - stemHeight / 2}, 100 ${190 - stemHeight}`" />
        <g v-for="(leaf, i) in leaves" :key="i" :transform="`translate(100 ${leaf.y}) scale(${leaf.side * leaf.size} ${leaf.size})`">
          <path class="leaf" d="M0 0 C 14 -18, 40 -16, 46 -4 C 34 6, 12 8, 0 0Z" />
        </g>
        <circle v-if="stage === 'mature'" class="flower" cx="100" :cy="190 - stemHeight - 6" r="9" />
      </g>

      <path class="pot" d="M60 190 h80 l-10 56 h-60 Z" />
      <rect class="pot-rim" x="54" y="184" width="92" height="12" rx="3" />
    </svg>
    <figcaption>
      <span>{{ species }}</span>
      <span class="muted small">{{ stageLabel }}{{ days !== null ? `｜第 ${days} 天` : '' }}</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.plant-visual {
  margin: 0;
  height: 100%;
  min-height: 260px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 16px;
  border-radius: 16px;
  background: linear-gradient(180deg, var(--plant-bg-top), var(--plant-bg-bottom));
}
svg { width: 100%; max-width: 220px; height: auto; }
figcaption { display: flex; flex-direction: column; align-items: center; }
.stem { fill: none; stroke: #3f8f3a; stroke-width: 5; stroke-linecap: round; }
.leaf { fill: #5cb85c; stroke: #2f7a2b; stroke-width: 1.5; }
.flower { fill: #f4a3c0; stroke: #d0658c; stroke-width: 2; }
.pot { fill: #b5653a; }
.pot-rim { fill: #9a5230; }
.plant { transform-origin: 100px 190px; transition: transform 0.6s ease; }
.plant.droop { transform: rotate(-6deg) scaleY(0.94); }
.thirsty .leaf { fill: #b5c75a; }
.offline svg { filter: grayscale(1) opacity(0.6); }
.drops path { fill: #4aa3df; animation: drip 1s ease-in infinite; }
@keyframes drip {
  from { transform: translateY(0); opacity: 1; }
  to { transform: translateY(140px); opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .drops path { animation: none; }
}
</style>
