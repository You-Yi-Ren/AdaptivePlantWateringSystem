// 🚧 後端尚未實作：澆水模式與水泵命令。
// 後端 README：命令需要裝置驗證、命令 ID、期限與結果回報，且 ESP32 端必須有本地保護。
// 因此在後端完成前，命令函式一律丟出 NotImplementedYetError，UI 會提示而不會假裝已出水。
// 只有「模式」先存在 localStorage，方便展示自動模式下的按鍵封鎖規則。
//
// 建議的後端 API 合約：
//   GET  /api/v1/devices/{device_id}/control          -> ControlState
//   PUT  /api/v1/devices/{device_id}/control/mode     <- { mode: 'auto' | 'manual' }
//   POST /api/v1/devices/{device_id}/commands         <- { command_id: uuid, action: 'water'|'stop'|'emergency_stop', seconds?: number }
//                                                     -> { command_id, status: 'queued'|'rejected', reason? }
//   GET  /api/v1/devices/{device_id}/commands/{id}    -> { status: 'queued'|'sent'|'done'|'failed'|'expired' }
//   實際出水狀態以量測中的 pump_running 為準。

import type { ControlState, WateringMode } from '../types'
import { NotImplementedYetError } from './http'
import { loadLocal, saveLocal } from './localStore'

export const CONTROL_BACKEND_READY = false

export async function getControlState(deviceId: string): Promise<ControlState> {
  return loadLocal(`control:${deviceId}`, {
    device_id: deviceId,
    mode: 'manual',
    pending_command: null,
  } satisfies ControlState)
}

export async function setWateringMode(deviceId: string, mode: WateringMode): Promise<ControlState> {
  const state: ControlState = { device_id: deviceId, mode, pending_command: null }
  saveLocal(`control:${deviceId}`, state)
  return state
}

export async function startWatering(_deviceId: string, _seconds: number): Promise<void> {
  throw new NotImplementedYetError('開始澆水')
}

export async function stopWatering(_deviceId: string): Promise<void> {
  throw new NotImplementedYetError('停止澆水')
}

export async function emergencyStop(_deviceId: string): Promise<void> {
  throw new NotImplementedYetError('立即停泵')
}
