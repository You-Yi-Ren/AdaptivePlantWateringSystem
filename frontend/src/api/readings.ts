// ✅ 已串接後端：backend/main.py
import type { DeviceSummary, Reading, ReadingPage } from '../types'
import { ApiError, getJson } from './http'

export function listDevices(): Promise<DeviceSummary[]> {
  return getJson<DeviceSummary[]>('/api/v1/devices')
}

/** 無資料時回傳 null（後端回 404）。 */
export async function getLatestReading(deviceId: string): Promise<Reading | null> {
  try {
    return await getJson<Reading>(`/api/v1/devices/${encodeURIComponent(deviceId)}/readings/latest`)
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

export function getReadingHistory(deviceId: string, limit = 50, offset = 0): Promise<ReadingPage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return getJson<ReadingPage>(`/api/v1/devices/${encodeURIComponent(deviceId)}/readings?${query}`)
}

export function checkHealth(): Promise<{ status: string; database: string }> {
  return getJson('/health')
}
