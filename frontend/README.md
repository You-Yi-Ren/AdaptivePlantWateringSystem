# 前端（Vue 3 + TypeScript + Vite）

## 模擬控制台（2026-12-07）

預設頁籤已改為「模擬控制台」，搭配 0.3.0 後端，可建立 `demo-` 裝置、選植物、填生長階段與症狀、設定模擬水分／水位／離線，並執行自動澆水、手動澆水與停止。
狀態每秒更新，事件與設定保存在伺服器；頁面關閉後自動模式仍持續執行。完整步驟與遠端連線見 [展示指南](../backend/SIMULATION.md)。
模擬設定與舊監控頁的 localStorage 草稿、圖鑑的人工試算設定分開；請在控制台選擇模擬裝置的植物與模式。舊 `control.ts` 保留未串接實體控制的狀態。

## 植物圖鑑與建議（2026-12-06）

主畫面新增「植物圖鑑與建議」頁籤，需要搭配 0.2.0 後端。
可搜尋／篩選 5 種植物、閱讀栽培條件與來源、手動輸入條件取得建議。

快速測試：選黃金葛 →「填入測試範例」→「試算照護建議」，預期估算 150 mL。
改選蘆薈再試算，同樣只有表層乾燥時預期提示等待。此數字來自測試盆重差，不是物種固定水量。
手動將目前盆重改成 750 g，黃金葛範例估算為 200 mL。
結果會自動捲動至畫面中；改變條件時清除舊結果，需重新計算。

有裝置資料時，可「保存目前植物與盆器設定」到後端 SQLite，再「結合裝置資料取得建議」。
實測保存後重新載入仍可讀回；裝置量測過舊時不提供補水量。
盆口直徑可留白，等待固定盆器尺寸確定後再設定，不影響圖鑑試算。
溫度、光照、盆重為手動輸入，未假設感測裝置已提供。
新圖鑑設定不會修改舊版 localStorage 的控制模式與參數。
所有試算均不會啟動水泵。

2026-12-06 已通過 TypeScript/Vite 建置與瀏覽器操作驗證（範例、物種差異、手動改值、保存讀回及過舊量測提示）。

依手繪 prototype 實作的單頁植物監控畫面。

## 啟動

```powershell
cd frontend
npm install
npm run dev   # http://localhost:5173（後端 CORS 已允許此埠）
```

後端需先啟動並有資料（見 [backend/README.md](../backend/README.md)，可用 `simulate_device.py` 產生）。
API 預設使用同源路徑；開發時 Vite proxy 轉送至 `http://127.0.0.1:8000`。建置後由 FastAPI 同時提供網頁與 API，手機不會誤連自己的 localhost。如需跨來源開發才設定 `VITE_API_BASE`；手機展示請清除舊的 localhost 覆寫再建置。

## 畫面對照 prototype

| 區塊 | 元件 | 說明 |
| --- | --- | --- |
| 三條線漢堡選單 | `SideMenu.vue` | 切換植物、澆水公式參數／門檻設定、歷史紀錄 |
| 植物名稱 | `AppHeader.vue` | 顯示目前植物名稱 |
| 通知（紅點＋未讀數） | `AppHeader.vue`、`NotificationPanel.vue` | 缺水、感測異常、離線、自動澆水完成；可標已讀／全部已讀／清除已讀 |
| 圖或動畫 | `PlantVisual.vue` | SVG 植物，依種植天數變幼苗／成長／成熟；偏乾會垂葉、水泵運轉有水滴、離線變灰 |
| 手動／自動澆水 | `ControlPanel.vue` | 切換模式 |
| 澆水鍵（澆水／停止切換） | `ControlPanel.vue` | 依 `pump_running` 切換文字 |
| 立即停泵 | `ControlPanel.vue` | 只有離線時鎖住 |
| 當前狀態／數值 | `StatusPanel.vue` | 在線／離線、最後更新時間、土壤濕度、水位、水泵、溫度（待提供） |
| 切換植物後右下角提示 | `ToastHost.vue` | 顯示公式、目標濕度、門檻、出水上限、冷卻、模式，數秒後消失 |
| 參數設定視窗 | `SettingsModal.vue` | 目標濕度、門檻、公式權重、單次出水秒數上限、冷卻秒數；儲存後提示「已套用至某植物」 |

按鍵封鎖規則寫在 `src/logic/status.ts` 的 `computeLocks`：

1. 自動澆水模式時，澆水鍵不可按
2. 缺水或感測異常時，澆水鍵封鎖
3. 離線時，三個澆水相關按鍵都不可使用

## 程式結構與後端串接狀態

```
src/
  types.ts                 後端資料型別 + 尚未實作功能的資料形狀
  config.ts                API 位址、輪詢間隔、離線判定秒數
  api/
    http.ts                fetch 包裝、ApiError、NotImplementedYetError
    readings.ts            ✅ 已串接：裝置列表、最新量測、歷史量測
    plants.ts              🚧 植物資料、澆水參數（暫存 localStorage）
    control.ts             🚧 模式（暫存 localStorage）、澆水／停止／立即停泵（丟出未實作錯誤）
    alerts.ts              🚧 警示（前端依量測產生，已讀存 localStorage）
    localStore.ts          暫存工具，後端完成後可刪除
  logic/status.ts          在線判定、感測異常判定、按鍵封鎖、生長階段（純函式）
  composables/
    usePlantDashboard.ts   主畫面狀態與動作，每 5 秒輪詢
    useToast.ts            右下角提示
  components/              各畫面元件（只負責顯示）
```

每個 🚧 檔案開頭都寫了建議的後端 API 合約。後端完成時：

1. 把該檔函式內容改成 `getJson` / fetch 呼叫，簽名與回傳型別不變，元件不用改。
2. 把檔案中的 `*_BACKEND_READY` 改為 `true`，畫面上的「🚧 尚未完成」提示就會消失。
3. 在線判定與感測異常目前是前端暫定（`logic/status.ts`），後端提供正式欄位後改用後端值。

澆水命令在後端完成前不會假裝成功：按下會顯示「功能尚未開放」。實際出水狀態一律以量測回報的 `pump_running` 為準。
