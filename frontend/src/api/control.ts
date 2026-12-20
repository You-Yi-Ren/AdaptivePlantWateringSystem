// ✅ 已串接後端 0.5.0（實體裝置）。
// 自動／手動模式 = 裝置設定的 auto_enabled，存在後端，裝置下次輪詢（約 5 秒內）套用。
// 澆水／停止 = 命令佇列；按下後只代表「命令已送出」，實際結果以裝置回報與量測為準。
// 模擬資料來源（simulate_device.py）沒有實體水泵：模式只存在瀏覽器，命令一律不送出。
import type { ControlState, WateringMode } from '../types'
import * as device from './device'
import { NotImplementedYetError } from './http'
import { loadLocal, saveLocal } from './localStore'

export const CONTROL_BACKEND_READY = true

export async function getControlState(deviceId: string, real: boolean): Promise<ControlState> {
  if (real) {
    const config = await device.getDeviceConfig(deviceId)
    return { device_id: deviceId, mode: config.auto_enabled ? 'auto' : 'manual', pending_command: null }
  }
  return loadLocal(`control:${deviceId}`, { device_id: deviceId, mode: 'manual', pending_command: null } satisfies ControlState)
}

export async function setWateringMode(
  deviceId: string, mode: WateringMode, real: boolean, current: device.DeviceConfig | null,
): Promise<ControlState> {
  if (real) {
    const base = current ?? (await device.getDeviceConfig(deviceId))
    const saved = await device.putDeviceConfig(deviceId, { ...device.configToInput(base), auto_enabled: mode === 'auto' })
    return { device_id: deviceId, mode: saved.auto_enabled ? 'auto' : 'manual', pending_command: null }
  }
  const state: ControlState = { device_id: deviceId, mode, pending_command: null }
  saveLocal(`control:${deviceId}`, state)
  return state
}

function requireReal(real: boolean, feature: string) {
  if (!real) throw new NotImplementedYetError(`${feature}（模擬資料來源沒有實體水泵）`)
}

export async function startWatering(deviceId: string, real: boolean, seconds = 60) {
  requireReal(real, '開始澆水')
  return device.sendCommand(deviceId, 'water', seconds)
}

export async function stopWatering(deviceId: string, real: boolean) {
  requireReal(real, '停止澆水')
  return device.sendCommand(deviceId, 'stop', 60)
}

/** 立即停泵：送出停止命令，並關閉自動模式，避免剛停下又被自動澆水。 */
export async function emergencyStop(deviceId: string, real: boolean, current: device.DeviceConfig | null) {
  requireReal(real, '立即停泵')
  const command = await device.sendCommand(deviceId, 'stop', 60)
  if (current?.auto_enabled) {
    await device.putDeviceConfig(deviceId, { ...device.configToInput(current), auto_enabled: false })
  }
  return command
}
