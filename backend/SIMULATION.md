# 模擬澆水與遠端監控展示（0.3.0）

此版本可完整展示「選植物 → 判斷模擬缺水 → 啟泵 → 水分上升 → 停泵 → 紀錄」。所有水泵動作均為伺服器模擬，不會控制真實 GPIO、ESP32 或水泵。盆器尺寸與水泵流量尚未確認，因此不宣稱實際澆了多少 mL。

## 啟動

在專案根目錄開 PowerShell。已有環境可跳過安裝：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Push-Location frontend
npm ci
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

開啟 <http://127.0.0.1:8000>。無須另啟 Vite 或舊版 `simulate_device.py`。修改前端後需重跑 `npm run build`；修改後端後重啟服務。使用單一 Uvicorn worker，勿使用多 worker 同時執行模擬迴圈。

## 兩分鐘展示

1. 在「模擬控制台」選黃金葛，按「建立模擬盆栽」，預設 ID 為 `demo-plant-01`。若已有裝置直接選取；另一盆需換新名稱。
2. 模擬情境填水分 25%、水箱充足、在線，按「套用模擬情境」。
3. 按「開啟自動澆水」；約一秒後開始，水分逐步上升，達目標或最長 10 秒便停止。停泵後等待 20 秒滲透，再允許下一次澆水。
4. 按「停止並關閉自動模式」可取消自動運作。等待冷卻結束後，設定水分 25%，按「手動澆水」驗證遠端命令。
5. 運轉中將水箱改缺水或裝置改離線並套用，會立即停泵。低水位、離線、資料過期、讀值為 0/100 或冷卻期間皆拒絕新啟動。
6. 改選蘆薈並儲存設定，再設水分 25%；開自動模式後不立即澆水，因展示門檻為 20%。水分會緩慢下降，之後才可能觸發。
7. 選幼苗或葉片發黃等症狀，儲存後可看到對應建議。這些是手動紀錄與規則式提醒，不是自動辨識生長、疾病診斷或施肥處方。

變更植物／生長設定會停泵並關閉自動模式。一般模擬水分／水箱情境變更保留原模式；補水或恢復在線後，若仍為自動模式，條件符合便可再次澆水。

## 展示參數與邊界

| 植物 | 缺水啟動（低於） | 停止目標 |
| --- | --- | --- |
| 黃金葛 | 30% | 55% |
| 白鶴芋 | 35% | 60% |
| 虎尾蘭 | 15% | 35% |
| 玉樹 | 20% | 40% |
| 蘆薈 | 20% | 40% |

這些數字專門用於模擬流程，**不是植物學資料來源給定的精確土壤含水率**。虛擬水分每秒下降約 0.05 個百分點，澆水每秒上升約 3 個百分點。實機需依感測器乾濕校正、介質、固定盆器、排水與水泵流量重新設定。

自動判斷每秒在後端執行，無須瀏覽器常駐；電腦休眠或服務停止時不運作。模擬迴圈中斷超過 5 秒會停泵並取消自動模式。服務重啟保留資料、設定與紀錄，但所有模擬裝置預設離線、關閉自動；重新套用在線情境後再啟用。

## 同一 Wi-Fi 的手機／隊友電腦

先完成前端建置。在伺服器電腦的 PowerShell 設定隨機共享金鑰，再啟動：

```powershell
$env:PLANT_ACCESS_TOKEN = & .\.venv\Scripts\python.exe -c 'import secrets; print(secrets.token_urlsafe(32))'
Write-Host "本次連線金鑰：$env:PLANT_ACCESS_TOKEN"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
```

1. 用 `ipconfig` 找伺服器的區域網路 IPv4。
2. 手機連同一 Wi-Fi，開 `http://電腦IPv4:8000`；伺服器電腦保持開機。若 Windows 防火牆阻擋，只針對私人網路允許此 Python 服務，不需關閉防火牆。
3. 展開「遠端連線金鑰」，輸入終端機顯示的金鑰後套用。伺服器一旦設定金鑰，本機頁面也需要輸入。
4. 選相同的 `demo-` 裝置，會看見同一份伺服器狀態與紀錄，並可手動澆水或停止。金鑰保留於分頁 sessionStorage，關閉分頁後需再輸入。

金鑰至少 24 字元；所有 API 的讀取與修改都檢查 `Authorization: Bearer <key>`。無金鑰時拒絕非本機 API。這是共用金鑰的專題展示，尚未提供個人帳號、裝置擁有權或分角色授權；持有金鑰者可操作所有模擬裝置。

上述 HTTP 僅適用可信任的區域網路；尚未提供網際網路公開網址或加密傳輸。跨不同網路使用前需加入 HTTPS、正式身分驗證與部署設定，勿直接把 8000 埠轉發至網際網路。未替使用者修改防火牆或路由器。

## API 與保存

| 方法與路徑 | 用途 |
| --- | --- |
| GET /api/v1/simulation/devices | 列出模擬裝置 ID |
| POST /api/v1/simulation/devices | 建立裝置：device_id、species_id、growth_stage、symptom |
| GET /api/v1/simulation/devices/{id} | 即時狀態、門檻、建議與最近 30 筆事件 |
| PUT /api/v1/simulation/devices/{id}/settings | 選植物、生長階段與症狀；停泵並取消自動 |
| PUT /api/v1/simulation/devices/{id}/scenario | 設定 soil_moisture、water_level、online |
| POST /api/v1/simulation/devices/{id}/commands | action：auto_on / auto_off / water / stop，以及 UUID request_id |

相同 request_id 與 action 重試不重複執行；相同 ID 改 action 回 409。啟動條件不滿足也回 409。SQLite 交易序列化同時操作，避免多個手動請求重複啟動水泵。停止會關閉自動模式，避免下一個迴圈立即重啟。

`demo-` 前綴保留給控制台，不接受一般 `/readings` 上傳，避免把真實資料與模擬控制混在一起。模擬裝置仍將讀值寫入共用 readings，因此也可由舊監控／歷史查詢頁查看。模擬控制設定存在 simulation_devices；舊圖鑑人工建議的 cultivation_profiles 與 localStorage 設定不會改動模擬控制設定。

SQLite 仍位於 `backend/data/plant.db`，由 Git 忽略。事件永久保存、畫面只顯示最近 30 筆；此展示版每秒寫入模擬量測，長期部署前應另做資料保留與彙總。暫停展示可設裝置離線，或關閉後端。

## 驗證紀錄

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
Push-Location frontend
npm run build
Pop-Location
```

2026-12-07：56 項後端測試通過；涵蓋五種植物的不同觸發、目標／時間上限停泵、冷卻、缺水／離線／感測端點保護、過期與迴圈中斷、重複與併發指令、重啟保存並取消自動、生長建議、兩個 HTTP 客戶端讀取同一狀態及遠端金鑰檢查。前端 TypeScript/Vite 建置通過。瀏覽器已實際操作建立裝置、25% 黃金葛自動澆水、水分上升、停泵與黃葉建議。

尚未驗證真實手機穿越使用者 Wi-Fi／防火牆，也未測試實體水泵。既有 Starlette/httpx 相容性淘汰警告仍存在，不影響目前測試。
