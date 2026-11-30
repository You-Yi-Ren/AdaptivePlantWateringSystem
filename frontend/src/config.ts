/** 後端位址；可在 frontend/.env.local 設定 VITE_API_BASE 覆寫。 */
export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined) ?? 'http://127.0.0.1:8000'

/** 前端輪詢最新量測的間隔（毫秒）。 */
export const POLL_INTERVAL_MS = 5000

/**
 * 前端暫定的離線判定：超過此秒數沒收到資料視為離線。
 * 後端 README 說明 last_received_at 不代表在線；待後端提供正式判定後改用後端結果。
 */
export const OFFLINE_AFTER_SECONDS = 60
