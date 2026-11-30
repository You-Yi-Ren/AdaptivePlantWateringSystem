// ===== 後端已提供（對應 backend/main.py）=====

export interface Reading {
  id: number
  device_id: string
  sample_id: string
  soil_moisture: number // 0–100，校正後相對濕度
  water_level: 'ok' | 'low' // 水箱是否足夠
  pump_running: boolean // 裝置回報的狀態，不是命令
  source: 'simulated' | 'device'
  measured_at: string // UTC ISO 8601
  received_at: string
}

export interface ReadingPage {
  items: Reading[]
  limit: number
  offset: number
}

export interface DeviceSummary {
  device_id: string
  last_received_at: string
  reading_count: number
}

// ===== 後端尚未提供（前端先定義資料形狀）=====

/** 植物基本資料；一個裝置對應一株植物。 */
export interface PlantProfile {
  device_id: string
  name: string
  species: string
  planted_at: string // YYYY-MM-DD，用來推算生長階段
}

export type WateringFormula = 'threshold' | 'weighted'

/** 澆水公式參數／門檻設定。 */
export interface WateringSettings {
  device_id: string
  formula: WateringFormula
  target_moisture: number // 目標濕度 %
  threshold_moisture: number // 低於此值開始澆水 %
  weight_moisture: number // weighted 公式：濕度權重
  weight_trend: number // weighted 公式：下降趨勢權重
  max_seconds_per_run: number // 單次出水秒數上限
  cooldown_seconds: number // 兩次澆水的冷卻秒數
  updated_at: string | null
}

export type WateringMode = 'auto' | 'manual'

export interface ControlState {
  device_id: string
  mode: WateringMode
  pending_command: 'water' | 'stop' | 'emergency_stop' | null
}

export type AlertKind = 'low_water' | 'sensor_fault' | 'offline' | 'auto_watered'

export interface PlantAlert {
  id: string
  device_id: string
  kind: AlertKind
  message: string
  created_at: string
  read: boolean
}

/** 連線判定結果。 */
export type Connectivity = 'online' | 'offline' | 'unknown'
