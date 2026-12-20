<script setup lang="ts">
import { COMMAND_STATUS_TEXT } from '../api/device'
import type { DeviceCommand } from '../api/device'
import { formatTime } from '../logic/status'

defineProps<{ commands: DeviceCommand[] }>()

const ACTION_TEXT = { water: '澆水', stop: '停泵' } as const
function detail(c: DeviceCommand): string {
  const parts: string[] = []
  if (c.pump_seconds !== null) parts.push(`出水 ${c.pump_seconds.toFixed(1)} 秒`)
  if (c.reason) parts.push(c.reason)
  return parts.join('｜')
}
</script>

<template>
  <section class="log" aria-label="最近命令">
    <h2 class="title">最近命令</h2>
    <p v-if="!commands.length" class="muted small">尚未送出任何命令。</p>
    <ul v-else>
      <li v-for="c in commands" :key="c.command_id">
        <span class="action">{{ ACTION_TEXT[c.action] }}</span>
        <span class="state" :class="c.status">{{ COMMAND_STATUS_TEXT[c.status] }}</span>
        <span class="muted small">{{ formatTime(c.created_at) }}</span>
        <span v-if="detail(c)" class="muted small detail">{{ detail(c) }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.log { background: var(--surface-2); border-radius: 16px; padding: 14px 16px; display: grid; gap: 8px; }
.title { margin: 0; font-size: 0.95rem; }
ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
li { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
.action { font-weight: 700; }
.state { font-size: 0.8rem; padding: 1px 8px; border-radius: 999px; background: var(--muted); color: #fff; }
.state.done { background: var(--ok); }
.state.rejected, .state.expired { background: var(--danger); }
.state.queued, .state.delivered { background: #1e88c8; }
.detail { flex-basis: 100%; }
</style>
