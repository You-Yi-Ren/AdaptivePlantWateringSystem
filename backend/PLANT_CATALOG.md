# 植物圖鑑與照護建議（0.2.0）

第一版收錄黃金葛、虎尾蘭、白鶴芋、玉樹、蘆薈，以一般室內土耕盆栽為範圍。
提供中文名、學名、別名、溫度區間、光照、澆水需求、乾濕條件、介質與照護提示。
這是規則式參考工具，尚未以實體植栽驗證最佳化效果，也不會發出泵浦命令。

## 本機操作

在儲存庫根目錄啟動：

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

開啟 <http://127.0.0.1:8000/docs>，查看 `plant catalog`、`cultivation` 區段。
如果先前服務仍在執行，先停止再重啟以載入新版。

| 方法 | 路徑 | 用途 |
| --- | --- | --- |
| GET | `/api/v1/plant-catalog` | 全部圖鑑，可用 q 搜尋中文／學名／別名 |
| GET | `/api/v1/plant-catalog?watering_need=low` | 篩選低需水類型 |
| GET | `/api/v1/plant-catalog/{species_id}` | 單一植物完整資料 |
| POST | `/api/v1/plant-catalog/{species_id}/advice` | 不需硬體，依手動觀察產生建議 |
| PUT | `/api/v1/devices/{device_id}/cultivation` | 選擇植物，保存名稱及盆器資訊 |
| GET | `/api/v1/devices/{device_id}/cultivation` | 讀取保存資料 |
| POST | `/api/v1/devices/{device_id}/care-advice` | 使用保存物種，並檢查最新量測／水箱／泵浦 |

支援的 ID：`pothos`、`snake-plant`、`peace-lily`、`jade-plant`、`aloe-vera`。
搜尋不分英文大小寫，未知物種／尚未保存的裝置栽培資料回傳 404，非法輸入回傳 422。

### 選擇植物並儲存

對 `PUT /api/v1/devices/sim-plant-01/cultivation` 傳送：

```json
{
  "species_id": "pothos",
  "name": "窗邊黃金葛",
  "pot_diameter_cm": 15,
  "has_drainage": true,
  "planted_at": "2026-12-06"
}
```

資料存入 SQLite 的新表 `cultivation_profiles`，重啟後保留，既有 readings 不變。
PUT 是整份設定取代，需再次傳送想保留的選填欄位。允許在感測裝置首次上傳前建立資料；
現有 `/devices` 清單仍列出有量測紀錄的裝置，不是栽培設定清單。
盆徑與種植日期先保存供後續擴充，不會自動推算水量或生長階段。

### 取得建議與水量估算

對 `POST /api/v1/plant-catalog/pothos/advice` 傳送：

```json
{
  "temperature_c": 26,
  "light": "bright_indirect",
  "substrate_state": "top_dry",
  "has_drainage": true,
  "current_pot_weight_g": 800,
  "drained_reference_weight_g": 950
}
```

預期 `action=consider_watering`、`estimated_water_ml=150`、`automatic_control=false`。
相同條件改成蘆薈時，只有表層乾燥尚不符合其乾透條件，回傳 `wait` 及 null 水量。
上述數字僅為 API 展示範例，不是 15 公分盆或黃金葛的固定推薦水量。

水量估算以目前盆重與先前「澆透、瀝乾後」的同盆參考重量作差，使用約 1 g 水 ≈ 1 mL。
它估算恢復參考重量的水分差，並非精準植物需水量。假設盆器、介質、植株一致，重量差主要來自水分。
需要使用秤手動量測，換盆／植株明顯成長後重測參考重量。分次人工補水、觀察排水並復秤。
資料不足、介質仍濕、無排水孔或重量與乾燥觀察矛盾時，不給毫升數。
低需水與中需水指澆水需求類型，不是固定每日用水量，亦不採用固定週期自動出水。

光照值：`low`、`bright_indirect`、`direct_sun`。
介質狀態：`unknown`、`wet`、`top_dry`、`dry`，由使用者實際觀察。
回應包括 action、建議訊息、缺少的資料、估算依據、物種版本與來源連結。

## 裝置建議與限制

`care-advice` 使用相同請求格式，物種由已保存的 cultivation 取得。
保存設定若無排水孔，請求中的預設 true 不會覆寫此限制。
目前後端量測沒有溫度、光照或秤重，這些值來自此次請求，並非假設感測器已提供。

- 無量測、量測超過 5 分鐘或超前超過 1 分鐘：先確認裝置，不回傳補水量。
- 最新量測水箱 low：提示補水，不提供裝置補水量。
- 最新量測 pump_running=true：提醒確認正在運轉，不重複澆水。
- 模擬來源會明確標示，不能視為真實環境驗證。
- 土壤百分比會顯示供參考，但沒有校正前不映射為物種水分門檻。

裝置建議 5 分鐘的量測有效期是本版本規則，與前端 60 秒在線提示不同，並非已驗證的控制時序。
本機開發服務仍沒有帳號、裝置權限或實體控制功能。
前端已新增「植物圖鑑與建議」頁面，使用本文件的 catalog/cultivation API。
既有前端控制設定仍為 localStorage，不能直接將
`PLANTS_BACKEND_READY` 改 true（原 `/plant`、`/settings` 合約未實作）。
新介面與舊控制設定分開，舊設定尚未遷移，圖鑑選擇不會改動原本的澆水控制參數。

## 參考來源與擴充

資料經 2026-12-06 查閱 RHS 園藝資料，溫度是一般栽培參考範圍，不是絕對生存界線。
不同品種、台灣室內微氣候與介質仍需實測調整，不照搬英國月份作為台灣澆水日程。

- [黃金葛栽培](https://www.rhs.org.uk/plants/epipremnum/growing-guide)、[乾濕判斷](https://www.rhs.org.uk/plants/epipremnum)
- [虎尾蘭](https://www.rhs.org.uk/plants/sansevieria/growing-guide)
- [白鶴芋](https://www.rhs.org.uk/plants/peace-lilies/how-to-grow-peace-lilies)
- [玉樹與蘆薈](https://www.rhs.org.uk/shows-events/rhs-urban-show/houseplant-profiles/houseplants-for-sunlight)、[蘆薈光照與介質](https://www.rhs.org.uk/plants/aloe)

這些資料支持植物照護條件；盆重估算、輸入檢查及資料時效規則是本專案的工程設計，並非 RHS 推薦的演算法。
新增植物時在 `backend/catalog.py` 加入一筆 Species，使用穩定且不重複的 ID、來源連結與查閱日期。
更動資料時更新 revision，新增物種時同步更新目錄數量測試；不需更動 SQLite schema。

## 驗證

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe backend\tests\smoke_http.py
```

2026-12-06：37 項測試通過，涵蓋圖鑑搜尋、物種差異、盆重估算、資料不足、
輸入驗證、設定持久化／裝置隔離、缺水／過舊／運轉狀態及 CORS PUT。
HTTP 冒煙測試另外使用暫存資料庫驗證六筆量測、圖鑑列表與補水估算。
既有 Starlette/httpx 淘汰警告仍存在，不影響目前測試。
