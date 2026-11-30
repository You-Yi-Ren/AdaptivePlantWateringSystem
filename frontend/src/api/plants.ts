// 🚧 後端尚未實作：植物資料與澆水參數。
// 目前存在 localStorage。後端完成後，把每個函式內容換成 fetch 即可，函式簽名與回傳型別不變。
//
// 建議的後端 API 合約：
//   GET  /api/v1/devices/{device_id}/plant      -> PlantProfile
//   PUT  /api/v1/devices/{device_id}/plant      <- PlantProfile
//   GET  /api/v1/devices/{device_id}/settings   -> WateringSettings
//   PUT  /api/v1/devices/{device_id}/settings   <- WateringSettings（伺服器驗證範圍並回傳 updated_at）

import type { PlantProfile, WateringSettings } from '../types'
import { loadLocal, saveLocal } from './localStore'

export const PLANTS_BACKEND_READY = false

export function defaultProfile(deviceId: string): PlantProfile {
  return { device_id: deviceId, name: deviceId, species: '未設定', planted_at: '' }
}

export function defaultSettings(deviceId: string): WateringSettings {
  return {
    device_id: deviceId,
    formula: 'threshold',
    target_moisture: 55,
    threshold_moisture: 30,
    weight_moisture: 0.7,
    weight_trend: 0.3,
    max_seconds_per_run: 10,
    cooldown_seconds: 600,
    updated_at: null,
  }
}

/** 參數範圍；後端實作時應做相同驗證。 */
export const SETTINGS_LIMITS = {
  target_moisture: { min: 0, max: 100, step: 1 },
  threshold_moisture: { min: 0, max: 100, step: 1 },
  weight_moisture: { min: 0, max: 1, step: 0.05 },
  weight_trend: { min: 0, max: 1, step: 0.05 },
  max_seconds_per_run: { min: 1, max: 60, step: 1 },
  cooldown_seconds: { min: 0, max: 86400, step: 10 },
} as const

export function validateSettings(s: WateringSettings): string[] {
  const errors: string[] = []
  for (const [key, range] of Object.entries(SETTINGS_LIMITS)) {
    const value = s[key as keyof typeof SETTINGS_LIMITS]
    if (!Number.isFinite(value) || value < range.min || value > range.max) {
      errors.push(`${key} 需介於 ${range.min}–${range.max}`)
    }
  }
  if (s.threshold_moisture >= s.target_moisture) errors.push('啟動門檻需低於目標濕度')
  if (s.formula === 'weighted' && Math.abs(s.weight_moisture + s.weight_trend - 1) > 0.001) {
    errors.push('權重合計需為 1')
  }
  return errors
}

export async function getPlantProfile(deviceId: string): Promise<PlantProfile> {
  return loadLocal(`profile:${deviceId}`, defaultProfile(deviceId))
}

export async function savePlantProfile(profile: PlantProfile): Promise<PlantProfile> {
  saveLocal(`profile:${profile.device_id}`, profile)
  return profile
}

export async function getWateringSettings(deviceId: string): Promise<WateringSettings> {
  return loadLocal(`settings:${deviceId}`, defaultSettings(deviceId))
}

export async function saveWateringSettings(settings: WateringSettings): Promise<WateringSettings> {
  const errors = validateSettings(settings)
  if (errors.length) throw new Error(errors.join('；'))
  const saved = { ...settings, updated_at: new Date().toISOString() }
  saveLocal(`settings:${settings.device_id}`, saved)
  return saved
}

export function describeFormula(s: WateringSettings): string {
  if (s.formula === 'threshold') {
    return `門檻式：濕度 < ${s.threshold_moisture}% 時澆水，至 ${s.target_moisture}% 停止`
  }
  return `加權式：${s.weight_moisture}×濕度差 + ${s.weight_trend}×下降趨勢，目標 ${s.target_moisture}%`
}
