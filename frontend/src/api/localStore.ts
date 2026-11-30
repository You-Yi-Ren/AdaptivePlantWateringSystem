/** 後端未實作前的暫存：存在瀏覽器 localStorage，換成真 API 時整個檔案可刪除。 */

const PREFIX = 'apws:'

export function loadLocal<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(PREFIX + key)
    return raw ? ({ ...fallback, ...JSON.parse(raw) } as T) : fallback
  } catch {
    return fallback
  }
}

export function loadLocalList<T>(key: string): T[] {
  try {
    const raw = localStorage.getItem(PREFIX + key)
    const parsed: unknown = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? (parsed as T[]) : []
  } catch {
    return []
  }
}

export function saveLocal(key: string, value: unknown): void {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value))
  } catch {
    /* 無痕模式等情況無法寫入，忽略 */
  }
}
