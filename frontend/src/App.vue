<script setup lang="ts">
import { computed, ref } from 'vue'
import { ALERTS_BACKEND_READY } from './api/alerts'
import { PLANTS_BACKEND_READY } from './api/plants'
import AppHeader from './components/AppHeader.vue'
import PlantCatalog from './components/PlantCatalog.vue'
import SimulationPanel from './components/SimulationPanel.vue'
import ControlPanel from './components/ControlPanel.vue'
import HistoryModal from './components/HistoryModal.vue'
import NotificationPanel from './components/NotificationPanel.vue'
import PlantVisual from './components/PlantVisual.vue'
import CommandLog from './components/CommandLog.vue'
import DeviceSettings from './components/DeviceSettings.vue'
import SettingsModal from './components/SettingsModal.vue'
import SideMenu from './components/SideMenu.vue'
import StatusPanel from './components/StatusPanel.vue'
import ToastHost from './components/ToastHost.vue'
import { usePlantDashboard } from './composables/usePlantDashboard'
import { daysSince, growthStage } from './logic/status'
import type { DeviceConfigInput } from './api/device'
import type { PlantProfile, WateringSettings } from './types'

const d = usePlantDashboard()
const activeView = ref<'simulation' | 'monitor' | 'catalog'>('simulation')
const accessKey = ref('')
function saveAccessKey() {
  if (accessKey.value.trim()) sessionStorage.setItem('plant-access-token', accessKey.value.trim())
  else sessionStorage.removeItem('plant-access-token')
  location.reload()
}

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

async function onSaveDeviceConfig(config: DeviceConfigInput, profile: PlantProfile) {
  if (await d.saveDeviceConfig(config, profile)) settingsOpen.value = false
}

async function onSaveSettings(settings: WateringSettings, profile: PlantProfile) {
  if (await d.saveSettings(settings, profile)) settingsOpen.value = false
}
</script>

<template>
  <div class="app">
    <AppHeader
      :title="activeView === 'simulation' ? '植物遠端控制台' : title"
      :unread-count="d.unreadCount.value"
      @menu="menuOpen = true"
      @notifications="notificationsOpen = !notificationsOpen"
    />

    <main class="main">
      <details class="access-key">
        <summary>遠端連線金鑰</summary>
        <form @submit.prevent="saveAccessKey">
          <label>伺服器設定金鑰時，請在此輸入 <input v-model="accessKey" type="password" autocomplete="off" aria-label="遠端存取金鑰" /></label>
          <button class="btn small" type="submit">套用並重新連線</button>
          <p class="muted">金鑰僅保留於此瀏覽器分頁。留白套用可清除。</p>
        </form>
      </details>
      <nav class="view-tabs" aria-label="主要頁面">
        <button class="btn" :class="{ primary: activeView === 'simulation' }" :aria-pressed="activeView === 'simulation'" @click="activeView = 'simulation'">模擬控制台</button>
        <button class="btn" :class="{ primary: activeView === 'monitor' }" :aria-pressed="activeView === 'monitor'" @click="activeView = 'monitor'">即時監控</button>
        <button class="btn" :class="{ primary: activeView === 'catalog' }" :aria-pressed="activeView === 'catalog'" @click="activeView = 'catalog'">植物圖鑑與建議</button>
      </nav>
      <SimulationPanel v-if="activeView === 'simulation'" />
      <PlantCatalog v-else-if="activeView === 'catalog'" :device-id="d.selectedId.value" />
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
            :backend-ready="d.isReal.value"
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
          :target-moisture="d.isReal.value ? null : (d.settings.value?.target_moisture ?? null)"
          :backend-online="d.isReal.value && d.deviceStatus.value ? d.deviceStatus.value.online : null"
          :forecast="d.isReal.value ? d.forecast.value : null"
        />
        <CommandLog v-if="d.isReal.value" :commands="d.commands.value" />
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

    <DeviceSettings
      v-if="d.isReal.value"
      :open="settingsOpen"
      :config="d.deviceConfig.value"
      :profile="d.profile.value"
      @close="settingsOpen = false"
      @save="onSaveDeviceConfig"
    />
    <SettingsModal
      v-else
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
