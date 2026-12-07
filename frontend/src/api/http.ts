import { API_BASE } from '../config'

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** 標示「後端尚未實作」的功能，UI 會據此顯示提示而不是假裝成功。 */
export class NotImplementedYetError extends Error {
  constructor(feature: string) {
    super(`${feature}：後端尚未提供此 API`)
  }
}

export async function getJson<T>(path: string): Promise<T> {
  return requestJson<T>(path)
}

export async function requestJson<T>(path: string, method = 'GET', payload?: unknown): Promise<T> {
  let response: Response
  const headers: Record<string, string> = {}
  const token = sessionStorage.getItem('plant-access-token')
  if (token) headers.Authorization = `Bearer ${token}`
  if (payload !== undefined) headers['Content-Type'] = 'application/json'
  try {
    response = await fetch(API_BASE + path, { method, signal: AbortSignal.timeout(10000),
      headers,
      body: payload === undefined ? undefined : JSON.stringify(payload) })
  } catch {
    throw new ApiError(0, '無法連線到後端，請確認服務已啟動')
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
      else if (Array.isArray(body.detail)) detail = '輸入資料不符合要求，請檢查數值範圍與必填欄位。'
    } catch {
      /* 非 JSON 回應 */
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}
