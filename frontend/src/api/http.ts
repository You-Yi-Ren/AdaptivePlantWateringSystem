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
  let response: Response
  try {
    response = await fetch(API_BASE + path)
  } catch {
    throw new ApiError(0, '無法連線到後端，請確認服務已啟動')
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* 非 JSON 回應 */
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}
