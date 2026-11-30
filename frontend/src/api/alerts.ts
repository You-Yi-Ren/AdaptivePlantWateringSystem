// 🚧 後端尚未實作：警示通知。
// 目前由前端依「最新量測 + 暫定在線判定」產生警示，已讀狀態存在 localStorage。
// 後端完成後改為：
//   GET    /api/v1/alerts?unread=true            -> PlantAlert[]
//   POST   /api/v1/alerts/{id}/read
//   POST   /api/v1/alerts/read-all
//   DELETE /api/v1/alerts                        （清除已讀）
// 並刪除 syncDerivedAlerts（改由後端在收到量測／自動澆水完成時產生）。

import type { AlertKind, PlantAlert } from '../types'
import { loadLocalList, saveLocal } from './localStore'

export const ALERTS_BACKEND_READY = false

const ALERTS_KEY = 'alerts'
const ACTIVE_KEY = 'alerts-active'
const MAX_ALERTS = 100

const MESSAGES: Record<AlertKind, string> = {
  low_water: '水箱水位偏低，請補水',
  sensor_fault: '感測數值異常，請檢查感測器',
  offline: '裝置離線，超過時間未收到資料',
  auto_watered: '自動澆水完成',
}

export async function listAlerts(): Promise<PlantAlert[]> {
  return loadLocalList<PlantAlert>(ALERTS_KEY)
}

export async function markAlertRead(id: string): Promise<PlantAlert[]> {
  const alerts = (await listAlerts()).map((a) => (a.id === id ? { ...a, read: true } : a))
  saveLocal(ALERTS_KEY, alerts)
  return alerts
}

export async function markAllAlertsRead(): Promise<PlantAlert[]> {
  const alerts = (await listAlerts()).map((a) => ({ ...a, read: true }))
  saveLocal(ALERTS_KEY, alerts)
  return alerts
}

export async function clearReadAlerts(): Promise<PlantAlert[]> {
  const alerts = (await listAlerts()).filter((a) => !a.read)
  saveLocal(ALERTS_KEY, alerts)
  return alerts
}

/**
 * 依目前狀況產生警示：某狀況「由無變有」時新增一則，持續存在不重複新增。
 * activeKinds 為此裝置目前成立的狀況。
 */
export async function syncDerivedAlerts(
  deviceId: string,
  plantName: string,
  activeKinds: AlertKind[],
): Promise<PlantAlert[]> {
  const activeMap = loadLocalList<[string, AlertKind[]]>(ACTIVE_KEY)
  const previous = new Set(activeMap.find(([id]) => id === deviceId)?.[1] ?? [])
  const alerts = await listAlerts()
  const now = new Date().toISOString()
  for (const kind of activeKinds) {
    if (previous.has(kind)) continue
    alerts.unshift({
      id: `${deviceId}-${kind}-${Date.now()}`,
      device_id: deviceId,
      kind,
      message: `${plantName}：${MESSAGES[kind]}`,
      created_at: now,
      read: false,
    })
  }
  saveLocal(ALERTS_KEY, alerts.slice(0, MAX_ALERTS))
  saveLocal(ACTIVE_KEY, [...activeMap.filter(([id]) => id !== deviceId), [deviceId, activeKinds]])
  return alerts.slice(0, MAX_ALERTS)
}
