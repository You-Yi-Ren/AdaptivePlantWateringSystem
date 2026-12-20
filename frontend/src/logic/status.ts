// 純邏輯（不依賴 Vue），方便單元測試與日後搬到後端。
import { OFFLINE_AFTER_SECONDS } from '../config'
import type { AlertKind, Connectivity, Reading, WateringMode } from '../types'

/** 暫定在線判定：依最後收件時間。後端提供正式判定後改用後端欄位。 */
export function getConnectivity(
  lastReceivedAt: string | null | undefined,
  now: number = Date.now(),
): Connectivity {
  if (!lastReceivedAt) return 'unknown'
  const age = (now - new Date(lastReceivedAt).getTime()) / 1000
  if (!Number.isFinite(age)) return 'unknown'
  return age > OFFLINE_AFTER_SECONDS ? 'offline' : 'online'
}

/**
 * 暫定感測異常判定：濕度卡在 0 或 100 常見於感測器脫落或短路。
 * 後端／韌體提供 sensor_status 欄位後改用正式欄位。
 */
export function isSensorFault(reading: Reading | null): boolean {
  if (!reading) return false
  return reading.soil_moisture <= 0 || reading.soil_moisture >= 100
}

export interface LockInput {
  connectivity: Connectivity
  mode: WateringMode
  waterLow: boolean
  sensorFault: boolean
  /** 此裝置有實體水泵可被遠端控制（false = 模擬資料來源）。預設 true。 */
  controllable?: boolean
  /** 已有澆水命令等待裝置處理。 */
  commandPending?: boolean
}

export interface ButtonLock {
  disabled: boolean
  reason: string
}

export interface ButtonLocks {
  mode: ButtonLock
  water: ButtonLock
  emergency: ButtonLock
}

/**
 * 依 prototype 規則：
 * 1. 自動澆水模式時，澆水鍵不可按
 * 2. 缺水或感測異常時，澆水鍵封鎖
 * 3. 離線時，三個澆水相關按鍵都不可使用
 * （立即停泵在線上時永遠可按，作為安全出口）
 */
export function computeLocks(input: LockInput): ButtonLocks {
  const ok: ButtonLock = { disabled: false, reason: '' }
  if (input.connectivity !== 'online') {
    const reason = input.connectivity === 'offline' ? '裝置離線' : '尚無裝置資料'
    const lock = { disabled: true, reason }
    return { mode: lock, water: lock, emergency: lock }
  }
  let water = ok
  if (input.controllable === false) {
    water = { disabled: true, reason: '模擬資料，無實體水泵' }
    return { mode: ok, water, emergency: { disabled: true, reason: water.reason } }
  }
  if (input.mode === 'auto') water = { disabled: true, reason: '自動模式中，請先切到手動' }
  else if (input.waterLow) water = { disabled: true, reason: '水箱缺水' }
  else if (input.sensorFault) water = { disabled: true, reason: '感測異常' }
  else if (input.commandPending) water = { disabled: true, reason: '命令處理中，等待裝置回報' }
  return { mode: ok, water, emergency: ok }
}

/** 目前成立的警示狀況，交給 alerts 模組產生通知。 */
export function activeAlertKinds(reading: Reading | null, connectivity: Connectivity): AlertKind[] {
  const kinds: AlertKind[] = []
  if (connectivity === 'offline') kinds.push('offline')
  if (reading?.water_level === 'low') kinds.push('low_water')
  if (isSensorFault(reading)) kinds.push('sensor_fault')
  return kinds
}

export type GrowthStage = 'seedling' | 'growing' | 'mature'

export function growthStage(plantedAt: string, now: number = Date.now()): GrowthStage {
  if (!plantedAt) return 'growing'
  const days = (now - new Date(plantedAt).getTime()) / 86_400_000
  if (!Number.isFinite(days) || days < 0) return 'growing'
  if (days < 14) return 'seedling'
  if (days < 45) return 'growing'
  return 'mature'
}

export function daysSince(plantedAt: string, now: number = Date.now()): number | null {
  if (!plantedAt) return null
  const days = Math.floor((now - new Date(plantedAt).getTime()) / 86_400_000)
  return Number.isFinite(days) && days >= 0 ? days : null
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-TW', { hour12: false })
}
