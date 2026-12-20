// ✅ 已串接後端 0.5.0：backend/device_commands.py、backend/device_config.py
// 只適用於實體裝置（source = 'device'）。demo- 裝置請用模擬 API。
import { ApiError, getJson, requestJson } from './http'

export interface DeviceCommand {
  command_id: string
  device_id: string
  action: 'water' | 'stop'
  status: 'queued' | 'delivered' | 'done' | 'rejected' | 'expired' | 'cancelled'
  created_at: string
  expires_at: string
  delivered_at: string | null
  finished_at: string | null
  reason: string | null
  pump_seconds: number | null
}

export interface DeviceStatus {
  device_id: string
  online: boolean
  online_threshold_seconds: number
  last_received_at: string
  seconds_since_last: number
  soil_moisture: number
  water_level: 'ok' | 'low'
  pump_running: boolean
  pending_command: DeviceCommand | null
  can_water: boolean
  blocked_reason: string | null
}

/** PUT /config 的內容；整份取代，所以更新單一欄位時要帶完整設定。 */
export interface DeviceConfigInput {
  species_id: string | null
  auto_enabled: boolean
  dry_pct: number | null
  dry_samples: number
  pump_seconds: number
  cooldown_seconds: number
  raw_dry: number
  raw_wet: number
}

export interface DeviceConfig extends DeviceConfigInput {
  device_id: string
  version: number
  effective_dry_pct: number
  threshold_source: 'custom' | 'species_demo' | 'default'
  updated_at: string | null
}

export interface Forecast {
  device_id: string
  threshold_pct: number
  current_pct: number | null
  drying_rate_pct_per_hour: number | null
  hours_until_threshold: number | null
  samples_used: number
  note: string
}

/** 與韌體硬上限一致；後端也會驗證，這裡只是先擋掉明顯錯誤。 */
export const DEVICE_LIMITS = {
  dry_pct: { min: 5, max: 80, step: 1 },
  dry_samples: { min: 2, max: 6, step: 1 },
  pump_seconds: { min: 1, max: 5, step: 1 },
  cooldown_seconds: { min: 30, max: 600, step: 10 },
  raw_dry: { min: 0, max: 1023, step: 1 },
  raw_wet: { min: 0, max: 1023, step: 1 },
} as const

export function validateDeviceConfig(c: DeviceConfigInput): string[] {
  const errors: string[] = []
  const labels: Record<keyof typeof DEVICE_LIMITS, string> = {
    dry_pct: '啟動門檻', dry_samples: '連續偏乾次數', pump_seconds: '單次出水秒數',
    cooldown_seconds: '冷卻秒數', raw_dry: '乾燥 raw 值', raw_wet: '濕潤 raw 值',
  }
  for (const [key, range] of Object.entries(DEVICE_LIMITS)) {
    const value = c[key as keyof typeof DEVICE_LIMITS]
    if (key === 'dry_pct' && value === null) continue
    if (typeof value !== 'number' || !Number.isInteger(value) && key !== 'dry_pct' || value < range.min || value > range.max) {
      errors.push(`${labels[key as keyof typeof DEVICE_LIMITS]}需介於 ${range.min}–${range.max}`)
    }
  }
  if (c.raw_wet < c.raw_dry + 100) errors.push('濕潤 raw 值需比乾燥 raw 值至少大 100')
  return errors
}

export function configToInput(c: DeviceConfig): DeviceConfigInput {
  return {
    species_id: c.species_id, auto_enabled: c.auto_enabled, dry_pct: c.dry_pct,
    dry_samples: c.dry_samples, pump_seconds: c.pump_seconds, cooldown_seconds: c.cooldown_seconds,
    raw_dry: c.raw_dry, raw_wet: c.raw_wet,
  }
}

const base = (id: string) => `/api/v1/devices/${encodeURIComponent(id)}`

export async function getDeviceStatus(id: string): Promise<DeviceStatus | null> {
  try {
    return await getJson<DeviceStatus>(`${base(id)}/status`)
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 409)) return null
    throw error
  }
}

export const getDeviceConfig = (id: string) => getJson<DeviceConfig>(`${base(id)}/config`)
export const putDeviceConfig = (id: string, config: DeviceConfigInput) =>
  requestJson<DeviceConfig>(`${base(id)}/config`, 'PUT', config)

export async function getForecast(id: string): Promise<Forecast | null> {
  try {
    return await getJson<Forecast>(`${base(id)}/forecast`)
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 409)) return null
    throw error
  }
}

export const listCommands = (id: string, limit = 10) =>
  getJson<DeviceCommand[]>(`${base(id)}/commands?limit=${limit}`)

export function sendCommand(id: string, action: 'water' | 'stop', ttlSeconds = 60): Promise<DeviceCommand> {
  return requestJson<DeviceCommand>(`${base(id)}/commands`, 'POST', {
    command_id: crypto.randomUUID(), action, ttl_seconds: ttlSeconds,
  })
}

export const COMMAND_STATUS_TEXT: Record<DeviceCommand['status'], string> = {
  queued: '等待裝置領取', delivered: '裝置已收到', done: '已完成',
  rejected: '裝置拒絕', expired: '逾期未處理', cancelled: '已取消',
}
