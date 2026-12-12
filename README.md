# Adaptive Plant Watering System

智慧植栽監測與自動澆水系統。現在可在沒有硬體的情況下展示植物圖鑑、感測資料查詢、依植物門檻模擬自動澆水、遠端手動澆水與生長照護建議。

**新版操作與手機連線：[模擬澆水展示指南](backend/SIMULATION.md)**

**啟動步驟、模擬展示與 API 合約：[後端說明](backend/README.md)**

前端包含「模擬控制台」、「即時監控」、「植物圖鑑與建議」，詳見 [前端說明](frontend/README.md)。模擬控制狀態與紀錄保存在 SQLite，其他瀏覽器可連入同一伺服器。遠端 API 需共享存取金鑰；尚無個別使用者帳號、實體水泵控制、硬體校正、oneM2M/OM2M 整合或公開網站部署。生長階段與症狀由使用者填寫，建議不是影像辨識或疾病診斷。

## Vue 3 + TypeScript + Vite

This template should help get you started developing with Vue 3 and TypeScript in Vite. The template uses Vue 3 `<script setup>` SFCs, check out the [script setup docs](https://v3.vuejs.org/api/sfc-script-setup.html#sfc-script-setup) to learn more.

Learn more about the recommended Project Setup and IDE Support in the [Vue Docs TypeScript Guide](https://vuejs.org/guide/typescript/overview.html#project-setup).
