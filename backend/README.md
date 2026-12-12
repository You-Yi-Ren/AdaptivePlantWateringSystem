# 後端：無硬體資料流程與植物圖鑑

0.3.0 新增獨立的伺服器模擬裝置、自動／手動澆水、停止、事件紀錄及生長觀察建議。
新版請先看 [模擬澆水與遠端連線](SIMULATION.md)。以下 `simulate_device.py` 仍是舊版資料上傳測試，不會自動澆水。

0.2.0 新增 5 種常見植栽圖鑑、裝置栽培資料保存，以及可解釋的照護建議。
操作範例、資料來源與擴充方式見 [植物圖鑑 API](PLANT_CATALOG.md)。
前端現有設定仍使用 localStorage，新 API 不會自動將舊設定遷移或改動澆水模式。

使用 FastAPI + SQLite。一般量測 API 負責接收、保存與查詢；新增的 `/api/v1/simulation` 只控制伺服器中的虛擬水泵，不發出實體水泵指令。

## Windows 啟動

需要 Python 3.10 以上，以下命令皆在儲存庫根目錄執行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

已有 `.venv` 可跳過建立步驟，無須啟用 PowerShell 腳本。

本次在 Windows / Python 3.12 驗證；`requirements-lock.txt` 記錄當次完整套件版本，需要重現時以 `-r backend\requirements-lock.txt` 安裝。API 測試 18 項通過，HTTP 冒煙測試通過。現用 Starlette 對 httpx 測試介面會顯示淘汰警告，目前不影響測試，未來升級時需同步檢查測試相容性。

- API 操作頁：<http://127.0.0.1:8000/docs>
- 健康檢查：<http://127.0.0.1:8000/health>

未設定金鑰時僅允許本機 API 存取。0.3.0 可設定 `PLANT_ACCESS_TOKEN` 啟用共享金鑰，詳見展示指南；仍無個別帳號與裝置驗證。實體 ESP32 或公開部署仍需裝置權限與 HTTPS。

## 沒有硬體的展示方式

保持後端執行，開第二個終端機：

```powershell
.\.venv\Scripts\python.exe backend\simulate_device.py --count 6 --interval 1
Invoke-RestMethod http://127.0.0.1:8000/api/v1/devices
Invoke-RestMethod http://127.0.0.1:8000/api/v1/devices/sim-plant-01/readings/latest
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/devices/sim-plant-01/readings?limit=6'
```

預期顯示六筆 stored，最後一筆濕度 20、水位 low、來源 simulated。pump_running 全為 false；偏乾或缺水不會觸發控制。重跑會新增六筆，因此總筆數不一定為六。

預設每秒一筆方便展示；符合提案週期可用 `--interval 10`。可設定 `--device-id sim-plant-02` 展示另一個裝置，或 `--url http://127.0.0.1:8001` 指向其他開發服務。

在 `/docs` 展開 POST `/api/v1/readings`，按 Try it out，貼入：

```json
{
  "device_id": "sim-plant-01",
  "sample_id": "617e280b-4487-4561-a2ed-89109f7814dd",
  "soil_moisture": 28.5,
  "water_level": "ok",
  "pump_running": false,
  "source": "simulated",
  "measured_at": "2026-11-30T10:00:00+08:00"
}
```

這是固定日期的歷史樣本；要更新最新資料，使用目前含時區的時間和新 UUID。重送相同內容會得到 duplicate=true；濕度 101 回傳 422；同一 sample_id 改為另一個合法濕度回傳 409。

## API 合約

| 方法 | 路徑 | 回傳 |
| --- | --- | --- |
| GET | `/health` | 服務與資料表讀取狀態 |
| POST | `/api/v1/readings` | `{duplicate, reading}` |
| GET | `/api/v1/devices` | 有資料的裝置、last_received_at、reading_count |
| GET | `/api/v1/devices/{device_id}/readings/latest` | 最新量測，無資料回傳 404 |
| GET | `/api/v1/devices/{device_id}/readings` | `{items, limit, offset}`，無資料 items 為空 |

歷史查詢：limit 為 1–200，預設 50；offset 為非負整數，預設 0。量測時間降冪，同時間依 id 降冪。連續上傳時 offset 分頁可能因新增資料而移動；後續可改成游標分頁。

| 必填欄位 | 說明 |
| --- | --- |
| device_id | 1–64 字元，限英數字、底線與連字號 |
| sample_id | UUID，新量測產生新 ID，重試保留原 ID |
| soil_moisture | 0–100 數值，校正後相對濕度，非體積含水率 |
| water_level | ok 或 low，水箱是否足夠，非百分比 |
| pump_running | JSON 布林值，回報狀態，不是控制命令 |
| source | simulated 或 device，來源標記不是身分驗證 |
| measured_at | 含時區 ISO 8601，不得超前伺服器五分鐘以上 |

未知欄位與無效數值回傳 422。後端轉成 UTC 儲存，received_at 由伺服器產生。相同 device_id/sample_id 重送相同內容不新增紀錄；不同內容回傳 409。舊資料補傳不會覆蓋較新的量測。

last_received_at 只表示最後收件時間，不代表現在在線。現階段前端應顯示時間，尚未提供在線／離線判定。

## 資料庫與測試

首次啟動自動建立 `backend/data/plant.db`，重啟保留資料，資料庫不提交 Git。可在啟動前設定其他路徑：

```powershell
$env:PLANT_DB_PATH = 'C:\你的資料夾\demo.db'
```

測試使用臨時 SQLite，不影響展示資料：

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

實際 HTTP 冒煙測試（自動啟動臨時服務、執行模擬器、查詢六筆資料，最後關閉服務）：

```powershell
.\.venv\Scripts\python.exe backend\tests\smoke_http.py
```

## Vue 串接

已允許 localhost:5173 與 127.0.0.1:5173 的開發前端；Vite 換埠需同步修改 CORS。

```ts
const response = await fetch(
  'http://127.0.0.1:8000/api/v1/devices/sim-plant-01/readings/latest'
)
if (response.status === 404) {
  // 顯示尚無感測資料。
} else if (!response.ok) {
  throw new Error(`API error: ${response.status}`)
} else {
  const reading = await response.json()
  console.log(reading.soil_moisture, reading.water_level, reading.measured_at)
}
```

## 後續進度

1. 與硬體組確認水位感測形式、裝置 ID、校正與欄位格式。
2. 加入使用者／裝置驗證，再實作命令 ID、期限及結果回報。
3. ESP32 實作本地限時、缺水及冷卻保護；前後端不取代裝置保護。
4. 接上 Vue 狀態頁、歷史圖表及離線提示，最後驗收真實硬體。

參考：[FastAPI Testing](https://fastapi.tiangolo.com/tutorial/testing/)、[FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/)。
