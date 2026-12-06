<script setup lang="ts">
import { computed, ref } from 'vue'
import { ALERTS_BACKEND_READY } from './api/alerts'
import { CONTROL_BACKEND_READY } from './api/control'
import { PLANTS_BACKEND_READY } from './api/plants'
import AppHeader from './components/AppHeader.vue'
import PlantCatalog from './components/PlantCatalog.vue'
import ControlPanel from './components/ControlPanel.vue'
import HistoryModal from './components/HistoryModal.vue'
import NotificationPanel from './components/NotificationPanel.vue'
import PlantVisual from './components/PlantVisual.vue'
import SettingsModal from './components/SettingsModal.vue'
import SideMenu from './components/SideMenu.vue'
import StatusPanel from './components/StatusPanel.vue'
import ToastHost from './components/ToastHost.vue'
import { usePlantDashboard } from './composables/usePlantDashboard'
import { daysSince, growthStage } from './logic/status'
import type { PlantProfile, WateringSettings } from './types'

const d = usePlantDashboard()
const activeView = ref<'monitor' | 'catalog'>('monitor')

const menuOpen = ref(false)
const notificationsOpen = ref(false)
const settingsOpen = ref(false)
const historyOpen = ref(false)

const title = computed(() => (d.selectedId.value ? d.plantName(d.selectedId.value) : '尚未選擇植物'))

async function onSelect(deviceId: string) {
  menuOpen.value = false
  await d.selectPlant(deviceId)
}

function openSettings() {
  menuOpen.value = false
  settingsOpen.value = true
}

function openHistory() {
  menuOpen.value = false
  historyOpen.value = true
}

async function onSaveSettings(settings: WateringSettings, profile: PlantProfile) {
  if (await d.saveSettings(settings, profile)) settingsOpen.value = false
}
</script>

<template>
  <div class="app">
    <AppHeader
      :title="title"
      :unread-count="d.unreadCount.value"
      @menu="menuOpen = true"
      @notifications="notificationsOpen = !notificationsOpen"
    />

    <main class="main">
      <nav class="view-tabs" aria-label="主要頁面">
        <button class="btn" :class="{ primary: activeView === 'monitor' }" :aria-pressed="activeView === 'monitor'" @click="activeView = 'monitor'">即時監控</button>
        <button class="btn" :class="{ primary: activeView === 'catalog' }" :aria-pressed="activeView === 'catalog'" @click="activeView = 'catalog'">植物圖鑑與建議</button>
      </nav>
      <PlantCatalog v-if="activeView === 'catalog'" :device-id="d.selectedId.value" />
      <template v-else>
      <p v-if="d.backendError.value" class="banner error">
        後端連線失敗：{{ d.backendError.value }}
        <button type="button" class="btn small" @click="d.refresh()">重試</button>
      </p>
      <p v-else-if="d.loading.value" class="muted center">載入中…</p>
      <p v-else-if="!d.devices.value.length" class="banner">
        尚無裝置資料。請先啟動後端並執行 <code>backend/simulate_device.py</code>。
      </p>

      <template v-if="d.selectedId.value && d.profile.value">
        <div class="top-grid">
          <PlantVisual
            :stage="growthStage(d.profile.value?.planted_at ?? '')"
            :days="daysSince(d.profile.value?.planted_at ?? '')"
            :species="d.profile.value?.species ?? ''"
            :moisture="d.latest.value?.soil_moisture ?? null"
            :threshold="d.settings.value?.threshold_moisture ?? 30"
            :pump-running="d.pumpRunning.value"
            :connectivity="d.connectivity.value"
          />
          <ControlPanel
            :mode="d.control.value?.mode ?? 'manual'"
            :pump-running="d.pumpRunning.value"
            :locks="d.locks.value"
            :backend-ready="CONTROL_BACKEND_READY"
            @toggle-mode="d.toggleMode()"
            @toggle-water="d.toggleWatering()"
            @emergency="d.triggerEmergencyStop()"
          />
        </div>

        <StatusPanel
          :connectivity="d.connectivity.value"
          :last-seen="d.lastSeen(d.selectedId.value ?? '')"
          :reading="d.latest.value"
          :sensor-fault="d.sensorFault.value"
          :target-moisture="d.settings.value?.target_moisture ?? null"
        />
      </template>
      </template>
    </main>

    <SideMenu
      :open="menuOpen"
      :devices="d.devices.value"
      :selected-id="d.selectedId.value"
      :plant-name="d.plantName"
      :last-seen="d.lastSeen"
      @close="menuOpen = false"
      @select="onSelect"
      @settings="openSettings"
      @history="openHistory"
    />

    <NotificationPanel
      :open="notificationsOpen"
      :alerts="d.alerts.value"
      :backend-ready="ALERTS_BACKEND_READY"
      @close="notificationsOpen = false"
      @read="d.readAlert"
      @read-all="d.readAllAlerts()"
      @clear-read="d.clearReadAlerts()"
    />

    <SettingsModal
      :open="settingsOpen"
      :settings="d.settings.value"
      :profile="d.profile.value"
      :backend-ready="PLANTS_BACKEND_READY"
      @close="settingsOpen = false"
      @save="onSaveSettings"
    />

    <HistoryModal
      :open="historyOpen"
      :device-id="d.selectedId.value"
      :plant-name="title"
      @close="historyOpen = false"
    />

    <ToastHost />
  </div>
</template>

<style scoped>
.app { min-height: 100vh; display: flex; flex-direction: column; }
.main {
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
  padding: 16px;
  display: grid;
  gap: 16px;
  box-sizing: border-box;
}
.top-grid { display: grid; grid-template-columns: 1fr 150px; gap: 12px; }
.view-tabs { display:flex; gap:10px; flex-wrap:wrap; }
@media (max-width: 420px) {
  .top-grid { grid-template-columns: 1fr 120px; }
}
.banner { margin: 0; padding: 12px 14px; border-radius: 10px; background: var(--surface-2); display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.banner.error { border: 1px solid var(--danger); }
.center { text-align: center; }
</style>
