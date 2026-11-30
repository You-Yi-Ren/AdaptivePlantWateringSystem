import { computed, onMounted, onUnmounted, ref } from 'vue'
import { POLL_INTERVAL_MS } from '../config'
import * as alertsApi from '../api/alerts'
import * as controlApi from '../api/control'
import { NotImplementedYetError } from '../api/http'
import * as plantsApi from '../api/plants'
import * as readingsApi from '../api/readings'
import {
  activeAlertKinds,
  computeLocks,
  getConnectivity,
  isSensorFault,
} from '../logic/status'
import type {
  ControlState,
  DeviceSummary,
  PlantAlert,
  PlantProfile,
  Reading,
  WateringSettings,
} from '../types'
import { useToast } from './useToast'

const SELECTED_KEY = 'apws:selected-device'

/** 主畫面的狀態與動作；元件只負責顯示。 */
export function usePlantDashboard() {
  const toast = useToast()

  const devices = ref<DeviceSummary[]>([])
  const profiles = ref<Record<string, PlantProfile>>({})
  const latestByDevice = ref<Record<string, Reading | null>>({})
  const selectedId = ref<string | null>(null)
  const settings = ref<WateringSettings | null>(null)
  const control = ref<ControlState | null>(null)
  const alerts = ref<PlantAlert[]>([])
  const backendError = ref<string | null>(null)
  const loading = ref(true)
  const now = ref(Date.now())

  const selectedDevice = computed(() => devices.value.find((d) => d.device_id === selectedId.value) ?? null)
  const profile = computed(() =>
    selectedId.value ? profiles.value[selectedId.value] ?? plantsApi.defaultProfile(selectedId.value) : null,
  )
  const latest = computed(() => (selectedId.value ? latestByDevice.value[selectedId.value] ?? null : null))

  function lastSeen(deviceId: string): string | null {
    const summary = devices.value.find((d) => d.device_id === deviceId)?.last_received_at
    const reading = latestByDevice.value[deviceId]?.received_at
    if (!summary) return reading ?? null
    if (!reading) return summary
    return new Date(summary) > new Date(reading) ? summary : reading
  }

  const connectivity = computed(() =>
    selectedId.value ? getConnectivity(lastSeen(selectedId.value), now.value) : 'unknown',
  )
  const sensorFault = computed(() => isSensorFault(latest.value))
  const waterLow = computed(() => latest.value?.water_level === 'low')
  const pumpRunning = computed(() => latest.value?.pump_running ?? false)

  const locks = computed(() =>
    computeLocks({
      connectivity: connectivity.value,
      mode: control.value?.mode ?? 'manual',
      waterLow: waterLow.value,
      sensorFault: sensorFault.value,
    }),
  )

  const unreadCount = computed(() => alerts.value.filter((a) => !a.read).length)

  function plantName(deviceId: string): string {
    return profiles.value[deviceId]?.name || deviceId
  }

  // ---------- 資料讀取 ----------

  async function refresh() {
    try {
      devices.value = await readingsApi.listDevices()
      backendError.value = null
      for (const d of devices.value) {
        if (!profiles.value[d.device_id]) {
          profiles.value[d.device_id] = await plantsApi.getPlantProfile(d.device_id)
        }
      }
      const results = await Promise.all(devices.value.map((d) => readingsApi.getLatestReading(d.device_id)))
      devices.value.forEach((d, i) => (latestByDevice.value[d.device_id] = results[i] ?? null))

      if (!selectedId.value && devices.value.length) {
        const saved = localStorage.getItem(SELECTED_KEY)
        const initial = devices.value.find((d) => d.device_id === saved)?.device_id ?? devices.value[0]!.device_id
        await selectPlant(initial, false)
      }

      now.value = Date.now()
      for (const d of devices.value) {
        const kinds = activeAlertKinds(latestByDevice.value[d.device_id] ?? null, getConnectivity(lastSeen(d.device_id), now.value))
        alerts.value = await alertsApi.syncDerivedAlerts(d.device_id, plantName(d.device_id), kinds)
      }
    } catch (error) {
      backendError.value = error instanceof Error ? error.message : String(error)
    } finally {
      loading.value = false
    }
  }

  async function selectPlant(deviceId: string, announce = true) {
    selectedId.value = deviceId
    localStorage.setItem(SELECTED_KEY, deviceId)
    const [s, c] = await Promise.all([
      plantsApi.getWateringSettings(deviceId),
      controlApi.getControlState(deviceId),
    ])
    settings.value = s
    control.value = c
    if (announce) {
      toast.show(`已切換至「${plantName(deviceId)}」`, [
        plantsApi.describeFormula(s),
        `目標濕度 ${s.target_moisture}%｜啟動門檻 ${s.threshold_moisture}%`,
        `單次出水上限 ${s.max_seconds_per_run} 秒｜冷卻 ${s.cooldown_seconds} 秒`,
        `模式：${c.mode === 'auto' ? '自動' : '手動'}`,
      ])
    }
  }

  // ---------- 設定 ----------

  async function saveSettings(next: WateringSettings, nextProfile: PlantProfile) {
    try {
      settings.value = await plantsApi.saveWateringSettings(next)
      profiles.value[nextProfile.device_id] = await plantsApi.savePlantProfile(nextProfile)
      toast.show('已套用設定', [`已套用至「${plantName(next.device_id)}」`], 'success')
      return true
    } catch (error) {
      toast.show('儲存失敗', [error instanceof Error ? error.message : String(error)], 'error', 6000)
      return false
    }
  }

  // ---------- 控制 ----------

  function reportControlError(error: unknown) {
    const title = error instanceof NotImplementedYetError ? '功能尚未開放' : '指令失敗'
    toast.show(title, [error instanceof Error ? error.message : String(error)], 'warning', 5000)
  }

  async function toggleMode() {
    if (!selectedId.value || !control.value || locks.value.mode.disabled) return
    const mode = control.value.mode === 'auto' ? 'manual' : 'auto'
    try {
      control.value = await controlApi.setWateringMode(selectedId.value, mode)
      toast.show(`已切換為${mode === 'auto' ? '自動' : '手動'}澆水`, [], 'success', 2500)
    } catch (error) {
      reportControlError(error)
    }
  }

  async function toggleWatering() {
    if (!selectedId.value || locks.value.water.disabled) return
    try {
      if (pumpRunning.value) await controlApi.stopWatering(selectedId.value)
      else await controlApi.startWatering(selectedId.value, settings.value?.max_seconds_per_run ?? 5)
    } catch (error) {
      reportControlError(error)
    }
  }

  async function triggerEmergencyStop() {
    if (!selectedId.value || locks.value.emergency.disabled) return
    try {
      await controlApi.emergencyStop(selectedId.value)
    } catch (error) {
      reportControlError(error)
    }
  }

  // ---------- 通知 ----------

  async function readAlert(id: string) {
    alerts.value = await alertsApi.markAlertRead(id)
  }
  async function readAllAlerts() {
    alerts.value = await alertsApi.markAllAlertsRead()
  }
  async function clearReadAlerts() {
    alerts.value = await alertsApi.clearReadAlerts()
  }

  // ---------- 生命週期 ----------

  let pollTimer = 0
  let clockTimer = 0
  onMounted(async () => {
    alerts.value = await alertsApi.listAlerts()
    await refresh()
    pollTimer = window.setInterval(refresh, POLL_INTERVAL_MS)
    clockTimer = window.setInterval(() => (now.value = Date.now()), 1000)
  })
  onUnmounted(() => {
    window.clearInterval(pollTimer)
    window.clearInterval(clockTimer)
  })

  return {
    // state
    devices, profiles, selectedId, selectedDevice, profile, latest, settings, control,
    alerts, unreadCount, backendError, loading, connectivity, sensorFault, waterLow,
    pumpRunning, locks,
    // helpers
    plantName, lastSeen,
    // actions
    refresh, selectPlant, saveSettings, toggleMode, toggleWatering, triggerEmergencyStop,
    readAlert, readAllAlerts, clearReadAlerts,
  }
}

export type PlantDashboard = ReturnType<typeof usePlantDashboard>
